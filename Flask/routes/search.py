"""检索类路由：把 `RAG.api.search()` 接上 HTTP 层。

契约: POST /api/search（见 OpenAPI/openapi.yaml，v0.3.0）。
本文件只做**参数校验 + 异常→状态码映射**（AGENTS.md 第 2 节）：向量化、查库、回查字偏移、
`ok` 的含义一律在区域 C。B 层不判断命中好坏、不改写字段、不包装响应体。

状态码由**异常**决定，绝不由 `ok` 决定——`search()` 的 docstring 专门警告过它的 `ok` 口径与
`health()` / `ingest()` 各不相同：`ok=false` 表示"跑通了但根本没法检索"（collection 不存在 /
索引未构建），那是业务事实而不是 HTTP 失败，照样 200。
"""
from __future__ import annotations

import json
from typing import Any, Dict, Optional, Tuple

from flask import Blueprint, current_app, jsonify, request

# 区域 B 只允许从 RAG.api 取物（AGENTS.md 第 2 节），包名必须大写
from Flask.config import API_PREFIX
from RAG import api as rag_api
from RAG.api import RagNotImplemented

bp = Blueprint("search", __name__, url_prefix=API_PREFIX)

# 契约声明的入参就这四个，多出来的一律拒绝：静默忽略一个拼错的 top_k
# 会让客户端以为自己的 k 生效了。
ALLOWED_FIELDS = ("query", "k", "collection", "dedup")


def _error(code: str, message: str, detail: Optional[Dict[str, Any]] = None,
           status: int = 400) -> Tuple[Dict[str, Any], int]:
    """统一走契约的 Error schema（{code, message, detail}），不裸抛 HTML 错误页。"""
    return {"code": code, "message": message, "detail": detail or {}}, status


def _is_embedding_error(exc: BaseException) -> bool:
    """结构性识别 `RAG.embedding.EmbeddingError`，不 import 它。

    为什么不用 `except EmbeddingError`：那个类住在 `RAG/embedding.py`，而 AGENTS.md 第 2 节
    禁止区域 B 引用 `RAG` 的任何非 `api` 子模块——`rag_api.embedding.EmbeddingError` 这种
    "顺着门面摸内部模块"同样算绕边界（C 改名即断）。所以按"类名 + 所属包"匹配整条 MRO。
    干净的做法是让区域 C 把 EmbeddingError 从 `RAG/api.py` 再导出一份，属跨区改动，已上抛。
    """
    for cls in type(exc).__mro__:
        if cls.__name__ == "EmbeddingError" and str(cls.__module__).startswith("RAG."):
            return True
    return False


def _parse_body() -> Tuple[Optional[Dict[str, Any]], Optional[Tuple[Dict[str, Any], int]]]:
    """手工 json.loads（与 Flask/routes/index.py 同路子）：`request.get_json()` 分不开
    "空体＝缺省"与"坏 JSON＝400"，而 query 虽是本接口唯一必填项，仍要走"缺体→400 missing_query"
    而不是 Werkzeug 的 415/400。
    """
    raw = request.get_data(as_text=True) or ""
    if not raw.strip():
        return {}, None
    try:
        data = json.loads(raw)
    except ValueError as exc:
        return None, _error("invalid_json", "请求体不是合法 JSON", {"reason": str(exc)})
    if not isinstance(data, dict):
        return None, _error("invalid_payload", "请求体必须是 JSON 对象",
                           {"received": type(data).__name__})
    unknown = sorted(k for k in data if k not in ALLOWED_FIELDS)
    if unknown:
        return None, _error("unknown_field", "不支持的字段: {0}".format(",".join(unknown)),
                            {"unknown": unknown, "allowed": list(ALLOWED_FIELDS)})
    return data, None


def _query(data: Dict[str, Any]) -> Tuple[Optional[str], Optional[Tuple[Dict[str, Any], int]]]:
    value = data.get("query")
    if value is None:
        # 缺省与显式 null 同口径：query 是唯一必填项
        return None, _error("missing_query", "query 必填且必须是字符串",
                            {"field": "query", "allowed": list(ALLOWED_FIELDS)})
    if not isinstance(value, str):
        return None, _error("invalid_field_type", "query 必须是字符串",
                            {"field": "query", "received": type(value).__name__})
    # 空串/纯空白**不在这里判**：C 抛 ValueError，由下面的映射转 400，报错文案用 C 的原文。
    return value, None


def _positive_int(data: Dict[str, Any], field: str) -> Tuple[Optional[int], Optional[Tuple[Dict[str, Any], int]]]:
    value = data.get(field)
    if value is None:
        return None, None
    # bool 是 int 的子类，显式挡掉，别让 true 变成 1
    if isinstance(value, bool) or not isinstance(value, int):
        return None, _error("invalid_field_type", "{0} 必须是正整数或 null".format(field),
                            {"field": field, "received": type(value).__name__})
    if value <= 0:
        # 下限属契约声明的取值域（schema: minimum 1），B 层判它不算复制 C 的策略；
        # **上限** SEARCH_MAX_K 住在 RAG/config.py，B 层绝不重复实现——复制一份必然漂移，
        # 超上限交给 C 抛 ValueError → 400 invalid_query。
        return None, _error("invalid_field_value", "{0} 必须大于 0".format(field),
                            {"field": field, "received": value})
    return value, None


