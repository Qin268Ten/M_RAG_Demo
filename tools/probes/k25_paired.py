#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""三件收尾测量（一次跑完）：
1) 长拒答漏判计数：阶段 2 标为 answer 的草稿里，有多少其实是"参考段落未提及…"式拒答
   ——这是 parse_refusal 的债，不该记在支撑校验层的功劳上。
2) paired A/B：金标落在 rank 21–25 的 12 题（k=25 相对 k=20 唯一买到的那批），
   同一条问句分别按 k=20 与 k=25 走「草稿 + 校验」，比可用答案数。没有这个数，
   "k 提到 25 值不值"就只是 hit@k 的 1.2pp 而非端到端收益。
3) 急症词表缺口：paired 里 qid 697「过量服用帕尔克会致命」emergency.detect 是否命中。
"""
import io
import json
import re
import os
import sys
import time

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # 仓库根＝按目录深度算，不硬编机器路径
sys.path.insert(0, _ROOT)
from RAG import answer as A, config, emergency, retrieval  # noqa: E402
from pathlib import Path

BUDGET, CAP = 4600, 140
rows = json.load(io.open(Path(__file__).resolve().parents[2] / "runtime" / "eval" / r"k25_probe\phase2_rows.json", encoding="utf-8"))
cov = {o["qid"]: o for o in json.load(io.open(Path(__file__).resolve().parents[2] / "runtime" / "eval" / r"k25_probe\coverage.json", encoding="utf-8"))}
dev = {str(json.loads(l)["qid"]): json.loads(l) for l in io.open(Path(__file__).resolve().parents[2] / "runtime" / "eval" / r"eval_full\eval_dev_rows.jsonl", encoding="utf-8")}

REFUSAL_WORDS = ("未提及", "未明确", "未提供", "未涉及", "没有提及", "未说明", "无法回答", "无法据此",
                 "不足以", "未能回答", "无法判断", "未直接回答", "并未明确")
_RW = re.compile("|".join(REFUSAL_WORDS))

print("== [1] 阶段 2 草稿里的「长拒答」（解析器判 answer、语义其实是拒答）==")
n_ans = n_verbose = 0
verbose_rows = []
for r in rows:
    if r.get("draft_kind") != "answer":
        continue
    n_ans += 1
    body = (r.get("draft") or "")
    if _RW.search(body) or "NO_EVIDENCE" in body.upper():
        n_verbose += 1
        c = cov.get(r["qid"], {})
        verbose_rows.append((r["band"], r["qid"], r["verdict"], c.get("coverage"), body[:64]))
print("  判为作答 %d 题，其中含拒答措辞 %d 题 = %.1f%%" % (n_ans, n_verbose, 100.0 * n_verbose / max(n_ans, 1)))
for b in verbose_rows:
    print("    %-8s qid %-4s 校验=%-11s 覆盖%s | %s" % (b[0], b[1], b[2], b[3], b[4].replace("\n", " ")))

# 按桶给"若把拒答措辞也计入拒答"的比例
from collections import defaultdict  # noqa: E402
per = defaultdict(lambda: [0, 0])
for r in rows:
    if "verdict" not in r:
        continue
    per[r["band"]][0] += 1
    body = (r.get("draft") or "")
    is_ref = (r["verdict"] == "already_refused") or bool(_RW.search(body)) or "NO_EVIDENCE" in body.upper() \
        or r["verdict"] == "UNSUPPORTED"
    per[r["band"]][1] += int(is_ref)
print("\n  三层合并后每桶的拒答率（解析器 + 措辞 + 校验）")
for k in ("r1", "r2_5", "r6_10", "r11_20", "r21_25", "miss"):
    t, f = per[k]
    print("    %-8s %2d/%2d = %5.1f%%" % (k, f, t, 100.0 * f / max(t, 1)))
tot = sum(v[0] for v in per.values())
tot_f = sum(v[1] for v in per.values())
print("    合计     %2d/%2d = %5.1f%%（投影到 1,000 题 ≈ %d 题拒答）" % (tot_f, tot, 100.0 * tot_f / tot, round(1000.0 * tot_f / tot)))

print("\n== [2] paired A/B：金标 rank 21–25 的 12 题，k=20 vs k=25 ==")
config.ANSWER_PROMPT_MAX_CHARS, config.ANSWER_PASSAGE_MAX_CHARS = BUDGET, CAP
qid21 = sorted([o["qid"] for o in cov.values() if o["band"] == "r21_25"], key=int)
VERIFY_SYS = A.__dict__.get("VERIFY_SYS")
VS = ("你是中文医疗答案校验器。只依据【参考段落】判断【候选答案】是否站得住。"
      "候选答案里每一条医学说法都能在段落里直接找到依据才算支撑；只要有一条找不到，或段落答不了这个问题，"
      "就算不支撑。输出只允许一个英文词：SUPPORTED 或 UNSUPPORTED。不要解释。")
_NORMVER = re.compile(r"[^a-z]+")


def parse_verdict(text):
    if not text:
        return "empty"
    n = _NORMVER.sub("", (text or "").lower())
    if "unsupported" in n:
        return "UNSUPPORTED"
    if "supported" in n:
        return "SUPPORTED"
    return "unparsed"


result = {}
for qid in qid21:
    q = dev[qid]["query"]
    gold = {str(g) for g in (dev[qid].get("gold_pids") or [])}
    arms = {}
    for k in (20, 25):
        res = retrieval.search(q, k=k, collection=None, dedup=False)
        results = res.get("results") or []
        prompt, injected = A.build_prompt(q, results)
        gi = any(str(x.get("pid")) in gold for x in injected)
        g = A.generation.generate(prompt, system=A.SYSTEM_PROMPT)
        refused, kind = A.parse_refusal(g["text"])
        verdict = "skipped"
        if kind in ("answer", "dirty"):
            g2 = A.generation.generate(prompt + "\n\n【候选答案】" + g["text"].strip(), system=VS, num_predict=8)
            verdict = parse_verdict(g2["text"])
        elif kind == "clean":
            verdict = "self_refused"
        else:
            verdict = "empty"
        has_refusal_word = bool(_RW.search(g["text"]))
        usable = (verdict == "SUPPORTED") and not has_refusal_word
        arms[k] = {"injected": len(injected), "gold_in": gi, "kind": kind, "verdict": verdict,
                   "refusal_word": has_refusal_word, "usable": usable, "ptok": g.get("prompt_tokens"),
                   "draft": g["text"][:90].replace("\n", " ")}
        if k == 25:
            print("  qid %-4s detect=%s" % (qid, emergency.detect(q)))
    result[qid] = arms
    print("  %-4s k20: gold_in=%-5s verdict=%-11s usable=%-5s | k25: gold_in=%-5s verdict=%-11s usable=%s | %s"
          % (qid, arms[20]["gold_in"], arms[20]["verdict"], arms[20]["usable"],
             arms[25]["gold_in"], arms[25]["verdict"], arms[25]["usable"], q[:22]))
u20 = sum(1 for v in result.values() if v[20]["usable"])
u25 = sum(1 for v in result.values() if v[25]["usable"])
gain = sum(1 for v in result.values() if v[25]["usable"] and not v[20]["usable"])
loss = sum(1 for v in result.values() if v[20]["usable"] and not v[25]["usable"])
print("\n  可用答案数：k=20 → %d 题，k=25 → %d 题；净增 %d 题，净减 %d 题（样本仅 12 题，1 题＝8.3pp）" % (u20, u25, gain, loss))
json.dump(result, io.open(Path(__file__).resolve().parents[2] / "runtime" / "eval" / r"k25_probe\paired2025.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

print("\n== [3] 急症词表缺口（词序变体）==")
for s in ("过量服用帕尔克会致命", "吃了20片安眠药", "服药过量怎么办", "老公喝了很多农药", "孩子吞了纽扣电池"):
    print("  %-16s detect=%s" % (s, emergency.detect(s)))
