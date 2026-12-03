# -*- coding: utf-8 -*-
"""判分器偏差上界：dev 1,000 条金标正文里，有多少条在语料中存在**同文不同 pid** 的替身。
这些题即使检索到"一模一样的答案"也会因 pid 不等被判 miss ⇒ 指标的真实低估上界。
只读 data/raw/ 与 qrels，产物落 D:\Cache。内存与语料规模无关（只持有 1,000 个金标哈希）。
"""
import json
import re
import time
import unicodedata
from pathlib import Path

RAW = Path(Path(__file__).resolve().parents[2] / r"data\raw\medical_passages_full.tsv")
QRELS = Path(Path(__file__).resolve().parents[2] / r"data\datasets\Multi-CPR\Multi-CPR\data\medical\qrels.dev.tsv")
OUT = Path(Path(__file__).resolve().parents[2] / "runtime" / "eval" / r"grader_dup_bound.json")


def norm(s):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s))


def main():
    t0 = time.perf_counter()
    gold_pids = set()
    with QRELS.open("r", encoding="utf-8", newline="") as fh:
        for line in fh:
            parts = line.rstrip("\r\n").split("\t")
            if len(parts) >= 3:
                gold_pids.add(parts[2].strip())
    print("gold pids:", len(gold_pids), flush=True)

    gold_text_by_pid = {}
    gold_hash_owner = {}   # norm(text) -> [pid, ...] （只统计金标那一遍）
    rows = 0
    hits = []              # (pid, gold_pid) 语料里与金标同文的非金标行
    with RAW.open("r", encoding="utf-8") as fh:
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            if len(parts) != 2:
                continue
            rows += 1
            pid = parts[0].strip()
            h = norm(parts[1])
            if pid in gold_pids:
                gold_text_by_pid[pid] = parts[1]
                gold_hash_owner.setdefault(h, []).append(pid)
            elif h in gold_hash_owner:
                hits.append((pid, list(gold_hash_owner[h])))
    print("rows:", rows, "gold texts:", len(gold_text_by_pid),
          "same-text non-gold rows:", len(hits), "in",
          round(time.perf_counter() - t0, 1), "s", flush=True)

    affected_gold = {}
    for pid, glist in hits:
        for g in glist:
            affected_gold.setdefault(g, []).append(pid)

    out = {
        "corpus_rows": rows,
        "gold_pids": len(gold_pids),
        "gold_texts_found_in_raw": len(gold_text_by_pid),
        "gold_with_same_text_other_pid": len(affected_gold),
        "pct_of_dev": round(100.0 * len(affected_gold) / max(1, len(gold_pids)), 2),
        "understatement_upper_bound_pp_at_any_k": round(100.0 * len(affected_gold) / max(1, len(gold_pids)), 2),
        "extra_rows_sharing_gold_text": len(hits),
        "examples": [{"gold_pid": g, "twins": v[:4]} for g, v in list(affected_gold.items())[:12]],
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
