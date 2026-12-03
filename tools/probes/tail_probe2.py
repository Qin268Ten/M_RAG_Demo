# -*- coding: utf-8 -*-
"""位置对照探针（更大 n，配对设计）：长段落的「尾部」到底是不是比「头部」更难召回。

只查 10k 现役库、只读。三条 arm 用**同一条 passage** 的同长度片段，只差取的位置：
  head —— 开头 12 个连续汉字
  mid  —— 中间 12 个连续汉字
  tail —— 结尾 12 个连续汉字
  self —— 整段原文当 query（自匹配闸门：应接近 100% rank1，若 self 也掉，说明是数据问题不是长度问题）

判读：
  head ≈ mid ≈ tail  ⇒ bge-m3 没在 512 字上截断、也没有明显位置衰减 ⇒ 不切块安全。
  tail 明显低于 head  ⇒ 长段尾部信息在向量里被吃掉 ⇒ 才需要考虑切块（且要重建）。
"""
import json
import re
import os
import sys
import time
from pathlib import Path

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # 仓库根＝按目录深度算，不硬编机器路径
sys.path.insert(0, _ROOT)
RAW = Path(__file__).resolve().parents[2] / r"data\raw\medical_passages_full.tsv"
TAG = re.compile(r"<[^>]{0,80}>")
N = 12


def phrases(text, n=N):
    clean = TAG.sub(" ", text)
    runs = re.findall(u"[一-鿿]{%d,}" % n, clean)
    if len(runs) < 3:
        return None
    return {"head": runs[0][:n], "mid": runs[len(runs) // 2][:n], "tail": runs[-1][-n:]}


rows = []
with open(RAW, "r", encoding="utf-8", errors="strict") as f:
    for i, line in enumerate(f):
        if i >= 10000:
            break
        p = line.rstrip("\n").split("\t")
        if len(p) == 2 and len(p[1]) >= 450:
            rows.append((p[0], p[1]))

from RAG import api  # noqa: E402

stats = {a: {"n": 0, "rank1": 0, "rank5": 0, "rank10": 0, "miss": 0} for a in
         ("head", "mid", "tail", "self")}
per_item = []
t0 = time.perf_counter()
for pid, text in rows:
    ph = phrases(text)
    if not ph:
        continue
    rec = {"pid": pid, "len": len(text)}
    for arm, q in list(ph.items()) + [("self", text)]:
        r = api.search(q, k=10)
        rank = None
        for h in r["results"]:
            if h.get("pid") == pid:
                rank = h["rank"]
                break
        s = stats[arm]
        s["n"] += 1
        if rank == 1:
            s["rank1"] += 1
        if rank is not None and rank <= 5:
            s["rank5"] += 1
        if rank is not None and rank <= 10:
            s["rank10"] += 1
        if rank is None:
            s["miss"] += 1
        rec[arm] = rank
    per_item.append(rec)

for a in stats:
    s = stats[a]
    n = max(s["n"], 1)
    print("{0:5s} n={1} rank1={2:5.1f}% rank5={3:5.1f}% rank10={4:5.1f}% top10外={5:5.1f}%".format(
        a, s["n"], 100.0 * s["rank1"] / n, 100.0 * s["rank5"] / n,
        100.0 * s["rank10"] / n, 100.0 * s["miss"] / n), flush=True)

# 配对：head 命中但 tail 不命中 vs tail 命中但 head 不命中（这才是干净的对照）
both = sum(1 for r in per_item if r["tail"] is not None and r["head"] is not None)
h_only = sum(1 for r in per_item if r["head"] is not None and r["tail"] is None)
t_only = sum(1 for r in per_item if r["head"] is None and r["tail"] is not None)
print("paired top10: both={0} head_only={1} tail_only={2}  (n={3}, 1 item = {4:.1f}pp)".format(
    both, h_only, t_only, len(per_item), 100.0 / max(len(per_item), 1)), flush=True)
print("wall_s =", round(time.perf_counter() - t0, 1), flush=True)
with open(Path(__file__).resolve().parents[2] / "runtime" / "eval" / r"tail_probe2.json", "w", encoding="utf-8") as f:
    json.dump({"stats": stats, "paired": {"both": both, "head_only": h_only, "tail_only": t_only},
               "per_item": per_item}, f, ensure_ascii=False)
print("DONE", flush=True)
