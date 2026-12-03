"""问答类路由：把 `RAG.api.answer()` 接上 HTTP 层。

契约: POST /api/ask（见 OpenAPI/openapi.yaml，v0.6.0）。
本文件只做**参数校验 + 异常→状态码映射**（AGENTS.md 第 2 节），口径逐条对齐 `Flask/routes/search.py`：
检索、重排、四层拒答、第二发支撑校验、急症判定一律在区域 C。B 层不判断命中好坏、不改写字段、
不包装响应体、**不做流式**（`answer()` 没有 stream 形参，凭空声明只会承诺做不到的能力）。

三条最容易踩的口径，写在这里而不是藏在注释里：

1. **拒答走 200**。`ok=True 且 refused=True` 是正常业务状态——「语料中未找到相关内容」不是 HTTP
   失败；`ok=False`（索引未构建／集合缺失）同样走 200，与 `/api/search` 一致。状态码只由**异常**决定。
2. **急症信息不能随异常丢掉**。C 在抛异常前已算出急症并把三个属性挂在异常对象上
   （`RAG/answer.py:_attach`），所以 503/500 的 `detail` 也带回
   `emergency / emergency_terms / emergency_advice`：Ollama 挂了的时候，用户页至少还能显示
   「请立即就医」。用 `getattr(exc, "emergency", False)` 取，取不到也不报错。
3. **`question` 不是 `query`**。`RAG.api.answer()` 的形参就叫 question，沿用 search 的字段名会让
   同一个概念在两个接口里换名字——契约里则是两个不同字段，客户端必须各写各的。
"""
from __future__ import annotations

import json
from typing import Any, Dict, Optional, Tuple

from flask import Blueprint, current_app, jsonify, request

# 区域 B 只允许从 RAG.api 取物（AGENTS.md 第 2 节），包名必须大写
from Flask.config import API_PREFIX
from RAG import api as rag_api
from RAG.api import GenerationError, RagNotImplemented

bp = Blueprint("qa", __name__, url_prefix=API_PREFIX)

# 契约声明的入参就这四个，多出来的一律拒绝：静默忽略一个拼错的 top_k
# 会让客户端以为自己的注入段数生效了。
ALLOWED_FIELDS = ("question", "k", "collection", "dedup")


def _error(code: str, message: str, detail: Optional[Dict[str, Any]] = None,
           status: int = 400) -> Tuple[Dict[str, Any], int]:
    """统一走契约的 Error schema（{code, message, detail}），不裸抛 HTML 错误页。"""
    return {"code": code, "message": message, "detail": detail or {}}, status


def _is_embedding_error(exc: BaseException) -> bool:
    """结构性识别 `RAG.embedding.EmbeddingError`，不 import 它（与 routes/search.py 同路子）。

    为什么 `GenerationError` 能直接 import 而这个不行：区域 C 已在 `RAG/api.py:49` 把
    `GenerationError` 再导出一份并写进 `__all__`，那是 `api` 的公开面；`EmbeddingError` 的同类
    再导出仍属跨区待办（C-6 任务书明写"本轮未顺手改"）。AGENTS.md 第 2 节禁止 B 引用 `RAG` 的
    非 `api` 子模块，`rag_api.embedding.EmbeddingError` 这种"顺着门面摸内部模块"同样算绕边界，
    所以只能按"类名 + 所属包"匹配整条 MRO。
    """
    for cls in type(exc).__mro__:
        if cls.__name__ == "EmbeddingError" and str(cls.__module__).startswith("RAG."):
            return True
    return False


def _emergency_detail(exc: BaseException, detail: Dict[str, Any]) -> Dict[str, Any]:
    """把异常对象上的急症三属性并入 detail（**只增键，不覆盖已有键**）。

    这三个键恒存在（取不到就是 False/[]/None）：客户端不必写 `"emergency" in detail` 这种防御，
    否则"没有急症"和"B 层忘了带"在报文里就分不开了。
    """
    detail["emergency"] = bool(getattr(exc, "emergency", False))
    detail["emergency_terms"] = list(getattr(exc, "emergency_terms", []) or [])
    detail["emergency_advice"] = getattr(exc, "emergency_advice", None)
    return detail


