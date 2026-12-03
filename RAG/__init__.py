"""区域 C：RAG 引擎。对外只暴露 api 门面（`from RAG import api`），其余子模块属内部实现。

包名首字母大写，与目录名严格一致：实测本 Windows + Python 3.9 的 importlib 区分大小写，
写成小写 `rag` 会直接 ModuleNotFoundError。
"""
from __future__ import annotations

__all__ = ["api", "config"]
