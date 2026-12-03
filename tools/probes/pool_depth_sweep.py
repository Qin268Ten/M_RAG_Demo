#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""最后一张决策表：**重排池深**能买回多少延迟、代价是多少命中与多少误杀。

12.8 s/题是 pool=200 的开销，且 onnxruntime 是纯 CPU、耗时≈线性于池深 ⇒ 池深减半≈延迟减半。
而 200 维重排分已经全在 full1000_rows.jsonl 里，所以**任意池深都能离线切**，不必再烧 CPU。
每档报：RRF30 命中（可及上限）、p1 的 AUC、打到拒答召回 70% 的误杀率、估算重排秒数、注入字数。
⚠ p1 绑池深：换档必须重标阈值——这张表本身就是"每档各自的阈值"，不能跨档搬。
"""
import io
import json
import os

import numpy as np

_RUNTIME = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "runtime")   # 仓库内运行时件（12-03 从 D:\Cache\RAG_Demo 移植）

OUT = os.path.join(_RUNTIME, "eval", r"rerank_probe")
SLOTS, RRF_K = 25, 30
CAP, BUD = 160, 5200          # RAG/config.py:122 / :123
SEC200 = 12.8                 # 实测 pool=200 中位重排秒数

rr = [json.loads(l) for l in io.open(os.path.join(OUT, "full1000_rows.jsonl"), encoding="utf-8")]
lens = json.load(io.open(os.path.join(OUT, "pid_lens_full.json"), encoding="utf-8"))
n = len(rr)
print("题数 %d" % n)


def rrf(pool, sc, k=RRF_K, total=SLOTS):
    order = np.argsort(-np.asarray(sc, float))
    cr = dict((p, i + 1) for i, p in enumerate(pool))
    rk = dict((pool[int(idx)], pos + 1) for pos, idx in enumerate(order))
    s = dict((p, 1.0 / (k + cr[p]) + 1.0 / (k + rk[p])) for p in pool)
    return [str(x) for x, _v in sorted(s.items(), key=lambda x: -x[1])[:total]]


def p1(sc):
    sc = np.asarray(sc, float)
    e = np.exp(sc - sc.max())
    return float((e / e.sum()).max())


def auc(pos, neg):
    pos, neg = np.asarray(pos, float), np.asarray(neg, float)
    if len(pos) == 0 or len(neg) == 0:
        return float("nan")
    allv = np.concatenate([pos, neg])
    o = np.argsort(allv)
    rk = np.empty(len(allv), float)
    sv = allv[o]
    i = 0
    while i < len(sv):
        j = i
        while j + 1 < len(sv) and sv[j + 1] == sv[i]:
            j += 1
        rk[o[i:j + 1]] = (i + j) / 2.0 + 1.0
        i = j + 1
    n1, n0 = float(len(pos)), float(len(neg))
    return (np.sum(rk[:len(pos)]) - n1 * (n1 + 1) / 2.0) / (n1 * n0)


print("\n%-6s %7s %8s %7s %9s %9s %9s %8s %8s" % (
    "池深", "RRF命中", "可及%", "AUC", "拒70%误杀", "阈值p1", "重排s/题", "注入中位字", "max字"))
res = {}
for D in (50, 75, 100, 150, 200):
    hits, p1s, reach, plen = 0, [], [], []
    for r in rr:
        pool = [str(x) for x in r["pool"][:D]]
        sc = np.array(r["scores"][:D], float)
        g = set(str(x) for x in r["gold"])
        sel = rrf(pool, sc)
        reach.append(bool(g & set(sel)))
        p1s.append(p1(sc))
        hits += int(bool(g & set(sel)))
        plen.append(sum(min(int(lens.get(p, CAP)), CAP) for p in sel))
    reach = np.array(reach)
    p1s = np.array(p1s)
    a = auc(p1s[reach], p1s[~reach])
    th = float(np.percentile(p1s[~reach], 70))
    fk = 100.0 * np.mean(p1s[reach] < th)
    sec = SEC200 * D / 200.0
    res[D] = {"hits": hits, "reach": int(reach.sum()), "auc": round(a, 4), "th70": round(th, 4),
              "false_kill70": round(fk, 1), "sec": round(sec, 2),
              "prompt_med": int(np.median(plen)), "prompt_max": int(max(plen)),
              "over_budget_pct": round(100.0 * float(np.mean([x > BUD for x in plen])), 2)}
    print("%-6d %7d %7.1f%% %7.3f %8.1f%% %9.3f %8.1f %8d %8d" % (
        D, hits, 100.0 * hits / n, a, fk, th, sec, int(np.median(plen)), int(max(plen))))

print("\n== 免费判据（不花重排）在 τ 上的阈值代价，标签＝金标进得了 cos25（上限 48.2%）==")
cos = dict((str(json.loads(l)["qid"]), json.loads(l)) for l in io.open(os.path.join(OUT, "cos200_scores.jsonl"), encoding="utf-8"))
lf = []
sigs = dict((t, []) for t in (0.02, 0.05, 0.1, 0.2))
bm = []
for r in rr:
    q = str(r["qid"])
    c = cos[q]
    sc = np.array(c["scores"], float)
    g = set(str(x) for x in r["gold"])
    lf.append(bool(g & set(str(x) for x in c["pids"][:SLOTS])))
    for t in sigs:
        z = sc / t
        e = np.exp(z - z.max())
        sigs[t].append(float((e / e.sum()).max()))
    bm.append(float(sc[0] - np.median(sc)))
lf = np.array(lf)
print("%-14s %8s %10s %10s %10s" % ("信号", "AUC", "拒70%误杀", "阈值", "迁移(前半标)"))
half = n // 2
for name, v in [("cos p1 τ=0.02", sigs[0.02]), ("cos p1 τ=0.05", sigs[0.05]),
                ("cos p1 τ=0.1", sigs[0.1]), ("cos p1 τ=0.2", sigs[0.2]),
                ("cos best-med", bm)]:
    v = np.array(v)
    th = float(np.percentile(v[~lf], 70))
    th_a = float(np.percentile(v[:half][~lf[:half]], 70))
    tr = "拒%.1f%% 误杀%.1f%%" % (100.0 * np.mean(v[half:][~lf[half:]] < th_a),
                                  100.0 * np.mean(v[half:][lf[half:]] < th_a))
    print("%-14s %8.3f %9.1f%% %10.3f %14s" % (
        name, auc(v[lf], v[~lf]), 100.0 * np.mean(v[lf] < th), th, tr))
json.dump({"pool_depth": res, "n": n}, io.open(os.path.join(OUT, "pool_depth_summary.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("\n汇总落盘 " + os.path.join(OUT, "pool_depth_summary.json"))
