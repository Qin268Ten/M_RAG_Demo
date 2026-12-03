#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""k=25 两段探针（总汇报者 5e024a9a，2026-12-02）。

阶段 1（不调生成）：1,000 题在 n_results=25 下，把四种提示词预算方案全量算一遍——注入几段、
   prompt 多少字、按实测 0.647 token/字折成 ctx 占比。回答"k=25 要不要提预算、提到多少"。
阶段 2（调模型，120 题分层）：真走 retrieval.search(k=25) → build_prompt(选定方案) → 草稿
   → **支撑校验第二次调用**（SUPPORTED/UNSUPPORTED）。回答"无证据就拒答"这层能不能落地：
   拦截率（miss 桶里多少被判定 unsupported）与误杀率（r1 桶里多少正确回答被误杀）。

只读 data/，不写仓库；产物落 D:\\Cache\\RAG_Demo\\k25_probe\\。
"""
import io
import json
import os
import random
import re
import sys
import time

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # 仓库根＝按目录深度算，不硬编机器路径
sys.path.insert(0, _ROOT)
from RAG import answer as A, config, embedding, retrieval, vectorstore  # noqa: E402
from pathlib import Path

_RUNTIME = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "runtime")   # 仓库内运行时件（12-03 从 D:\Cache\RAG_Demo 移植）

OUT = os.path.join(_RUNTIME, "eval", r"k25_probe")
if not os.path.isdir(OUT):
    os.makedirs(OUT)
DEV = os.path.join(_RUNTIME, "eval", r"eval_full\eval_dev_rows.jsonl")
CORPUS = Path(__file__).resolve().parents[2] / r"data\raw\medical_passages_full.tsv"
TOK_PER_CHAR = 0.647   # 今日实测：prompt 4,639 字 → prompt_eval_count 3,003
CTX = 4096

dev = [json.loads(l) for l in io.open(DEV, encoding="utf-8")]
buckets = json.load(io.open(Path(__file__).resolve().parents[2] / "runtime" / "eval" / r"k25_buckets.json", encoding="utf-8"))
by = {str(r["qid"]): r for r in dev}
print("dev=%d  collection=%s  ef_search=%s  llm=%s  模型=%s"
      % (len(dev), config.COLLECTION, config.HNSW_EF_SEARCH, config.LLM_MODEL, config.EMBEDDING_MODEL))

# ── 阶段 1 ─────────────────────────────────────────────────────────────────
PLANS = [("A_current", 2600, 220), ("B_4600_140", 4600, 140),
         ("C_5200_160", 5200, 160), ("D_6100_220", 6100, 220)]
K = 25
col = vectorstore.get_collection(config.COLLECTION)
print("col.count()=%d" % col.count())

t0 = time.time()
vecs = embedding.embed_all([r["query"] for r in dev])
print("[p1] 1,000 条 query 向量化 %.1f s" % (time.time() - t0))

t0 = time.time()
pid_lists = {}
gold_rank = {}
for r, vec in zip(dev, vecs):
    qid = str(r["qid"])
    gold = {str(g) for g in (r.get("gold_pids") or [])}
    hits = vectorstore.top_hits(col, vec, K, with_documents=False)
    order = [str(h["metadata"].get("pid")) for h in hits]
    pid_lists[qid] = order
    gold_rank[qid] = next((j + 1 for j, p in enumerate(order) if p in gold), None)
print("[p1] 检索完成 %.1f s" % (time.time() - t0))

need = set()
for order in pid_lists.values():
    need |= set(order)
texts = {}
t0 = time.time()
for line in io.open(CORPUS, encoding="utf-8"):
    pr = line.rstrip("\n").split("\t")
    if len(pr) >= 2 and pr[0] in need:
        texts[pr[0]] = pr[1]
print("[p1] 正文回捞 %d/%d 段，%.1f s" % (len(texts), len(need), time.time() - t0))

hit = sum(1 for v in gold_rank.values() if v)
print("\n== 阶段 1：k=25 命中与预算 ==")
print("  hit@25 = %d/%d (%.2f%%)   （离线口径 482）" % (hit, len(dev), 100.0 * hit / len(dev)))

p1 = {"hit25": hit, "plans": {}}
for name, budget, cap in PLANS:
    oldb, oldc = config.ANSWER_PROMPT_MAX_CHARS, config.ANSWER_PASSAGE_MAX_CHARS
    config.ANSWER_PROMPT_MAX_CHARS, config.ANSWER_PASSAGE_MAX_CHARS = budget, cap
    try:
        inj, chars, trunc = [], [], 0
        for r in dev:
            qid = str(r["qid"])
            res = [{"pid": p, "rank": i + 1, "text": texts.get(p, "")} for i, p in enumerate(pid_lists[qid])]
            prompt, injected = A.build_prompt(r["query"], res)
            inj.append(len(injected))
            chars.append(len(prompt))
            trunc += sum(1 for x in injected if len((x.get("text") or "").strip()) > cap)
    finally:
        config.ANSWER_PROMPT_MAX_CHARS, config.ANSWER_PASSAGE_MAX_CHARS = oldb, oldc
    inj_sorted = sorted(inj)
    ch_sorted = sorted(chars)
    full = sum(1 for x in inj if x == K)
    tok_med = TOK_PER_CHAR * ch_sorted[len(ch_sorted) // 2]
    tok_max = TOK_PER_CHAR * ch_sorted[-1]
    tok_p99 = TOK_PER_CHAR * ch_sorted[int(0.99 * len(ch_sorted)) - 1]
    print("  %-11s 预算%5d 每段%3d → 注入满 %2d 段的题 %4d/%d｜中位注入 %.1f 段｜"
          "prompt 字 med=%d p99=%d max=%d｜tok med≈%.0f p99≈%.0f max≈%.0f（%.0f%% ctx）｜段内截断 %d 次"
          % (name, budget, cap, K, full, len(dev), sum(inj) / float(len(inj)),
             ch_sorted[len(ch_sorted) // 2], ch_sorted[int(0.99 * len(ch_sorted)) - 1], ch_sorted[-1],
             tok_med, tok_p99, tok_max, 100.0 * tok_max / CTX, trunc))
    p1["plans"][name] = {"budget": budget, "cap": cap, "full25": full, "inj_mean": sum(inj) / float(len(inj)),
                         "inj_min": inj_sorted[0], "chars_med": ch_sorted[len(ch_sorted) // 2],
                         "chars_p99": ch_sorted[int(0.99 * len(ch_sorted)) - 1], "chars_max": ch_sorted[-1],
                         "tok_p99": round(tok_p99), "tok_max": round(tok_max), "truncated_passages": trunc}
json.dump(p1, io.open(os.path.join(OUT, "phase1.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

# ── 阶段 2 ─────────────────────────────────────────────────────────────────
PLAN = ("B_4600_140", 4600, 140)
ALLOC = [("r1", 25), ("r2_5", 20), ("r6_10", 12), ("r11_20", 15), ("r21_25", 12), ("miss", 36)]
rng = random.Random(20261202)
sample = []
for bname, take in ALLOC:
    pool = buckets[bname]
    step = max(1, len(pool) // take)
    picked = pool[::step][:take]
    for qid in picked:
        sample.append((bname, qid))
    print("  抽样 %-8s 桶 %3d → %2d 题" % (bname, len(pool), len(picked)))
print("\n== 阶段 2：%d 题真跑草稿 + 支撑校验（方案 %s）==" % (len(sample), PLAN[0]))

VERIFY_SYS = (
    "你是中文医疗答案校验器。只依据【参考段落】判断【候选答案】是否站得住。"
    "判定标准：候选答案里每一条医学说法都能在参考段落里直接找到依据，才算支撑。"
    "只要有一条在段落里找不到依据，或段落根本回答不了这个问题，就算不支撑。"
    "输出**只允许一个英文词**：支撑输出 SUPPORTED，不支撑输出 UNSUPPORTED。不要解释。"
)
_NORMVER = re.compile(r"[^a-z]+")


def parse_verdict(text):
    """unsupported 先判——'UNSUPPORTED' 含子串 'SUPPORTED'，反过来会把不支撑误判成支撑。"""
    if not text:
        return "empty"
    n = _NORMVER.sub("", text.lower())
    if "unsupported" in n:
        return "UNSUPPORTED"
    if "supported" in n:
        return "SUPPORTED"
    return "unparsed"


rows = []
t_start = time.time()
for i, (bname, qid) in enumerate(sample, 1):
    r = by[qid]
    q = r["query"]
    gold = {str(g) for g in (r.get("gold_pids") or [])}
    oldb, oldc, oldm = (config.ANSWER_PROMPT_MAX_CHARS, config.ANSWER_PASSAGE_MAX_CHARS, config.ANSWER_MAX_K)
    config.ANSWER_PROMPT_MAX_CHARS, config.ANSWER_PASSAGE_MAX_CHARS, config.ANSWER_MAX_K = PLAN[1], PLAN[2], K
    try:
        res = retrieval.search(q, k=K, collection=None, dedup=False)
        results = res.get("results") or []
        prompt, injected = A.build_prompt(q, results)
        draft = None
        draft_kind = "not_called"
        ptok = etok = None
        wall = None
        if injected:
            g = A.generation.generate(prompt, system=A.SYSTEM_PROMPT)
            draft = g["text"]
            ptok, etok, wall = g.get("prompt_tokens"), g.get("eval_tokens"), g.get("wall_ms")
            refused, draft_kind = A.parse_refusal(draft)
        vtext = vtok = None
        verdict = "skipped"
        if draft and draft_kind in ("answer", "dirty"):
            vp = prompt + "\n\n【候选答案】" + draft.strip()
            g2 = A.generation.generate(vp, system=VERIFY_SYS, num_predict=8)
            vtext = g2["text"]
            vtok = g2.get("prompt_tokens")
            verdict = parse_verdict(vtext)
        elif draft_kind in ("clean", "empty"):
            verdict = "already_refused"
        row = {
            "band": bname, "qid": qid, "query": q,
            "gold_rank": gold_rank.get(qid),
            "n_results": len(results),
            "injected": len(injected),
            "gold_injected": any(str(x.get("pid")) in gold for x in injected),
            "top1_score": (results[0].get("score") if results else None),
            "prompt_chars": len(prompt),
            "draft_kind": draft_kind,
            "draft": (draft or "")[:400],
            "draft_tokens": etok,
            "prompt_tokens": ptok,
            "verify_prompt_tokens": vtok,
            "verdict": verdict,
            "verify_raw": (vtext or "")[:60],
            "gen_ms": wall,
        }
        rows.append(row)
        if i % 10 == 0:
            print("  %3d/%d 题  %.0f s" % (i, len(sample), time.time() - t_start))
    except Exception as exc:
        rows.append({"band": bname, "qid": qid, "error": "%s: %s" % (type(exc).__name__, str(exc)[:200])})
        print("  qid %s 异常 %s: %s" % (qid, type(exc).__name__, str(exc)[:150]))
    finally:
        config.ANSWER_PROMPT_MAX_CHARS, config.ANSWER_PASSAGE_MAX_CHARS, config.ANSWER_MAX_K = oldb, oldc, oldm
json.dump(rows, io.open(os.path.join(OUT, "phase2_rows.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("\n阶段 2 用时 %.0f s，%d 题" % (time.time() - t_start, len(rows)))

# ── 交叉表 ─────────────────────────────────────────────────────────────────
print("\n== 桶 × 判定 ==")
print("  %-9s %5s %8s %11s %11s %9s %7s" % ("桶", "n", "已拒答", "SUPPORTED", "UNSUPPORTED", "误杀/正解", "无据拦下"))
agg = {}
for bname, _ in ALLOC:
    rs = [x for x in rows if x.get("band") == bname and "verdict" in x]
    n = len(rs)
    refused = sum(1 for x in rs if x["verdict"] == "already_refused")
    sup = sum(1 for x in rs if x["verdict"] == "SUPPORTED")
    unsup = sum(1 for x in rs if x["verdict"] == "UNSUPPORTED")
    unpar = sum(1 for x in rs if x["verdict"] in ("unparsed", "empty", "skipped"))
    # 误杀＝金标已注入却被判不支撑；净拦下＝无据作答（金标未注入）被判不支撑
    kill = sum(1 for x in rs if x["verdict"] == "UNSUPPORTED" and x["gold_injected"])
    caught = sum(1 for x in rs if x["verdict"] == "UNSUPPORTED" and not x["gold_injected"])
    ungrounded = sum(1 for x in rs if not x["gold_injected"] and x["draft_kind"] == "answer")
    agg[bname] = dict(n=n, refused=refused, sup=sup, unsup=unsup, unpar=unpar, kill=kill,
                      caught=caught, ungrounded=ungrounded)
    print("  %-9s %5d %8d %11d %11d %9d %7d   （无据作答 %d 题）"
          % (bname, n, refused, sup, unsup, kill, caught, ungrounded))

tot = sum(a["n"] for a in agg.values())
print("\n  合计 %d 题｜草稿已自拒 %d｜校验拦下 UNSUPPORTED %d（其中金标未注入 %d、金标已注入=%误杀 %d）"
      % (tot, sum(a["refused"] for a in agg.values()), sum(a["unsup"] for a in agg.values()),
         sum(a["caught"] for a in agg.values()), sum(a["kill"] for a in agg.values())))
g1 = [x for x in rows if x.get("band") == "r1" and "verdict" in x]
if g1:
    print("  r1 桶误杀率 = %d/%d = %.1f%%" % (agg["r1"]["kill"], agg["r1"]["n"],
                                            100.0 * agg["r1"]["kill"] / max(agg["r1"]["n"], 1)))
ungrounded_all = [x for x in rows if "verdict" in x and not x["gold_injected"] and x["draft_kind"] == "answer"]
if ungrounded_all:
    flip = sum(1 for x in ungrounded_all if x["verdict"] == "UNSUPPORTED")
    print("  无据作答样本 %d 题里校验拦下 %d 题 = %.1f%%" % (len(ungrounded_all), flip, 100.0 * flip / len(ungrounded_all)))
ptoks = [x["prompt_tokens"] for x in rows if x.get("prompt_tokens")]
vptoks = [x["verify_prompt_tokens"] for x in rows if x.get("verify_prompt_tokens")]
if ptoks:
    pt = sorted(ptoks)
    print("\n  草稿 prompt_tokens: med=%d p95=%d max=%d（%.0f%% ctx）"
          % (pt[len(pt) // 2], pt[int(0.95 * len(pt)) - 1], pt[-1], 100.0 * pt[-1] / CTX))
if vptoks:
    vt = sorted(vptoks)
    print("  校验 prompt_tokens: med=%d p95=%d max=%d（%.0f%% ctx）"
          % (vt[len(vt) // 2], vt[int(0.95 * len(vt)) - 1], vt[-1], 100.0 * vt[-1] / CTX))
gt = [x["gen_ms"] for x in rows if x.get("gen_ms")]
if gt:
    gt = sorted(gt)
    print("  草稿 wall_ms med=%.0f max=%.0f｜阶段 2 平均 %.2f s/题"
          % (gt[len(gt) // 2], gt[-1], (time.time() - t_start) / float(len(rows))))
json.dump(agg, io.open(os.path.join(OUT, "phase2_summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("\n产物：", OUT)
