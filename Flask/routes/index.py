"""索引类路由：把 `RAG.api.ingest()` 接上 HTTP 层。

契约: POST /api/index/rebuild（见 OpenAPI/openapi.yaml，v0.5.0）。
本文件只做**参数校验 + 状态码映射**（AGENTS.md 第 2 节）：
解析、向量化、落盘、collection 取舍、`ok` 的含义一律在区域 C，B 层不判断、不改写、不包装响应体。

自 0.5.0（2026-12-02，BREAKING）起本接口**必须**带 `confirm="DROP_INDEX"`：默认目标已是
`medical_full`＝960,526 条现役全量库，一次重建＝先 drop 再同步跑约 5 小时 03 分，
且 `data/meta/` 三件套整体覆写。少这道闸，一个误触的按钮就能把现役库换掉。
"""
from __future__ import annotations

import json
from typing import Any, Dict, Optional, Tuple

from flask import Blueprint, jsonify, request, current_app

# 区域 B 只允许从 RAG.api 取物（AGENTS.md 第 2 节），包名必须大写
from Flask.config import API_PREFIX
from RAG import api as rag_api
from RAG.api import RagNotImplemented

bp = Blueprint("index", __name__, url_prefix=API_PREFIX)

# 契约里声明的入参就这四个，多出来的一律拒绝：
# 静默忽略一个拼错的 limit 会让客户端以为小样本生效了。
ALLOWED_FIELDS = ("limit", "collection", "batch_size", "confirm")

# 破坏性动作的显式确认口令（契约 IndexRebuildRequest.confirm 的 enum 值）。
# **逐字比较**：不 strip、不小写化、不做"近似就算通过"——这道闸的语义就是"客户端必须
# 原样打出这串字符"，任何归一化都是在替用户做决定。
CONFIRM_TOKEN = "DROP_INDEX"
CONFIRM_DETAIL_WHY = "重建会先删除目标 collection 再同步重建，需显式确认"
RECEIVED_MAX_CHARS = 64          # 回显原值只为排错，超长值截断，不把客户端塞来的大串吐回去


def _error(code: str, message: str, detail: Optional[Dict[str, Any]] = None) -> Tuple[Dict[str, Any], int]:
    """统一走契约的 Error schema（{code, message, detail}），不裸抛 HTML 错误页。"""
    return {"code": code, "message": message, "detail": detail or {}}, 400


def _confirm(data: Dict[str, Any]) -> Optional[Tuple[Dict[str, Any], int]]:
    """必填确认闸。**必须在 rag_api.ingest() 之前**判完：走到这里就已经是写盘前的最后一步。

    返回值只可能是"一个 400 响应"或 None（放行）。刻意不回传值：`confirm` 属 B 层的闸门，
    `RAG.api.ingest()` 的签名里没有它，**绝不透传给 C**，传过去只会撞 TypeError。

    **为什么统一必填，而不是"只有目标＝默认全量库时才必填"**：B 层根本不知道默认 collection 是
    什么——`config.COLLECTION` 住在 `RAG/config.py`，AGENTS.md 第 2 节禁止除 `RAG.api` 以外
    引用 RAG 子模块，要按 collection 分流就得让 C 新加一个只读门面函数＝跨区改动。
    而"不带 collection 就是覆盖默认库"这种默认行为本身就危险，统一必填反而更省、方向更安全：
    误放的代价是 400（客户端立刻知道要补），漏放的代价是删掉现役库。

    三种拒绝都落 400，走契约 `Error` schema，`detail` 一律 snake_case：
      缺失（含空体）      -> code=confirmation_required, detail.present=false
      非字符串            -> code=invalid_field_type（与 limit/collection 同口径，不另造码）
      字符串但值不等      -> code=confirmation_required, detail.present=true, detail.received=原值(截 64)
    """
    if "confirm" not in data:
        return _error("confirmation_required",
                      '重建索引需要显式确认：请求体必须带 confirm="{0}"'.format(CONFIRM_TOKEN),
                      {"present": False, "expected": CONFIRM_TOKEN, "why": CONFIRM_DETAIL_WHY})
    value = data["confirm"]
    if not isinstance(value, str):
        # 类型不对就说类型不对（received 给 Python 类型名），别把它降级成"确认不符"——
        # 后者会让客户端以为换个大小写就能过。None（显式 confirm:null）也走这条：键在、值不是串。
        return _error("invalid_field_type", 'confirm 必须是字符串 "{0}"'.format(CONFIRM_TOKEN),
                      {"field": "confirm", "received": type(value).__name__})
    if value != CONFIRM_TOKEN:
        detail = {"present": True, "expected": CONFIRM_TOKEN,
                  "received": value[:RECEIVED_MAX_CHARS]}
        if len(value) > RECEIVED_MAX_CHARS:
            # 只在真的截断过时才多报一个长度：否则客户端会把"截断后的串"当成"它发来的整串"，
            # 排查时反而会去改一个本来就对的值。
            detail["received_len"] = len(value)
        return _error("confirmation_required",
                      'confirm 值不符：必须逐字等于 "{0}"（大小写敏感、不做 trim）'.format(CONFIRM_TOKEN),
                      detail)
    return None


