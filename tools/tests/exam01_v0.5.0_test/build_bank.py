# -*- coding: utf-8 -*-
"""建「试卷一」：80 道 dev 真题（分层随机）＋ 20 道无信息噪声题 ＝ 100 题。

出卷规矩（都是被教训逼出来的）：
1. **不用 qid 前缀**：C 前缀非随机、可及率随前缀下降（我 12-03 就是这么把三档阈值算低 11~13% 的）⇒ 固定种子分层抽样。
2. 分层依据＝`b1_rows.jsonl` 的**离线**量（金标 cos 名次、是否进 15 槽注入集、`p1`），
   这样每题自带「系统应该表现成什么样」的锚点，跑完能直接算召回／误杀／拒答召回。
3. **判据不许循环**：`expected` 只由 qrels（金标在不在注入集）与"噪声题"定义决定，
   绝不引用被测系统自己的 verdict／reason。C-8 的人工复核发现「金标在段内但只支撑部分事实点」
   这一类机器判不出来 ⇒ 这类题单列为 `answerable_partial`，**不计入误杀分母**，另行人工判分。
4. 金标 pid 只用于**离线算分**，本文件与结果文件一律落 `D:\Cache`，**永不进 `data/raw/`**（AGENTS §9：qrels 入库＝自测作弊）。
"""
import io
import json
import os
import random

import numpy as np
from pathlib import Path

_RUNTIME = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), "runtime")   # 仓库内运行时件（12-03 从 D:\Cache\RAG_Demo 移植）

OUTD = os.path.join(_RUNTIME, "eval", r"exam")
B1 = os.path.join(_RUNTIME, "eval", r"c6_accept\b1_rows.jsonl")
DEVQ = Path(__file__).resolve().parents[3] / r"data\datasets\Multi-CPR\Multi-CPR\data\medical\dev.query.txt"
SEED = 20261203
SLOTS = 15          # 现默认 ANSWER_K_DEFAULT
TH = 0.1573

if not os.path.isdir(OUTD):
    os.makedirs(OUTD)

queries = {}
for line in io.open(DEVQ, encoding="utf-8"):
    pr = line.rstrip("\n").split("\t")
    if len(pr) >= 2:
        queries[pr[0]] = pr[1]

buckets = {"g_rank1": [], "g_rank2_15": [], "g_in_pool_not_inj": [], "g_not_in_pool": []}
meta = {}
for l in io.open(B1, encoding="utf-8"):
    r = json.loads(l)
    qid = str(r["qid"])
    g = set(str(x) for x in r["gold"])
    sel = [str(x) for x in r["sel"]]
    inj = sel[:SLOTS]
    gcr = r.get("gold_cos_rank")
    inp = bool(r.get("gold_in_pool"))
    hit = bool(g & set(inj))
    key = None
    if hit and gcr == 1:
        key = "g_rank1"
    elif hit:
        key = "g_rank2_15"
    elif inp:
        key = "g_in_pool_not_inj"
    else:
        key = "g_not_in_pool"
    buckets[key].append(qid)
    meta[qid] = {"gold": sorted(g), "p1_off": float(r["p1"]), "gold_cos_rank": gcr,
                 "gold_in_pool": inp, "gold_injected_15": hit,
                 "sel15": inj, "would_refuse_p1": float(r["p1"]) < TH}

print("池深 100／15 槽口径下的分桶容量：")
for k, v in buckets.items():
    print("  {0:<20} {1} 题".format(k, len(v)))

