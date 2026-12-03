"""生成（区域 C 内部模块）：调 Ollama `POST /api/generate` 做**单轮、非流式**问答。

与 `RAG/embedding.py` 同位同构：HTTP 细节只出现在本模块，上层（`RAG/answer.py`）只管拼提示词与
解析结果。失败一律抛 `GenerationError` 并**原样上抛**——绝不在 C 里把"模型不可用"兜成"没查到"
（那是把服务故障伪装成语料缺失，前端和用户都无从分辨）。B 层应把它映射成 503，与
`EmbeddingError` 同一条路；`RAG/api.py` 已把这个类**再导出一份**，B 可以 `except
RAG.api.GenerationError`，不必越界 import 本子模块。

响应形态＝2026-12-02 本机实测（`D:\Cache\RAG_Demo\answer_probe_c4\_api_shape.py`，不是文档推测）：
- 200 → 键含 `response / done / done_reason / prompt_eval_count / eval_count / load_duration /
  total_duration / prompt_eval_cached_count`（`done_reason` 取 `stop` 或 `length`，后者＝被
  `num_predict` 截断，调用方要如实报出来而不是把半句话当完整答案）；
- **模型不存在 → HTTP 404** `{"error":"model 'x' not found"}` ⇒ 属不可重试，重试也变不出模型；
- 未知字段被服务端**静默忽略**（实测带 `totally_bogus_field` 仍 200）⇒ 不能靠"有没有报错"来验证
  参数生效，`think:false` 是否真关掉思考链要看返回文本，这里按已实测的 qwen3.5:4b 口径保留该字段。

本模块不碰磁盘、不 import chromadb。
"""
from __future__ import annotations

import time
from typing import Any, Dict, Optional

import requests

from . import config

__all__ = ["GenerationError", "generate"]

# 明确不重试的 HTTP 状态（重试只是把一次失败拖成两次等待）。
_NON_RETRYABLE_STATUS = (400, 401, 403, 404, 422)


class GenerationError(RuntimeError):
    """一次生成失败（或重试用尽）。带 HTTP 状态与 `retryable`，便于定位而不是笼统报"模型不可用"。"""

    def __init__(self, message: str, status: Optional[int] = None,
                 retryable: bool = False, tries: int = 0, cause: Optional[BaseException] = None):
        super(GenerationError, self).__init__(message)
        self.status = status
        self.retryable = retryable
        self.tries = tries
        self.cause = cause


def _once(prompt: str, system: str, model: str, num_predict: int, timeout: float) -> Dict[str, Any]:
    """单次 HTTP 调用。任何不满足"200 + 有 response 字段"的情形都收敛成 GenerationError。"""
    payload = {
        "model": model,
        "prompt": prompt,
        "system": system,
        "stream": False,        # 非流式：一次拿到全文，B 层不需要 SSE（真要流式属契约变更）
        "think": False,         # qwen3.5:4b 支持关思考链（实测见 AGENTS.md 5.2）
        "keep_alive": "5m",     # 与 embedding.embed 同口径，避免每次冷加载（冷加载实测 3.7 s）
        "options": {"temperature": 0, "num_predict": int(num_predict)},  # 贪心：同问同答，可复核
    }
    started = time.perf_counter()
    try:
        resp = requests.post(config.OLLAMA_BASE_URL + "/api/generate", json=payload, timeout=timeout)
    except (requests.ConnectionError, requests.Timeout) as exc:
        # 连不上／超时＝典型"服务没起"或"这一次卡住了"，可重试
        raise GenerationError(
            "生成请求失败（模型 {0}）：{1}: {2}".format(model, type(exc).__name__, exc),
            retryable=True, cause=exc)
    wall_ms = (time.perf_counter() - started) * 1000.0
    if resp.status_code != 200:
        body = (resp.text or "")[:200]
        retryable = resp.status_code not in _NON_RETRYABLE_STATUS and resp.status_code >= 500
        raise GenerationError(
            "生成返回 HTTP {0}：{1}".format(resp.status_code, body),
            status=resp.status_code, retryable=retryable)
    try:
        data = resp.json()
    except ValueError as exc:
        raise GenerationError("生成响应不是 JSON：{0}".format(exc), status=resp.status_code,
                              retryable=True, cause=exc)
    text = data.get("response")
    if text is None:
        raise GenerationError("响应缺少 response 字段，键={0}".format(sorted(data.keys()))[:180],
                              status=resp.status_code, retryable=True)
    load_us = data.get("load_duration")
    return {
        "text": text,
        "wall_ms": round(wall_ms, 2),
        "prompt_tokens": data.get("prompt_eval_count"),   # 真实 token 占用（ctx 预算的唯一可信来源）
        "eval_tokens": data.get("eval_count"),
        "done_reason": data.get("done_reason"),           # stop / length
        "load_ms": round(load_us / 1000.0, 2) if isinstance(load_us, (int, float)) else None,
        "model": model,
    }


def generate(prompt: str,
             system: str = "",
             model: Optional[str] = None,
             num_predict: Optional[int] = None,
             timeout: Optional[float] = None,
             tries: Optional[int] = None) -> Dict[str, Any]:
    """`prompt` → 模型文本。返回 `{text, wall_ms, prompt_tokens, eval_tokens, done_reason, load_ms, model}`。

    重试只针对连接失败／超时／5xx；4xx（含"模型不存在"的 404）立即上抛。退避 1 s（与 embed 的
    1/2/4 s 同族，但生成只有一次机会成本更高，默认 `ANSWER_GEN_TRIES=2`）。
    刻意**不在这里做拒答解析**：那是 `RAG/answer.py` 的口径问题，本模块只管"有没有拿到文本"。
    """
    model = model or config.LLM_MODEL
    num_predict = int(num_predict if num_predict is not None else config.ANSWER_NUM_PREDICT)
    timeout = timeout if timeout is not None else config.ANSWER_GEN_TIMEOUT
    tries = max(1, int(tries if tries is not None else config.ANSWER_GEN_TRIES))
    last = None  # type: Optional[GenerationError]
    for attempt in range(1, tries + 1):
        try:
            return _once(prompt, system, model, num_predict, timeout)
        except GenerationError as exc:
            if not exc.retryable:
                exc.tries = attempt
                raise
            last = exc
            if attempt < tries:
                time.sleep(2 ** (attempt - 1))
    raise GenerationError(
        "生成失败（模型 {0}，重试 {1} 次）：{2}".format(model, tries, last),
        status=last.status if last else None, tries=tries, cause=last.cause if last else None)
