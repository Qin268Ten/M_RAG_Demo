#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""四区边界 + 契约漂移自检（AGENTS.md 第 7 节）。

用法：python tools/check_contract.py
全部通过输出 OK 并返回 0；任何一项失败返回 1 并打印原因。

目录命名：Web / Flask / RAG / OpenAPI（首字母大写）。实测本 Windows + Python 3.9.13 的
importlib 名称查找区分大小写，因此 `import flask` 不会被本地 Flask/ 目录顶掉，
但反过来引用本工程内部包必须严格写大写 `Flask` / `RAG`，小写直接 ModuleNotFoundError。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

if hasattr(sys.stdout, "reconfigure"):  # Windows 控制台默认 GBK，中文输出会乱码
    sys.stdout.reconfigure(encoding="utf-8")

CONTRACT = ROOT / "OpenAPI" / "openapi.yaml"
API_PREFIX = "/api"

# ---------------------------------------------------------------- docs/ 白名单（2026-12-02）
# 由来：AGENTS.md 第 10 节原写"`docs/**` 归总汇报者独占写"，但用户 2026-12-02 明确要**多任务共享
# 文档**（他会同时在别的会话里问检索细节、让那边往 docs/ 落说明）。所以规矩改成**白名单制**：
# docs/ 下允许登记在册的文件被任何对话追加写，**未登记的文件一律 FAIL**——把"谁都能写"收敛成
# "写进清单的才许写"，避免再出现 12-02 那种出处待指认的匿名文档静默进仓。
# 加一个文件＝改下面这一行的元组 + 在 docs/API_CHANGELOG.md 留一行登记（谁建的、写什么用途）。
DOCS_DIR = ROOT / "docs"
DOCS_WHITELIST = ("API_CHANGELOG.md", "RETRIEVAL_SPEC.md", "PARAM_CHANGELOG.md")

problems = []  # type: list
notes = []  # type: list


def fail(msg):
    problems.append(msg)


# ---------------------------------------------------------------- 1. 契约可解析
def load_contract():
    try:
        import yaml
    except ImportError:
        fail("缺少 PyYAML，无法解析契约")
        return None
    if not CONTRACT.exists():
        fail("契约文件缺失: {0}".format(CONTRACT))
        return None
    try:
        return yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        fail("openapi.yaml 解析失败: {0}: {1}".format(type(exc).__name__, exc))
        return None


def contract_routes(spec):
    out = set()
    for path, item in (spec.get("paths") or {}).items():
        if not path.startswith(API_PREFIX):
            notes.append("契约中的非 /api 路径: " + path)
        for method in (item or {}):
            if method.lower() in ("get", "post", "put", "patch", "delete", "head", "options"):
                out.add((path, method.upper()))
    return out


# ---------------------------------------------------------------- 2. 代码里的路由
def implemented_routes():
    try:
        from Flask.app import app
    except Exception as exc:  # noqa: BLE001
        fail("导入 Flask.app 失败（检查是否误写成小写 flask/server/rag）: {0}: {1}".format(type(exc).__name__, exc))
        return set()
    out = set()
    for rule in app.url_map.iter_rules():
        if rule.endpoint == "static" or not str(rule.rule).startswith(API_PREFIX):
            continue
        methods = {m for m in rule.methods if m not in ("HEAD", "OPTIONS")}
        for m in methods:
            out.add((str(rule.rule), m))
    return out


# ---------------------------------------------------------------- 3. 版本号一致
def check_version(spec):
    try:
        from Flask.config import CONTRACT_VERSION
    except Exception as exc:  # noqa: BLE001
        fail("导入 Flask.config 失败: {0}".format(exc))
        return
    spec_v = str((spec.get("info") or {}).get("version", ""))
    if spec_v != CONTRACT_VERSION:
        fail("版本不一致: openapi.yaml info.version={0} 但 Flask/config.py CONTRACT_VERSION={1}".format(spec_v, CONTRACT_VERSION))


# ---------------------------------------------------------------- 4. 留痕注释（AGENTS.md 第 3.5 条）
PATH_LINE = re.compile(r"^(\s*)(/[^\s:]+):\s*$")
FUNC_REF = re.compile(r"([BC]):\s*([\w./\-]+\.py):(\w+)\(\)")


