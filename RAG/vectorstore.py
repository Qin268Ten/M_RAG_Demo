"""Chroma 向量库封装（区域 C 内部模块）。

⚠ **本文件禁止在模块顶层 `import chromadb`**——实测冷启动 5.2 s，而 `Flask/` 只 import
`RAG.api`，顶层导入会让 Flask 启动与 `/api/health` 白挨这 5 秒（AGENTS.md 5.1 / 第 9 节）。
所以 chromadb 只出现在函数体里，首次真正要用时才加载、并按目录缓存 client。

约定：collection 距离函数一律 `cosine`（bge-m3 向量归一化后点积即余弦）；向量由
`RAG/embedding.py` 显式算好后传 `embeddings=`，**不给 collection 挂 embedding_function**。

⚠ **建库参数的两个实测陷阱（chromadb 1.5.9，2026-12-01；写错不报错，只会让指标全部失效）**：

1. `configuration={"hnsw": {...}}` 里的 hnsw 字典是**整体覆盖**，没写的字段回落默认值——
   所以 `configuration={"hnsw": {"ef_search": 400}}`（不写 space）会把空间**静默改成 l2**，
   实测距离从 cosine 的 `[0.0, 1.0]` 变成 l2 的 `[0.0, 5.0]`；此时 `score = 1.0 - distance`
   和"cosine 距离可为负"这两个前提全错，检索照样返回一堆看着合理的数。
   要用 `configuration` 就**必须把 space 与 ef_search 写进同一个字典**。
2. 键名不是 `search_ef`：`configuration={"hnsw": {"search_ef": 400}}` 直接
   `InvalidArgumentError: unknown field search_ef, expected one of space, ef_construction, ef_search…`。
   只有 legacy `metadata={"hnsw:search_ef": …}` 里的前缀写法才叫 `search_ef`。

本模块走 legacy metadata 这条路（`COLLECTION_METADATA`）：实测它与
`configuration={"hnsw": {"ef_search": 400, "space": "cosine"}}` 落到 `schema_str` 的结果一致
（space=cosine、ef_search=400），但不用每次改动都重述 space，也就踩不到陷阱 1。
注意 `configuration` 的优先级**压过** metadata，两者混着写（`configuration` 只给 ef_search +
`metadata` 给 space）兑不回来，实测仍是 l2。
"""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from . import config

# path(str) -> chromadb client。同进程复用，避免每次重建 collection 都重开一遍 sqlite。
_CLIENTS = {}  # type: Dict[str, Any]
# C-8：`count()` 的进程内 TTL 缓存，{collection 名: (条数, time.monotonic())}。
# 存在理由见 `count()` 文档串（96 万集合上热路径实测 ≈353 ms/次、轮中偶发 8.9 s）。
_COUNT_CACHE = {}  # type: Dict[str, Any]

# 建 collection 用的 legacy metadata（键名带 `hnsw:` 前缀才生效）。
# ef_search 是 2026-12-01 任务 b 加的：默认 100 会让 HNSW 漏掉真最近邻（压低每档 ≈2.6pp），
# 且它是建库期参数、不是查询期旋钮 → 只能重建。space 必须与它同批写清楚，见模块 docstring。
COLLECTION_METADATA = {
    "hnsw:space": config.HNSW_SPACE,
    "hnsw:search_ef": int(config.HNSW_EF_SEARCH),
}


def chroma_version() -> str:
    """读已装版本号用 importlib.metadata（毫秒级），不要为了取版本去 import chromadb（5.2 s）。"""
    try:
        from importlib import metadata as imeta
        return imeta.version("chromadb")
    except Exception:  # noqa: BLE001 - 查不到就退回 unknown，不该让自检变红
        return "unknown"