def _dedup(data: Dict[str, Any]) -> Tuple[Optional[bool], Optional[Tuple[Dict[str, Any], int]]]:
    value = data.get("dedup")
    if value is None:
        return None, None  # 缺省＝用 C 的默认值（config.SEARCH_DEDUP_DEFAULT＝False）
    if not isinstance(value, bool):
        # "yes"/1 这种字符串或整数不当布尔收：静默 truthy 会让客户端以为去重开了
        return None, _error("invalid_field_type", "dedup 必须是布尔值",
                            {"field": "dedup", "received": type(value).__name__})
    return value, None


def _collection(data: Dict[str, Any]) -> Tuple[Optional[str], Optional[Tuple[Dict[str, Any], int]]]:
    value = data.get("collection")
    if value is None:
        return None, None
    if not isinstance(value, str):
        return None, _error("invalid_field_type", "collection 必须是字符串",
                            {"field": "collection", "received": type(value).__name__})
    if not value.strip():
        return None, _error("invalid_field_value", "collection 不能是空字符串",
                            {"field": "collection", "received": value})
    # 只判空，不 strip、不改写：目标 collection 名不能由 B 层悄悄改变
    return value, None


@bp.route("/search", methods=["POST"])
def search():
    """契约: POST /api/search —— 直调 `RAG.api.search()`，响应体即其真实返回（平铺、不包 data 层）。

    实测（2026-12-01，本服务第 2～4 次调用）warm total ≈114～117 ms（embed ≈110 ms + 查库 ≈2.2 ms），
    进程首调 2.20 s（chromadb 懒加载 + chunks.jsonl 首读 ≈29 ms + bge-m3 冷加载），
    故客户端超时建议 ≥15 s。B 层不加超时、不做缓存、不裁剪 results——那些都属 C 或前端。
    """
    data, bad = _parse_body()
    if bad is not None:
        return jsonify(bad[0]), bad[1]
    assert data is not None

    query, bad = _query(data)
    if bad is not None:
        return jsonify(bad[0]), bad[1]

    k, bad = _positive_int(data, "k")
    if bad is not None:
        return jsonify(bad[0]), bad[1]

    dedup, bad = _dedup(data)
    if bad is not None:
        return jsonify(bad[0]), bad[1]

    collection, bad = _collection(data)
    if bad is not None:
        return jsonify(bad[0]), bad[1]

    try:
        # **缺省字段一律不传**（而不是传 None）：`search(dedup=None)` 虽然行为上等价于 False
        # （RAG/retrieval.py 用 `bool(dedup)` 且 if 判 falsy），但那是把"B 层的空值表示"耦合进
        # C 的空值处理。少传参数＝让 C 的默认值（config.SEARCH_K_DEFAULT / COLLECTION /
        # SEARCH_DEDUP_DEFAULT）自己生效，才是"不传就用默认值"的字面实现。
        optional = {}
        if k is not None:
            optional["k"] = k
        if collection is not None:
            optional["collection"] = collection
        if dedup is not None:
            optional["dedup"] = dedup
        result = rag_api.search(query, **optional)
    except RagNotImplemented as exc:
        # search 已是真实现，正常到不了；分支保留，与 routes/index.py 同构
        return jsonify({"code": "rag_not_implemented", "message": str(exc), "detail": {}}), 501
    except (TypeError, ValueError) as exc:
        # ⚠ 本行假设"检索路径上的 TypeError/ValueError 都来自入参"。目前成立：
        # RAG/retrieval.py 的入参守卫就是这两个类型。但 RAG/documents.py:CorpusError 与
        # RAG/metadata.py:MetaFormatError 同为 **ValueError 子类**，将来若被带进检索路径，
        # 这一分支会把服务端故障说成客户端错误——那时必须改成先精确识别这两个类再落 400。
        # message 用 C 的原文，B 层不重写、不翻译（C 的文案已经具体到"k=9999 超过上限 100"）。
        return jsonify({"code": "invalid_query", "message": str(exc),
                        "detail": {"exc_type": type(exc).__name__}}), 400
    except RuntimeError as exc:
        if _is_embedding_error(exc):
            # 推理运行时不可用（Ollama 不可达 / 批量向量化重试用尽）＝暂时不能服务，
            # 不是客户端的错。混进 400 会让前端以为查询写错了。
            return jsonify({"code": "embedding_unavailable",
                            "message": "查询向量不可用：{0}".format(type(exc).__name__),
                            "detail": {"exc_type": type(exc).__name__, "exc_message": str(exc)}}), 503
        # 其他 RuntimeError（如 chroma 内部错误）不冒充"模型不可用"，落 500
        current_app.logger.exception("search failed")
        return jsonify({"code": "rag_error", "message": "检索失败：{0}".format(type(exc).__name__),
                        "detail": {"exc_type": type(exc).__name__, "exc_message": str(exc)}}), 500
    except Exception as exc:  # noqa: BLE001
        # traceback 只进服务端日志，不回客户端（与 routes/index.py 同口径）
        current_app.logger.exception("search failed")
        return jsonify({"code": "rag_error", "message": "检索失败：{0}".format(type(exc).__name__),
                        "detail": {"exc_type": type(exc).__name__, "exc_message": str(exc)}}), 500

    # 平铺透传：distance 可为负（实测 -9.5e-07）、score=1.0-distance、text 原文照存——
    # B 层一律不加工：不加 `>=0` 判断、不舍入、不截断、不把 \uXXXX 改成裸中文（ensure_ascii 保持 Flask 默认）。
    return jsonify(result)
