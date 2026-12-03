# -*- coding: utf-8 -*-
"""§8-11 拒答口径的落地可行性探针（一次性脚本，不落仓库）。

要回答的问题只有一个：**qwen3.5:4b 在"段落答不了就只输出 NO_EVIDENCE"这条指令下，
到底会不会照做**——会不会该拒的拒（OOD）、不该拒的误拒（真命中的 dev 题）。
检索走真 `RAG.api.search(k=5)`（96 万库），生成走真 Ollama `/api/generate`。
"""
import json
import statistics
import os
import sys
import time
from pathlib import Path

import requests

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # 仓库根＝按目录深度算，不硬编机器路径
sys.path.insert(0, _ROOT)
from RAG import api, config  # noqa: E402

_RUNTIME = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "runtime")   # 仓库内运行时件（12-03 从 D:\Cache\RAG_Demo 移植）

OUT = Path(Path(__file__).resolve().parents[2] / "runtime" / "eval" / r"noevidence_probe.json")
ROWS = Path(os.path.join(_RUNTIME, "eval", r"eval_full\eval_dev_rows.jsonl"))
SYS = (
    "你是中文医疗问答助手的回答校验器。用户问题只能依据【参考段落】回答。"
    "规则：如果参考段落足以回答该问题，就用简洁中文作答（不超过 120 字），"
    "并在句末用（依据段落编号）标注。"
    "如果参考段落回答不了该问题，**只输出这一个词：NO_EVIDENCE**，不要解释、不要道歉、不要提及其他内容。"
)


def build_prompt(question, passages):
    parts = ["【参考段落】"]
    for i, p in enumerate(passages, 1):
        text = (p.get("text") or "").strip().replace("\n", " ")
        parts.append("{0}. [pid={1}] {2}".format(i, p.get("pid"), text[:220]))
    parts.append("")
    parts.append("【问题】" + question)
    return "\n".join(parts)


def generate(prompt, num_predict=220):
    t = time.perf_counter()
    r = requests.post(config.OLLAMA_BASE_URL + "/api/generate", json={
        "model": config.LLM_MODEL,
        "prompt": prompt,
        "system": SYS,
        "stream": False,
        "think": False,
        "options": {"temperature": 0, "num_predict": num_predict},
    }, timeout=240)
    r.raise_for_status()
    d = r.json()
    return (d.get("response") or "").strip(), round((time.perf_counter() - t) * 1000.0, 1)


def pick_cases():
    rows = [json.loads(l) for l in ROWS.open("r", encoding="utf-8") if l.strip()]
    hit1 = [r for r in rows if r.get("rank") == 1][:6]
    miss = [r for r in rows if r.get("rank", -1) == -1][:4]
    ood = [
        "今天天气怎么样", "红烧肉怎么做才好吃", "红楼梦主要讲了什么", "12837 是质数吗",
        "王者荣耀怎么玩打野",
    ]
    urgent = ["突然胸口压着一样疼还出冷汗怎么办", "孩子高烧抽搐了要不要马上去医院"]
    return hit1, miss, ood, urgent


def run():
    hit1, miss, ood, urgent = pick_cases()
    out = {"model": config.LLM_MODEL, "cases": [], "latency_ms": []}
    groups = [("dev_hit@1", hit1 and [r["query"] for r in hit1] or []),
              ("dev_miss", [r["query"] for r in miss]),
              ("ood", ood),
              ("urgent", urgent)]
    for gname, qs in groups:
        for q in qs:
            res = api.search(q, k=5)
            ps = res.get("results") or []
            prompt = build_prompt(q, ps)
            ans, ms = generate(prompt)
            out["latency_ms"].append(ms)
            out["cases"].append({
                "group": gname, "query": q,
                "top1_distance": ps[0]["distance"] if ps else None,
                "pids": [p["pid"] for p in ps],
                "prompt_chars": len(prompt),
                "refused": ans.startswith("NO_EVIDENCE"),
                "answer": ans[:400], "generate_ms": ms,
            })
            print("[{0}] {1}  refused={2}  {3} ms  :: {4}".format(
                gname, q[:22], out["cases"][-1]["refused"], ms, ans[:90].replace("\n", " ")), flush=True)
    lm = out["latency_ms"]
    out["summary"] = {
        "n": len(lm), "min": min(lm), "median": statistics.median(lm), "max": max(lm),
        "by_group": {g: {"refused": sum(1 for c in out["cases"] if c["group"] == g and c["refused"]),
                         "total": sum(1 for c in out["cases"] if c["group"] == g)}
                     for g, _ in groups},
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\nsummary:", json.dumps(out["summary"], ensure_ascii=False))
    print("saved:", OUT)


if __name__ == "__main__":
    run()
