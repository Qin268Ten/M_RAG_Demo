"""区域 B 入口：同源托管 Web/ + 挂载 /api 路由。

启动：python Flask/app.py   →   http://127.0.0.1:8090/
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from flask import Flask, jsonify  # noqa: E402  第三方包，小写

from Flask.config import HOST, PORT, WEB_DIR  # noqa: E402
from Flask.routes.index import bp as index_bp  # noqa: E402
from Flask.routes.qa import bp as qa_bp  # noqa: E402
from Flask.routes.search import bp as search_bp  # noqa: E402
from Flask.routes.system import bp as system_bp  # noqa: E402
from RAG.api import RagNotImplemented  # noqa: E402


def create_app() -> Flask:
    app = Flask(__name__, static_folder=str(WEB_DIR), static_url_path="")

    @app.route("/")
    def index():  # noqa: WPS430
        return app.send_static_file("index.html")

    app.register_blueprint(system_bp)
    app.register_blueprint(index_bp)
    app.register_blueprint(search_bp)
    app.register_blueprint(qa_bp)

    @app.errorhandler(RagNotImplemented)
    def _rag_stub(exc):  # 能力未实现 → 显式 501，不返回空结果骗过前端
        return jsonify({"code": "rag_not_implemented", "message": str(exc), "detail": {}}), 501

    @app.errorhandler(404)
    def _not_found(exc):
        return jsonify({"code": "not_found", "message": "no such api route", "detail": {}}), 404

    @app.errorhandler(405)
    def _bad_method(exc):
        return jsonify({"code": "method_not_allowed", "message": "method not allowed", "detail": {}}), 405

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host=HOST, port=PORT, debug=False)