def check_annotations(spec):
    if not CONTRACT.exists():
        return
    lines = CONTRACT.read_text(encoding="utf-8").splitlines()
    expected = {}
    for path, item in (spec.get("paths") or {}).items():
        ids = []
        for verb, op in (item or {}).items():
            if isinstance(op, dict) and op.get("operationId"):
                ids.append(op["operationId"])
        expected[path] = ids

    for idx, line in enumerate(lines):
        m = PATH_LINE.match(line)
        if not m:
            continue
        path = m.group(2)
        block = []
        j = idx - 1
        while j >= 0 and lines[j].strip().startswith("#"):
            block.insert(0, lines[j].strip())
            j -= 1
        joined = " ".join(block)
        for op_id in expected.get(path, []):
            if op_id not in joined:
                fail("留痕缺失: {0} 上方注释块没有 operationId {1}（AGENTS.md 第 3.5 条）".format(path, op_id))
        if not block:
            fail("留痕缺失: {0} 上方没有任何注释行".format(path))
            continue
        for b in block:
            segs = [s.strip() for s in b.lstrip("#").split("|")]
            if len(segs) < 5:
                fail("留痕格式: {0} 的注释不是 5 段（operationId | 函数名 | 日期 | 类型 | 改动点）-> {1}".format(path, b[:80]))
            for kind, rel, fn in FUNC_REF.findall(b):
                target = ROOT / rel
                if not target.exists():
                    fail("留痕指向不存在的文件: {0} {1}: -> {2} ({3})".format(path, kind, rel, fn))


# ---------------------------------------------------------------- 5. 跨区边界
# 只允许这三种写法引用引擎层，且包名必须大写 RAG
ALLOWED_RAG_IMPORT = re.compile(
    r"^\s*(from\s+RAG\.api\s+import|from\s+RAG\s+import\s+api|import\s+RAG\.api)"
)
ANY_RAG_IMPORT = re.compile(r"^\s*(from|import)\s+[Rr][Aa][Gg]([\s.,])")
FLASK_IMPORT = re.compile(r"^\s*(from|import)\s+[Ff][Ll][Aa][Ss][Kk]([\s.])")


def _lines(folder, pattern="*.py"):
    for f in sorted((ROOT / folder).rglob(pattern)):
        if "__pycache__" in f.parts:
            continue
        for ln, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if line.strip().startswith("#"):
                continue
            yield f, ln, line


# 纯注释行（留痕注释/文档注释）。2026-12-03 加，起因＝区域 A 按第 3.5 条在 `Web/js/user.js` 与
# `Web/user.html` 里写留痕注释，正文提到 `/api/ask`、`127.0.0.1:8090` 就被本闸门判成"硬编地址越界"。
# 判据：**注释字符串本身发不出请求**，把它当违规是假阳性，而且会逼着留痕信息从代码里消失（比留着更糟）。
# 所以只对**整行就是注释**的行放行；代码行行尾跟一句注释仍然照查。
# 残留风险要说清：有人可以把真路径藏进注释里绕闸门——但注释不参与请求构造，绕过去也不会产生违规调用。
_PROSE_PREFIXES = ("//", "/*", "*", "<!--", "-->")   # 只有 .js/.html 走这条，故不收 "#"（CSS 的 #id 选择器会误放行）


def _is_prose(line):
    s = line.strip()
    return s.startswith(_PROSE_PREFIXES)


def scan_boundaries():
    # B 只能从 RAG.api 取物；写成小写 rag 也算越界（改名后会直接 import 失败）
    for f, ln, line in _lines("Flask"):
        if ANY_RAG_IMPORT.match(line) and not ALLOWED_RAG_IMPORT.match(line):
            fail("越界: {0}:{1} 引用了 RAG 内部模块或小写包名 -> {2}".format(f.relative_to(ROOT), ln, line.strip()))

    # C 不得依赖 flask（第三方小写包名或本地大写包名都不行）
    for f, ln, line in _lines("RAG"):
        if FLASK_IMPORT.match(line):
            fail("越界: {0}:{1} RAG 层引入了 flask 依赖 -> {2}".format(f.relative_to(ROOT), ln, line.strip()))

    # A 不得硬编码地址 / 直连模型服务 / 绕过 api.js 发请求
    for folder, pattern in (("Web", "*.js"), ("Web", "*.html")):
        for f in sorted((ROOT / folder).rglob(pattern)):
            rel = f.relative_to(ROOT)
            text = f.read_text(encoding="utf-8")
            for ln, line in enumerate(text.splitlines(), 1):
                prose = _is_prose(line)
                if not prose and (re.search(r"(localhost|127\.0\.0\.1|0\.0\.0\.0)", line) or ":11434" in line):
                    fail("越界: {0}:{1} 前端出现硬编码地址/端口 -> {2}".format(rel, ln, line.strip()))
                if "fetch(" in line and f.name != "api.js" and not prose:
                    fail("越界: {0}:{1} 请求必须集中在 Web/js/api.js -> {2}".format(rel, ln, line.strip()))
                if re.search(r"[\"'`]/api/", line) and f.name != "api.js" and not prose:
                    fail("越界: {0}:{1} 接口路径字面量必须集中在 Web/js/api.js -> {2}".format(rel, ln, line.strip()))


