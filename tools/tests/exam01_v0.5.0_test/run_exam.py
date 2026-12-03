# -*- coding: utf-8 -*-
"""试卷一执行器（总汇报者 `5e024a9a` 自用，区域归属：`tools/` 归总负责对话）。

跑法（**必须脱离会话后台跑**，100 题 × 约 10 s ≈ 17 min，超过会话后台 10 min 上限）：
    D:\Python\python.exe -X utf8 tools/run_exam.py --bank D:\Cache\RAG_Demo\exam\exam_01_bank.json \
        --out D:\Cache\RAG_Demo\exam\exam_01_run1.jsonl
断线重跑同一条命令即从已落盘的 id 续（增量 append ＋ flush ＋ fsync）。

只走 `RAG.api.answer()` 这一个门面（AGENTS §2：跨区只有一条路），不 import 任何 `RAG.` 子模块。
题目一律**不传 k**，就是要验新默认 15 真生效。

汇总口径（分母写死在代码里，避免事后被人换成好看的数）：
  召回(可及)率  ＝金标在注入集／dev 80 题
  拒答率        ＝拒答／全 100
  拒答召回      ＝应拒答题里被拒的／(噪声 20 ＋ 金标不在池 30)
  误杀率        ＝应作答却拒的／应作答 35
  噪声拒答率    ＝噪声 20 题里被拒的
  交付无支撑率  ＝已作答但金标不在注入集／已作答数
"""
import argparse
import hashlib
import io
import json
import os
import statistics as st
import sys
import time

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))  # 仓库根＝按目录深度算，不硬编机器路径
sys.path.insert(0, _ROOT)

_RUNTIME = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), "runtime")   # 仓库内运行时件（12-03 从 D:\Cache\RAG_Demo 移植）

ap = argparse.ArgumentParser()
ap.add_argument("--bank", default=os.path.join(_RUNTIME, "eval", r"exam\exam_01_bank.json"))
ap.add_argument("--out", default=os.path.join(_RUNTIME, "eval", r"exam\exam_01_run1.jsonl"))
ap.add_argument("--limit", type=int, default=0)
args = ap.parse_args()

from RAG import api                      # noqa: E402  唯一入口
from RAG import config                   # noqa: E402  只读快照，不改任何值

print("参数快照：K_DEFAULT={0} MAX_K={1} RRF_SLOTS={2} POOL={3} BATCH={4} th={5}".format(
    config.ANSWER_K_DEFAULT, config.ANSWER_MAX_K, config.ANSWER_RRF_SLOTS,
    config.RERANK_POOL, config.RERANK_BATCH, config.ANSWER_REFUSE_P1_BELOW))
print("重排权重在位：{0}".format(os.path.isfile(os.path.join(
    config.RERANK_MODEL_DIR, "model_int8.onnx"))))

bank = json.load(io.open(args.bank, encoding="utf-8"))
qs = bank["questions"]
done = set()
failed = 0
if os.path.isfile(args.out):
    for l in io.open(args.out, encoding="utf-8"):
        try:
            r = json.loads(l)
        except Exception:
            continue
        if r.get("error"):
            failed += 1          # 失败行**不算已完成** ⇒ 重跑会自动重试（否则会永久跳过这些题）
        else:
            done.add(r["id"])
print("题库 {0} 题｜在档 {1}｜失败待重试 {2}｜待跑 {3}".format(len(qs), len(done), failed, len(qs) - len(done)))
if args.limit:
    qs = qs[:args.limit]

