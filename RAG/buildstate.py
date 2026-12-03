"""分段建库的**状态机**（区域 C 内部模块）：进度水位、写侧选择、提交点格式。

从 `RAG/ingest.py` 拆出来是因为那文件为了讲清"分段为什么安全"写了大段口径说明，
代码本身一超过 400 行就不好审了（AGENTS.md 建议单文件 < 400）。这里只有三件事：

- `_resolve_watermark()` —— 判定本次 `offset` 是不是合法起点（水位 或 上一段起点）；
- `open_chunks_writer()` —— 按"重建 / 追加"选 `JsonlWriter`（.tmp+rename）或
  `JsonlAppender`（追加 + 按提交点截断）；
- `progress_obj()` / `read_progress()` —— `ingest_progress.json` 的格式与读写。

**提交点 = `ingest_progress.json`**：每批数据 fsync 之后才原子覆写它，所以它只会落后于数据、
不会领先；落后的部分由续跑时的"截 jsonl + 删 sqlite 超前行"吸收。恢复动作只有一个：
**重跑同一段**。为什么不能跳段：向量侧没有"这段属于第几批"的记录，多出来的向量找不回来。

本模块不碰 chromadb、不碰网络，纯文件操作，可单独测试。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import chunksdb, config, documents, metadata


def progress_path(meta_dir: Optional[Path] = None) -> Path:
    return Path(meta_dir or config.META_DIR) / config.INGEST_PROGRESS_NAME


def read_progress(meta_dir: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    """读提交点（只读）。没有＝从没成功跑过一段。"""
    return metadata.read_json(progress_path(meta_dir))


def resolve_watermark(prev: Optional[Dict[str, Any]], collection_name: str,
                      start_seq: int) -> Tuple[int, int, bool, Optional[str]]:
    """append 模式的水位判定。返回 `(rows_before, jsonl 字节起点, 是否重跑上一段, 错误信息)`。

    只允许两种起点：
      - `offset == next_seq`：正常跑下一段（连续、不重叠）。
      - `offset == 上一段起点`：重跑上一段＝崩溃恢复，此时要把数据回滚到该段开头。
    其他一律拒绝。理由见模块文档串：**跳段会让 Chroma 比元数据多出行，而没有任何办法找回**
    （向量侧不记录批次归属），最后只能靠重建整库收尾。

    `rows_before` 与 `offset` 在合法路径上恒等（分段连续 ⇒ 已提交行数 == 本段起点 seq）。
    之所以还单独返回它，是为了让调用方能拿"两个数不相等"当不变量被破坏的报警，而不是
    默认它们永远一样。
    """
    if not prev:
        return 0, 0, False, ("append=True 但找不到 ingest_progress.json：无法确定提交点。"
                             "第一段请用 append=False（先删后建）")
    if prev.get("collection") != collection_name:
        return 0, 0, False, ("append=True 但进度里的 collection={0!r} 与本次 {1!r} 不同："
                             "跨集合追加会让元数据与向量对不上".format(prev.get("collection"), collection_name))
    next_seq = int(prev.get("next_seq", 0))
    segs = prev.get("segments") or []
    last = segs[-1] if segs else None
    if start_seq == next_seq:
        return next_seq, int(prev.get("jsonl_bytes", 0)), False, None
    if last is not None and int(last.get("offset", -1)) == start_seq:
        return int(last.get("rows_at_start", start_seq)), int(last.get("jsonl_bytes_before", 0)), True, None
    return next_seq, 0, False, ("offset={0} 既不是水位 next_seq={1}、也不是上一段起点 {2}："
                                "分段必须连续、不重叠、升序（要恢复就重跑上一段）".format(
                                    start_seq, next_seq, (last or {}).get("offset")))


def known_doc_ids(prev: Optional[Dict[str, Any]]) -> List[str]:
    """自愈要按哪些 doc_id 删 sqlite 行：进度里的主 doc_id + per_file 里出现过的。"""
    out = []  # type: List[str]
    if prev and prev.get("doc_id"):
        out.append(str(prev["doc_id"]))
    for v in ((prev or {}).get("per_file") or {}).values():
        d = str(v.get("doc_id", ""))
        if d and d not in out:
            out.append(d)
    return out


def open_chunks_writer(chunks_jsonl: Path, append: bool, start_seq: int,
                       bytes_before: int) -> Tuple[Any, int]:
    """按模式选写侧，返回 (writer, 本段起点的**实际**字节数)。

    - 重建（append=False）：`metadata.JsonlWriter` —— `.tmp` + `os.replace`，就是 5.3 说的
      "整体覆写且原子"，与旧实现逐字相同。
    - 追加（append=True）：`metadata.JsonlAppender` —— 先把文件截回**进度记的**字节水位
      （自愈第 2 步），再以 `initial_rows=start_seq` 起算累计行数，于是进度里的 `rows`
      是全库累计而不是本段的。返回 `w.bytes_before`（截断之后的真实长度）而不是进度里的
      数字：万一文件被外力改短，报告里用的是真实值。
    """
    if not append:
        return metadata.JsonlWriter(chunks_jsonl).open(), 0
    w = metadata.JsonlAppender(chunks_jsonl, initial_rows=start_seq)
    w.open(truncate_to=int(bytes_before), initial_rows=start_seq)
    return w, w.bytes_before


def open_chunks_db(meta_dir: Path) -> chunksdb.ChunksDbWriter:
    db = chunksdb.ChunksDbWriter(meta_dir=meta_dir)
    return db.open()


def progress_obj(collection_name: str, doc_id: str, source: str, cum_rows: int, cum_bytes: int,
                 bytes_before: int, batches: int, per_file: Dict[str, Any],
                 segs_before: List[Dict[str, Any]], start_seq: int, limit: Optional[int],
                 mode: str, embed_ms: float, store_ms: float) -> Dict[str, Any]:
    """构造提交点对象。`segments` 滚动保留最近 24 段；重跑上一段时**替换**那条而不是追加。

    `rows` / `jsonl_bytes` 是 jsonl 的**已 fsync** 累计水位；`next_seq` 是下一段起点。
    因为分段被强制"连续 + 升序"，`next_seq == rows` 恒成立（seq 在保留行空间里是稠密的）；
    两个键都留着只为让读文件的人一眼看出它们是同一件事，而不是两份可能打架的真相。
    """
    seg = {"offset": int(start_seq), "limit": limit, "rows": int(cum_rows) - int(start_seq),
           "rows_at_start": int(start_seq), "jsonl_bytes_before": int(bytes_before),
           "jsonl_bytes": int(cum_bytes), "batches": int(batches),
           "at": documents.iso_utc(),
           "embed_ms": round(embed_ms, 1), "store_ms": round(store_ms, 1)}
    segs = list(segs_before)
    if segs and int(segs[-1].get("offset", -1)) == start_seq:
        segs[-1] = seg                     # 重跑上一段：覆盖记录，历史不重复堆叠
    else:
        segs.append(seg)
    # 顶层 `batches` 是**全库累计**（各段之和），不是本段的——`build.json.batches` 用它，
    # 否则 6 段建完看到的会只是最后一段的批次数，像个 bug 又像在撒谎。
    batches_total = sum(int(s.get("batches", 0)) for s in segs)
    return {"at": seg["at"], "mode": mode, "collection": collection_name, "doc_id": doc_id,
            "source": source, "rows": int(cum_rows), "jsonl_bytes": int(cum_bytes),
            "next_seq": int(cum_rows), "batches": int(batches_total), "per_file": per_file,
            "segments": segs[-24:]}


def save_progress(meta_dir: Path, obj: Dict[str, Any]) -> None:
    """原子覆写提交点（`.tmp` + `os.replace`）。**必须在数据 fsync 之后**调用。"""
    metadata.write_json_atomic(progress_path(meta_dir), obj)
