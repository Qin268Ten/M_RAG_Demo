import os
# -*- coding: utf-8 -*-
"""试卷一人工判分辅助：把「按标签算的误杀」与「该拒」分开。

只读：读 `exam_01_run1.jsonl` ＋ `data/raw/medical_passages_full.tsv`（单遍流式，350 MB）
＋ `data/meta/chunks.sqlite3`（`mode=ro`，只用来对 pid 是否存在）。**不写仓库任何文件**，
输出落 `D:\Cache\RAG_Demo\exam\`。

判分口径（我人工按这个读）：
  A 类＝真误杀：草稿其实正确且没有编造段落外的具体医学断言，却被 `unsupported_by_evidence`
      或 `model_no_evidence` 打死 ⇒ 该修的是判据/提示词，不是模型。
  B 类＝拒得对：草稿出现了注入段落里没有的剂量／疗程／禁忌／检查值等具体断言 ⇒ 校验层立功。
  C 类＝标签问题：金标不在池但别的段落能答 ⇒ `expected=refuse` 其实可答。
"""
import io
import json
import sqlite3
from pathlib import Path

_RUNTIME = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), "runtime")   # 仓库内运行时件（12-03 从 D:\Cache\RAG_Demo 移植）

EXAM = os.path.join(_RUNTIME, "eval", r"exam\exam_01_run1.jsonl")
TSV = Path(__file__).resolve().parents[3] / r"data\raw\medical_passages_full.tsv"
OUT = os.path.join(_RUNTIME, "eval", r"exam\grade_pack.json")
rows = [json.loads(l) for l in io.open(EXAM, encoding="utf-8") if l.strip()]
rows = sorted({r["id"]: r for r in rows}.values(), key=lambda r: r["id"])
print("行数 %d（唯一 id）" % len(rows))

# 需要取原文的题：应作答却被拒（候选误杀）＋ 应拒答却没拒（漏放）＋ 判不了档已作答的
need = [r for r in rows if (r["expected"] == "answer" and r.get("refused"))
        or (r["expected"] == "refuse" and not r.get("refused"))]
print("待人工判 %d 题（应作答被拒 %d／应拒答没拒 %d）" % (
    len(need),
    sum(1 for r in need if r["expected"] == "answer" and r.get("refused")),
    sum(1 for r in need if r["expected"] == "refuse" and not r.get("refused"))))

want = set()
for r in need:
    want.update(str(x) for x in (r.get("gold_pids") or []))
    want.update(str(x) for x in (r.get("cited_pids") or []))
print("需取原文的 pid 数 %d" % len(want))

texts = {}
with io.open(TSV, encoding="utf-8") as fh:
    for line in fh:
        pid = line.split("\t", 1)[0]
        if pid in want:
            texts[pid] = line.rstrip("\n").split("\t", 1)[1] if "\t" in line else ""
            if len(texts) == len(want):
                break
print("单遍扫完，取到 %d/%d 段原文" % (len(texts), len(want)))

pack = []
for r in need:
    pack.append({
        "id": r["id"], "qid": r["qid"], "group": r["group"], "expected": r["expected"],
        "query": r["query"], "refused": r.get("refused"), "reason": r.get("reason"),
        "verdict": r.get("verdict"), "p1": (r.get("usage") or {}).get("p1"),
        "gold_pids": r.get("gold_pids"), "gold_in_citations": r.get("gold_in_citations"),
        "answer": r.get("answer"), "draft": r.get("draft"),
        "cited_pids": (r.get("cited_pids") or [])[:15],
        "gold_texts": [texts.get(str(p), "<未取到>") for p in (r.get("gold_pids") or [])],
        "cited_texts": dict((p, texts.get(p, "<未取到>")[:220]) for p in (r.get("cited_pids") or [])[:15]),
    })
io.open(OUT, "w", encoding="utf-8").write(json.dumps(
    {"n_rows": len(rows), "n_grade": len(pack), "source_file": "exam_01_run1.jsonl",
     "pack": pack}, ensure_ascii=False, indent=1))
print("判分包落盘", OUT)

for p in pack[:12]:
    print("\n--- %s qid %s [%s/%s] refused=%s reason=%s p1=%s gold_in=%s" % (
        p["id"], p["qid"], p["group"], p["expected"], p["refused"], p["reason"],
        round(float(p["p1"] or 0), 4), p["gold_in_citations"]))
    print("    Q:", p["query"][:90])
    print("    草稿:", (p["draft"] or "<无>")[:190])
    print("    金标:", (p["gold_texts"][0] if p["gold_texts"] else "<无>")[:150])