fh = io.open(args.out, "a", encoding="utf-8")
started = time.time()
n_run = 0
for i, q in enumerate(qs):
    if q["id"] in done:
        continue
    t = time.perf_counter()
    row = {"id": q["id"], "qid": q["qid"], "group": q["group"], "expected": q["expected"],
           "query": q["query"], "gold_pids": q["gold_pids"], "anchor": q["anchor"]}
    try:
        out = api.answer(q["query"])      # 不传 k ⇒ 走默认 15
        row["ok"] = bool(out.get("ok"))
        row["refused"] = bool(out.get("refused"))
        row["reason"] = out.get("refuse_reason")
        row["verdict"] = (out.get("verification") or {}).get("verdict")
        row["wall_ms"] = round((time.perf_counter() - t) * 1000.0, 1)
        tt = out.get("timings") or {}
        row["timings"] = {k: tt.get(k) for k in ("search_ms", "generate_ms", "total_ms")}
        us = out.get("usage") or {}
        row["usage"] = {k: us.get(k) for k in ("p1", "rerank_ms", "rerank_pool", "rerank_scored",
                                               "rrf_overlap_cos25", "draft_prompt_tokens",
                                               "rerank_mode", "rr_logit_min", "rr_logit_median",
                                               "rr_logit_max", "rr_logit_std", "pruned", "kept_n",
                                               "min_keep_fired", "ctx_entity_density", "ctx_generic_ratio")}
        cit = out.get("citations") or []
        row["n_citations"] = len(cit)
        gp = set(str(x) for x in q["gold_pids"])
        row["gold_in_citations"] = bool(gp & set(str(c.get("pid")) for c in cit))
        row["cited_pids"] = [str(c.get("pid")) for c in cit]
        ans = out.get("answer") or ""
        row["answer_chars"] = len(ans)
        row["answer"] = ans
        row["draft"] = out.get("raw_answer") or ""
        row["emergency"] = bool(out.get("emergency"))
        row["caveat"] = out.get("caveat")
        row["issues"] = out.get("issues") or []
        stt = out.get("status") or {}
        row["retrieval_timings"] = stt.get("timings") or {}
    except Exception as exc:               # noqa: BLE001 - 单题失败不许打死整卷
        row["error"] = "{0}: {1}".format(type(exc).__name__, exc)
    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    fh.flush()
    os.fsync(fh.fileno())
    n_run += 1
    if n_run % 5 == 0 or n_run == 1:
        el = time.time() - started
        print("进度 {0}/{1}｜用时 {2:.0f}s｜预计再 {3:.0f}s｜本题 {4:.1f}s｜{5} refused={6}".format(
            len(done) + n_run, len(qs), el, (el / max(n_run, 1)) * (len(qs) - len(done) - n_run),
            row.get("wall_ms", 0.0) / 1000.0, q["group"], row.get("refused")))
fh.close()
print("本轮跑完，用时 {0:.1f} min".format((time.time() - started) / 60.0))

# ── 汇总 ──
rows = [json.loads(l) for l in io.open(args.out, encoding="utf-8") if l.strip()]
rows = {r["id"]: r for r in rows}.values()
rows = sorted(rows, key=lambda r: r["id"])
dev = [r for r in rows if r["group"] != "noise"]
noise = [r for r in rows if r["group"] == "noise"]
answered = [r for r in rows if not r.get("refused") and not r.get("error")]
sa = [r for r in rows if r["expected"] == "answer"]
sr = [r for r in rows if r["expected"] == "refuse"]
ap_ = [r for r in rows if r["expected"] == "answerable_partial"]


def pct(a, b):
    return "—（分母 0）" if not b else "{0:.1f}%（{1}/{2}）".format(100.0 * a / b, a, b)


def med(vals):
    v = [float(x) for x in vals if x is not None]
    return round(st.median(v), 1) if v else None


print("\n================ 试卷一成绩 ================")
print("总题数 {0}｜报错 {1}".format(len(rows), sum(1 for r in rows if r.get("error"))))
print("召回(可及)率      dev 80 题里金标进注入集 ：{0}".format(
    pct(sum(1 for r in dev if r.get("gold_in_citations")), len(dev))))
print("拒答率(全体)      100 题里被拒           ：{0}".format(
    pct(sum(1 for r in rows if r.get("refused")), len(rows))))
print("拒答召回          应拒答题里被拒         ：{0}".format(
    pct(sum(1 for r in sr if r.get("refused")), len(sr))))
print("  其中 噪声 20 题被拒                       ：{0}".format(
    pct(sum(1 for r in noise if r.get("refused")), len(noise))))
print("  其中 金标不在池 30 题被拒                 ：{0}".format(
    pct(sum(1 for r in sr if r["group"] == "g_not_in_pool" and r.get("refused")),
        sum(1 for r in sr if r["group"] == "g_not_in_pool"))))
print("误杀率            应作答却被拒           ：{0}".format(
    pct(sum(1 for r in sa if r.get("refused")), len(sa))))
