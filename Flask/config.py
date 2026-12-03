"""区域 B（Flask HTTP 层）配置：只放 HTTP 层关心的东西。

目录名为什么可以叫 Flask：实测本机 Windows + Python 3.9.13 下，importlib 的模块名
查找区分大小写，即使本目录含 __init__.py，`import flask` 仍解析到 site-packages 的真包。
代价见 AGENTS.md 第 6 节——引用本工程内部包必须严格写大写 `Flask` / `RAG`。
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT / "Web"
CONTRACT_FILE = ROOT / "OpenAPI" / "openapi.yaml"

API_PREFIX = "/api"
CONTRACT_VERSION = "0.6.0"  # 必须与 OpenAPI/openapi.yaml 的 info.version 一致（0.6.0＝**新增** POST /api/ask（接上 RAG.api.answer，非破坏性：只加一条路径与三个 schema，未改任何既有接口的字段）；info.version 由总汇报者升、RAG/config.py:CONTRACT_VERSION_FALLBACK 也已由你同步，B 层只动这一处，2026-12-03）

HOST = os.environ.get("RAG_DEMO_HOST", "127.0.0.1")
PORT = int(os.environ.get("RAG_DEMO_PORT", "8090"))
