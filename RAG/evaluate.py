"""dev 检索评测（区域 C 内部模块，**只读**）：Multi-CPR medical dev 集 → hit@k / MRR@10。

红线（AGENTS.md 5.4 第 10 条 + 第 9 节）：
- `dev.query.txt` / `qrels.dev.tsv` 只当**评测集**读，绝不进索引；本轮也不把 query 写进任何库。
- 指标出来什么样就报什么样。**禁止**为了让数字好看去调 k、改清洗、改文本；要建议就写进 `advice`。
- 产物只落 `config.EVAL_OUT_DIR`（＝`runtime/eval/`；12-03 起在项目内，整目录 `.gitignore`）。`data/` 与 `docs/` 都不装运行产物（5.3）。

两条口径事实（2026-12-01 实测，别当两个成果报）：
- 每个 qid **恰好 1 个金标 pid** ⇒ `recall@k ≡ hit@k`，本脚本只报 hit@k。
- 1,000 个金标 pid **100% 落在已入库的 10,000 条里** ⇒ 测的是"1 万候选集内的 recall"，
  与论文 960,526 候选**不可比**（5.4 表第 11 条）。

跑法：`python -X utf8 -m RAG.evaluate --limit 20`（干跑通路）→ `python -X utf8 -m RAG.evaluate`
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import api, config, documents, metadata, retrieval, vectorstore

KS = (1, 3, 5, 10, 20)          # 报的 hit@k 档位
MRR_CUTOFF = 10                 # MRR@10
K_MAX_DEFAULT = 20              # 跑到最大档，hit@20 也算得出来


def _log(msg: str) -> None:
    try:
        print(msg, flush=True)
    except UnicodeEncodeError:  # GBK 控制台兜底（同 api._log 的理由）
        print(msg.encode("ascii", "backslashreplace").decode("ascii"), flush=True)


def load_dev_queries(path: Optional[Path] = None) -> List[Tuple[str, str]]:
    """`dev.query.txt` → [(qid, query)]。实测 1,000 行、恰好 2 列、无表头。"""
    p = Path(path or config.DEV_QUERY_FILE)
    out = []  # type: List[Tuple[str, str]]
    with p.open("r", encoding="utf-8", newline="") as fh:
        for lineno, raw in enumerate(fh, start=1):
            line = raw.rstrip("\r\n")
            if not line.strip():
                continue
            parts = line.split("\t")
            if len(parts) != 2:
                raise ValueError("{0}:{1} 不是恰好 2 列（收到 {2} 列），dev 集形态与实测不符".format(
                    p.name, lineno, len(parts)))
            out.append((parts[0].strip(), parts[1]))
    return out


def load_dev_qrels(path: Optional[Path] = None) -> Dict[str, List[str]]:
    """`qrels.dev.tsv`（`qid<TAB>0<TAB>pid<TAB>1`）→ qid -> [gold pid]。

    保留"一 qid 多金标"的通用结构，但实测值会如实进 summary（`qrels_per_query_min/max`），
    将来换评测集不用改代码。
    """
    p = Path(path or config.DEV_QRELS_FILE)
    out = {}  # type: Dict[str, List[str]]
    with p.open("r", encoding="utf-8", newline="") as fh:
        for lineno, raw in enumerate(fh, start=1):
            line = raw.rstrip("\r\n")
            if not line.strip():
                continue
            parts = line.split("\t")
            if len(parts) < 3:
                raise ValueError("{0}:{1} 列数 {2} < 3，不是 qid/0/pid 形态".format(p.name, lineno, len(parts)))
            out.setdefault(parts[0].strip(), []).append(parts[2].strip())
    return out


def gold_texts(pids: set, files: Optional[List[Path]] = None) -> Dict[str, str]:
    """从 `data/raw/` 现读金标原文（只读，仅用于错例归因，不落盘）。

    ⚠ 文件名**不写死**（2026-12-01 任务 C-3 顺带修）：原来这里硬编码
    `medical_passages_10k.tsv`，而该文件已被移出 `data/raw/`（现役语料＝全量
    `medical_passages_full.tsv`）。硬编码的后果不是报错而是**静默返回空 dict**——
    miss 文件里的 `gold_text` 全变 null，错例归因当场失效。现在按 `config.INGEST_SUFFIXES`
    扫 raw 一层（与 ingest 同一套文件判据），多文件时逐个找、命中即停。
    """
    got = {}  # type: Dict[str, str]
    if not pids:
        return got
    srcs = files or [p for p in sorted(Path(config.RAW_DIR).glob("*"))
                     if p.is_file() and p.suffix.lower() in config.INGEST_SUFFIXES]
    for src in srcs:
        if not src.exists() or len(got) == len(pids):
            continue
        for pas in documents.iter_passages(src):
            if pas.pid in pids and pas.pid not in got:
                got[pas.pid] = pas.text
        if len(got) == len(pids):
            break
    return got


def chunk_summary() -> Dict[str, Any]:
    """流式扫一遍 `chunks.jsonl`，只收集评测需要的三个量（**不整表载入**）。

    为什么不用 `metadata.chunk_records()`：它把整个文件读成 `chunk_id -> 行` 的 dict。
    10k 行没问题，96 万行 ×197 B ≈ 180 MB JSON → 几百 MB 常驻 dict，评测进程白挨一次，
    而且这里根本不需要按 chunk_id 随机查（只要 doc_id 集合、pid 集合、行数）。
    """
    p = Path(config.META_DIR) / config.CHUNKS_JSONL_NAME
    doc_ids = set()  # type: set
    pids = set()     # type: set
    rows = 0
    bad = 0
    if not p.exists():
        return {"path": p.as_posix(), "rows": 0, "bad": 0, "doc_ids": set(), "pids": set()}
    with p.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                bad += 1
                continue
            rows += 1
            if rec.get("doc_id"):
                doc_ids.add(str(rec["doc_id"]))
            if rec.get("pid"):
                pids.add(str(rec["pid"]))
    return {"path": p.as_posix(), "rows": rows, "bad": bad, "doc_ids": doc_ids, "pids": pids}


def _rank_of(gold_pids: List[str], hit_keys: List[str]) -> int:
    """金标在命中列表里的 1-based 名次；多金标取最好；未命中返回 -1。"""
    best = -1
    for g in gold_pids:
        if g in hit_keys:
            r = hit_keys.index(g) + 1
            best = r if best < 0 else min(best, r)
    return best


def _pct(s: List[float], q: float) -> float:
    if not s:
        return 0.0
    idx = int(round((len(s) - 1) * q))
    return float(s[max(0, min(len(s) - 1, idx))])


def _stats(vals: List[float]) -> Dict[str, Any]:
    s = sorted(vals)
    if not s:
        return {"n": 0}
    return {"n": len(s), "mean": round(sum(s) / len(s), 2), "median": round(_pct(s, 0.5), 2),
            "p95": round(_pct(s, 0.95), 2), "p99": round(_pct(s, 0.99), 2),
            "min": round(s[0], 2), "max": round(s[-1], 2)}


def metrics(rows: List[Dict[str, Any]], field: str) -> Dict[str, Any]:
    """按 `field`（"rank" 或 "rank_dedup"）算 hit@k 与 MRR@10。"""
    n = len(rows)
    out = {"n": n}
    for k in KS:
        hits = sum(1 for r in rows if 0 < r[field] <= k)
        out["hit@{0}".format(k)] = round(100.0 * hits / n, 2) if n else 0.0
        out["hits@{0}".format(k)] = hits
    rr = sum((1.0 / r[field] if 0 < r[field] <= MRR_CUTOFF else 0.0) for r in rows)
    out["mrr@{0}".format(MRR_CUTOFF)] = round(rr / n, 4) if n else 0.0
    return out


def histogram(rows: List[Dict[str, Any]], field: str, k_max: int) -> Dict[str, int]:
    buckets = {"1": 0, "2": 0, "3": 0, "4-5": 0, "6-10": 0, "11-{0}".format(k_max): 0,
               "miss": 0}  # type: Dict[str, int]
    for r in rows:
        rk = r[field]
        if rk == 1:
            buckets["1"] += 1
        elif rk == 2:
            buckets["2"] += 1
        elif rk == 3:
            buckets["3"] += 1
        elif rk in (4, 5):
            buckets["4-5"] += 1
        elif 0 < rk <= 10:
            buckets["6-10"] += 1
        elif 0 < rk <= k_max:
            buckets["11-{0}".format(k_max)] += 1
        else:
            buckets["miss"] += 1
    return buckets


def run(limit: Optional[int] = None, k_max: int = K_MAX_DEFAULT,
        out_dir: Optional[Path] = None, progress: bool = True) -> Dict[str, Any]:
    """跑 dev 评测，返回汇总 dict 并把 summary/rows/miss 三件落 `config.EVAL_OUT_DIR`。

    每 query 只调一次 `api.search(k=k_max)`；去重版指标用**同一批命中**在本地算——
    省一半向量化请求，且保证两版可比（同候选、同排序、同一次 embed）。
    """
    if k_max > config.SEARCH_MAX_K:
        raise ValueError("k_max={0} 超过 config.SEARCH_MAX_K={1}".format(k_max, config.SEARCH_MAX_K))
    if k_max < max(KS):
        raise ValueError("k_max={0} < 报表档位 {1}：hit@20 会从更短的列表里算出来，属虚报".format(k_max, KS))
    out_dir = Path(out_dir or config.EVAL_OUT_DIR)
    out_dir.mkdir(parents=True, exist_ok=True)

    queries = load_dev_queries()
    qrels = load_dev_qrels()
    if limit is not None:
        queries = queries[:int(limit)]
    h = api.health()
    build = metadata.build_info() or {}
    # 引擎参数留痕：命中率必须能对应到具体的 hnsw 配置，否则两轮 dev 数字分不清是语料变了
    # 还是 ef_search 变了（2026-12-01 任务 b）。走 `hnsw_schema()` 的**只读 sqlite** 回读，
    # 不为此 import chromadb——它一开 client 就往 chroma.sqlite3 写行。
    engine = vectorstore.hnsw_schema()
    records = chunk_summary()
    doc_ids = records["doc_ids"]
    gold_all = set(g for ps in qrels.values() for g in ps)
    pids_in_index = records["pids"]
    gold_covered = [g for g in gold_all if g in pids_in_index]

    rows = []  # type: List[Dict[str, Any]]
    top1_text_by_qid = {}  # type: Dict[str, Any]
    wall0 = time.perf_counter()
    cold = None  # type: Optional[Dict[str, Any]]
    n_chunk_rank_mismatch = 0
    for i, (qid, qtext) in enumerate(queries, start=1):
        r = api.search(qtext, k=k_max, dedup=False)
        hit_pids = [x["pid"] for x in r["results"]]
        hit_chunks = [x["chunk_id"] for x in r["results"]]
        rank = _rank_of(qrels.get(qid, []), hit_pids)
        gold_chunks = ["{0}:{1}".format(next(iter(doc_ids)), g) for g in qrels.get(qid, [])] if doc_ids else []
        rank_c = _rank_of(gold_chunks, hit_chunks)
        if rank_c != rank:
            n_chunk_rank_mismatch += 1
        deduped, removed = retrieval.dedup_by_text(r["results"], k=None)
        rank_d = _rank_of(qrels.get(qid, []), [x["pid"] for x in deduped])
        rec = {
            "qid": qid, "query": qtext, "gold_pids": qrels.get(qid, []),
            "rank": rank, "rank_dedup": rank_d, "dup_removed": removed,
            "ok": r["ok"], "issues": r["issues"], "n_results": len(r["results"]),
            "top1_pid": hit_pids[0] if hit_pids else None,
            "top1_chunk_id": hit_chunks[0] if hit_chunks else None,
            "top1_distance": r["results"][0]["distance"] if r["results"] else None,
            "topk_pids": hit_pids,
            "timings": r["timings"],
        }
        rows.append(rec)
        if not (0 < rank <= 10) and r["results"]:
            top1_text_by_qid[qid] = {"text": r["results"][0]["text"],
                                     "pid": hit_pids[0], "distance": r["results"][0]["distance"],
                                     "char_start": r["results"][0]["char_start"]}
        if i == 1:
            cold = dict(r["timings"])
        if progress and (i % 100 == 0 or i == len(queries)):
            _log("eval: {0}/{1}（hit@10 累计 {2}，用时 {3:.1f}s）".format(
                i, len(queries), sum(1 for x in rows if 0 < x["rank"] <= 10),
                time.perf_counter() - wall0))
    wall = time.perf_counter() - wall0

    totals = [r["timings"]["total_ms"] for r in rows]
    embeds = [r["timings"]["embed_ms"] for r in rows]
    qonly = [r["timings"]["query_ms"] for r in rows]
    m_raw = metrics(rows, "rank")
    m_dedup = metrics(rows, "rank_dedup")
    deltas = {}
    prev = None
    for k in KS:
        cur = m_raw["hit@{0}".format(k)]
        if prev is not None:
            deltas["hit@{0}_minus_prev".format(k)] = round(cur - prev, 2)
        prev = cur
    steps = [(1, 3), (3, 5), (5, 10), (10, 20)]
    # 建议 k ＝ 相邻收益仍 >= 1.0pp（＝ >= 10 题）的最大档；1 题＝0.1pp，低于 1.0pp 视为噪声带边缘
    rec_k = 1
    for a, b in steps:
        if m_raw["hit@{0}".format(b)] - m_raw["hit@{0}".format(a)] >= 1.0:
            rec_k = b
    miss10 = [r for r in rows if not (0 < r["rank"] <= 10)]

    summary = {
        "at": documents.iso_utc(time.time()),
        "collection": config.COLLECTION,
        "hnsw": {"space": engine.get("space"), "ef_search": engine.get("ef_search"),
                 "dimension": engine.get("dimension"), "readback": engine.get("error")},
        "health_index": h["index"],
        "build": {kk: build.get(kk) for kk in ("built_at", "n_docs", "n_chunks", "partial", "clean",
                                               "embedding_model", "dim", "contract_version")},
        "eval_set": {
            "queries_file": str(config.DEV_QUERY_FILE).replace("\\", "/"),
            "qrels_file": str(config.DEV_QRELS_FILE).replace("\\", "/"),
            "n_queries": len(rows), "n_qrels_qid": len(qrels),
            "gold_pids_total": len(gold_all), "gold_pids_in_index": len(gold_covered),
            "gold_coverage_pct": round(100.0 * len(gold_covered) / len(gold_all), 2) if gold_all else 0.0,
            "qrels_per_query_min": min((len(v) for v in qrels.values()), default=0),
            "qrels_per_query_max": max((len(v) for v in qrels.values()), default=0),
            "queries_not_in_qrels": sum(1 for q, _ in queries if q not in qrels),
            "recall_at_k_equals_hit_at_k": True,
            "doc_ids_in_index": sorted(doc_ids),
            # 元数据规模留痕：全量库这行会写 960526，用来确认"评的是哪个库"而不是记忆。
            "chunks_jsonl_rows": records["rows"],
            "chunks_jsonl_bad_lines": records["bad"],
            "rank_pid_vs_chunkid_mismatch": n_chunk_rank_mismatch,
        },
        "k_max": k_max,
        "metrics_raw": m_raw,
        "metrics_dedup": m_dedup,
        "rank_histogram_raw": histogram(rows, "rank", k_max),
        "rank_histogram_dedup": histogram(rows, "rank_dedup", k_max),
        "dedup_effect": {
            "queries_with_dup_in_topk": sum(1 for r in rows if r["dup_removed"] > 0),
            "total_dup_removed": sum(r["dup_removed"] for r in rows),
            "rank_changed_queries": sum(1 for r in rows if r["rank_dedup"] != r["rank"]),
            "hit@10_raw": m_raw["hit@10"], "hit@10_dedup": m_dedup["hit@10"],
            "mrr@10_raw": m_raw["mrr@10"], "mrr@10_dedup": m_dedup["mrr@10"],
        },
        "search_health": {
            "n_not_ok": sum(1 for r in rows if not r["ok"]),
            "n_with_issues": sum(1 for r in rows if r["issues"]),
            "n_empty_results": sum(1 for r in rows if r["n_results"] == 0),
            "n_issue_strings": sum(len(r["issues"]) for r in rows),
        },
        "latency_ms": {
            "first_query": cold,
            "warm_total": _stats(totals[1:]) if len(totals) > 1 else _stats(totals),
            "warm_embed": _stats(embeds[1:]) if len(embeds) > 1 else _stats(embeds),
            "chroma_query": _stats(qonly),
            "all_total": _stats(totals),
            "wall_s": round(wall, 1),
            "queries_per_s": round(len(rows) / wall, 2) if wall > 0 else 0.0,
        },
        "hit_deltas": deltas,
        "answer_k_advice": {
            "recommended_k": rec_k,
            "rule": "相邻档收益 >= 1.0pp（＝ >= 10 题，噪声带边缘）就继续加档",
            "gains": [{"{0}->{1}".format(a, b): round(m_raw["hit@{0}".format(b)] - m_raw["hit@{0}".format(a)], 2)
                       for a, b in steps}],
        },
        "top1_distance": _stats([r["top1_distance"] for r in rows if r["top1_distance"] is not None]),
        "miss_hit10_n": len(miss10),
    }

    p_json = out_dir / "eval_dev_summary.json"
    p_rows = out_dir / "eval_dev_rows.jsonl"
    p_miss = out_dir / "eval_dev_miss_hit10.jsonl"
    with metadata.JsonlWriter(p_rows) as w:
        for r in rows:
            w.write(r)
    gt = gold_texts(set(g for r in miss10 for g in r["gold_pids"]))
    with metadata.JsonlWriter(p_miss) as w:
        for r in miss10:
            gp = r["gold_pids"][0] if r["gold_pids"] else ""
            t1 = top1_text_by_qid.get(r["qid"], {})
            w.write({"qid": r["qid"], "query": r["query"], "gold_pid": gp,
                     "gold_text": gt.get(gp), "gold_rank": r["rank"],
                     "top1_pid": r["top1_pid"], "top1_distance": r["top1_distance"],
                     "top1_text": t1.get("text"), "top1_char_start": t1.get("char_start")})
    summary["files"] = {"summary": p_json.as_posix(), "rows": p_rows.as_posix(),
                        "miss_hit10": p_miss.as_posix(), "n_miss_hit10": len(miss10)}
    metadata.write_json_atomic(p_json, summary)
    return summary


def verify_dedup_equivalence(n: int = 12) -> Dict[str, Any]:
    """断言 `search(dedup=True)` 与"本地对不去重结果去重"逐字一致（两版指标同一口径的前提）。"""
    queries = load_dev_queries()[:n]
    bad = []
    for qid, qtext in queries:
        a = api.search(qtext, k=20, dedup=False)
        b = api.search(qtext, k=20, dedup=True)
        local, removed = retrieval.dedup_by_text(a["results"], k=None)
        if [x["chunk_id"] for x in b["results"]] != [x["chunk_id"] for x in local]:
            bad.append(qid)
        if b["counts"]["deduped"] != removed:
            bad.append(qid + ":deduped")
    return {"n_checked": len(queries), "mismatch": bad, "identical": not bad}


def main(argv: List[str]) -> int:
    limit = None
    k_max = K_MAX_DEFAULT
    for i, a in enumerate(argv):
        if a == "--limit" and i + 1 < len(argv):
            limit = int(argv[i + 1])
        elif a == "--k" and i + 1 < len(argv):
            k_max = int(argv[i + 1])
        elif a == "--verify-dedup":
            _log(json.dumps(verify_dedup_equivalence(), ensure_ascii=False))
            return 0
    s = run(limit=limit, k_max=k_max)
    _log(json.dumps({k: s[k] for k in ("metrics_raw", "metrics_dedup", "rank_histogram_raw",
                                      "dedup_effect", "latency_ms", "answer_k_advice",
                                      "eval_set", "miss_hit10_n", "files")},
                   ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
