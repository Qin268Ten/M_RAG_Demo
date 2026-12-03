"""`chunks.sqlite3` —— **查询期索引**（区域 C 内部模块，标准库 `sqlite3`，零新增依赖）。

为什么要有这个文件（2026-12-01 任务 C-3）：`search()` 原来靠 `metadata.chunk_records()` 把
整个 `chunks.jsonl` 读成 `chunk_id -> 行` 的字典。10,000 行 ≈ 2 MB、首读 ~35 ms，无所谓；
但全量是 960,526 行 × 实测 197 B/行 ≈ **180 MB JSON**，进程首调要付 **秒级**解析、之后常驻
**几百 MB** dict——`/api/search` 现在整个进程内才 45 ms，这条会把检索打死。
所以改成：建库时顺手写一份 sqlite，查询期**只按本次命中的 ≤k 个 chunk_id 走主键查**。

三条口径（都是上抛项，这里先按最保守的实现落地）：

1. **`chunks.jsonl` 继续产出，字段与格式一字未改**（AGENTS.md 5.3 要求元数据可 diff）。
   本文件只是它的**派生物**，不是替代品：两者必须由同一次 ingest 的同一批行写出，
   谁单独漂移谁就是脏数据——所以 `chunksdb.stats()` 的行数会进 `search()` 的 `issues` 自检。
2. **本模块不存原文**：表里只有 `char_start/char_end/text_len` 这类映射（5.3 规则 1 的精神
   是"元数据不内嵌大 payload"，向量不落这里，350 MB 正文同样不落）。
3. **读侧一律 `mode=ro`**：`search()` 对 `data/meta/` 必须只读。普通 `sqlite3.connect(path)`
   会顺手创建/触摸文件（还会留下 `-journal`/`-wal`），所以这里走 URI 只读连接，
   并且**不用 WAL**（WAL 需要可写的 `-shm`，只读打开会失败）。

分段续跑时的对齐靠 `seq`：`seq` 是"该行在整份源文件里的第几个保留行"（见 documents 的
`iter_passages`），与分段方式无关，所以"删掉 `seq >= 水位` 的行"就是精确回滚到提交点，
不需要重扫、也不依赖 chunk_id 有序。
"""
from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from . import config

FIELDS = ("chunk_id", "pid", "doc_id", "seq", "char_start", "char_end", "text_len")

_DDL = """
CREATE TABLE IF NOT EXISTS chunks (
  chunk_id   TEXT PRIMARY KEY,
  pid        TEXT,
  doc_id     TEXT,
  seq        INTEGER,
  char_start INTEGER,
  char_end   INTEGER,
  text_len   INTEGER
)
"""
_DDL_META = "CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT)"
_IDX_SEQ = "CREATE INDEX IF NOT EXISTS ix_chunks_doc_seq ON chunks(doc_id, seq)"

# path -> (conn, (st_size, st_mtime_ns))；只读连接按文件版本缓存，文件被换掉（切库/重建）自动重开。
_RO_CONNS = {}  # type: Dict[str, Tuple[Any, Tuple[int, int]]]
# ⚠ 2026-12-01 起这个字典**恒空**：连接缓存已撤（sqlite 连接跨线程不可用，Flask 每请求一个线程，
# 缓存必然撞上 ProgrammingError → search() 退回 chunks.jsonl 整表载入 96 万行）。保留名字只为
# 不让外部引用与 invalidate() 断掉；新代码请依赖 _ro_conn() 的"开一条、用完关一条"。


def chunk_row(doc_id: str, pas, dim: int) -> Dict[str, Any]:
    """`chunks.jsonl` 与 `chunks.sqlite3` **共用**的一行映射（同一份字段表＝不会各写各的）。

    字段名与顺序与 2026-12-01 第一版逐字相同（5.3 要求元数据可 diff）。刻意不含 `text`：
    原文在 Chroma 的 documents 与 `data/raw/` 里各有一份，再存第三份就是三份真相。
    也不含向量（5.3 规则 1，`_assert_no_vectors` 也会拦）。
    """
    return {
        "chunk_id": "{0}:{1}".format(doc_id, pas.pid),
        "doc_id": doc_id,
        "seq": pas.seq,
        "pid": pas.pid,
        "char_start": pas.char_start,
        "char_end": pas.char_end,
        "text_len": len(pas.text),
        "embedding_model": config.EMBEDDING_MODEL,
        "dim": dim,
    }


