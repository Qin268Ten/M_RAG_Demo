#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""n≈753 的合并复算（修掉 rrf_signal_probe.py 里那版 rrf 的名次 bug 之后重写，一次性出全表）。

产出四张表，全部离线：不重跑 embedding、不重跑检索、不调模型，只读 full1000_rows.jsonl。
  ① 注入选择：cos25 / rr25 / 三种配额 / RRF(k 扫描) 的金标命中、净增、丢 cos25 命中、与 cos25 的名次重叠。
  ② 判据信号 AUC：预测「金标能否进注入集」，绝对分 vs 题内对比量 vs 免费的 cos_top1。
  ③ 阈值代价：拦到 50/60/70/80% 拒答召回各要误杀多少可及题（含阈值数值）。
  ④ 阈值可迁移性：前半标定搬到后半（真正决定能不能写进 RAG/config.py）。
  ⑤ 注入正文字符数（要扫一遍语料，只为拿长度；用于 ctx 预算）。
"""
import io
import json
import os
import sys
import time

import numpy as np
from pathlib import Path

_RUNTIME = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "runtime")   # 仓库内运行时件（12-03 从 D:\Cache\RAG_Demo 移植）

OUT = os.path.join(_RUNTIME, "eval", r"rerank_probe")
CORPUS = Path(__file__).resolve().parents[2] / r"data\raw\medical_passages_full.tsv"
ROWSF = os.path.join(OUT, "full1000_rows.jsonl")
LFEN = os.path.join(OUT, "pid_lens_full.json")
SLOTS = 25

rows = []
for l in io.open(ROWSF, encoding="utf-8"):
    try:
        rows.append(json.loads(l))
    except Exception:
        pass
TOP1 = json.load(io.open(os.path.join(OUT, "top1_score.json"), encoding="utf-8"))
n = len(rows)
print("题数 %d（一级池 %d 深）" % (n, len(rows[0]["scores"])))


def gold_set(r):
    return set(str(x) for x in r["gold"])


def cos_list(pool):
    return list(pool)


def rr_list(pool, order, total=SLOTS):
    return [pool[int(i)] for i in order[:total]]


def quota(pool, order, n_cos, total=SLOTS):
    picked = list(pool[:n_cos])
    seen = set(picked)
    for i in order:
        if len(picked) >= total:
            break
        p = pool[int(i)]
        if p not in seen:
            picked.append(p)
            seen.add(p)
    return picked


def rrf(pool, order, k=30, total=SLOTS):
    """名次融合。**名次 = 在 order 里的位置**，不是 pool 下标（上一版错在这里，结论已作废重算）。"""
    cr = dict((p, i + 1) for i, p in enumerate(pool))
    rr = dict((pool[int(idx)], pos + 1) for pos, idx in enumerate(order))
    s = dict((p, 1.0 / (k + cr[p]) + 1.0 / (k + rr[p])) for p in pool)
    return [p for p, _v in sorted(s.items(), key=lambda x: -x[1])[:total]]


KSWEEP = [4, 10, 20, 30, 60, 100]
names = ["cos25", "rr25", "quota10+15", "quota15+10", "quota20+5"] + ["rrf%d" % k for k in KSWEEP]
hit = dict((nm, 0) for nm in names)
lost = dict((nm, 0) for nm in names)
ovl = dict((nm, [] ) for nm in names)
orders = {}
for r in rows:
    pool = r["pool"]
    o = np.argsort(-np.array(r["scores"], dtype=np.float64))
    orders[r["qid"]] = o
    g = gold_set(r)
    c25 = set(str(x) for x in pool[:SLOTS])
    sets = {
        "cos25": pool[:SLOTS],
        "rr25": rr_list(pool, o),
        "quota10+15": quota(pool, o, 10),
        "quota15+10": quota(pool, o, 15),
        "quota20+5": quota(pool, o, 20),
    }
    for k in KSWEEP:
        sets["rrf%d" % k] = rrf(pool, o, k)
    for nm, s in sets.items():
        ss = set(str(x) for x in s)
        if g & ss:
            hit[nm] += 1
        if (g & c25) and not (g & ss):
            lost[nm] += 1
        ovl[nm].append(len(c25 & ss))

print("\n== ① 注入选择（n=%d，槽位 %d，金标在池上限 %d）==" % (n, SLOTS, n))
print("%-13s %6s %7s %9s %11s" % ("方案", "命中", "净增", "丢cos25", "均重叠/25"))
for nm in names:
    print("%-13s %6d %+7d %9d %11.2f" % (nm, hit[nm], hit[nm] - hit["cos25"], lost[nm], float(np.mean(ovl[nm]))))

# ② 信号
REF = "rrf30"
sig = dict((kk, []) for kk in ("rerank_best", "softmax_p1", "best-median", "z_best", "best-top2", "cos_top1"))
lab_inj = []
lab_pool = []
for r in rows:
    sc = np.array(r["scores"], dtype=np.float64)
    o = orders[r["qid"]]
    pool = r["pool"]
    e = np.exp(sc - sc.max())
    p = e / e.sum()
    sig["rerank_best"].append(float(sc.max()))
    sig["softmax_p1"].append(float(p.max()))
    sig["best-median"].append(float(sc.max() - np.median(sc)))
    sig["z_best"].append(float((sc.max() - sc.mean()) / (sc.std() + 1e-9)))
    sig["best-top2"].append(float(sc[o[0]] - sc[o[1]]))
    sig["cos_top1"].append(float(TOP1[str(r["qid"])]))
    g = gold_set(r)
    lab_inj.append(bool(g & set(str(x) for x in [pool[int(i)] for i in o[:SLOTS]])))
    lab_ref = rrf(pool, o, 30)
    lab_pool.append(bool(g & set(str(x) for x in pool)))
lab_rrf = []
for r in rows:
    pool = r["pool"]
    lab_rrf.append(bool(gold_set(r) & set(str(x) for x in rrf(pool, orders[r["qid"]], 30))))


def auc(pos, neg):
    pos = np.asarray(pos, float)
    neg = np.asarray(neg, float)
    if len(pos) == 0 or len(neg) == 0:
        return float("nan")
    allv = np.concatenate([pos, neg])
    order = np.argsort(allv)
    ranks = np.empty(len(allv), float)
    sv = allv[order]
    i = 0
    while i < len(sv):
        j = i
        while j + 1 < len(sv) and sv[j + 1] == sv[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2.0 + 1.0
        i = j + 1
    n1, n0 = float(len(pos)), float(len(neg))
    return (np.sum(ranks[:len(pos)]) - n1 * (n1 + 1) / 2.0) / (n1 * n0)


print("\n== ② 信号判别力 AUC（正例＝金标进得了注入集）==")
print("%-14s %10s %10s   正/负(rrf30口径)" % ("信号", "对rr25", "对rrf30"))
for kk in ("rerank_best", "softmax_p1", "best-median", "z_best", "best-top2", "cos_top1"):
    v = np.array(sig[kk])
    a1 = auc(v[[i for i, y in enumerate(lab_inj) if y]], v[[i for i, y in enumerate(lab_inj) if not y]])
    a2 = auc(v[[i for i, y in enumerate(lab_rrf) if y]], v[[i for i, y in enumerate(lab_rrf) if not y]])
    print("%-14s %10.3f %10.3f   %d/%d" % (kk, a1, a2, sum(lab_rrf), n - sum(lab_rrf)))
print("可及上限：rr25 %d/%d＝%.1f%%   rrf30 %d/%d＝%.1f%%   cos25 %d/%d＝%.1f%%   在池内 %d/%d＝%.1f%%" % (
    sum(lab_inj), n, 100.0 * sum(lab_inj) / n, sum(lab_rrf), n, 100.0 * sum(lab_rrf) / n,
    hit["cos25"], n, 100.0 * hit["cos25"] / n, sum(lab_pool), n, 100.0 * sum(lab_pool) / n))

print("\n== ③ 阈值代价（对 rrf30 可及标签；th＝分位数标定值）==")
print("%-14s %s" % ("信号", "  ".join("拒%d%%→误杀" % x for x in (50, 60, 70, 80))))
for kk in ("rerank_best", "softmax_p1", "best-median", "z_best", "cos_top1"):
    v = np.array(sig[kk])
    pv = v[[i for i, y in enumerate(lab_rrf) if y]]
    nv = v[[i for i, y in enumerate(lab_rrf) if not y]]
    cells = []
    for want in (50, 60, 70, 80):
        th = float(np.percentile(nv, want))
        cells.append("%5.1f%%(%.3f)" % (100.0 * np.mean(pv < th), th))
    print("%-14s %s" % (kk, "  ".join(cells)))

print("\n== ④ 阈值迁移（前半标 70%% 拒答线，搬到后半）==")
half = n // 2
for kk in ("rerank_best", "softmax_p1", "best-median", "cos_top1"):
    v = np.array(sig[kk])
    out = []
    for a, b in ((slice(0, half), slice(half, n)), (slice(half, n), slice(0, half))):
        la, lb = lab_rrf[a], lab_rrf[b]
        neg_a = v[a][[i for i, y in enumerate(la) if not y]]
        th = float(np.percentile(neg_a, 70))
        neg_b = v[b][[i for i, y in enumerate(lb) if not y]]
        pos_b = v[b][[i for i, y in enumerate(lb) if y]]
        out.append("拒%4.1f%% 误杀%4.1f%%" % (100.0 * np.mean(neg_b < th), 100.0 * np.mean(pos_b < th)))
    print("  %-13s %s | 反向 %s" % (kk, out[0], out[1]))

# ⑤ 注入正文长度
need = set()
for r in rows:
    pool = r["pool"]
    o = orders[r["qid"]]
    need |= set(str(x) for x in pool[:SLOTS])
    need |= set(str(x) for x in [pool[int(i)] for i in o[:SLOTS]])
    need |= set(str(x) for x in rrf(pool, o, 30))
lens = {}
if os.path.exists(LFEN):
    lens = json.load(io.open(LFEN, encoding="utf-8"))
miss = need - set(lens)
print("\n== ⑤ 注入长度（需 %d 段，缓存有 %d，待扫 %d）==" % (len(need), len(lens), len(miss)))
if miss:
    t0 = time.time()
    for line in io.open(CORPUS, encoding="utf-8"):
        pr = line.rstrip("\n").split("\t")
        if len(pr) >= 2 and pr[0] in miss:
            lens[pr[0]] = len(pr[1])
    json.dump(lens, io.open(LFEN, "w", encoding="utf-8"), ensure_ascii=False)
    print("  语料扫描 %.0f s，命中 %d/%d" % (time.time() - t0, len(lens), len(need)))
CAP = 160  # ANSWER_PASSAGE_MAX_CHARS（RAG/config.py:122 落地值；先前误按 140 估，字数偏保守）
BUD = 5200  # ANSWER_PROMPT_MAX_CHARS


def plen(pidlist):
    return sum(min(int(lens.get(str(p), CAP)) or CAP, CAP) for p in pidlist)


stats = {}
for nm, fn in (("cos25", lambda r: r["pool"][:SLOTS]),
               ("rr25", lambda r: [r["pool"][int(i)] for i in orders[r["qid"]][:SLOTS]]),
               ("rrf30", lambda r: rrf(r["pool"], orders[r["qid"]], 30))):
    xs = [plen(fn(r)) for r in rows]
    stats[nm] = xs
    print("  %-6s 注入字符 中位 %5d  p90 %5d  max %5d  超预算 %5.1f%%" % (
        nm, int(np.median(xs)), int(np.percentile(xs, 90)), int(max(xs)),
        100.0 * np.mean([x > BUD for x in xs])))
tok = 0.67
print("  按 0.67 token/字 估：rrf30 中位 %.0f token，p90 %.0f，最坏占 ctx %.0f%%（上限 4096，系统+问题另计）" % (
    np.median(stats["rrf30"]) * tok, np.percentile(stats["rrf30"], 90) * tok,
    100.0 * max(stats["rrf30"]) * tok / 4096.0))
auc_map = {}
for kk in sig:
    v = np.array(sig[kk])
    auc_map[kk] = round(auc(v[[i for i, y in enumerate(lab_rrf) if y]],
                            v[[i for i, y in enumerate(lab_rrf) if not y]]), 4)
json.dump({"n": n, "hit": hit, "lost": lost, "overlap": dict((k, float(np.mean(v))) for k, v in ovl.items()),
           "auc": auc_map,
           "reach_rr25": sum(lab_inj), "reach_rrf30": sum(lab_rrf), "in_pool": sum(lab_pool),
           "prompt_med": dict((k, int(np.median(v))) for k, v in stats.items()),
           "prompt_max": dict((k, int(max(v))) for k, v in stats.items())},
          io.open(os.path.join(OUT, "rrf_summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("\n汇总落盘 " + os.path.join(OUT, "rrf_summary.json"))