def check_docs_whitelist():
    """docs/ 只允许白名单在册文件（第 10 节白名单制）。只读扫描，不写任何文件。"""
    if not DOCS_DIR.exists():
        notes.append("docs/ 不存在（跳过白名单检查）")
        return
    allowed = set(DOCS_WHITELIST)
    present = []
    for f in sorted(DOCS_DIR.rglob("*")):
        if f.is_dir() or "__pycache__" in f.parts:
            continue
        rel = f.relative_to(DOCS_DIR).as_posix()
        if rel.startswith("."):          # 隐藏/临时件（如 .tmp）不参与判定，交给 gitignore
            continue
        present.append(rel)
        if rel not in allowed:
            fail("docs/ 出现未登记文件: {0} -> 白名单见 tools/check_contract.py:DOCS_WHITELIST；"
                 "登记＝改那一行 + 在 docs/API_CHANGELOG.md 留一行（AGENTS.md 第 10 节）".format(rel))
    for miss in sorted(allowed - set(present)):
        notes.append("docs/ 白名单在册但当前不存在: {0}（不算失败，可能只是尚未创建）".format(miss))
    notes.append("docs/ 在册文件 {0} 个: {1}".format(len(present), ", ".join(present) or "无"))


def check_param_ledger():
    """参数台账的结构闸（AGENTS 第 6 节倒数第二条）：表头必须是固定七列，
    数据行必须恰好七格，并分隔符行数一致。**只查结构，不查数字真假**。"""
    f = DOCS_DIR / "PARAM_CHANGELOG.md"
    if not f.exists():
        notes.append("docs/PARAM_CHANGELOG.md 尚未创建（参数台账结构检查跳过）")
        return
    header = "| 时间 | 参数名 | 改动前数据 | 改动后数据 | 是否改善 | 改善值 | 值不值得 |"
    sep = "|---|---|---|---|---|---|---|"
    rows = 0
    pending = 0
    seen_header = False
    seen_sep = False
    for ln, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
        s = line.strip()
        if not s.startswith("|"):
            continue
        if s == header:
            seen_header = True
            continue
        if set(s.replace("|", "")) <= {"-", " "}:
            if not seen_header:
                fail("docs/PARAM_CHANGELOG.md:{0} 分隔行出现在表头之前".format(ln))
            seen_sep = True
            if s != sep:
                fail("docs/PARAM_CHANGELOG.md:{0} 分隔行列数与七列不符 -> {1}".format(ln, s))
            continue
        if not seen_header:
            continue
        cells = [c for c in s.split("|")]
        if len(cells) != 9:                      # 首尾各一个空串 ⇒ 七格
            fail("docs/PARAM_CHANGELOG.md:{0} 台账行不是固定七格（实得 {1}）-> {2}".format(
                ln, len(cells) - 2, s[:70]))
            continue
        rows += 1
        body = "".join(cells[1:-1])
        if "未测" in body:
            pending += 1
        if not cells[1].strip():
            fail("docs/PARAM_CHANGELOG.md:{0} 台账行缺时间".format(ln))
        if not cells[2].strip():
            fail("docs/PARAM_CHANGELOG.md:{0} 台账行缺参数名".format(ln))
    if not seen_header:
        fail("docs/PARAM_CHANGELOG.md 缺固定表头行：{0}".format(header))
    notes.append("docs/PARAM_CHANGELOG.md 台账 {0} 行；其中标注「未测，待探针」{1} 行".format(rows, pending))


def main():
    spec = load_contract()
    if spec is None:
        spec = {"paths": {}, "info": {}}

    declared = contract_routes(spec)
    actual = implemented_routes()

    for route in sorted(actual - declared):
        fail("代码有但契约没有（补 OpenAPI/openapi.yaml）: {0} {1}".format(route[1], route[0]))
    for route in sorted(declared - actual):
        fail("契约有但代码没有（未实现或该挪去 ENDPOINT_QUEUE.md）: {0} {1}".format(route[1], route[0]))

    check_version(spec)
    check_annotations(spec)
    scan_boundaries()
    check_docs_whitelist()
    check_param_ledger()

    print("契约接口 {0} 个 / 代码路由 {1} 个".format(len(declared), len(actual)))
    for n in notes:
        print("note: " + n)
    if problems:
        print("\nFAIL ({0})".format(len(problems)))
        for p in problems:
            print("  - " + p)
        print("\n修齐后重跑本脚本，通过前不要汇报『已完成』。")
        return 1
    print("\nOK  契约与代码一致，四区边界未被跨越，docs/ 全部在册。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