def db_path(meta_dir: Optional[Path] = None) -> Path:
    return Path(meta_dir or config.META_DIR) / config.CHUNKS_DB_NAME


def _row_of(rec: Dict[str, Any]) -> Tuple[Any, ...]:
    def _i(v):  # None 保留为 NULL，不把缺失伪造成 0
        return None if v is None else int(v)
    return (str(rec.get("chunk_id")), str(rec.get("pid", "")), str(rec.get("doc_id", "")),
            _i(rec.get("seq")), _i(rec.get("char_start")), _i(rec.get("char_end")),
            _i(rec.get("text_len")))


class ChunksDbWriter(object):
    """批量写 `chunks.sqlite3`（一个事务一批，配合 `RAG/ingest.py` 的字节水位当提交点）。

    崩溃恢复语义：sqlite 允许比水位**超前**（一批写完但进度文件没落），不允许落后——
    续跑时 `RAG/ingest.py` 先 `delete_from_seq(doc_id, watermark)` 把超前的删干净，
    再把 jsonl 截到水位，于是两边都回到同一个提交点。`INSERT OR REPLACE` 兜住同 id 重放。
    """

    def __init__(self, path: Optional[Path] = None, meta_dir: Optional[Path] = None):
        # `path`＝db 文件全名（测试/暂存用）；否则按 `meta_dir`（默认 config.META_DIR）拼标准名。
        self.path = Path(path) if path is not None else db_path(meta_dir)
        self.conn = None  # type: Optional[sqlite3.Connection]
        self.rows = 0

    def open(self) -> "ChunksDbWriter":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path))
        self.conn.execute(_DDL)
        self.conn.execute(_DDL_META)
        self.conn.execute(_IDX_SEQ)
        # journal_mode 保持默认 DELETE（见模块文档第 3 条）；synchronous=NORMAL：真正的
        # 提交点是进度文件，这里超前也能靠 delete_from_seq 回滚，不值得每批 fsync 数据页。
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.commit()
        return self

    def write_many(self, rows: Iterable[Dict[str, Any]]) -> int:
        if self.conn is None:
            raise RuntimeError("ChunksDbWriter 未 open")
        vals = [_row_of(r) for r in rows]
        if not vals:
            return 0
        self.conn.executemany(
            "INSERT OR REPLACE INTO chunks ({0}) VALUES ({1})".format(
                ", ".join(FIELDS), ", ".join("?" * len(FIELDS))),
            vals)
        self.conn.commit()       # 一批＝一个事务：要么整批在，要么整批不在
        self.rows += len(vals)
        return len(vals)

    def set_meta(self, **kv: Any) -> None:
        if self.conn is None:
            raise RuntimeError("ChunksDbWriter 未 open")
        for k, v in kv.items():
            self.conn.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
                              (str(k), json.dumps(v, ensure_ascii=False)))
        self.conn.commit()

    def delete_from_seq(self, doc_id: str, seq: int) -> int:
        """把 `seq >= 水位` 的行回滚掉（追加式续跑的自愈动作）。返回删除行数。"""
        if self.conn is None:
            raise RuntimeError("ChunksDbWriter 未 open")
        cur = self.conn.execute("DELETE FROM chunks WHERE doc_id = ? AND seq >= ?",
                                (str(doc_id), int(seq)))
        self.conn.commit()
        return int(cur.rowcount or 0)

    def delete_unknown_doc_ids(self, keep: Sequence[str]) -> int:
        """删掉不属于本次构建的 doc_id 的行（脏数据/换语料残留）。返回删除行数。

        为什么需要这一条：`delete_from_seq` 只按 `(doc_id, seq)` 精确回滚同源的超前数据，
        但"上次跑的是另一份语料"留下的行带着**别的 doc_id**，seq 也接不上，按 seq 删不掉。
        这类行留在查询期索引里就是幽灵：`search()` 会给它查出偏移，而它早就不在集合里了。
        `keep` 由调用方给出（本次 run 的候选 doc_id + 进度里记过的 doc_id），不猜。
        """
        if self.conn is None:
            raise RuntimeError("ChunksDbWriter 未 open")
        keep = [str(k) for k in keep if k]
        if keep:
            cur = self.conn.execute(
                "DELETE FROM chunks WHERE doc_id NOT IN ({0})".format(
                    ", ".join("?" * len(keep))), keep)
        else:
            cur = self.conn.execute("DELETE FROM chunks")
        self.conn.commit()
        return int(cur.rowcount or 0)

    def reset(self) -> int:
        """清空整张表（先删后建模式配套）。返回删掉的行数。

        为什么必须清：`chunks.jsonl` 在 append=False 时是**整体覆写**（JsonlWriter 的
        .tmp+rename），sqlite 若只靠 INSERT OR REPLACE 追加，就会留下上一次构建的 chunk_id
        ——那些 id 在新库里根本不存在，却会被 `search()` 当成有效偏移查出来，比"查不到"更坏
        （错的 char_start 会让前端高亮到无关段落）。所以覆写 jsonl 必须同时覆写 sqlite。
        """
        if self.conn is None:
            raise RuntimeError("ChunksDbWriter 未 open")
        n = int(self.conn.execute("select count(*) from chunks").fetchone()[0])
        self.conn.execute("DELETE FROM chunks")
        self.conn.execute("DELETE FROM meta")
        self.conn.commit()
        return n

    def count(self) -> int:
        if self.conn is None:
            return 0
        return int(self.conn.execute("select count(*) from chunks").fetchone()[0])

    def close(self) -> None:
        if self.conn is not None:
            try:
                self.conn.commit()
                self.conn.close()
            except sqlite3.Error:  # noqa: BLE001 - 收尾失败不该让整次 ingest 判失败
                pass
            self.conn = None
        invalidate(str(self.path))

    def __enter__(self) -> "ChunksDbWriter":
        return self.open()

    def __exit__(self, exc_type, exc, tb) -> bool:
        self.close()
        return False