def client(index_dir: Optional[Path] = None):
    """懒加载 PersistentClient（首次调用才会付那 5.2 秒）。"""
    path = Path(index_dir or config.INDEX_DIR)
    key = str(path)
    if key not in _CLIENTS:
        import chromadb  # ← 刻意放在函数内
        path.mkdir(parents=True, exist_ok=True)
        try:
            from chromadb.config import Settings
            _CLIENTS[key] = chromadb.PersistentClient(
                path=key, settings=Settings(anonymized_telemetry=False))
        except Exception:  # noqa: BLE001 - 不同大版本 Settings 位置/参数可能不同，退回落默认参数
            _CLIENTS[key] = chromadb.PersistentClient(path=key)
    return _CLIENTS[key]


def list_collections(index_dir: Optional[Path] = None) -> List[str]:
    c = client(index_dir)
    try:
        items = c.list_collections()
    except Exception:  # noqa: BLE001
        return []
    out = []  # type: List[str]
    for it in items:
        out.append(getattr(it, "name", None) or str(it))
    return sorted(out)


def _exists(c, name: str) -> bool:
    try:
        c.get_collection(name)
        return True
    except Exception:  # noqa: BLE001 - 不存在时 chroma 抛的是它的自定义异常，种类跨版本不稳，一律按"没有"处理
        return False


def open_collection(name: Optional[str] = None, recreate: bool = True,
                    index_dir: Optional[Path] = None) -> Dict[str, Any]:
    """拿到（或建好）cosine collection。

    `recreate=True`＝**先删后建**：同名 collection 整份丢掉的再建。理由见回报——一句话是
    upsert 会让上一次构建残留的 chunk 活下来，导致 `count()` 大于本次 n_chunks、
    元数据与索引对不上（5.3 的三条对齐规则就不成立了）。
    ⚠ 先删后建也是 **ef_search 唯一能生效的路径**：对已存在的 collection 再传 metadata，
    chroma 不会把新参数写进已有的 `schema_str`。
    返回 {"collection": obj, "dropped": bool, "name": str}。
    """
    name = name or config.COLLECTION
    c = client(index_dir)
    dropped = False
    if recreate and _exists(c, name):
        c.delete_collection(name)
        dropped = True
    col = c.get_or_create_collection(name, metadata=dict(COLLECTION_METADATA))
    return {"collection": col, "dropped": dropped, "name": name}


def hnsw_schema(name: Optional[str] = None,
                index_dir: Optional[Path] = None) -> Dict[str, Any]:
    """**只读**回查 collection 真正落盘的 hnsw 参数——重建后的验收闸门就靠它。

    为什么不用 `client().get_collection()`：实测 chromadb 1.5.9 一开 PersistentClient 就往
    `chroma.sqlite3` 的 `acquire_write` 插行（≈1 行/进程），"检查参数"这件事本身会改动
    索引目录。这里用 `mode=ro` 的 sqlite 连接，只读不写、也不触发 5.2 s 的 chromadb 导入。
    返回 {"found", "space", "ef_search", "dimension", "error"}；读不到一律如实标出来，
    不猜默认值。
    """
    name = name or config.COLLECTION
    db = Path(index_dir or config.INDEX_DIR) / "chroma.sqlite3"
    out = {"found": False, "space": None, "ef_search": None, "dimension": None,
           "db": str(db).replace("\\", "/"), "error": None}  # type: Dict[str, Any]
    if not db.exists():
        out["error"] = "chroma.sqlite3 不存在"
        return out
    try:
        con = sqlite3.connect("file:{0}?mode=ro".format(str(db).replace("\\", "/")), uri=True)
        try:
            row = con.execute(
                "select dimension, schema_str from collections where name=?", (name,)).fetchone()
        finally:
            con.close()
    except sqlite3.Error as exc:  # noqa: BLE001 - 诊断函数不能把异常抛给调用方
        out["error"] = "{0}: {1}".format(type(exc).__name__, exc)
        return out
    if not row:
        out["error"] = "collections 表里没有 {0!r}".format(name)
        return out
    out["found"] = True
    out["dimension"] = row[0]
    try:
        schema = json.loads(row[1] or "{}")
        cfg = schema.get("defaults", {}).get("float_list", {}).get("vector_index", {}).get("config", {})
        out["space"] = cfg.get("space")
        out["ef_search"] = (cfg.get("hnsw") or {}).get("ef_search")
    except ValueError as exc:
        out["error"] = "schema_str 解析失败: {0}".format(exc)
    return out


