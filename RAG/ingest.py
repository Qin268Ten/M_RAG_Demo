"""入库（区域 C 内部模块）：`data/raw/` 的 passage-TSV → bge-m3 向量 → index + meta。

对外仍然只经 `RAG.api.ingest()` 调用（AGENTS.md 第 2 节：区域 B 只允许 `from RAG import api`）。
从 api.py 拆出来有两个原因：① api.py 已 360 行，流式改造再加就破 400 行；② 入库是**写侧**、
检索是**读侧**，失败语义完全不同，混在一个文件里容易改错。分段续跑的状态机又单独拆到
`RAG/buildstate.py`（本文件专注"读一批、算一批、写一批"的主循环）。

## 2026-12-01 任务 C-3：为什么必须改

旧实现 `records = list(documents.iter_passages(path))` 把整个文件的行一次性物化，再建
`ids/metas/texts` 三条 96 万元素的列表，并且 `len(records) > IN_MEMORY_ROWS_LIMIT` 就抛
RuntimeError —— 96 万行**必然**被这道闸拒掉。现在改成"边读边攒批、一批 embed + 一批写"，
任何时刻内存里只有当前批（峰值实测见回报，与总行数无关）。

## 三个新入参的确切语义（默认值＝旧行为逐字不变）

    offset   —— 跳过前 N 条**实际保留**的行。N 不参与 seq / char_start 的计算：
                `iter_passages` 对被跳的行照常前进字节游标与 `seq`，所以一行的
                `pid/seq/char_start/char_end` 与它是不是分段跑出来的**无关**。
                分段只改"这次吐哪些行"，不改任何一行的内容——这是"切片拼起来 == 一次性跑完"
                成立的前提，冒烟里拿它与既有 10k 元数据逐行对账验证。
    append   —— False＝先删后建（默认）；True＝不 drop collection，改用 `col.upsert()` 续写。
                幂等来自 upsert：同 offset 重跑＝同批 chunk_id 覆盖，`count()` 不虚高、
                不产生重复 id。本次 upsert 条数回报在 `counts.upserted`。
    finalize —— True＝收尾写 documents.jsonl + build.json（默认）；False＝中途段，只写数据。
                `build.json.n_chunks` 一律取 `col.count()`（不是本次行数），所以追加到一半
                也不会把"本次跑了多少"当成"库里有多少"。

分段合法性、提交点格式与失败恢复的完整推导在 `RAG/buildstate.py`；一句话版本：
**段必须连续、不重叠、升序；中途失败就重跑同一段**（`offset` 不等于水位也不等于上一段起点时
本函数直接 ValueError 拒跑，因为跳段会让向量比元数据多、而那多出来的部分没有任何办法找回）。

⚠ 本文件**不得在顶层 `import chromadb`**（实测 5.2 s，会连累 Flask 启动）；chromadb 只出现在
`vectorstore.py` 的函数体内，本模块只调 `vectorstore.*`。
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from . import buildstate, chunksdb, config, documents, embedding, metadata, vectorstore


def _log(msg: str) -> None:
    try:
        print(msg, flush=True)
    except UnicodeEncodeError:  # GBK 控制台兜底（同 api._log 的理由）
        print(msg.encode("ascii", "backslashreplace").decode("ascii"), flush=True)


def ingest(limit: Optional[int] = None,
           collection: Optional[str] = None,
           batch_size: Optional[int] = None,
           progress: bool = True,
           offset: Optional[int] = None,
           append: bool = False,
           finalize: bool = True) -> Dict[str, Any]:
    """流式入库，支持分段续跑。不传 offset/append/finalize 时行为与旧版逐字相同。

    口径（AGENTS.md 5.4）：**不切块**，一行 passage ＝ 一个 chunk；`doc_id` ＝ 源文件 sha256
    前 12 位、`chunk_id` ＝ `doc_id:pid` 且逐字等于 Chroma 的 `ids`；原文不清洗。

    失败语义**没变**的两件事：① 任一批向量化重试（1/2/4 s）用尽仍失败 → 原样上抛，提交点
    停在上一批，重跑该段即可；② 不跳过坏批继续——那会让 `count()` 与元数据行数不符，
    属"把部分索引伪装成完整"（5.4 的如实要求）。
    **变了**的一件事：总行数不再受限。`IN_MEMORY_ROWS_LIMIT` 的语义从"语料规模上限（超了就
    RuntimeError）"换成"**单批**驻留上限"——它现在只拦"你把 batch_size 写成几十万"这种调用错误。
    """
    collection_name = collection or config.COLLECTION
    batch = int(batch_size or config.EMBED_BATCH)
    started = time.perf_counter()
    issues = []  # type: List[str]
    index_dir = Path(config.INDEX_DIR)
    meta_dir = Path(config.META_DIR)
    mode = "append" if append else "drop_and_recreate"

    if batch <= 0:
        raise ValueError("batch_size 必须为正整数，收到 {0}".format(batch))
    if batch > config.IN_MEMORY_ROWS_LIMIT:
        raise ValueError("batch_size={0} 超过单批驻留上限 IN_MEMORY_ROWS_LIMIT={1}："
                         "内存里只放一批行，总行数不再受限，但一批拽太多就失去了流式的意义".format(
                             batch, config.IN_MEMORY_ROWS_LIMIT))
    start_seq = 0 if offset is None else int(offset)
    if start_seq < 0:
        raise ValueError("offset 必须 >= 0，收到 {0}".format(start_seq))
    if limit is not None and int(limit) <= 0:
        raise ValueError("limit 必须为正整数或 None，收到 {0}".format(limit))

    raw_files = documents.user_files(config.RAW_DIR)
    candidates = [p for p in raw_files if p.suffix.lower() in config.INGEST_SUFFIXES]
    skipped = [p for p in raw_files if p not in candidates]
    if not candidates:
        return {
            "ok": False,
            "collection": collection_name,
            "n_docs": 0,
            "n_chunks": 0,
            "skipped_files": [p.name for p in skipped],
            "issues": ["data/raw 里没有可入库的纯文本语料（只认 {0}）".format(
                "/".join(config.INGEST_SUFFIXES))],
        }
    if append and start_seq > 0 and len(candidates) > 1:
        raise ValueError("append+offset 分段要求 data/raw 只有**一个**语料文件（当前 {0} 个：{1}）；"
                         "offset 在多文件下是按每个文件各跳一次，段边界会错位".format(
                             len(candidates), ", ".join(p.name for p in candidates)))

    # 提交点前移：本次跑完之前 `index.built` 一律为 False（5.3 规则 3），半成品不会被说成成品。
    stale_build = meta_dir / config.BUILD_JSON_NAME
    if stale_build.exists():
        try:
            stale_build.unlink()
        except OSError as exc:
            issues.append("旧 build.json 删不掉，索引状态暂不可信: {0}".format(exc))

    index_dir.mkdir(parents=True, exist_ok=True)
    meta_dir.mkdir(parents=True, exist_ok=True)

    opened = vectorstore.open_collection(collection_name, recreate=not append,
                                        index_dir=index_dir)
    col = opened["collection"]
    embedded_at = documents.iso_utc(time.time())

    # ── 写侧三件套：chunks.jsonl（5.3 可 diff）+ chunks.sqlite3（查询期索引）+ 进度水位 ──
    chunks_jsonl = meta_dir / config.CHUNKS_JSONL_NAME
    prev = buildstate.read_progress(meta_dir) if append else None
    bytes_before = 0
    rerun = False
    if append:
        wm_rows, bytes_before, rerun, perr = buildstate.resolve_watermark(
            prev, collection_name, start_seq)
        if perr:
            raise ValueError(perr)
        if wm_rows != start_seq:      # 不变量：分段连续 ⇒ 已提交行数 == 本段起点
            issues.append("进度水位 rows={0} 与 offset={1} 不等（连续段假设被破坏，按 offset 继续）".format(
                wm_rows, start_seq))
    chunks_w, bytes_before = buildstate.open_chunks_writer(chunks_jsonl, append, start_seq,
                                                           bytes_before)
    db = buildstate.open_chunks_db(meta_dir)
    if not append:
        # 先删后建模式下 chunks.jsonl 是整体覆写的，sqlite 必须一起清：否则会留着上一次构建的
        # chunk_id，那些 id 在新库里不存在、却仍会被 search() 查出偏移——错的 char_start
        # 比"查不到"更坏（前端会高亮到无关段落）。详见 chunksdb.ChunksDbWriter.reset()。
        dropped_rows = db.reset()
        if dropped_rows:
            _log("ingest: chunks.sqlite3 清空 {0} 行（配合 chunks.jsonl 整体覆写）".format(dropped_rows))
        # 进度文件也属于"上一次构建"，留着会让下一段拿错水位。
        stale_prog = buildstate.progress_path(meta_dir)
        if stale_prog.exists():
            try:
                stale_prog.unlink()
            except OSError as exc:
                issues.append("旧 ingest_progress.json 删不掉: {0}".format(exc))
    if append and rerun:
        _log("ingest: 检测到重跑 offset={0} 的上一段，接下来按进度水位回滚数据".format(start_seq))
    # ⚠ sqlite 侧的自愈（删超前行 / 删别个 doc_id 的残留）刻意放在**文件循环里**、紧跟
    # describe() 之后：那时才知道本次的 doc_id，才能把"该保留的 doc_id"说准。放在循环外
    # 只能照进度删，碰上"上次跑的是另一份语料"就会留下幽灵行——它有 seq、doc_id 却对不上，
    # search() 会给它查出偏移，而它早就不在集合里了。

    docs_rows = []  # type: List[Dict[str, Any]]
    parse_stats = {}  # type: Dict[str, Any]
    per_file = {}  # type: Dict[str, Any]
    if append and prev:
        for k, v in (prev.get("per_file") or {}).items():
            f = dict(v)
            # 把"该文件累计行数"回滚到本段起点：重跑上一段时不重复计数（分段连续 ⇒ 值就是 start_seq）。
            f["rows"] = min(int(v.get("rows", 0)), start_seq)
            per_file[k] = f
    segs_before = list((prev or {}).get("segments") or []) if append else []

    rows_this_run = 0
    upserted = 0
    dim = 0
    embed_ms = 0.0
    store_ms = 0.0
    scan_ms = 0.0
    meta_ms = 0.0
    batches = 0
    n_chunk_lines = 0
    sqlite_rows = 0
    progress_doc_id = ""      # 最后一个成功处理的文件的 doc_id/文件名，给收尾写水位用
    progress_source = ""
    succeeded = False

    try:
        for path in candidates:
            t_scan = time.perf_counter()
            info = documents.describe(path, config.ROOT)   # 流式 sha256：350 MB ≈ 秒级
            scan_ms += (time.perf_counter() - t_scan) * 1000.0
            if append and prev and prev.get("doc_id") and prev["doc_id"] != info["doc_id"]:
                raise RuntimeError("源文件 {0} 在分段之间被改动过：进度里 doc_id={1}，本次 sha256 前 12 位"
                                   "={2}。再写就是把两个 doc_id 混进同一份索引。".format(
                                       path.name, prev["doc_id"], info["doc_id"]))
            stats = documents.new_stats()
            if append:
                # 自愈第 3 步（续跑对齐）：① 同源超前行——崩在"sqlite 事务已提交、进度还没覆写"
                # 之间时，库里会有 seq >= 本段起点 的行，按 seq 精确删掉；② 异源残留——doc_id
                # 不属于"进度记过的 + 本次候选的"，说明这份元数据库掺过别的语料，一并清掉。
                # 正常续跑两条都删 0 行。keep 用并集而不是只填本次 doc_id：多文件时不能把
                # 同一轮里前面那个文件的合法行当成残留删了。
                keep = buildstate.known_doc_ids(prev) + [info["doc_id"]]
                d_same = db.delete_from_seq(info["doc_id"], start_seq)
                d_other = db.delete_unknown_doc_ids(list(set(keep)))
                if d_same or d_other:
                    _log("ingest: chunks.sqlite3 自愈——回滚 seq>={0} 的 {1} 行、清掉异源残留 {2} 行".format(
                        start_seq, d_same, d_other))
                if d_other:
                    issues.append("chunks.sqlite3 里有 {0} 行的 doc_id 不属于本次构建，已清掉；"
                                  "若 chunks.jsonl 也含这些行（行数因此不等），说明这份元数据被"
                                  "混用过，正确处置是整库重建而不是继续追加".format(d_other))
            windowed = offset is not None   # 显式分段才早停；只给 limit 的老路径仍扫全文件、统计仍是全文件的
            rows_for_file = 0
            fkey = info["name"]
            progress_doc_id, progress_source = info["doc_id"], path.name
            fstat = per_file.setdefault(fkey, {"rows": 0, "doc_id": info["doc_id"], "path": info["path"]})

            gen = documents.iter_passages(path, limit=limit, stats=stats, skip=start_seq,
                                          stop_after_window=windowed)
            for buf in documents.iter_batches(gen, batch):
                rows = [chunksdb.chunk_row(info["doc_id"], p, dim) for p in buf]   # 首批 dim=0，向量回来再回填
                ids = [r["chunk_id"] for r in rows]
                metas = [{"doc_id": info["doc_id"], "pid": p.pid, "seq": p.seq,
                          "source": info["name"], "text_len": len(p.text)} for p in buf]
                texts = [p.text for p in buf]

                t_e = time.perf_counter()
                vecs = embedding.embed(texts, model=config.EMBEDDING_MODEL, batch_index=batches)
                embed_ms += (time.perf_counter() - t_e) * 1000.0
                if not dim and vecs:
                    dim = len(vecs[0])
                    for r in rows:
                        r["dim"] = dim       # 首批的 dim 在向量回来才知道，回填后才落盘

                t_a = time.perf_counter()
                if append:
                    upserted += vectorstore.upsert(col, ids, vecs, metas, texts)
                else:
                    vectorstore.add(col, ids, vecs, metas, texts)   # 新建的空集合，ids 必不重复
                store_ms += (time.perf_counter() - t_a) * 1000.0
                batches += 1

                # 元数据落盘顺序＝先数据（jsonl 每批 fsync + sqlite 一事务）、后进度（提交点）。
                t_m = time.perf_counter()
                for r in rows:
                    chunks_w.write(r)
                db.write_many(rows)
                # ⚠ 计数必须先加再写进度：`per_file` 是要被序列化进提交点的，晚一步就永远
                # 比 jsonl 水位少一批（实测少 8 行→documents.jsonl 的 n_chunks 就错了）。
                rows_this_run += len(buf)
                rows_for_file += len(buf)
                fstat["rows"] += len(buf)
                cum_rows, cum_bytes = chunks_w.commit_batch()
                if append:
                    # 只有追加模式才逐批写进度：那时 jsonl 是正式文件、字节数就是水位。
                    # 重建模式下数据还在 .tmp 里，rename 之前写进度等于把提交点记在一个
                    # 尚不存在的文件长度上——所以那里的进度放到循环之后一次性写。
                    buildstate.save_progress(meta_dir, buildstate.progress_obj(
                        collection_name, info["doc_id"], path.name, cum_rows, cum_bytes,
                        bytes_before, batches, per_file, segs_before, start_seq, limit, mode,
                        embed_ms, store_ms))
                meta_ms += (time.perf_counter() - t_m) * 1000.0
                if progress and batches % 25 == 0:
                    _log("ingest: {0} 本段 {1} 条（库内约 {2}，批次 {3}，向量化 {4:.1f}s，写入 {5:.1f}s）".format(
                        path.name, rows_this_run, start_seq + rows_this_run, batches,
                        embed_ms / 1000.0, store_ms / 1000.0))

            one_stats = dict(stats)
            one_stats["ingested"] = rows_for_file
            one_stats["scan_mode"] = "window" if windowed else "full-file"
            # dup_pid 的口径要说清楚：documents.iter_passages 的 seen 集合是**每次调用一个**，
            # 所以它是"本窗口内去重"。跨段重复另有两道闸：chunk_id 是 sqlite 主键、向量侧 upsert
            # 覆盖；且 corpus 的 pid 全库唯一（AGENTS.md 5.4）——别拿 per-window 的 dup_pid 当
            # 全库唯一性的证明。
            one_stats["dup_pid_scope"] = "per-segment-window"
            one_stats["segment"] = {"offset": start_seq, "limit": limit, "finalize": bool(finalize)}
            parse_stats[path.name] = one_stats

            row = dict(info)
            row["n_chunks"] = int(fstat["rows"])          # 累计值：追加模式下这才是该文件的全量行数
            row["embedded_at"] = documents.iso_utc(time.time())
            row["embedding_model"] = config.EMBEDDING_MODEL
            row["dim"] = dim
            docs_rows.append(row)
        succeeded = True
    finally:
        sqlite_rows = db.count()            # 必须在 close 之前读，conn 关掉就查不到了
        if succeeded:
            n_chunk_lines = chunks_w.commit()
        else:
            chunks_w.abort()
            n_chunk_lines = chunks_w.rows_written()
        db.close()
        metadata.invalidate_chunks_cache(chunks_jsonl)

    if succeeded and not append and progress_doc_id:
        # 重建模式：rename 之后 jsonl 才是正式文件，这时才写水位（供紧接着的第二段 append 用）。
        # `bytes_written` 此刻等于最终文件长度，所以它是真水位而不是 .tmp 的中间态。
        buildstate.save_progress(meta_dir, buildstate.progress_obj(
            collection_name, progress_doc_id, progress_source, n_chunk_lines,
            chunks_w.bytes_written, 0, batches, per_file, [], 0, limit, mode, embed_ms, store_ms))

    chroma_count = vectorstore.count(col)
    real_lines = metadata.count_lines(chunks_jsonl)       # 收尾实数一遍（180 MB ≈ 百毫秒，每次运行一次）
    if chroma_count != n_chunk_lines:
        issues.append("Chroma count()={0} 与写侧行数={1} 不一致".format(chroma_count, n_chunk_lines))
    if real_lines != n_chunk_lines:
        issues.append("chunks.jsonl 实际行数={0} 与写侧计数={1} 不一致（进度水位与文件不符）".format(
            real_lines, n_chunk_lines))
    if sqlite_rows != real_lines:
        issues.append("chunks.sqlite3 行数={0} 与 chunks.jsonl 行数={1} 不一致（派生物漂移）".format(
            sqlite_rows, real_lines))

    cv = metadata.contract_version()
    if cv != config.CONTRACT_VERSION_FALLBACK:
        issues.append("契约 info.version={0} 与 RAG/config.CONTRACT_VERSION_FALLBACK={1} 不同步".format(
            cv, config.CONTRACT_VERSION_FALLBACK))

    documents_jsonl = meta_dir / config.DOCS_JSONL_NAME
    build_json = meta_dir / config.BUILD_JSON_NAME
    n_doc_lines = metadata.count_lines(documents_jsonl)
    if finalize:
        with metadata.JsonlWriter(documents_jsonl) as dw:
            for row in docs_rows:
                dw.write(row)
        n_doc_lines = len(docs_rows)
        engine = vectorstore.hnsw_schema(collection_name, index_dir=index_dir)
        pr_now = buildstate.read_progress(meta_dir) or {}
        metadata.write_json_atomic(build_json, {
            "built_at": embedded_at,
            "contract_version": cv,
            "vectorstore": "chromadb {0}".format(vectorstore.chroma_version()),
            "collection": collection_name,
            "embedding_model": config.EMBEDDING_MODEL,
            "dim": dim,
            "chunker": {"name": "none", "params": {"source": "multi-cpr-medical-passage"}},
            "n_docs": len(docs_rows),
            "n_chunks": chroma_count,                                   # 取 count()，不取本次行数
            "clean": bool(config.CLEAN_TEXT),                           # 5.4 表第 3 条未拍板 → 原文照存
            "partial": chroma_count < config.SOURCE_CORPUS_TOTAL,       # 判据原样保留（5.3）
            # ↓ C-3 新增。build.json 的键不在契约里，但 5.3 的元数据清单要不要收它们属上抛项。
            "mode": mode,
            "batches": int(pr_now.get("batches", batches)),   # 全库累计（本段值在返回体 timings.batches）
            "hnsw": {"space": engine.get("space"), "ef_search": engine.get("ef_search"),
                     "dimension": engine.get("dimension")},
            "meta_rows": {config.CHUNKS_JSONL_NAME: real_lines,
                          config.CHUNKS_DB_NAME: sqlite_rows},
        })

    # C-8：本进程改过库 ⇒ 查询期条数 TTL 缓存立刻失效（口径见 `vectorstore.count()`）。
    vectorstore.clear_count_cache(collection_name)

    total_ms = (time.perf_counter() - started) * 1000.0
    if progress:
        _log("ingest: {0} 完成（offset={1} limit={2} finalize={3}）本次 {4} 条 / 库内 {5} 条，"
             "用时 {6:.1f}s（向量化 {7:.1f}s / 写入 {8:.1f}s / 元数据 {9:.1f}s）".format(
                 mode, start_seq, limit, finalize, rows_this_run, chroma_count,
                 total_ms / 1000.0, embed_ms / 1000.0, store_ms / 1000.0, meta_ms / 1000.0))
    return {
        "ok": not issues,
        "collection": collection_name,
        "mode": mode,
        "vectorstore": "chromadb {0}".format(vectorstore.chroma_version()),
        "embedding_model": config.EMBEDDING_MODEL,
        "dim": dim,
        "n_docs": len(docs_rows),
        "n_chunks": chroma_count,
        "rebuild_mode": mode,
        "dropped_existing": bool(opened["dropped"]),
        "offset": start_seq,
        "limit": limit,
        "finalize": bool(finalize),
        "chunker": {"name": "none", "params": {"source": "multi-cpr-medical-passage"}},
        "clean": bool(config.CLEAN_TEXT),
        "partial": chroma_count < config.SOURCE_CORPUS_TOTAL,
        "corpus_total": config.SOURCE_CORPUS_TOTAL,
        "contract_version": cv,
        "built_at": embedded_at,
        "counts": {"chroma_count": chroma_count,
                   "chunks_jsonl": real_lines,
                   "chunks_jsonl_counted": n_chunk_lines,
                   "chunks_sqlite": sqlite_rows,
                   "documents_jsonl": n_doc_lines,
                   "rows_this_run": rows_this_run,
                   "upserted": upserted},
        "timings": {"total_ms": round(total_ms, 1), "embed_ms": round(embed_ms, 1),
                    "store_ms": round(store_ms, 1), "scan_ms": round(scan_ms, 1),
                    "meta_ms": round(meta_ms, 1), "batches": batches, "batch_size": batch,
                    "ms_per_chunk": round(embed_ms / rows_this_run, 2) if rows_this_run else 0.0},
        "paths": {"index_dir": str(index_dir).replace("\\", "/"),
                  "meta_dir": str(meta_dir).replace("\\", "/"),
                  "documents_jsonl": str(documents_jsonl).replace("\\", "/"),
                  "chunks_jsonl": str(chunks_jsonl).replace("\\", "/"),
                  "chunks_sqlite": chunksdb.db_path(meta_dir).as_posix(),
                  "build_json": str(build_json).replace("\\", "/"),
                  "progress_json": str(buildstate.progress_path(meta_dir)).replace("\\", "/")},
        "documents": docs_rows,
        "parse_stats": parse_stats,
        "skipped_files": [p.name for p in skipped],
        "index_collections": vectorstore.list_collections(index_dir),
        "issues": issues,
    }