def invalidate(path: Optional[str] = None) -> None:
    """关掉并丢弃缓存的只读连接。

    ⚠ 必须真的 `close()`：Windows 上只要还有一个句柄开着，`os.remove`/`os.replace` 这个
    db 文件就会 `PermissionError`（实测 WinError 32）。写侧收尾、切库、删库前都要走这里。
    """
    keys = list(_RO_CONNS.keys()) if path is None else [str(path)]
    for key in keys:
        got = _RO_CONNS.pop(key, None)
        if got is None:
            continue
        try:
            got[0].close()
        except sqlite3.Error:  # noqa: BLE001 - 关不掉也不能让调用方炸
            pass


def _ro_conn(p: Path) -> Optional[sqlite3.Connection]:
    """现开一条只读连接（URI `mode=ro`）：不创建文件、不写 journal、**用完由调用方 close()**。

    刻意不缓存（2026-12-01 修，见 `_RO_CONNS` 上方注释）：跨线程复用 sqlite 连接会抛
    ProgrammingError，而 Flask threaded＝每请求一个新线程，缓存等于每请求都失败一次再退回整表载入。
    探表用 `limit 1` 不用 `count(*)`：后者在 96 万行上要多花 0.3~0.7 s，且每次开连接都付。
    """
    key = str(p)
    try:
        conn = sqlite3.connect("file:{0}?mode=ro".format(key.replace("\\", "/")), uri=True)
    except sqlite3.Error:  # noqa: BLE001 - 文件不存在/无权访问，都让调用方走 error 分支
        return None
    try:
        conn.execute("PRAGMA busy_timeout=2000")   # 别的进程正在建库时，等一下而不是直接抛
        conn.execute("select 1 from chunks limit 1").fetchone()   # 早暴露"表不存在/文件损坏"
    except sqlite3.Error:  # noqa: BLE001
        try:
            conn.close()
        except sqlite3.Error:  # noqa: BLE001
            pass
        return None
    return conn


