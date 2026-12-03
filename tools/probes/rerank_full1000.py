#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""全量 dev 1,000 题的 pool-200 重排打分，**存完整分数向量**（不是只存 best/top2）。

为什么要这一发：上一轮 join120 只存了标量摘要，于是「20 槽 cosine + 5 槽 rerank」这类
配额方案离线算不出来，只能再烧一次 CPU。存下 200 维分数向量后，任意混合比例（n_cos 段
按 cosine 取、其余按 rerank 取）都能离线切，不再重跑。

口径：
  一级池顺序＝pool200_orders.json（cosine 序，深度 200，1,000 题全覆盖，不重新检索）。
  重排＝bge-reranker-v2-m3 int8 ONNX / CPUExecutionProvider，max_len=192、batch=24、按长度排序。
  金标＝eval_dev_rows.jsonl 的 gold_pids。

健壮性（12-02 丢数据的教训）：逐题 append + flush + fsync；重启跳过已在档的 qid；
每 20 题打印滚动汇总；结束时汇总**先**从文件重算再打印，中途被杀也不影响已落盘数据。
"""
import io
import json
import os
import sys
import time

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer
from pathlib import Path

_RUNTIME = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "runtime")   # 仓库内运行时件（12-03 从 D:\Cache\RAG_Demo 移植）

MD = os.path.join(_RUNTIME, r"reranker\bge-reranker-v2-m3-int8")
OUT = os.path.join(_RUNTIME, "eval", r"rerank_probe")
RAW = Path(__file__).resolve().parents[2] / r"data\raw\medical_passages_full.tsv"
ROWSF = os.path.join(OUT, "full1000_rows.jsonl")
LOGF = os.path.join(OUT, "full1000.log")
POOL, MAXLEN, BATCH, THREADS = 200, 192, 24, 14


def log(msg):
    line = time.strftime("%H:%M:%S ") + msg
    print(line)
    sys.stdout.flush()
    with io.open(LOGF, "a", encoding="utf-8") as f:
        f.write(line + "\n")


orders = json.load(io.open(os.path.join(OUT, "pool200_orders.json"), encoding="utf-8"))["orders"]
dev = {}
for l in io.open(Path(__file__).resolve().parents[2] / "runtime" / "eval" / r"eval_full\eval_dev_rows.jsonl", encoding="utf-8"):
    r = json.loads(l)
    dev[str(r["qid"])] = r
qids = sorted(dev.keys(), key=lambda x: int(x))
log("dev 题数 {0}，其中一级池在档 {1}".format(len(qids), sum(1 for q in qids if q in orders)))

want = set()
for q in qids:
    want |= set(orders.get(q, [])[:POOL])
log("需要正文的唯一 pid {0} 条，开始流式回捞".format(len(want)))
texts = {}
t0 = time.time()
n = 0
for line in io.open(RAW, encoding="utf-8"):
    n += 1
    pr = line.rstrip("\n").split("\t")
    if len(pr) >= 2 and pr[0] in want:
        texts[pr[0]] = pr[1]
        if len(texts) == len(want):
            break
log("回捞 {0}/{1} 段，读了 {2} 行，用时 {3:.0f} s".format(len(texts), len(want), n, time.time() - t0))

opt = ort.SessionOptions()
opt.intra_op_num_threads = THREADS
opt.inter_op_num_threads = 1
opt.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
sess = ort.InferenceSession(os.path.join(MD, "model_int8.onnx"), sess_options=opt,
                            providers=["CPUExecutionProvider"])
tok = Tokenizer.from_file(os.path.join(MD, "tokenizer.json"))
tok.enable_padding(pad_id=1, pad_token="<pad>")
tok.enable_truncation(MAXLEN)
log("模型就绪（threads={0}）".format(THREADS))

done = set()
if os.path.exists(ROWSF):
    for l in io.open(ROWSF, encoding="utf-8"):
        try:
            done.add(json.loads(l)["qid"])
        except Exception:
            pass
log("在档 {0} 题，跳过；待跑 {1} 题".format(len(done), len(qids) - len(done)))

fh = io.open(ROWSF, "a", encoding="utf-8")
t_start = time.time()
cnt = 0
ms_list = []
for gi, qid in enumerate(qids, 1):
    if qid in done:
        continue
    g = set(str(x) for x in (dev[qid].get("gold_pids") or []))
    pids = orders[qid][:POOL]
    docs = [texts.get(p, "") or "空" for p in pids]
    idx = sorted(range(len(pids)), key=lambda i: len(docs[i]))
    sc = np.zeros(len(pids), dtype=np.float64)
    t1 = time.time()
    for st in range(0, len(idx), BATCH):
        part = idx[st:st + BATCH]
        enc = tok.encode_batch([(dev[qid]["query"], docs[i]) for i in part])
        ids = np.array([e.ids for e in enc], dtype=np.int64)
        am = np.array([e.attention_mask for e in enc], dtype=np.int64)
        sc[part] = sess.run(None, {"input_ids": ids, "attention_mask": am})[0].reshape(-1)
    ms = (time.time() - t1) * 1000.0
    ms_list.append(ms)
    order = [int(i) for i in np.argsort(-sc)]
    grank = None
    for pos, i in enumerate(order, 1):
        if pids[i] in g:
            grank = pos
            break
    crank = None
    for pos, p in enumerate(pids, 1):
        if p in g:
            crank = pos
            break
    row = {"qid": qid, "ms": round(ms, 1), "pool": pids,
           "scores": [round(float(x), 4) for x in sc],
           "gold": sorted(g), "cos_gold_rank": crank, "rerank_gold_rank": grank,
           "rerank_best": round(float(sc.max()), 4), "cos_top1": pids[0]}
    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    fh.flush()
    os.fsync(fh.fileno())
    cnt += 1
    if cnt % 20 == 0:
        el = time.time() - t_start
        med = float(np.median(ms_list))
        left = len(qids) - len(done) - cnt
        log("进度 {0}/{1}  中位 {2:.1f} s/题  已用 {3:.0f} min  预计再 {4:.0f} min  最近 qid {5} best={6:.3f}".format(
            cnt, len(qids) - len(done), med / 1000.0, el / 60.0, left * med / 1000.0 / 60.0, qid, row["rerank_best"]))
fh.close()
log("完成 {0} 题，用时 {1:.0f} min".format(cnt, (time.time() - t_start) / 60.0))
