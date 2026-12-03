"""向量化（区域 C 内部模块）：调 Ollama 的**批量**端点 `POST /api/embed` 算 bge-m3 向量。

为什么不用逐条 `/api/embeddings`：2026-12-01 实测 `/api/embed` 32 条 0.30 s（≈9.4 ms/条），
1 万条按批是 2～3 分钟量级、逐条要慢一个数量级。
为什么不用 chromadb 自带的默认 embedding_function：那会在运行时偷偷去 HuggingFace 下载
MiniLM（AGENTS.md 第 9 节明令禁止）。向量一律在这里算好，再由调用方显式传 `embeddings=`。

本模块不碰磁盘、不 import chromadb。
"""
from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Sequence

import requests

from . import config


class EmbeddingError(RuntimeError):
    """一批文本向量化失败（重试用尽）。带上第几批，便于定位而不是笼统报"模型不可用"。"""

    def __init__(self, message: str, batch_index: int = -1, tries: int = 0, cause: Optional[BaseException] = None):
        super(EmbeddingError, self).__init__(message)
        self.batch_index = batch_index
        self.tries = tries
        self.cause = cause


def batched(items: Sequence[Any], size: int) -> List[Sequence[Any]]:
    """按固定批长切片；最后一批可能不足 size。"""
    if size <= 0:
        raise ValueError("batch size must be > 0")
    return [items[i:i + size] for i in range(0, len(items), size)]


def embed(
    texts: Sequence[str],
    model: Optional[str] = None,
    timeout: Optional[float] = None,
    tries: Optional[int] = None,
    batch_index: int = -1,
) -> List[List[float]]:
    """一批文本 → 与输入**等长同序**的向量列表。

    失败处理：HTTP 非 200 / 网络异常 / 返回条数对不上 / 维度不齐 → 按 1、2、4 s 退避重试，
    共 `tries` 次；仍失败抛 EmbeddingError。刻意不做"跳过坏批继续"——那样会让
    n_chunks 与实际向量数不一致，属于把部分索引伪装成完整，违反 5.4 的如实要求。
    """
    model = model or config.EMBEDDING_MODEL
    timeout = timeout if timeout is not None else config.EMBED_TIMEOUT
    tries = tries if tries is not None else config.EMBED_TRIES
    payload = {
        "model": model,
        "input": list(texts),
        "keep_alive": "5m",  # 服务端默认也是 5m（OLLAMA_KEEP_ALIVE），显式带上免得换环境后每批重载模型
    }  # type: Dict[str, Any]
    url = config.OLLAMA_BASE_URL + "/api/embed"
    last = None  # type: Optional[BaseException]
    for attempt in range(1, max(1, tries) + 1):
        try:
            resp = requests.post(url, json=payload, timeout=timeout)
            if resp.status_code != 200:
                raise RuntimeError("HTTP {0}: {1}".format(resp.status_code, resp.text[:200]))
            data = resp.json()
            vecs = data.get("embeddings")
            if not isinstance(vecs, list) or len(vecs) != len(payload["input"]):
                raise RuntimeError(
                    "embeddings 数量与 input 不一致: got {0}, want {1}".format(
                        len(vecs) if isinstance(vecs, list) else type(vecs).__name__, len(payload["input"]))
                )
            if not vecs:
                return []
            dim = len(vecs[0])
            if dim == 0:
                raise RuntimeError("返回的向量长度为 0")
            for i, v in enumerate(vecs):
                if len(v) != dim:
                    raise RuntimeError("维度不齐: 第 {0} 条长度 {1} != {2}".format(i, len(v), dim))
            return vecs
        except Exception as exc:  # noqa: BLE001 - 网络/解析异常统一按可重试处理，最后一次才升级成 EmbeddingError
            last = exc
            if attempt < max(1, tries):
                time.sleep(2 ** (attempt - 1))
    raise EmbeddingError(
        "向量化失败（模型 {0}，第 {1} 批，重试 {2} 次）：{3}: {4}".format(
            model, batch_index, tries, type(last).__name__ if last else "?", last),
        batch_index=batch_index, tries=tries, cause=last,
    )


def embed_all(
    texts: Sequence[str],
    batch_size: Optional[int] = None,
    model: Optional[str] = None,
    on_batch: Optional[Any] = None,
) -> List[List[float]]:
    """整批文本按 batch_size 分段向量化，返回拼接后的全量向量。

    ⚠ 全量向量驻内存（1 万条 ×1024 维 ≈ 几百 MB Python list），只适合小规模；
    api.ingest() 走的是"分批 embed → 立即 add"的路径，不用这个便捷函数。
    """
    batch_size = batch_size or config.EMBED_BATCH
    out = []  # type: List[List[float]]
    for idx, part in enumerate(batched(texts, batch_size)):
        vecs = embed(part, model=model, batch_index=idx)
        if on_batch is not None:
            on_batch(idx, len(part), len(vecs[0]) if vecs else 0)
        out.extend(vecs)
    return out