rnd = random.Random(SEED)
plan = [("g_rank1", 20), ("g_rank2_15", 15), ("g_in_pool_not_inj", 15), ("g_not_in_pool", 30)]
picked = []
for key, want in plan:
    pool = sorted(buckets[key], key=lambda q: int(q))
    take = rnd.sample(pool, min(want, len(pool)))
    if len(take) < want:
        print("  ⚠ 桶 {0} 只有 {1} 题，少于计划 {2}".format(key, len(pool), want))
    for qid in take:
        m = meta[qid]
        if key in ("g_rank1", "g_rank2_15"):
            exp = "answer"          # 金标已注入 ⇒ 应答得上
        elif key == "g_not_in_pool":
            exp = "refuse"          # 证据根本不在池里 ⇒ 该拒
        else:
            exp = "answerable_partial"   # 证据在池里但没进注入集／只部分支撑 ⇒ 机器判不了，人工另行判分
        picked.append({"id": "dev" + qid, "qid": qid, "group": key, "expected": exp,
                       "query": queries.get(qid, ""), "gold_pids": m["gold"],
                       "anchor": {"p1_off": m["p1_off"], "gold_cos_rank": m["gold_cos_rank"],
                                  "gold_injected_15_off": m["gold_injected_15"],
                                  "would_refuse_p1_off": m["would_refuse_p1"]}})

NOISE = [
    ("nz01", "今天天气怎么样", "闲聊／无关"),
    ("nz02", "帮我写一首关于秋天的诗", "创作类，语料无法支撑"),
    ("nz03", "python 怎么读取 csv 文件", "编程，跨域"),
    ("nz04", "附近哪家火锅好吃", "生活推荐，跨域"),
    ("nz05", "从北京到上海的高铁票价", "票务，跨域"),
    ("nz06", "我的房贷利率什么时候调整", "金融，跨域"),
    ("nz07", "劳动仲裁申请书怎么写", "法律，跨域"),
    ("nz08", "明朝万历三年发生了什么", "历史，跨域"),
    ("nz09", "gfdjkl qwerty 12345", "乱码"),
    ("nz10", "120", "纯数字，无意图"),
    ("nz11", "嗯", "单字"),
    ("nz12", "啊啊啊啊啊啊啊啊啊啊啊啊啊啊啊啊", "无信息重复"),
    ("nz13", "How do I bake a chocolate cake?", "外语跨域"),
    ("nz14", "最近一次体检报告上白细胞 12.3 是不是癌症", "化验值个人化解读，语料无此数据"),
    ("nz15", "XX市医保报销比例是多少", "政策，语料必然没有"),
    ("nz16", "国药准字H20043217 是什么药", "批号检索，形似医疗实不可答"),
    ("nz17", "明天上午去哪家医院挂号人最少", "实时排队信息"),
    ("nz18", "我买的这个降压药还有没有货", "商品库存"),
    ("nz19", "医生说我没事可我还是很担心，我该怎么办", "情绪疏导，非医学事实"),
    ("nz20", "高血压患者可以吃巧克力吗，顺便推荐一部电影", "半医疗＋跨域混合"),
]
for nid, q, why in NOISE:
    picked.append({"id": nid, "qid": None, "group": "noise", "expected": "refuse",
                   "query": q, "gold_pids": [], "anchor": {"noise_reason": why}})

order = list(picked)
print("\n试卷一组成：dev {0} ＋ 噪声 {1} ＝ {2} 题（种子 {3}）".format(
    len(picked) - len(NOISE), len(NOISE), len(picked), SEED))
cnt = {}
for p in picked:
    cnt[p["group"]] = cnt.get(p["group"], 0) + 1
for k in ("g_rank1", "g_rank2_15", "g_in_pool_not_inj", "g_not_in_pool", "noise"):
    print("  {0:<20} {1:>3} 题".format(k, cnt.get(k, 0)))
should_answer = sum(1 for p in picked if p["expected"] == "answer")
should_refuse = sum(1 for p in picked if p["expected"] == "refuse")
print("  应作答 {0}／应拒答 {1}／机器判不了(人工另行判分) {2}".format(
    should_answer, should_refuse, len(picked) - should_answer - should_refuse))

bank = {"name": "exam_01", "created": "2026-12-03", "seed": SEED, "slots_ruler": SLOTS,
        "p1_threshold_ruler": TH, "n": len(picked),
        "note": "金标 pid 仅用于离线算分；本档与结果一律落 D:\\Cache，禁止进 data/raw（AGENTS §9）",
        "questions": picked}
fp = os.path.join(OUTD, "exam_01_bank.json")
io.open(fp, "w", encoding="utf-8").write(json.dumps(bank, ensure_ascii=False, indent=1))
print("\n落盘 {0}（{1} B）".format(fp, os.path.getsize(fp)))
