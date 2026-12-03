# -*- coding: utf-8 -*-
"""判分器口径漏洞量化：miss@10 的题里，top1 与金标是否其实是同一段话（pid 不同）。
纯离线读 D:\Cache\RAG_Demo\eval_full\eval_dev_miss_hit10.jsonl，不连 Ollama、不碰 data/。
"""
import json
import re
import unicodedata
from pathlib import Path

_RUNTIME = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "runtime")   # 仓库内运行时件（12-03 从 D:\Cache\RAG_Demo 移植）

MISS = Path(os.path.join(_RUNTIME, "eval", r"eval_full\eval_dev_miss_hit10.jsonl"))
def norm_exact(s):
    if not s:
        return ""
    s = unicodedata.normalize("NFKC", s)
    return re.sub(r"\s+", "", s)


def norm_loose(s):
    s = norm_exact(s)
    return re.sub(r"[^\w]", "", s, flags=re.UNICODE)


def main():
    rows = [json.loads(l) for l in MISS.read_text(encoding="utf-8").splitlines() if l.strip()]
    n = len(rows)
    exact = []      # 完全同文（不同 pid）
    loose = []      # 去标点/空白后同文
    contain = []    # 一方包含另一方（>=10 字）
    gold_missing = 0
    top1_missing = 0
    by_rank = {}
    for r in rows:
        gr = r.get("gold_rank")
        key = "11-20" if isinstance(gr, int) and 11 <= gr <= 20 else ("absent" if gr == -1 else str(gr))
        by_rank[key] = by_rank.get(key, 0) + 1
    for r in rows:
        g, t = r.get("gold_text"), r.get("top1_text")
        if not g:
            gold_missing += 1
        if not t:
            top1_missing += 1
        if not g or not t:
            continue
        if norm_exact(g) == norm_exact(t):
            exact.append(r["qid"])
        elif norm_loose(g) == norm_loose(t):
            loose.append(r["qid"])
        ng, nt = norm_exact(g), norm_exact(t)
        longer, shorter = (ng, nt) if len(ng) >= len(nt) else (nt, ng)
        if len(shorter) >= 10 and shorter in longer:
            contain.append(r["qid"])
    absent = set(r["qid"] for r in rows if r.get("gold_rank") == -1)
    print(json.dumps({
        "miss@10_rows": n,
        "split_by_gold_rank": by_rank,
        "gold_text_null": gold_missing,
        "top1_text_null": top1_missing,
        "identical_text_diff_pid": len(exact),
        "identical_after_punct_strip": len(loose),
        "one_contains_other_ge10": len(contain),
        "pct_identical": round(100.0 * len(exact) / n, 2),
        "pct_any_equivalent": round(100.0 * (len(exact) + len(loose) + len(contain)) / n, 2),
        "same_three_but_only_truly_absent": {
            "identical": len(set(exact) & absent),
            "punct_only": len(set(loose) & absent),
            "contains": len(set(contain) & absent),
        },
        "example_identical_qids": exact[:8],
        "example_loose_qids": loose[:8],
        "example_contain_qids": contain[:8],
    }, ensure_ascii=False, indent=1))
    for q in (exact[:2] + loose[:2] + contain[:2]):
        r = next(x for x in rows if x["qid"] == q)
        print("\n--- qid", q, "|", r["query"][:40], "| gold_pid", r["gold_pid"], "top1_pid", r["top1_pid"],
              "dist", round(r["top1_distance"], 4))
        print("  gold:", (r.get("gold_text") or "")[:90].replace("\n", " "))
        print("  top1:", (r.get("top1_text") or "")[:90].replace("\n", " "))


if __name__ == "__main__":
    main()