def lookup(chunk_ids: Sequence[str], meta_dir: Optional[Path] = None) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, Any]]:
    """按 chunk_id 批量回查（主键查，最多 k 条）→ `({chunk_id: 行}, info)`。

    `info` 里如实标出这条路走没走通：`{"source": "sqlite"|"missing"|"error", "db", "asked",
    "found", "error"}`。查不到与库不可用是两件事——前者是元数据缺行，后者要让 `search()`
    退回 `chunks.jsonl`，所以这里只报告、不做兜底决策。
    """
    p = db_path(meta_dir)
    info = {"source": "sqlite", "db": p.as_posix(), "asked": len(chunk_ids), "found": 0,
            "error": None}  # type: Dict[str, Any]
    if not chunk_ids:
        return {}, info
    if not p.exists():
        info["source"] = "missing"
        info["error"] = "chunks.sqlite3 不存在"
        return {}, info
    conn = _ro_conn(p)
    if conn is None:
        info["source"] = "error"
        info["error"] = "chunks.sqlite3 只读打开失败（表缺失/损坏/被占用）"
        return {}, info
    ids = [str(c) for c in chunk_ids]
    out = {}  # type: Dict[str, Dict[str, Any]]
    try:  # 连接是本函数开的，必须在 finally 里关——Windows 上留着句柄会让切库/删库撞 WinError 32
        # 一次 IN 查询取回整行；SEARCH_MAX_K=100 << sqlite 变量上限，不必分批。
        cur = conn.execute(
            "select {0} from chunks where chunk_id in ({1})".format(
                ", ".join(FIELDS), ", ".join("?" * len(ids))),
            ids)
        for row in cur.fetchall():
            rec = dict(zip(FIELDS, row))
            out[rec["chunk_id"]] = rec
    except sqlite3.Error as exc:  # noqa: BLE001 - 查询期不因元数据库异常而炸
        info["source"] = "error"
        info["error"] = "{0}: {1}".format(type(exc).__name__, exc)
        info["found"] = len(out)
        return out, info
    finally:
        try:
            conn.close()
        except sqlite3.Error:  # noqa: BLE001
            pass
    info["found"] = len(out)
    return out, info


def stats(meta_dir: Optional[Path] = None) -> Dict[str, Any]:
    """库的现状（行数 / 表是否存在 / meta 里的写侧留痕），只读、不触发创建。"""
    p = db_path(meta_dir)
    out = {"path": p.as_posix(), "exists": p.exists(), "rows": 0, "ready": False,
           "bytes": 0, "meta": {}, "error": None}  # type: Dict[str, Any]
    if not out["exists"]:
        out["error"] = "不存在"
        return out
    out["bytes"] = p.stat().st_size
    conn = _ro_conn(p)
    if conn is None:
        out["error"] = "只读打开失败"
        return out
    try:
        out["rows"] = int(conn.execute("select count(*) from chunks").fetchone()[0])
        out["ready"] = True
        for k, v in conn.execute("select k, v from meta").fetchall():
            try:
                out["meta"][str(k)] = json.loads(v)
            except ValueError:
                out["meta"][str(k)] = v
    except sqlite3.Error as exc:  # noqa: BLE001
        out["error"] = "{0}: {1}".format(type(exc).__name__, exc)
    finally:
        try:
            conn.close()
        except sqlite3.Error:  # noqa: BLE001
            pass
    return out


def build_from_jsonl(jsonl_path: Optional[Path] = None, db_file: Optional[Path] = None,
                     progress_every: int = 100000) -> Dict[str, Any]:
    """从既有 `chunks.jsonl` 流式补建 sqlite —— **给已经建好的库升级用，不必重建向量**。

    存在理由：现役 10k 库的 `data/meta/` 里没有 chunks.sqlite3（它比这个文件早）。逐条查
    的收益要在**不重跑 4 小时向量化**的前提下也能拿到，就靠这个函数。流式读、分批插，
    内存与行数无关。只写目标 db 文件，不碰 jsonl。
    """
    src = Path(jsonl_path or (Path(config.META_DIR) / config.CHUNKS_JSONL_NAME))
    if not src.exists():
        raise FileNotFoundError(str(src))
    target = Path(db_file) if db_file is not None else db_path(src.parent)
    w = ChunksDbWriter(target)
    w.open()
    rows = []  # type: List[Dict[str, Any]]
    total = 0
    bad = 0
    try:
        with src.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    bad += 1
                    continue
                if not rec.get("chunk_id"):
                    bad += 1
                    continue
                rows.append(rec)
                total += 1
                if len(rows) >= 5000:
                    w.write_many(rows)
                    rows = []
                if progress_every and total % progress_every == 0:
                    print("build_from_jsonl: {0} 行".format(total), flush=True)
        if rows:
            w.write_many(rows)
        w.set_meta(source=src.as_posix(), rows_written=total, bad_lines=bad,
                   note="built_from_jsonl")
        counted = w.count()          # ⚠ 必须在 close 之前读：conn 一关，count() 就返回 0
    finally:
        w.close()
    return {"path": w.path.as_posix(), "rows_written": total, "bad_lines": bad,
            "count": counted, "jsonl": src.as_posix()}
