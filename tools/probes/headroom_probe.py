# -*- coding: utf-8 -*-
"""Headroom decomposition above RRF: what layer is still losing questions.

Offline only. Reads cached artifacts:
  rerank_probe/full1000_rows.jsonl   (pool = cos top-200 pids, scores = rerank logits)
  rerank_probe/cos200_scores.jsonl   (dists, query_ms)
  rerank_probe/pid_lens_full.json    (pid -> char length)

For each pool depth N in {50,75,100,150,200}:
  ceiling(N)  = gold inside cos top-N            <- oracle for ANY selector at depth N
  rrf(N)      = RRF k=30 over (cos rank, rerank rank), top 25
  rr(N)       = pure rerank top-25 inside pool
  cos25       = cosine top-25 (prefix, depth-independent)
  fusion_loss = gold in pool AND gold in rr top-25 AND gold NOT in rrf25
  rerank_loss = gold in pool AND gold NOT in rr top-25
Also: length exposure of pool passages vs reranker max_len=192,
      and whether rerank_loss golds are longer than pool median.
"""
import json
import os

import numpy as np

_RUNTIME = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "runtime")   # 仓库内运行时件（12-03 从 D:\Cache\RAG_Demo 移植）

BASE = os.path.join(_RUNTIME, "eval", r"rerank_probe")
SLOTS, RRF_K = 25, 30
MAXLEN = 192
DEPTHS = [50, 75, 100, 150, 200]

rows = []
with open(os.path.join(BASE, "full1000_rows.jsonl"), encoding="utf-8") as fh:
    for line in fh:
        line = line.strip()
        if line:
            rows.append(json.loads(line))

cosrows = {}
with open(os.path.join(BASE, "cos200_scores.jsonl"), encoding="utf-8") as fh:
    for line in fh:
        line = line.strip()
        if line:
            r = json.loads(line)
            cosrows[str(r["qid"])] = r

lens = {}
p = os.path.join(BASE, "pid_lens_full.json")
if os.path.exists(p):
    with open(p, encoding="utf-8") as fh:
        lens = json.load(fh)
lens = dict((str(k), int(v)) for k, v in lens.items())

print("n =", len(rows), "| lens available =", len(lens))
qms = np.array([cosrows[str(r["qid"])].get("query_ms", np.nan) for r in rows], float)
qms = qms[~np.isnan(qms)]
print("cos retrieval query_ms: median %.1f  p90 %.1f  max %.1f (depth 200)"
      % (np.median(qms), np.percentile(qms, 90), qms.max()))
print()


def rrf(pool, sc, k=RRF_K, total=SLOTS):
    order = np.argsort(-np.asarray(sc, float))
    cr = dict((str(p), i + 1) for i, p in enumerate(pool))
    rk = dict((str(pool[int(idx)]), pos + 1) for pos, idx in enumerate(order))
    s = dict((p, 1.0 / (k + cr[p]) + 1.0 / (k + rk[p])) for p in cr)
    return [x for x, _v in sorted(s.items(), key=lambda t: -t[1])[:total]]


hdr = ("depth  ceiling  rrf30  rr25  cos25  fusion_loss  rerank_loss  "
       "gold_rank_in_rr(med, for losses)")
print(hdr)
out = []
for N in DEPTHS:
    ceil_n = rrf_n = rr_n = cos_n = 0
    fus = rql = 0
    rr_ranks_of_loss = []
    for r in rows:
        gold = set(str(g) for g in r["gold"])
        pool = [str(x) for x in r["pool"][:N]]
        sc = list(r["scores"][:N])
        pset = set(pool)
        inc = bool(gold & pset)
        ceil_n += int(inc)
        sel = set(rrf(pool, sc))
        hit = bool(gold & sel)
        rrf_n += int(hit)
        order = np.argsort(-np.asarray(sc, float))
        rr_list = [pool[int(i)] for i in order][:SLOTS]
        rr_n += int(bool(gold & set(rr_list)))
        cos_n += int(bool(gold & set(pool[:SLOTS])))
        if inc:
            in_rr25 = bool(gold & set(rr_list))
            if in_rr25 and not hit:
                fus += 1
            if not in_rr25:
                rql += 1
                pos = [i for i, pid in enumerate(order) if pid in gold]
                if pos:
                    rr_ranks_of_loss.append(int(pos[0]) + 1)
    med = int(np.median(rr_ranks_of_loss)) if rr_ranks_of_loss else -1
    print("%5d  %7d  %5d  %4d  %5d  %11d  %11d  %d"
          % (N, ceil_n, rrf_n, rr_n, cos_n, fus, rql, med))
    out.append(dict(depth=N, ceiling=ceil_n, rrf=rrf_n, rr=rr_n, cos=cos_n,
                    fusion_loss=fus, rerank_loss=rql))

print()
print("--- unreachable (gold not in cos top-200): %d questions = %.1f%%"
      % (1000 - out[-1]["ceiling"], (1000 - out[-1]["ceiling"]) / 10.0))
print("--- at depth 200: rrf %d of ceiling %d => selector efficiency %.1f%%; "
      "remaining headroom %d q = %.1f pp"
      % (out[-1]["rrf"], out[-1]["ceiling"],
         100.0 * out[-1]["rrf"] / out[-1]["ceiling"],
         out[-1]["ceiling"] - out[-1]["rrf"],
         (out[-1]["ceiling"] - out[-1]["rrf"]) / 10.0))
print("--- at depth 100: rrf %d of ceiling %d => efficiency %.1f%%; headroom %d q = %.1f pp"
      % (out[2]["rrf"], out[2]["ceiling"], 100.0 * out[2]["rrf"] / out[2]["ceiling"],
         out[2]["ceiling"] - out[2]["rrf"], (out[2]["ceiling"] - out[2]["rrf"]) / 10.0))

# ---- length exposure vs reranker max_len -------------------------------
print()
allp = []
gold_len, nongold_len = [], []
for r in rows:
    pool = [str(x) for x in r["pool"][:100]]
    gold = set(str(g) for g in r["gold"])
    allp.extend(pool)
    for pid in pool:
        L = lens.get(pid)
        if L is None:
            continue
        (gold_len if pid in gold else nongold_len).append(L)
allp_u = list(dict.fromkeys(allp))
Lu = [lens[p] for p in allp_u if p in lens]
if Lu:
    arr = np.array(Lu)
    over = int((arr > MAXLEN).sum())
    print("pool(100) unique passages with length: %d | median %.0f chars | p90 %.0f | max %.0f"
          % (len(arr), np.median(arr), np.percentile(arr, 90), arr.max()))
    print("exceeding reranker max_len=%d chars: %d = %.2f%% of pool passages"
          % (MAXLEN, over, 100.0 * over / len(arr)))
    for nm, xs in (("gold", gold_len), ("non-gold", nongold_len)):
        if xs:
            a = np.array(xs)
            print("  %-9s n=%5d median %.0f  >%d chars: %.2f%%"
                  % (nm, len(a), np.median(a), MAXLEN, 100.0 * (a > MAXLEN).mean()))
else:
    print("pid_lens_full.json missing or empty -> length exposure not computed")

with open(os.path.join(BASE, "headroom_summary.json"), "w", encoding="utf-8") as fh:
    json.dump(dict(per_depth=out, maxlen=MAXLEN, slots=SLOTS, rrf_k=RRF_K),
              fh, ensure_ascii=False, indent=1)
print()
print("wrote", os.path.join(BASE, "headroom_summary.json"))
