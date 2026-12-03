"""检索（区域 C 内部模块）：query 文本 → bge-m3 向量 → Chroma cosine top-k → 回查字偏移。

**本模块对 `data/index/` 只读**：只用 `vectorstore.get_collection()`，不用
`get_or_create_collection`——后者会让"查一个不存在的库"在向量目录里凭空建出空集合（＝新写入）；
也不 add、不 delete_collection。要改索引一律走 `api.ingest()`。

两条来自 2026-12-01 实测的口径（别改回去）：

1. **cosine 距离会出现负值**：自匹配实测 5.96e-08 / **-9.54e-07** / 8.34e-07，是浮点尾差。
   所以判"命中自己"用 `abs(distance) < SELF_MATCH_EPS`，**禁止** `distance >= 0` 这类阈值。
   相似度一律 `score = 1.0 - distance`（cosine 距离取值 [0,2] → score 越大越相似），
   排序按 `distance` 升序（`vectorstore.top_hits()` 里显式排过，不依赖 chroma 的返回顺序）。
2. **`char_start` / `char_end` 只从 `data/meta/` 回查**：Chroma 的 metadata 里只有
   `doc_id/pid/seq/source/text_len`，没有字符偏移，反推不出来。两边靠 `chunk_id`＝Chroma `ids`
   对齐（AGENTS.md 5.3 规则 2），对不上就在 `issues` 里报，不静默丢命中。
   2026-12-01 任务 C-3 起回查走 **`chunks.sqlite3` 主键查**（每次检索 ≤k 条）；
   原实现是把整个 `chunks.jsonl` 读成 dict——10k 行 ~35 ms 无所谓，96 万行 ×197 B ≈ 180 MB
   JSON 就是**秒级首调 + 几百 MB 常驻**，会把 45 ms 的 `/api/search` 打死。
   sqlite 缺失/打不开时**退回**整表载入并往 issues 写一条（旧元数据照常能查，非破坏性）。

`k` 超过 collection 实际条数时截断到实际条数并写进 issues——实测 chromadb 1.5.9 对
`n_results > count` 不报错，但行为跨版本不稳，截断比赌它宽容更可靠。
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from . import chunksdb, config, embedding, metadata, vectorstore

SELF_MATCH_EPS = 1e-6          # 自匹配判定阈值（cosine 距离会出现 ±1e-6 量级的尾差）
MAX_ISSUE_SAMPLES = 3          # issues 里同类问题只列前几条样例，避免一次检索刷出几十行

__all__ = ["search", "dedup_by_text", "score_of", "is_self_match", "SELF_MATCH_EPS",
           "fetch_offsets"]

# 元数据一致性快照的缓存：key＝(chunks.jsonl 的 size/mtime, chunks.sqlite3 的 size/mtime)。
# 为什么必须缓存：这条自检的本体是"数一遍 chunks.jsonl 的行数"，180 MB ≈ 100～200 ms，
# 每次检索都数就把刚省下来的时间又花回去。缓存按文件版本失效——重建/切库/追加都会改
# mtime，于是**每个进程对每份元数据只扫一次**，且绝不会拿旧快照配新文件。
_META_SNAPSHOT = {}  # type: Dict[Any, Dict[str, Any]]


def meta_consistency(meta_dir=None, refresh: bool = False) -> Dict[str, Any]:
    """`chunks.jsonl 行数 == chunks.sqlite3 行数`（再与 collection count 比，由调用方补）。

    返回 `{"jsonl_lines", "sqlite_rows", "sqlite_ready", "sqlite_error", "path_db",
    "count_ms", "stamped"}`。全程**只读**：jsonl 只数换行、sqlite 走 `mode=ro`，都不写文件。
    """
    jp = Path(meta_dir or config.META_DIR) / config.CHUNKS_JSONL_NAME
    dp = chunksdb.db_path(meta_dir or config.META_DIR)

    def _stamp(p):
        try:
            st = p.stat()
            return (st.st_size, st.st_mtime_ns)
        except OSError:
            return None

    key = (str(jp), _stamp(jp), _stamp(dp))
    cached = _META_SNAPSHOT.get(key)
    if cached is not None and not refresh:
        return dict(cached, stamped=True, count_ms=0.0)
    t = time.perf_counter()
    lines = 0
    bad = 0
    if jp.exists():
        with jp.open("r", encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                lines += 1
    st = chunksdb.stats(meta_dir or config.META_DIR)
    out = {"jsonl_lines": lines, "sqlite_rows": int(st["rows"]), "sqlite_ready": bool(st["ready"]),
           "bad_lines": bad, "sqlite_error": st["error"], "path_db": st["path"],
           "count_ms": round((time.perf_counter() - t) * 1000.0, 2), "stamped": False}
    _META_SNAPSHOT[key] = out
    return dict(out)


def fetch_offsets(chunk_ids: Sequence[str]) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, Any]]:
    """C-8 第 3 项的"后半段"：选完注入段之后再按 `chunk_id` 补查字偏移。

    走的是与 `search()` **同一条**既有元数据路径（`chunksdb.lookup` 主键查 `data/meta/chunks.sqlite3`），
    不是第二套正文／偏移真源；只读，不建库、不写文件。返回 `(records, info)`，`info["source"]`
    为 `sqlite|missing|error`——调用方据此决定是否退回，本函数不做兜底决策。
    """
    return chunksdb.lookup(list(chunk_ids))


def score_of(distance: Optional[float]) -> Optional[float]:
    """cosine 距离 → 相似度。刻意不做非负裁剪（负距离是真实尾差，裁剪就是撒谎）。"""
    if distance is None:
        return None
    return round(1.0 - float(distance), 6)


def is_self_match(distance: Optional[float]) -> bool:
    return distance is not None and abs(float(distance)) < SELF_MATCH_EPS


def dedup_by_text(hits: List[Dict[str, Any]],
                  k: Optional[int] = None) -> Tuple[List[Dict[str, Any]], int]:
    """完全相同 `text` 只留距离最小的一条，返回 (保留列表, 被去掉的条数)。

    口径出处＝AGENTS.md 5.4 表第 6 条：**去重放结果侧、不放索引侧**（全量有 165 行同文不同 pid，
    在索引侧删会把可追溯的 pid 弄没）。输入必须已按 distance 升序，所以"先出现的即最近的"。
    `k` 给定时截断到 k 条——注意这会让 `deduped` 只统计截断前已见的重复数，属口径之一，
    评测脚本里两种情形都跑（见 `RAG/evaluate.py`）。
    """
    seen = set()  # type: set
    kept = []  # type: List[Dict[str, Any]]
    removed = 0
    for h in hits:
        key = h.get("text")
        key = "" if key is None else key
        if key in seen:
            removed += 1
            continue
        seen.add(key)
        kept.append(h)
        if k is not None and len(kept) >= k:
            break
    return kept, removed


def _shell(name: str, query: str, requested_k: int, dedup: bool) -> Dict[str, Any]:
    """所有返回路径共用同一个字段壳，B 层不必为失败分支写特判。"""
    return {
        "ok": False,
        "collection": name,
        "query": query,
        "k": requested_k,
        "requested_k": requested_k,
        "dedup": bool(dedup),
        "embedding_model": config.EMBEDDING_MODEL,
        "dim": 0,
        "results": [],
        "counts": {"n_results": 0, "deduped": 0, "collection_count": 0},
        "timings": {"embed_ms": 0.0, "query_ms": 0.0, "meta_ms": 0.0, "total_ms": 0.0},
        "index": {"built": False, "collection_found": False, "distance": "cosine"},
        "issues": [],
    }


def _finish(out: Dict[str, Any], started: float) -> Dict[str, Any]:
    out["timings"]["total_ms"] = round((time.perf_counter() - started) * 1000.0, 2)
    out["counts"]["n_results"] = len(out["results"])
    out["k"] = int(out["k"])
    return out


def _validate(query: Any, k: Any) -> int:
    """参数校验走异常（B 层应转 400），因为这是调用方写错了，不是检索失败。"""
    if not isinstance(query, str):
        raise TypeError("query 必须是 str，收到 {0}".format(type(query).__name__))
    if not query.strip():
        raise ValueError("query 是空串/纯空白：向量无意义，不返回空列表假装查过了")
    if k is None:
        return int(config.SEARCH_K_DEFAULT)
    if isinstance(k, bool) or not isinstance(k, int):
        raise TypeError("k 必须是 int，收到 {0}".format(type(k).__name__))
    if k < 1:
        raise ValueError("k 必须 >= 1，收到 {0}".format(k))
    if k > config.SEARCH_MAX_K:
        raise ValueError("k={0} 超过单次检索上限 {1}（要更大请显式改 config.SEARCH_MAX_K）".format(
            k, config.SEARCH_MAX_K))
    return int(k)


def search(query: str,
           k: Optional[int] = None,
           collection: Optional[str] = None,
           dedup: bool = False,
           offsets_for: Optional[int] = None) -> Dict[str, Any]:
    """向量检索主路径。返回结构见 `RAG/api.py:search()` 的文档串。

    `ok` 的口径与 `health()`/`ingest()` **不同**，B 层务必注意：
    `ok=True` ＝ 检索通路跑通并产出了命中（此时 `issues` 里可能仍有非致命提示，例如 k 被截断、
    个别 chunk_id 回查不到字偏移）；`ok=False` ＝ 根本没法检索（索引未构建 / collection 不存在 /
    collection 为空）。所以 HTTP 状态码应当由"有没有异常"决定，不能拿 `ok` 当错误码用。
    向量化失败不在这里兜：`embedding.EmbeddingError` 原样上抛（把模型不可用说成"没查到"最坏）。

    C-8 第 3 项新增 `offsets_for`（**默认 None＝今天的口径逐字不变**，`/api/search` 不受影响）：
    只回查前 `offsets_for` 条的 `char_start/char_end`，其余留 null，由调用方（`answer()`）在选段
    之后再按选中的 `chunk_id` 补查。为什么只有这半可实施：

    * **正文不能延后**——重排要给整池打 `logit`，打分本身就要正文；而 `chunks.sqlite3` 的列是
      `chunk_id/pid/doc_id/seq/char_start/char_end/text_len`，**里面没有正文**。若改成"按偏移去读
      `data/raw/*.tsv`"就是新增第二套正文真源（AGENTS §6 禁止，且与"不碰 data/meta"同一条红线）。
      ⇒ 「RRF 选完再取正文」在逻辑上是循环依赖，做不到。
    * **偏移可以延后**——`char_start/char_end` 只有 `citations` 用得上，注入 15 段就只需 15 条。
      实测（`c6_accept/c8_docs_cost_probe.json`，n=30）：`chunksdb.lookup(100)` med **29.3 ms**、
      `lookup(15)` ≈4 ms ⇒ 这条能省 ≈25 ms/题。而整池 `documents` 取回只值 **45 ms**（不带正文
      5.7 ms），**不是**任务书估的 1.9 s——那 1.9 s 不在取文上（见 `c8_search_breakdown.json`）。
    * sqlite 不可用时会**忽略** `offsets_for` 走整表退回（正确性优先于省那 25 ms），并照常写 issue。
    """
    requested_k = _validate(query, k)
    name = collection or config.COLLECTION
    started = time.perf_counter()
    out = _shell(name, query, requested_k, dedup)
    issues = out["issues"]

    if not metadata.index_ready():
        issues.append("索引未构建（AGENTS.md 5.3 规则 3：data/index 有产物**且** data/meta/build.json "
                      "存在），检索不可用——先跑 RAG.api.ingest()")
        return _finish(out, started)
    out["index"]["built"] = True

    col = vectorstore.get_collection(name, index_dir=config.INDEX_DIR)
    if col is None:
        issues.append("data/index 里没有 collection {0!r}（现存 {1}）".format(
            name, vectorstore.list_collections(config.INDEX_DIR) or "无"))
        return _finish(out, started)
    out["index"]["collection_found"] = True

    # C-8：`count()` 现在走进程内 TTL 缓存（`config.SEARCH_COUNT_TTL_S`，默认 300 s，ingest 后
    # 显式失效）。96 万集合上它实测中位 ≈353 ms、轮中偶发 8.9 s、进程首调 52 s＝热路径最大的
    # 一段非检索开销；缓存前后同题配对 n=30：search(k=100) 中位 460.2 → **70.3 ms**、max 42,845 →
    # 180.9 ms，命中序与条数值 30/30 一致（`c6_accept/c8_count_ab_r1.json`）。
    n = vectorstore.count(col)
    out["counts"]["collection_count"] = n
    if n == 0:
        issues.append("collection {0!r} 存在但 0 条向量，无结果可给".format(name))
        return _finish(out, started)

    used_k = requested_k
    if requested_k > n:
        used_k = n
        issues.append("k={0} 超过 collection 实际条数 {1}，已截断为 {1}".format(requested_k, n))
    out["k"] = used_k

    t = time.perf_counter()
    vecs = embedding.embed([query], model=config.EMBEDDING_MODEL)
    out["timings"]["embed_ms"] = round((time.perf_counter() - t) * 1000.0, 2)
    if not vecs or not vecs[0]:
        issues.append("embedding 返回空向量，检索中止")
        return _finish(out, started)
    out["dim"] = len(vecs[0])

    t = time.perf_counter()
    hits = vectorstore.top_hits(col, vecs[0], used_k)
    out["timings"]["query_ms"] = round((time.perf_counter() - t) * 1000.0, 2)

    t = time.perf_counter()
    # 回查字偏移：只按本次命中的 ≤k 个 chunk_id 走 sqlite 主键查（返回体键一字未改）。
    # C-8：`offsets_for` 给定时只查前 N 条（`answer()` 传注入槽数），其余留 null、由调用方选完段再补查。
    asked = [h["chunk_id"] for h in (hits if offsets_for is None else hits[:max(0, int(offsets_for))])]
    records, linfo = chunksdb.lookup(asked)
    partial = offsets_for is not None and linfo["source"] == "sqlite" and len(asked) < len(hits)
    if linfo["source"] != "sqlite":
        # 退路：整表载入 chunks.jsonl。现役 10k 库的 meta 目录里本来就没有 chunks.sqlite3，
        # 不退回就等于把已经跑通的两页打挂——所以这是兼容性兜底，不是新路径的常态。
        # ⚠ 退路上**忽略** `offsets_for`：整表载入本来就是一次性的，逐条延后既不省时间、
        #   又会让后面那些段拿不到偏移（正确性优先于省 25 ms）。
        records = metadata.chunk_records()
        partial = False
        cstat = metadata.chunk_records_status()
        if cstat["missing"]:
            issues.append("data/meta/chunks.jsonl 读不到 → char_start/char_end 全为 null（索引与元数据不同步）")
        if cstat["bad_lines"]:
            issues.append("chunks.jsonl 有 {0} 行解析失败（写入是原子的，出现即元数据损坏）".format(cstat["bad_lines"]))
        issues.append("chunks.sqlite3 不可用（{0}），本次退回 chunks.jsonl 整表载入（{1} 行）；"
                      "全量规模下这条会把检索拖到秒级，补建办法＝RAG.chunksdb.build_from_jsonl()".format(
                          linfo.get("error") or linfo.get("source"), cstat["rows"]))

    # 一致性自检（AGENTS.md 5.3 对齐规则 2 的代码化）：三份行数必须相等，按文件版本缓存，
    # 同进程只真扫一次。sqlite 未就绪时不报 sqlite 那条，免得给旧元数据刷一堆假 issue。
    snap = meta_consistency()
    if snap["sqlite_ready"] and snap["sqlite_rows"] != snap["jsonl_lines"]:
        issues.append("元数据漂移：chunks.sqlite3 {0} 行 != chunks.jsonl {1} 行（两者必须由同一次 ingest 写出）".format(
            snap["sqlite_rows"], snap["jsonl_lines"]))
    if snap["jsonl_lines"] and snap["jsonl_lines"] != n:
        issues.append("chunks.jsonl {0} 行与 collection count {1} 不一致（5.3 对齐规则 2）".format(
            snap["jsonl_lines"], n))

    assembled = []  # type: List[Dict[str, Any]]
    missing_offset = 0
    not_asked = 0
    mismatch = []  # type: List[str]
    asked_set = set(asked)
    for rank, h in enumerate(hits, start=1):
        cid = h["chunk_id"]
        meta = h.get("metadata") or {}
        rec = records.get(cid)
        if rec is None:
            if partial and cid not in asked_set:
                not_asked += 1          # 本次**故意没查**（调用方选完段会自己补），不算"回查不到"
                char_start = char_end = None
            else:
                missing_offset += 1
                char_start = char_end = None
        else:
            char_start = rec.get("char_start")
            char_end = rec.get("char_end")
            for f in ("pid", "doc_id", "seq", "text_len"):
                if f in rec and f in meta and str(rec[f]) != str(meta[f]):
                    mismatch.append("{0}.{1}: chroma={2} meta={3}".format(cid, f, meta[f], rec[f]))
                    break
        text = h.get("text")
        if text is None and rec is not None:
            text = None  # Chroma 没回 documents（不该发生），如实留 null，不用偏移去猜原文
        row = {
            "rank": rank,
            "chunk_id": cid,
            "pid": str(meta.get("pid")) if meta.get("pid") is not None else None,
            "doc_id": meta.get("doc_id"),
            "seq": meta.get("seq"),
            "distance": h.get("distance"),
            "score": score_of(h.get("distance")),
            "text": text,
            "char_start": char_start,
            "char_end": char_end,
            "text_len": len(text) if isinstance(text, str) else meta.get("text_len"),
            "source": meta.get("source"),
        }
        assembled.append(row)
    out["timings"]["meta_ms"] = round((time.perf_counter() - t) * 1000.0, 2)

    if missing_offset:
        # 分母＝**本次真查过的那批**（`offsets_for` 只查前 N 条时不许拿 100 当分母，那是自造问题）
        issues.append("{0}/{1} 条命中在 chunks.jsonl 里回查不到字偏移".format(
            missing_offset, len(asked) if asked else len(hits)))
    if mismatch:
        issues.append("{0} 条命中的 chroma metadata 与 chunks.jsonl 不一致，例：{1}".format(
            len(mismatch), mismatch[:MAX_ISSUE_SAMPLES]))

    if dedup:
        assembled, removed = dedup_by_text(assembled, k=None)
        out["counts"]["deduped"] = removed
    out["results"] = assembled

    if len(hits) < used_k:
        issues.append("chroma 只返回 {0} 条（请求 {1}）".format(len(hits), used_k))
    if not assembled:
        issues.append("0 条命中——collection 有 {0} 条向量，这通常不正常".format(n))

    # `ok=False` 的条件是"查过的全都查不到"＝元数据与索引脱钩。用了 `offsets_for` 时**分母跟着缩**，
    # 否则 15/100 永远不等于 100，这条硬闸会被静默解除（＝比没写更危险）。
    if missing_offset == (len(asked) if asked else len(hits)) and hits:
        out["ok"] = False   # 全都回查不到偏移＝元数据与索引脱钩，这比"没查到"更严重
    else:
        out["ok"] = True    # 通路跑通（issues 里允许有非致命提示，见函数文档）
    return _finish(out, started)
