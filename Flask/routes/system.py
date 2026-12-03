"""系统类路由：自检与错误处理。"""
from __future__ import annotations

from importlib.metadata import version as pkg_version

from flask import Blueprint, jsonify  # 第三方包，小写

# 区域 B 只允许从 RAG.api 取物（AGENTS.md 第 2 节），且必须写大写包名
from Flask.config import API_PREFIX, CONTRACT_VERSION
from RAG import api as rag_api

bp = Blueprint("system", __name__, url_prefix=API_PREFIX)


@bp.route("/health", methods=["GET"])
def health():
    """契约: GET /api/health —— 只做聚合，不含业务判断。"""
    info = rag_api.health()
    ollama = info["ollama"]
    payload = {
        "status": "ok" if (info["ok"] and ollama["ok"]) else "degraded",
        "version": CONTRACT_VERSION,
        "components": {
            "flask": {"ok": True, "version": pkg_version("flask")},
            "rag": {
                "ok": info["ok"],
                "module": info["module"],
                "embedding_model": info["embedding_model"],
                "llm_model": info["llm_model"],
                "issues": info["issues"],
            },
            "ollama": ollama,
            "index": info["index"],
        },
    }
    return jsonify(payload)
