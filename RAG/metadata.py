"""元数据落盘（区域 C 内部模块）：`data/meta/` 的三件套，格式与字段表见 AGENTS.md 第 5.3 节。

三条硬要求在这里落实：
1. **先写 `.tmp` 再 `os.replace`**（rename 原子），中断不会留下半截 JSONL；
2. JSONL 一行一条、UTF-8 **无 BOM**、`\n` 结尾、非 ASCII 不转义（便于 diff）；
3. **元数据里不得出现向量数组**——本模块只收普通标量字段，调用方传向量进来会被拒。

`data/index/` 与 `data/meta/` 同生命周期：`dir_has_products()` 就是 5.3 规则 3 那条判定的实现。
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Optional, Tuple

from . import chunksdb, config

VECTOR_KEYS = ("embedding", "embeddings", "vector", "vectors")  # 元数据里出现这些键＝违反 5.3 规则 1


class MetaFormatError(ValueError):
    """试图把向量数组写进元数据。"""


def _assert_no_vectors(row: Dict[str, Any]) -> None:
    for k in row:
        if k in VECTOR_KEYS:
            raise MetaFormatError("元数据不得内嵌向量数组，收到字段 {0!r}（AGENTS.md 5.3 规则 1）".format(k))
        v = row[k]
        if isinstance(v, list) and len(v) > 8 and all(isinstance(x, (int, float)) for x in v[:8]):
            raise MetaFormatError("字段 {0!r} 看着像向量数组（长度 {1}），元数据不收（5.3 规则 1）".format(k, len(v)))


def _tmp_of(path: Path) -> Path:
    return path.with_name(path.name + ".tmp")


class JsonlWriter(object):
    """流式写 JSONL：开 `.tmp`、逐行 append、成功才 rename。

    用法：
        w = JsonlWriter(p); w.open()
        for row in rows: w.write(row)
        w.commit()          # 或异常路径上调 w.abort() 把 .tmp 删干净
    """

    def __init__(self, path: Path):
        self.path = Path(path)
        self.tmp = _tmp_of(self.path)
        self.rows = 0
        self.bytes_written = 0      # 累计 utf-8 字节；rename 之后它就是最终文件的长度
        self._fh = None

    def open(self) -> "JsonlWriter":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = self.tmp.open("w", encoding="utf-8", newline="\n")  # utf-8 不带 BOM
        return self

    def write(self, row: Dict[str, Any]) -> None:
        _assert_no_vectors(row)
        if self._fh is None:
            raise RuntimeError("JsonlWriter 未 open")
        data = json.dumps(row, ensure_ascii=False, sort_keys=False) + "\n"
        self._fh.write(data)
        self.bytes_written += len(data.encode("utf-8"))
        self.rows += 1

    def commit_batch(self):
        """与 `JsonlAppender.commit_batch()` 同签名，让 ingest 的主循环不必分叉。

        ⚠ 这里返回的字节数**还不是水位**：数据在 `.tmp` 里，只有 `commit()` 的 rename 才让它
        变成正式文件。所以 `RAG/ingest.py` 在 append=False 模式下**不逐批写进度**，等 rename
        之后一次性写——逐批写会把"还不存在的文件长度"记成提交点，比不记更坏。
        """
        if self._fh is None:
            raise RuntimeError("JsonlWriter 未 open")
        self._fh.flush()
        os.fsync(self._fh.fileno())
        return self.rows, self.bytes_written

    def rows_written(self) -> int:
        return self.rows

    def commit(self) -> int:
        if self._fh is None:
            raise RuntimeError("JsonlWriter 未 open")
        self._fh.flush()
        os.fsync(self._fh.fileno())
        self._fh.close()
        self._fh = None
        os.replace(str(self.tmp), str(self.path))
        invalidate_chunks_cache(self.path)   # 整体覆写后必须让"chunk_id -> 偏移"缓存作废（旧偏移配不上新向量）
        return self.rows

    def rows_written(self) -> int:
        return self.rows

    def abort(self) -> None:
        if self._fh is not None:
            try:
                self._fh.close()
            except Exception:  # noqa: BLE001
                pass
            self._fh = None
        try:
            if self.tmp.exists():
                self.tmp.unlink()
        except OSError:  # noqa: BLE001 - Windows 上句柄可能还没释放，留着 .tmp 也不影响判定
            pass

    def __enter__(self) -> "JsonlWriter":
        return self.open()

    def __exit__(self, exc_type, exc, tb) -> bool:
        if exc_type is None:
            self.commit()
        else:
            self.abort()
        return False


class JsonlAppender(object):
    """**追加式**写 JSONL，用于分段建库（2026-12-01 任务 C-3）。

    为什么不能沿用 `JsonlWriter`：它的原子性是".tmp 写完再 `os.replace`"，前提是一次写完
    整个文件。96 万条分 6 段跑，每段都 rename 一次就等于"用后半段覆写前半段"，前 5 段的行
    会丢。这里改成追加 + 显式 `fsync`，把 5.3 的原子口径换成**两条更弱的保证 + 一个提交点**：

    1. 每批写完 `flush()` + `os.fsync()`，并把累计字节数交给调用方记进进度文件；
       **进度文件才是提交点**（它自己仍走 `.tmp`+`os.replace`，见 `write_json_atomic`）。
    2. 续跑时先 `truncate_to(committed_bytes)`：崩溃/断电留在文件尾的半行或"进度没记上的整批"
       一律切掉，再从水位接着写。于是"重跑同一段"是幂等的，不需要重扫全库。
    3. 顺序刻意是 **数据先落、进度后落**：进度只会落后于数据，不会领先。落后的部分由第 2 条
       的截断吸收。反向（进度领先）会留下截不掉的洞，所以禁止先写进度。

    失败恢复方式（写死在这里，别靠记忆）：任一段中途失败 → **重跑同一段**（同 offset），
    本类截 jsonl、`RAG/ingest.py` 同步截 sqlite（按 seq 水位）并靠 `upsert` 收敛向量侧。
    """

    def __init__(self, path: Path, initial_rows: int = 0, initial_bytes: int = 0):
        self.path = Path(path)
        self.tmp = _tmp_of(self.path)          # 追加模式不产生 .tmp，留着只为与 JsonlWriter 同形
        self.rows = int(initial_rows)          # **累计**行数（含历史段），水位用它
        self.bytes_written = int(initial_bytes)
        self.bytes_before = int(initial_bytes)
        self._fh = None

    def open(self, truncate_to: Optional[int] = None, initial_rows: int = 0) -> "JsonlAppender":
        """`truncate_to`＝提交点字节数（续跑自愈：切掉半行与没记上进度的整批）。"""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if truncate_to is not None:
            self.truncate_to(truncate_to)
        self.rows = int(initial_rows)
        self._fh = self.path.open("ab")         # 二进制追加：换行与编码由 write() 自己控制
        self._fh.seek(0, os.SEEK_END)
        self.bytes_written = self._fh.tell()
        self.bytes_before = self.bytes_written
        return self

    def truncate_to(self, nbytes: int) -> int:
        """切到"上一个提交点"的字节数；返回实际切掉的字节。"""
        if not self.path.exists():
            return 0
        size = self.path.stat().st_size
        if size <= int(nbytes):
            return 0                            # 文件比水位短：不猜、不补，交给调用方报 issue
        with self.path.open("r+b") as fh:
            fh.truncate(int(nbytes))
            fh.flush()
            os.fsync(fh.fileno())
        return size - int(nbytes)

    def write(self, row: Dict[str, Any]) -> int:
        _assert_no_vectors(row)
        if self._fh is None:
            raise RuntimeError("JsonlAppender 未 open")
        data = (json.dumps(row, ensure_ascii=False, sort_keys=False) + "\n").encode("utf-8")
        self._fh.write(data)
        self.rows += 1
        self.bytes_written += len(data)
        return len(data)

    def commit_batch(self) -> Tuple[int, int]:
        """把本批字节推下去并 fsync，返回 (rows, bytes)＝可记进进度文件的水位。"""
        if self._fh is None:
            raise RuntimeError("JsonlAppender 未 open")
        self._fh.flush()
        os.fsync(self._fh.fileno())
        return self.rows, self.bytes_written

    def close(self) -> int:
        if self._fh is not None:
            try:
                self._fh.flush()
                os.fsync(self._fh.fileno())
            finally:
                self._fh.close()
                self._fh = None
        invalidate_chunks_cache(self.path)
        return self.rows

    # 与 JsonlWriter 同形，让 RAG/ingest.py 能用同一套 commit/abort 收尾：
    # 追加模式没有".tmp 再 rename"可言（数据已经原地落盘），commit 的含义就是"fsync 并交出行数"，
    # abort 的含义是"停手，已 fsync 的部分留在文件里，由进度水位决定要不要截掉"。
    def commit(self) -> int:
        return self.close()

    def abort(self) -> int:
        return self.close()

    def rows_written(self) -> int:
        return self.rows

    def __enter__(self) -> "JsonlAppender":
        return self.open()

    def __exit__(self, exc_type, exc, tb) -> bool:
        self.close()
        return False


def invalidate_chunks_cache(path: Optional[Path] = None) -> None:
    """让查询期缓存作废：ingest 覆写/追加元数据后必须调，否则新向量会配旧偏移。

    `chunks.jsonl` 的整表缓存与 `chunks.sqlite3` 的只读连接都要清——后者虽然按
    `(size, mtime_ns)` 自愈，但一次运行里文件被截断过就立刻重开更稳妥。
    """
    if path is None:
        _CHUNKS_CACHE.clear()
    else:
        _CHUNKS_CACHE.pop(str(Path(path)), None)
    chunksdb.invalidate()


def write_json_atomic(path: Path, obj: Dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = _tmp_of(path)
    with tmp.open("w", encoding="utf-8", newline="\n") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(str(tmp), str(path))


def read_json(path: Path) -> Optional[Dict[str, Any]]:
    path = Path(path)
    if not path.exists():
        return None
    try:
        with path.open("r", encoding="utf-8") as fh:
            return json.load(fh)
    except (ValueError, OSError):
        return None


def count_lines(path: Path) -> int:
    path = Path(path)
    if not path.exists():
        return 0
    n = 0
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                n += 1
    return n


# ── 供 health() 用的轻量判定（**不得触发 chromadb 导入**，只做文件系统扫描）──────────

def _visible_entries(d: Path) -> List[str]:
    if not d.exists():
        return []
    out = []  # type: List[str]
    for p in d.iterdir():
        if p.name.startswith("."):
            continue
        if p.is_file() and p.name.upper() == "NOTE.TXT":
            continue
        if p.name.endswith(".tmp"):
            continue  # 半截产物不算产物
        out.append(p.name)
    return out


def dir_has_products(d: Path) -> bool:
    """目录里是否有"真产物"：文件或子目录都算（Chroma 的 collection 是 UUID 子目录）。"""
    return bool(_visible_entries(Path(d)))


def index_ready(meta_dir: Optional[Path] = None, index_dir: Optional[Path] = None) -> bool:
    """AGENTS.md 5.3 对齐规则 3：index 与 meta **要么都空、要么都有 build.json**，半套＝未构建。"""
    meta_dir = Path(meta_dir or config.META_DIR)
    index_dir = Path(index_dir or config.INDEX_DIR)
    if not dir_has_products(index_dir):
        return False
    return (meta_dir / "build.json").exists()


def build_info(meta_dir: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    return read_json(Path(meta_dir or config.META_DIR) / "build.json")


def meta_status(meta_dir: Optional[Path] = None) -> Dict[str, Any]:
    meta_dir = Path(meta_dir or config.META_DIR)
    db = chunksdb.stats(meta_dir)
    return {
        "has_build": (meta_dir / config.BUILD_JSON_NAME).exists(),
        "documents_lines": count_lines(meta_dir / config.DOCS_JSONL_NAME),
        "chunks_lines": count_lines(meta_dir / config.CHUNKS_JSONL_NAME),
        "chunks_sqlite_rows": db["rows"],
        "chunks_sqlite_ready": db["ready"],
    }


# ── 检索期回查（**只读**）：chunks.jsonl → chunk_id -> 行，供 search() 取字偏移 ──────

_CHUNKS_CACHE = {}  # type: Dict[str, Dict[str, Any]]


def chunk_records(path: Optional[Path] = None, refresh: bool = False) -> Dict[str, Dict[str, Any]]:
    """`data/meta/chunks.jsonl` 读成 `chunk_id -> 行`（5.3 规则 2 的连接键就在这）。

    缓存键带 (size, mtime_ns)：`ingest()` 整体覆写该文件后 mtime 变化 → 自动失效，
    不会拿旧偏移配新向量。实测 10,000 行 ≈ 2 MB、首读 ~35 ms，之后查表 O(1)。
    坏行（json 解析失败）不炸检索，但会计进 `chunk_records_status()["bad_lines"]`，
    由 `retrieval.search()` 如实写进 issues——静默跳过等于把元数据损坏藏起来。
    """
    p = Path(path or config.META_DIR / "chunks.jsonl")
    key = str(p)
    try:
        st = p.stat()
        stamp = (st.st_size, st.st_mtime_ns)
    except OSError:
        _CHUNKS_CACHE[key] = {"stamp": None, "rows": {}, "bad_lines": 0, "missing": True}
        return {}
    cached = _CHUNKS_CACHE.get(key)
    if cached and cached.get("stamp") == stamp and not refresh:
        return cached["rows"]
    rows = {}  # type: Dict[str, Dict[str, Any]]
    bad = 0
    with p.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                bad += 1
                continue
            cid = row.get("chunk_id")
            if cid:
                rows[cid] = row
            else:
                bad += 1
    _CHUNKS_CACHE[key] = {"stamp": stamp, "rows": rows, "bad_lines": bad, "missing": False}
    return rows


def chunk_records_status(path: Optional[Path] = None) -> Dict[str, Any]:
    """回查表的可诊断快照（给 issues 与评测脚本用，不触发重复读盘）。"""
    p = Path(path or config.META_DIR / "chunks.jsonl")
    c = _CHUNKS_CACHE.get(str(p))
    if c is None:
        return {"path": p.as_posix(), "loaded": False, "rows": 0, "bad_lines": 0, "missing": not p.exists()}
    return {"path": p.as_posix(), "loaded": True, "rows": len(c["rows"]),
            "bad_lines": c["bad_lines"], "missing": c["missing"]}


_VERSION_LINE = re.compile(r"^version:\s*['\"]?([0-9][0-9A-Za-z.\-]*)['\"]?\s*$")


def contract_version(root: Optional[Path] = None) -> str:
    """从 OpenAPI/openapi.yaml 读 info.version（只读不写；真源是契约，RAG 不持有版本号）。

    读不到就退回 config.CONTRACT_VERSION_FALLBACK，并在调用方的 issues 里如实说明。
    """
    root = Path(root or config.ROOT)
    f = root / "OpenAPI" / "openapi.yaml"
    if f.exists():
        try:
            inside_info = False
            for line in f.read_text(encoding="utf-8").splitlines():
                if line.startswith("info:"):
                    inside_info = True
                    continue
                if inside_info:
                    if line and not line.startswith(" "):
                        break
                    m = _VERSION_LINE.match(line.strip())
                    if m:
                        return m.group(1)
        except OSError:
            pass
    return config.CONTRACT_VERSION_FALLBACK
