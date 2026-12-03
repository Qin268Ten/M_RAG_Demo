# -*- coding: utf-8 -*-
"""B-7 契约自洽：把已落盘的**真实响应体**逐个按 openapi.yaml 的 schema 校验。

openapi 3.0 的 `nullable: true` 不是 JSON Schema，jsonschema 看不懂 ⇒ 先做一次标准翻译
（nullable:true → type 追加 "null"），再校验。校验对象全是真跑出来的报文，不是手写样例。
"""
import io
import json
import sys
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="backslashreplace")
import yaml                                          # noqa: E402
import jsonschema                                    # noqa: E402

SPEC = yaml.safe_load(open(Path(__file__).resolve().parents[3] / r"OpenAPI\openapi.yaml", encoding="utf-8"))
S = SPEC["components"]["schemas"]
OUT = Path(r"D:\Cache\RAG_Demo")


def resolve(node, depth=0):
    """就地展开 $ref + 把 nullable 翻成 type 里的 "null"。"""
    if depth > 12:
        return node
    if isinstance(node, dict):
        if "$ref" in node:
            name = node["$ref"].split("/")[-1]
            merged = resolve(dict(S[name]), depth + 1)
            for k, v in node.items():
                if k != "$ref":
                    merged[k] = v
            return merged
        nullable = node.pop("nullable", False)
        enum_was = list(node.get("enum") or [])
        out = {k: resolve(v, depth + 1) for k, v in node.items()}
        if nullable:
            t = out.get("type")
            if isinstance(t, str) and "null" not in t:
                out["type"] = [t, "null"]
            # OpenAPI 语义下 nullable:true 就是允许 null 进 enum（否则 null 永远匹配不上枚举表）
            if enum_was and None not in out.get("enum", []):
                out["enum"] = list(out["enum"]) + [None]
            # 没写 type 的节点本来就允许 null，不用动
        return out
    if isinstance(node, list):
        return [resolve(x, depth + 1) for x in node]
    return node


ASK = resolve(S["AskResponse"])
ERR = resolve(S["Error"])
REQ = resolve(S["AskRequest"])

nfail = 0
CASES = [
    ("b7_live_1.json", ASK, "正例 cold"),
    ("b7_live_2.json", ASK, "噪声拒答 low_rerank_p1"),
    ("b7_live_3.json", ERR, "缺 question"),
    ("b7_live_4.json", ERR, "unknown_field"),
    ("b7_live_5.json", ASK, "集合不存在 ok=false"),
    ("b7_live_r6.json", ASK, "warm 正例"),
    ("b7_live_r7.json", ASK, "UNSUPPORTED 改口"),
    ("b7_live_r8.json", ERR, "k=99 超上限"),
    ("b7_live_r9.json", ERR, "空串 question"),
    ("b7_live_r10.json", ASK, "dedup=true"),
]
for fname, schema, label in CASES:
    p = OUT / fname
    if not p.exists():
        print("SKIP", fname, "不存在")
        continue
    body = json.loads(p.read_text(encoding="utf-8"))
    try:
        jsonschema.validate(body, schema)
        extra = ""
        if schema is ASK:
            extra = "（18 键 / usage {0} 键 / cites {1} 条 / verdict={2} / reason={3}）".format(
                len(body["usage"]), len(body["citations"]), body["verification"]["verdict"],
                body.get("refuse_reason"))
        print("PASS {0:22s} 符合 AskResponse/Error  {1}".format(label, extra))
    except jsonschema.ValidationError as exc:
        nfail += 1
        print("FAIL {0:22s} {1} @ {2}".format(label, exc.message[:160], list(exc.absolute_path)))

# 键集合与 schema 声明的 required 是否逐一对齐（防"我以为的 21 键"与实际不符）
live = json.loads((OUT / "b7_live_r6.json").read_text(encoding="utf-8"))
print("\n实际顶层键 {0} 个，schema required {1} 个，差集 {2}".format(
    len(live), len(ASK["required"]), set(live) ^ set(ASK["required"]) or "无"))
print("实际 usage 键 {0} 个，schema required {1} 个，差集 {2}".format(
    len(live["usage"]), len(S["AskUsage"]["required"]), set(live["usage"]) ^ set(S["AskUsage"]["required"]) or "无"))
print("实际 citations[0] 键 {0} 个，schema required {1} 个，差集 {2}".format(
    len(live["citations"][0]), len(S["AskCitation"]["required"]),
    set(live["citations"][0]) ^ set(S["AskCitation"]["required"]) or "无"))
print("实际 verification 键：{0} / timings 键：{1}".format(sorted(live["verification"]), sorted(live["timings"])))
print("refuse_reason 七值声明：{0}".format(S["AskResponse"]["properties"]["refuse_reason"]["enum"]))
print("verdict 五值声明：{0}".format(S["AskVerification"]["properties"]["verdict"]["enum"]))
for probe in ({"question": "x"}, {"question": "x", "rerank": True}, {"k": 1}, {"question": 1}):
    try:
        jsonschema.validate(probe, REQ)
        print("AskRequest 收了 {0}".format(probe))
    except jsonschema.ValidationError as exc:
        print("AskRequest 拒了 {0} -> {1}".format(probe, exc.message[:70]))
print("\nFAILS: {0}".format(nfail))
sys.exit(1 if nfail else 0)