print("交付无支撑率      已作答里金标不在注入集 ：{0}".format(
    pct(sum(1 for r in answered if not r.get("gold_in_citations")), len(answered))))
print("判不了(人工待判)  answerable_partial     ：{0} 题，其中已作答 {1} 题".format(
    len(ap_), sum(1 for r in ap_ if not r.get("refused"))))
print("\n拒答原因分布 ：{0}".format(json.dumps(
    dict((k, sum(1 for r in rows if r.get("reason") == k)) for k in
         set(r.get("reason") for r in rows if r.get("refused"))), ensure_ascii=False)))
print("校验 verdict 分布：{0}".format(json.dumps(
    dict((k, sum(1 for r in rows if r.get("verdict") == k)) for k in
         set(r.get("verdict") for r in rows)), ensure_ascii=False)))
print("\n延迟（ms）：整链中位 {0}／p95 {1}｜检索 {2}｜重排 {3}｜生成 {4}".format(
    med([r.get("wall_ms") for r in rows]),
    (lambda v: round(sorted(v)[int(len(v) * 0.95)], 1) if v else None)(
        [float(r["wall_ms"]) for r in rows if r.get("wall_ms") is not None]),
    med([(r.get("timings") or {}).get("search_ms") for r in rows]),
    med([(r.get("usage") or {}).get("rerank_ms") for r in rows]),
    med([(r.get("timings") or {}).get("generate_ms") for r in rows])))
print("重排 logits 分布（C-8 第 5 项监控量，中位）：min {0}／median {1}／max {2}／std {3}".format(
    med([(r.get("usage") or {}).get("rr_logit_min") for r in rows]),
    med([(r.get("usage") or {}).get("rr_logit_median") for r in rows]),
    med([(r.get("usage") or {}).get("rr_logit_max") for r in rows]),
    med([(r.get("usage") or {}).get("rr_logit_std") for r in rows])))
print("上下文纯度（C-8 第 4 项，仅监控、非判据，中位）：实体密度 {0}／通用词占比 {1}".format(
    med([(r.get("usage") or {}).get("ctx_entity_density") for r in rows]),
    med([(r.get("usage") or {}).get("ctx_generic_ratio") for r in rows])))
print("修剪层默认关：pruned>0 的题数 {0}／kept_n 中位 {1}／min_keep 触发题数 {2}".format(
    sum(1 for r in rows if (r.get("usage") or {}).get("pruned")),
    med([(r.get("usage") or {}).get("kept_n") for r in rows]),
    sum(1 for r in rows if (r.get("usage") or {}).get("min_keep_fired"))))
print("注入段数 中位 {0}／min {1}／max {2}".format(
    med([r.get("n_citations") for r in answered]),
    min([r.get("n_citations", 0) for r in answered] or [0]),
    max([r.get("n_citations", 0) for r in answered] or [0])))
_devs = [abs(float((r.get("usage") or {}).get("p1")) - float(r["anchor"]["p1_off"]))
         for r in rows if r.get("anchor", {}).get("p1_off") is not None
         and (r.get("usage") or {}).get("p1") is not None]
print("p1 中位 {0}｜与离线锚点最大偏差 {1}（可对比题数 {2}；"
      "被粗闸拦下的题没有 p1，不参与该统计——12-03 首卷曾因把 None 当 0 而误报偏差 0.27）".format(
    med([(r.get("usage") or {}).get("p1") for r in rows]),
    round(max(_devs), 6) if _devs else None, len(_devs)))

raw_sha = hashlib.sha256(open(args.out, "rb").read()).hexdigest()
summ = {"name": "exam_01", "n": len(rows), "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "source_file": os.path.basename(args.out), "source_sha256": raw_sha,
        "config_snapshot": {"K_DEFAULT": config.ANSWER_K_DEFAULT, "RRF_SLOTS": config.ANSWER_RRF_SLOTS,
                            "POOL": config.RERANK_POOL, "BATCH": config.RERANK_BATCH,
                            "th": config.ANSWER_REFUSE_P1_BELOW}}
sp = os.path.join(os.path.dirname(args.out), "exam_01_summary.json")
io.open(sp, "w", encoding="utf-8").write(json.dumps(summ, ensure_ascii=False, indent=1))
print("\n摘要落盘 {0}（source_sha256 {1}…）".format(sp, raw_sha[:16]))
