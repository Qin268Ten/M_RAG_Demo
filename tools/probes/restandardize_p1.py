# -*- coding: utf-8 -*-
"""Provisional re-standardization of the p1 threshold: batch=1 vs my old batch shape.

Same questions, same cosine pool -> the ONLY difference is how the rerank scores were
obtained (batch=1 vs pool-200 length-sorted batch=24). n is currently ~167, so every
aggregate count is labelled provisional (1 question = 0.6pp at n=167).

Also reports the per-question p1 shift, which is far more informative than counts:
the threshold has to be re-derived by exactly that amount.
"""
import io
import json
import os

import numpy as np

_RUNTIME = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "runtime")   # 仓库内运行时件（12-03 从 D:\Cache\RAG_Demo 移植）

OUT = os.path.join(_RUNTIME, "eval", r"c6_accept")
PROBE = os.path.join(_RUNTIME, "eval", r"rerank_probe")
RRF_K, SLOTS = 30, 25


def load(path, key="qid"):
    d = {}
    if not os.path.exists(path):
        return d
    for line in io.open(path, encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except ValueError:
            continue
        d[str(r[key])] = r
    return d


b1 = load(os.path.join(OUT, "b1_rows.jsonl"))
old = load(os.path.join(PROBE, "full1000_rows.jsonl"))
print("b1 rows: %d | cached old rows: %d" % (len(b1), len(old)))
if not b1:
    raise SystemExit("no b1 rows yet")
k0 = sorted(b1.keys())[:1]
print("b1 record keys:", sorted(b1[k0[0]].keys()))
print("old record keys:", sorted(old[k0[0]].keys()))


def rrf(pool, sc, k=RRF_K, total=SLOTS):
    pool = [str(x) for x in pool]
    order = np.argsort(-np.asarray(sc, float))
    cr = dict((p, i + 1) for i, p in enumerate(pool))
    rk = dict((pool[int(i)], pos + 1) for pos, i in enumerate(order))
    s = dict((p, 1.0 / (k + cr[p]) + 1.0 / (k + rk[p])) for p in cr)
    return [x for x, _v in sorted(s.items(), key=lambda t: -t[1])[:total]]


def p1_of(sc):
    sc = np.asarray(sc, float)
    e = np.exp(sc - sc.max())
    return float((e / e.sum()).max())


def auc(pos, neg):
    if not pos or not neg:
        return float("nan")
    a = np.asarray(pos + neg, float)
    order = np.argsort(a, kind="mergesort")
    ranks = np.empty(len(a), float)
    sv = a[order]
    i = 0
    while i < len(sv):
        j = i
        while j + 1 < len(sv) and sv[j + 1] == sv[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2.0 + 1.0
        i = j + 1
    np_, nn = len(pos), len(neg)
    s_pos = ranks[:np_].sum()
    return (s_pos - np_ * (np_ + 1) / 2.0) / (np_ * nn)


def calibrate(recs, depth, source):
    """recs: list of (pool, scores, goldset). Returns dict of metrics."""
    pos_p1, neg_p1 = [], []
    hits = lost = ceil = rr_hits = 0
    for pool, sc, gold in recs:
        pool = [str(x) for x in pool[:depth]]
        sc = list(sc[:depth])
        if not pool:
            continue
        sel = set(rrf(pool, sc))
        inpool = bool(gold & set(pool))
        ceil += int(inpool)
        hit = bool(gold & sel)
        hits += int(hit)
        rr_top = set(pool[int(i)] for i in np.argsort(-np.asarray(sc, float))[:SLOTS])
        rr_hits += int(bool(gold & rr_top))
        c25 = set(pool[:SLOTS])
        if (gold & c25) and not hit:
            lost += 1
        v = p1_of(sc)
        (pos_p1 if hit else neg_p1).append(v)
    lo = min(len(pos_p1), 1)
    best = None
    for th in np.unique(np.round(np.array(sorted(neg_p1) + pos_p1 + [0]), 6)):
        refused = sum(1 for v in neg_p1 if v < th) / max(len(neg_p1), 1)
        kill = sum(1 for v in pos_p1 if v < th) / max(len(pos_p1), 1)
        if refused >= 0.70:
            best = (float(th), refused, kill)
            break
    return dict(depth=depth, source=source, n=len(recs), ceiling=ceil, rrf=hits,
                rr25=rr_hits, cos25_lost=lost, n_pos=len(pos_p1), n_neg=len(neg_p1),
                auc=auc(pos_p1, neg_p1), th=best[0] if best else None,
                refusal=best[1] if best else None, kill=best[2] if best else None,
                deliver=(1 - (best[2] if best else 0)) * len(pos_p1))


for depth in (100, 50):
    recs_b1, recs_old, paired = [], [], []
    for q, r in b1.items():
        if q not in old:
            continue
        gold = set(str(g) for g in r["gold"])
        pb, sb = r["pool"], r["scores"]
        po, so = old[q]["pool"], old[q]["scores"]
        recs_b1.append((pb, sb, gold))
        recs_old.append((po, so, gold))
        paired.append((q, pb, po, sb, so, gold))
    print("\n=== paired n = %d (同一批评题、同一级池，只差打分批形) ===" % len(paired))
    for src, recs in (("batch=1", recs_b1), ("old(200批形切前缀)", recs_old)):
        m = calibrate(recs, depth, src)
        print(" depth %-3d %-22s ceiling %3d  rrf %3d (%.1f%%)  rr25 %3d  cos25丢 %2d  "
              "AUC %.3f  th %.4f  拒 %.3f  误杀 %.1f%%  交付 %.1f%%"
              % (m["depth"], m["source"], m["ceiling"], m["rrf"], 100.0 * m["rrf"] / len(recs),
                 m["rr25"], m["cos25_lost"], m["auc"], m["th"] or -1, m["refusal"] or -1,
                 100.0 * (m["kill"] or 0), 100.0 * m["deliver"] / len(recs)))
    # per-question shift + rank agreement
    d100, agree, setov = [], [], []
    for q, pb, po, sb, so, gold in paired:
        a, b = np.asarray(sb[:depth], float), np.asarray(so[:depth], float)
        if len(a) != len(b):
            continue
        d100.append(np.abs(a - b).max())
        ia = [pb[int(i)] for i in np.argsort(-a)[:SLOTS]]
        ib = [po[int(i)] for i in np.argsort(-b)[:SLOTS]]
        agree.append(len(set(ia) & set(ib)))
        setov.append(len(set(pb[:depth]) & set(po[:depth])))
    d = np.asarray(d100)
    ag = np.asarray(agree)
    print(" 跨批形分数差(max abs logit, 池深 %d): median %.3f  p90 %.3f  max %.3f"
          % (depth, np.median(d), np.percentile(d, 90), d.max()))
    print(" top-25 名次一致率: median %.1f/25  mean %.1f/25  完全一致 %d/%d"
          % (np.median(ag), ag.mean(), int((ag == 25).sum()), len(ag)))
    print(" 候选集合重叠: median %.1f/%d (应恒 %d＝池子一样)"
          % (np.median(setov), depth, depth))
    p_b = np.asarray([p1_of(r[1][:depth]) for r in recs_b1])
    p_o = np.asarray([p1_of(r[1][:depth]) for r in recs_old])
    shift = p_b - p_o
    print(" p1 位移(batch=1 减 旧口径): median %+.4f  p10 %+.4f  p90 %+.4f  |Δ|>0.02 占 %.1f%%"
          % (np.median(shift), np.percentile(shift, 10), np.percentile(shift, 90),
             100.0 * (np.abs(shift) > 0.02).mean()))