def add(col, ids: Sequence[str], embeddings: Sequence[Sequence[float]],
        metadatas: Sequence[Dict[str, Any]], documents: Sequence[str]) -> None:
    """显式传向量写入；ids 必须逐字等于元数据里的 chunk_id（5.3 对齐规则 2）。"""
    col.add(ids=list(ids), embeddings=[list(v) for v in embeddings],
            metadatas=list(metadatas), documents=list(documents))


def upsert(col, ids: Sequence[str], embeddings: Sequence[Sequence[float]],
           metadatas: Sequence[Dict[str, Any]], documents: Sequence[str]) -> int:
    """同 `add()`，但**同 id 覆盖而不是撞车**——分段续跑的幂等就靠它（2026-12-01 C-3）。

    为什么不用 `add()`：`append=True` 时同一段重跑（崩在中途再手动跑一次）会拿同一批
    `chunk_id` 再写一遍。`col.add()` 对已存在 id 的行为跨版本不稳（有的报 duplicates、
    有的静默追加），一旦静默追加，`count()` 就虚高、5.3 的三条对齐规则全废。
    `upsert()` 语义明确＝"有则替换、无则插入"，所以重跑一段的净效果与该段只跑一次相同。
    ⚠ 代价照实说：替换在 HNSW 里是"删旧点 + 插新点"，图会留下墓碑节点，反复重跑同一段
    会让图体积涨（`count()` 不受影响）。所以重跑是**恢复手段**，不是常规操作。
    返回本次提交条数（＝len(ids)，原样回报给调用方写进 ingest 返回体的 counts）。
    """
    n = len(list(ids))
    col.upsert(ids=list(ids), embeddings=[list(v) for v in embeddings],
               metadatas=list(metadatas), documents=list(documents))
    return n


def count(col, use_cache: Optional[bool] = None) -> int:
    """集合条数。**C-8 起带进程内 TTL 缓存**（默认开，`config.SEARCH_COUNT_TTL_S`）。

    为什么改：`retrieval.search()` 每次都调它（填 `counts.collection_count` ＋ k>n 截断判断），
    而 96 万集合上 `col.count()` 的实测**根本不是 12-01 那句 ≈0.8 ms（那是 1 万集合的旧尺，作废）**：
    `c6_accept/c8_search_instrument_r1.json`（同一进程 24 题，逐次计时）＝稳态中位 **≈353 ms**、
    轮中偶发 **8,867.9 ms**、进程首调 **52,193 ms**。⇒ 查询期 `search_ms` 的长尾主要落在这里，
    不在"取 100 条正文"（那半段实测只有 ≈45 ms）。

    口径与边界：
    * 缓存键＝collection 名（一个进程一个库，换库/切目录由 `client()` 那边同批处理）；
    * **TTL 而不是永久缓存**：跨进程重建（另开一个 python 跑 ingest）最坏 5 分钟内读到旧条数，
      只影响 `collection_count` 显示与"k>n 截断"提示，不影响命中集合本身；
    * 本进程内 ingest 完成时会显式失效（`clear_count_cache()` 由 `RAG/ingest.py` 调），不等 TTL。
    """
    name = getattr(col, "name", "") or "?"
    ttl = config.SEARCH_COUNT_TTL_S if use_cache is None else (
        config.SEARCH_COUNT_TTL_S if use_cache else 0)
    if ttl > 0:
        hit = _COUNT_CACHE.get(name)
        if hit and (time.monotonic() - hit[1]) < ttl:
            return hit[0]
    n = int(col.count())
    _COUNT_CACHE[name] = (n, time.monotonic())
    return n