def _parse_body() -> Tuple[Optional[Dict[str, Any]], Optional[Tuple[Dict[str, Any], int]]]:
    """空体仍解析成 {}（**但 0.5.0 起它过不了 _confirm 闸**）；有内容但非法才在这里报 400。

    手工 json.loads 而不是 request.get_json()：后者对"空体"和"坏 JSON"都返回 None，
    分不开第 3 节要求的"非法 JSON → 400"与"缺省 → 用默认值"。
    业务三字段的缺省逻辑不变，只是现在必须先有 confirm。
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


def _positive_int(data: Dict[str, Any], field: str) -> Tuple[Optional[int], Optional[Tuple[Dict[str, Any], int]]]:
    value = data.get(field)
    if value is None:
        return None, None
    # bool 是 int 的子类，显式挡掉，别让 true 变成 1
    if isinstance(value, bool) or not isinstance(value, int):
        return None, _error("invalid_field_type", "{0} 必须是正整数".format(field),
                            {"field": field, "received": type(value).__name__})
    if value <= 0:
        return None, _error("invalid_field_value", "{0} 必须大于 0".format(field),
                            {"field": field, "received": value})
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
    # 只判空，不 strip、不改写：传什么就用什么，避免 B 层悄悄改变目标 collection 名
    return value, None


@bp.route("/index/rebuild", methods=["POST"])
def rebuild():
    """契约: POST /api/index/rebuild —— 同步阻塞直调 `RAG.api.ingest()`，响应体即其真实返回值。

    校验顺序是**先白名单、再闸、后业务参数**：`_parse_body`（含 unknown_field）→ `_confirm` →
    limit/batch_size/collection。闸排在业务参数之前、契约外字段之后：没带 confirm 的请求在任何
    校验之后就返回，一次 `ingest()` 都不会被调用；而 `{"confirm":"DROP_INDEX","bogus":1}`
    仍先撞 `unknown_field`（契约外字段不该被放行）。

    这条路由**不做**超时保护、不异步化（本轮刻意如此，见契约 description）。耗时口径 2026-12-02 更正：
    默认 collection 已是 `medical_full`＝960,526 条，分段实测约 5 小时 03 分（≈18.94 ms/行）；
    旧文档里那个 172.5 s 属于已退居基线对的 `medical_10k`，别再拿它估超时。
    客户端即便按契约建议把超时设到 ≥10 min 后断开，**服务端仍在继续跑**，且 B 层的
    `ALLOWED_FIELDS` 传不到 `offset/append/finalize`，中断只能从头再来。
    """
    data, bad = _parse_body()
    if bad is not None:
        return jsonify(bad[0]), bad[1]
    assert data is not None

    bad = _confirm(data)          # 必填、逐字等于 "DROP_INDEX"；必须在 ingest() 之前
    if bad is not None:
        return jsonify(bad[0]), bad[1]

    limit, bad = _positive_int(data, "limit")
    if bad is not None:
        return jsonify(bad[0]), bad[1]

    batch_size, bad = _positive_int(data, "batch_size")
    if bad is not None:
        return jsonify(bad[0]), bad[1]

    collection, bad = _collection(data)
    if bad is not None:
        return jsonify(bad[0]), bad[1]

    try:
        # 三个业务参数照旧传；`confirm` 已被 _confirm() 消费掉，**不在这里出现**——
        # ingest() 签名（limit/collection/batch_size/progress/offset/append/finalize）没有它，
        # 多传一个就是 TypeError→500，把"确认通过了"变成"服务端报错了"。
        result = rag_api.ingest(limit=limit, collection=collection, batch_size=batch_size)
    except RagNotImplemented as exc:
        # 能力没实现就说没实现，不返回空结果骗前端（与 Flask/app.py 的全局 handler 同口径）
        return jsonify({"code": "rag_not_implemented", "message": str(exc), "detail": {}}), 501
    except Exception as exc:  # noqa: BLE001
        # traceback 只进服务端日志，不回客户端
        current_app.logger.exception("ingest failed")
        return jsonify({
            "code": "rag_error",
            "message": "索引重建失败：{0}".format(type(exc).__name__),
            "detail": {"exc_type": type(exc).__name__, "exc_message": str(exc)},
        }), 500

    # 平铺透传，不包 data 层：契约 schema 就是 ingest() 的返回值，包一层只会多一处漂移点。
    # 注意 ok=false 也走 200——"跑完了但 C 层自报有 issue"不是 HTTP 层的错误（如 data/raw 无可入库语料）。
    return jsonify(result)
