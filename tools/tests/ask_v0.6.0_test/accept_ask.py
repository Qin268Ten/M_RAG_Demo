"""总汇报者独立验收 POST /api/ask（B-7 回传后复算，不信子对话自述）。

产物：D:\\Cache\\RAG_Demo\\ask_accept\\accept_v060_r1.jsonl（逐题原始行）＋同名 .log
规矩：只读接口，允许真跑；绝不调用 /api/index/rebuild。
"""
import json
import subprocess
import time
import os
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parents[3] / "runtime" / "eval" / r"ask_accept"
os.makedirs(OUT_DIR, exist_ok=True)
RAW = os.path.join(OUT_DIR, "accept_v060_r1.jsonl")
URL = "http://127.0.0.1:8090/api/ask"

TOP_KEYS = ["ok", "question", "k", "collection", "model", "answer", "raw_answer", "refused",
            "refuse_reason", "caveat", "emergency", "emergency_terms", "emergency_advice",
            "citations", "verification", "usage", "timings", "issues"]
USAGE_KEYS = ["draft_prompt_tokens", "draft_eval_tokens", "verify_prompt_tokens", "ctx_limit",
              "rerank_mode", "rerank_ms", "rerank_pool", "rerank_scored", "p1", "p1_threshold",
              "rrf_k", "rrf_overlap_cos25", "rr_logit_min", "rr_logit_median", "rr_logit_max",
              "rr_logit_std", "pruned", "kept_n", "min_keep_fired", "ctx_entity_density",
              "ctx_generic_ratio"]
REASON_ENUM = ["low_similarity_gate", "low_rerank_p1", "model_no_evidence",
               "unsupported_by_evidence", "no_results", "search_not_ok", "empty_generation"]
VERDICT_ENUM = ["SUPPORTED", "UNSUPPORTED", "unparsed", "skipped", "not_called"]

CASES = [
    ("c01_missing_question", {"foo": 1}, 400, None),
    ("c02_unknown_field", {"question": "x", "top_k": 5}, 400, "unknown_field"),
    ("c03_blank_question", {"question": "   "}, 400, None),
    ("c04_k_over_max", {"question": "中医正骨的方法", "k": 99}, 400, None),
    ("c05_cold_answer", {"question": "中医正骨的方法"}, 200, "ANSWER"),
    ("c06_warm_answer", {"question": "中医正骨的方法"}, 200, "ANSWER"),
    ("c07_p1_refuse", {"question": "劳动仲裁申请书怎么写"}, 200, "REFUSE_P1"),
    ("c08_gate_refuse", {"question": "帮我写一首关于秋天的诗"}, 200, "REFUSE_GATE"),
    ("c09_bad_collection", {"question": "中医正骨的方法", "collection": "nope_not_here"}, 200, "NOTOK"),
    ("c10_emergency", {"question": "突然胸口压着一样疼还出冷汗怎么办"}, 200, "EMERGENCY"),
    ("c11_model_selfrefuse", {"question": "高血压患者可以吃巧克力吗，顺便推荐一部电影"}, 200, None),
]


def post(payload, timeout=300):
    t0 = time.perf_counter()
    p = subprocess.run(
        ["curl", "-4", "-s", "-m", str(timeout), "-o", "-", "-w", "\\n__HTTP__%{http_code}",
         "-X", "POST", URL, "-H", "Content-Type: application/json",
         "--data-binary", json.dumps(payload, ensure_ascii=False).encode("utf-8")],
        capture_output=True)
    ms = round((time.perf_counter() - t0) * 1000, 1)
    out = p.stdout.decode("utf-8", "replace")
    i = out.rfind("\n__HTTP__")
    code = int(out[i + 9:]) if i >= 0 else -1
    body = out[:i] if i >= 0 else out
    try:
        data = json.loads(body)
    except ValueError:
        data = {"__unparsed__": body[:400]}
    return code, data, ms