def _parse_body() -> Tuple[Optional[Dict[str, Any]], Optional[Tuple[Dict[str, Any], int]]]:
    """手工 json.loads（与 routes/search.py 同路子）：`request.get_json()` 分不开"空体＝缺省"
    与"坏 JSON＝400"，而 question 虽是必填项，仍要走"缺体→400 missing_question"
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


def _question(data: Dict[str, Any]) -> Tuple[Optional[str], Optional[Tuple[Dict[str, Any], int]]]:
    value = data.get("question")
    if value is None:
        # 缺省与显式 null 同口径：question 是本接口唯一必填项
        return None, _error("missing_question", "question 必填且必须是字符串",
                            {"field": "question", "allowed": list(ALLOWED_FIELDS)})
    if not isinstance(value, str):
        return None, _error("invalid_field_type", "question 必须是字符串",
                            {"field": "question", "received": type(value).__name__})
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
        # **上限** ANSWER_MAX_K(25) 与 SEARCH_MAX_K 都住在 RAG/config.py，B 层绝不重复实现——
        # 复制一份必然漂移，超上限交给 C 抛 ValueError → 400 invalid_query。
        return None, _error("invalid_field_value", "{0} 必须大于 0".format(field),
                            {"field": field, "received": value})
    return value, None


def _dedup(data: Dict[str, Any]) -> Tuple[Optional[bool], Optional[Tuple[Dict[str, Any], int]]]:
    value = data.get("dedup")
    if value is None:
        return None, None  # 缺省＝用 C 的默认值（与 search() 同一口径，透传给检索层）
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


@bp.route("/ask", methods=["POST"])
def ask():
    """契约: POST /api/ask —— 直调 `RAG.api.answer()`，响应体即其真实返回（平铺、不包 data 层）。

    本接口**同步阻塞、非流式**：一发草稿 + 一发支撑校验（`verification.verdict`）。实测（2026-12-03，
    96 万库、k=15 默认档）作答的 warm 整链 total **9.4～19.1 s/题**——大头是满池重排 7.2～13.0 s，
    检索只占 47.9 ms～1.9 s；被闸拦下时快得多（粗闸 0.39～0.69 s、`p1` 层 2.5～6.9 s）。同进程
    **冷启动首调 48.6 s**（search 31.6 s＝打开 96 万库，RSS 峰值 4.3～5.3 GB），故客户端超时建议 **≥240 s**。
    ⚠ 请求体必须是合法 UTF-8：非法字节会被 Werkzeug 替换成 U+FFFD 并照常 200，`question` 成了乱码，
    于是"检索不到→粗闸拒答"——实测同句 UTF-8 top1 0.8111、GBK 字节 top1 0.5496。B 层不加 charset 守卫
    （属新策略，已上抛）。B 层也不加服务端超时、不做缓存、不裁剪 citations、不把 `refused` 翻译成状态码。
    """
    data, bad = _parse_body()
    if bad is not None:
        return jsonify(bad[0]), bad[1]
    assert data is not None

    question, bad = _question(data)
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
        # **缺省字段一律不传**（而不是传 None）：少传参数＝让 C 的默认值自己生效
        # （config.ANSWER_K_DEFAULT=15 / COLLECTION / 检索层的 dedup 默认），才是"不传就用默认值"
        # 的字面实现，也不会把 B 的空值表示耦合进 C。
        optional = {}
        if k is not None:
            optional["k"] = k
        if collection is not None:
            optional["collection"] = collection
        if dedup is not None:
            optional["dedup"] = dedup
        result = rag_api.answer(question, **optional)
    except RagNotImplemented as exc:
        # answer 自 C-4 起已是真实现，正常到不了；分支保留，与 routes/index.py 同构
        return jsonify({"code": "rag_not_implemented", "message": str(exc), "detail": {}}), 501
    except GenerationError as exc:
        # 推理运行时不可用（Ollama 不可达／草稿或支撑校验两发重试用尽）＝暂时不能服务。
        # ⚠ 绝不能落进下面的 400：那会把"模型挂了"说成"你问得不对"。
        # ⚠ 也绝不能读成"校验通过"——校验没跑成和校验判 UNSUPPORTED 是两件事，前者是 503。
        return jsonify({"code": "generation_unavailable",
                        "message": "答案生成不可用：{0}".format(type(exc).__name__),
                        "detail": _emergency_detail(exc, {
                            "exc_type": type(exc).__name__, "exc_message": str(exc),
                            "status": getattr(exc, "status", None),
                            "retryable": getattr(exc, "retryable", None)})}), 503
    except (TypeError, ValueError) as exc:
        # ⚠ 本行假设"问答路径上的 TypeError/ValueError 都来自入参"。目前成立：
        # RAG/answer.py 的入参守卫就是这两个类型。但 RAG/documents.py:CorpusError 与
        # RAG/metadata.py:MetaFormatError 同为 **ValueError 子类**，将来若被带进问答路径，
        # 这一分支会把服务端故障说成客户端错误——那时必须改成先精确识别这两个类再落 400。
        # message 用 C 的原文，B 层不重写、不翻译（C 的文案已经具体到"k=99 超过注入段数上限 25"）。
        return jsonify({"code": "invalid_query", "message": str(exc),
                        "detail": {"exc_type": type(exc).__name__}}), 400
    except RuntimeError as exc:
        # GenerationError 已在上面精确捕获（它是 RuntimeError 子类），这里只剩"别的运行时错误"
        if _is_embedding_error(exc):
            # 查询向量不可用同属"暂时不能服务"，不是客户端的错。
            return jsonify({"code": "embedding_unavailable",
                            "message": "查询向量不可用：{0}".format(type(exc).__name__),
                            "detail": _emergency_detail(exc, {
                                "exc_type": type(exc).__name__, "exc_message": str(exc)})}), 503
        # 其他 RuntimeError（如 chroma 内部错误）不冒充"模型不可用"，落 500
        current_app.logger.exception("answer failed")
        return jsonify({"code": "rag_error", "message": "问答失败：{0}".format(type(exc).__name__),
                        "detail": _emergency_detail(exc, {
                            "exc_type": type(exc).__name__, "exc_message": str(exc)})}), 500
    except Exception as exc:  # noqa: BLE001
        # traceback 只进服务端日志，不回客户端（与 routes/index.py 同口径）
        current_app.logger.exception("answer failed")
        return jsonify({"code": "rag_error", "message": "问答失败：{0}".format(type(exc).__name__),
                        "detail": _emergency_detail(exc, {
                            "exc_type": type(exc).__name__, "exc_message": str(exc)})}), 500

    # 平铺透传：18 个顶层键由 RAG/answer.py:_shell() 在任何分支都给全（含拒答／ok=false），
    # usage 固定 21 键、citations 固定六键、verdict 永不为 null。B 层一律不加工：
    # 不把 p1/logits 换算成百分比（AGENTS §6：它们是未归一化 logits 的派生量，属相对量）、
    # 不裁剪 answer、不把 refused 当错误码、不改 ensure_ascii。
    return jsonify(result)