def clear_count_cache(name: Optional[str] = None) -> None:
    """入库/重建后显式失效条数缓存（`name=None`＝全清）。属 C-8 新增，不改对外行为。"""
    if name is None:
        _COUNT_CACHE.clear()
    else:
        _COUNT_CACHE.pop(name, None)


def get_collection(name: Optional[str] = None, index_dir: Optional[Path] = None):
    """**只读**取已存在的 collection；不存在返回 None，绝不顺手创建。

    为什么要单独一个函数：`get_or_create_collection` 会让"查一个不存在的库"在
    `data/index/` 里凭空建出一个空 collection（＝本轮明令禁止的新写入）。
    实测 chromadb 1.5.9 对缺失集合抛 `NotFoundError`，这里统一收敛成 None。
    """
    c = client(index_dir)
    try:
        return c.get_collection(name or config.COLLECTION)
    except Exception:  # noqa: BLE001 - NotFoundError 类名跨版本不稳，一律按"没有"处理
        return None


def top_hits(col, vector: Sequence[float], n_results: int = 10,
             where: Optional[Dict[str, Any]] = None,
             with_documents: bool = True) -> List[Dict[str, Any]]:
    """一次查询 → 按 distance **升序**的命中列表，**不调 count()**。

    实测 `col.count()` ≈0.8 ms、`col.query(n_results=20)` ≈1.4 ms（2026-12-01），
    count 虽不贵，但检索热路径里调用次数＝请求次数，能省就省；需要条数由调用方自取。
    """
    include = ["metadatas", "distances"]
    if with_documents:
        include.append("documents")
    kwargs = {"query_embeddings": [list(vector)], "n_results": max(1, int(n_results)),
              "include": include}  # type: Dict[str, Any]
    if where:
        kwargs["where"] = where
    res = col.query(**kwargs)
    ids = (res.get("ids") or [[]])[0]
    dists = (res.get("distances") or [[]])[0]
    metas = (res.get("metadatas") or [[]])[0]
    docs = (res.get("documents") or [[]])[0] if with_documents else []
    hits = []  # type: List[Dict[str, Any]]
    for i, cid in enumerate(ids):
        hits.append({
            "chunk_id": cid,
            "distance": dists[i] if i < len(dists) else None,
            "metadata": metas[i] if i < len(metas) else {},
            "text": docs[i] if i < len(docs) else None,
        })
    hits.sort(key=lambda h: float("inf") if h["distance"] is None else h["distance"])
    return hits


def query(col, vector: Sequence[float], n_results: int = 1,
          where: Optional[Dict[str, Any]] = None,
          with_documents: bool = True) -> Dict[str, Any]:
    """按现算向量检索，返回拍平后的第一条到第 n 条，方便直接断言 top-1（含 count，自检/验证用）。"""
    hits = top_hits(col, vector, n_results=n_results, where=where, with_documents=with_documents)
    return {"name": getattr(col, "name", ""), "count": count(col), "hits": hits}



def get_by_id(col, chunk_id: str, with_documents: bool = True) -> Optional[Dict[str, Any]]:
    """按 chunk_id 回查（重启可恢复验证与将来 search() 都要靠它）。"""
    kwargs = {"ids": [chunk_id]}  # type: Dict[str, Any]
    include = ["metadatas"]
    if with_documents:
        include.append("documents")
    kwargs["include"] = include
    res = col.get(**kwargs)
    ids = res.get("ids") or []
    if not ids:
        return None
    metas = (res.get("metadatas") or [{}])
    docs = (res.get("documents") or [None])
    return {"chunk_id": ids[0],
            "metadata": metas[0] if metas else {},
            "text": docs[0] if docs else None}


def where_pid(col, pid: str, limit: int = 5) -> List[str]:
    """验证 `where={"pid": ...}` 过滤可用（chroma 的元数据等值过滤）。"""
    res = col.get(where={"pid": str(pid)}, limit=int(limit), include=["metadatas"])
    return list(res.get("ids") or [])