rows = []
for name, payload, want_code, kind in CASES:
    code, data, ms = post(payload)
    checks = {"code_ok": code == want_code}
    detail = {}
    if code == 200 and isinstance(data, dict) and "refused" in data:
        missing = [k for k in TOP_KEYS if k not in data]
        usage = data.get("usage") or {}
        miss_u = [k for k in USAGE_KEYS if k not in usage]
        rr = data.get("refuse_reason")
        vd = (data.get("verification") or {}).get("verdict")
        checks.update({
            "top18_keys": not missing,
            "usage21_keys": not miss_u,
            "reason_in_enum": rr is None or rr in REASON_ENUM,
            "verdict_in_enum": vd in VERDICT_ENUM,
            "verdict_not_null": vd is not None,
            "citation6_keys": all(set(c.keys()) == {"pid", "doc_id", "rank", "score",
                                                   "char_start", "char_end"}
                                  for c in (data.get("citations") or [])),
            "refused_200": True,
        })
        detail = {"refused": data.get("refused"), "reason": rr, "verdict": vd,
                  "n_cit": len(data.get("citations") or []), "p1": usage.get("p1"),
                  "rerank_mode": usage.get("rerank_mode"), "rerank_ms": usage.get("rerank_ms"),
                  "search_ms": (data.get("timings") or {}).get("search_ms"),
                  "gen_ms": (data.get("timings") or {}).get("generate_ms"),
                  "total_ms": (data.get("timings") or {}).get("total_ms"),
                  "ok": data.get("ok"), "k": data.get("k"),
                  "emergency": data.get("emergency"),
                  "emergency_terms": data.get("emergency_terms"),
                  "caveat": data.get("caveat"),
                  "ans_head": (data.get("answer") or "")[:42],
                  "issues_n": len(data.get("issues") or [])}
    else:
        detail = {"code_field": data.get("code"), "message": str(data.get("message"))[:90]}
    rows.append({"name": name, "want": want_code, "code": code, "wall_ms": ms,
                 "checks": checks, "detail": detail, "payload": payload,
                 "raw_keys": sorted(data.keys()) if isinstance(data, dict) else None})
    print("{0:22s} HTTP {1} (want {2}) {4:.1f} ms  {3}".format(
        name, code, want_code, json.dumps(detail, ensure_ascii=False), ms)[:300], flush=True)
    print("      checks: " + json.dumps(checks, ensure_ascii=False), flush=True)

# c12: 非法 UTF-8 请求体（GBK 字节）—— 验 B 上抛那条 U+FFFD 现象
q = "中医正骨的方法"
body = json.dumps({"question": q}, ensure_ascii=False).encode("gbk")
p = subprocess.run(["curl", "-4", "-s", "-m", "300", "-o", "-", "-w", "\n__HTTP__%{http_code}",
                    "-X", "POST", URL, "-H", "Content-Type: application/json",
                    "--data-binary", "@-"], input=body, capture_output=True)
out = p.stdout.decode("utf-8", "replace")
i = out.rfind("\n__HTTP__")
code = int(out[i + 9:]) if i >= 0 else -1
try:
    d12 = json.loads(out[:i])
except ValueError:
    d12 = {"__unparsed__": out[:200]}
u = d12.get("usage") or {}
print("c12_gbk_bytes        HTTP {0} echo_question={1!r} refused={2} reason={3} top1_cite={4}".format(
    code, (d12.get("question") or "")[:14], d12.get("refused"), d12.get("refuse_reason"),
    (d12.get("citations") or [{}])[0].get("pid") if d12.get("citations") else None), flush=True)
rows.append({"name": "c12_gbk_bytes", "code": code, "detail": {
    "echo": d12.get("question"), "refused": d12.get("refused"),
    "reason": d12.get("refuse_reason"), "p1": u.get("p1")}})

with open(RAW, "w", encoding="utf-8") as f:
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")

bad = [r["name"] for r in rows if r.get("want") and r["code"] != r["want"]]
keys_bad = [r["name"] for r in rows if r.get("checks") and not all(r["checks"].values())]
print("\n==== 汇总 ====")
print("状态码不符:", bad or "无")
print("结构不符:", keys_bad or "无")
ans = [r for r in rows if r.get("detail", {}).get("refused") is False and "total_ms" in r["detail"]]
ref = [r for r in rows if r.get("detail", {}).get("refused") is True]
print("作答 {0} 发／拒答 {1} 发".format(len(ans), len(ref)))
if ans:
    print("作答 total_ms（含冷启动 c05）:", [a["detail"]["total_ms"] for a in ans])
    print("warm total_ms (c06):", [a["detail"]["total_ms"] for a in ans if a["name"] == "c06_warm_answer"])
print("落盘", RAW)
