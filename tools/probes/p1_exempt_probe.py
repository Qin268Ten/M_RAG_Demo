# -*- coding: utf-8 -*-
"""探针：`p1` 判据加一条"高 `logit_max` 豁免"能不能只放行"证据强但被摊薄"的题（2026-12-03，任务 C-10 第 3 项）。

**问什么**
第 2.5 层现在只看 `p1 = softmax(池内 100 条重排 logits).max()`。`p1` 量的是**证据集中度**，
不是"证据强不强"：池里并列第一的强相关段落越多，概率越被摊薄 ⇒ 语料里答案又多又齐的常见问题
（「糖尿病有什么症状」`p1=0.1412`／`lmax=6.0992`）反而被打到阈值以下，而同义句
（「糖尿病的症状有哪些」`p1=0.2498`）却放行。本探针问：**用池内最大 logit 当"确有强证据"的旁证，
在 `p1 < θ_p1` 时给它一次豁免，能救回多少误杀、代价是放走多少本该拒的题？**

**判据怎么算才算可证伪**
1. 数据源＝`runtime/eval/c6_accept/b1_rows.jsonl`（n=1,000 全量 dev，batch=1、池深 100，每题存了
   完整池分数）⇒ 全程**离线**，不开 Chroma、不打 Ollama，任何人可重跑。
2. **先自证读法一致**：用存盘 `scores` 现算 `softmax(scores).max()` 与存盘 `p1` 逐行比，
   要求 1,000 行全部 `|Δ| < 1e-4`（实测中位 0／最大 ~1e-5，差值来自她存盘把分数 round 到 4 位）。
   对不上就说明我把 `p1` 读错了 ⇒ 后面所有结论作废，脚本会直接 FAIL 退出。
3. 定义（与 `AGENTS.md` §8 第 17 条、`docs/PARAM_CHANGELOG.md` 09:5x/11:0x 两行同口径）：
   * **可及**＝金标进了 25 槽 RRF 注入集（`rrf_hit == 1`），实测 **507/1,000**；
   * **误杀可及**＝可及题里被拒的（这些是真丢掉的可用答案）；
   * **拦住未命中**＝不可及题里被拒的（这些是拒答召回的来源，目标 ≥70%）。
4. 规则对照：基线 `拒 ⟺ p1 < 0.1573`；候选 `拒 ⟺ p1 < 0.1573 且 logit_max < θ`，
   θ ∈ {inf(＝永不拒＝上界), 8, 6.5, 6, 5.5, 5, 4.5, 4, 3.5, 3}。每档报三件事：误杀可及题数／比例、
   拦住未命中题数／比例、**兑换率**＝每救回 1 题误杀要放走几题本该拒的（>1 就要犹豫，越大越不划算）。
5. 在线侧只做**落点核对**（不重跑模型）：14 发 `lmax` 来自总汇报者关闸实测（`RAG_DEMO_ANSWER_P1_MIN=0`），
   看 θ=6.0 是否恰好把"糖尿病／高血压"那类切在外面、把 8 道 dev 误杀与 `感冒了怎么办` 留在里面。

**产物落哪**
`runtime/eval/p1_exempt/p1_exempt_r{N}.json`（轮次自增、**绝不原地覆写**，AGENTS §9 血缘条）；
摘要内嵌两个输入文件的 `sha256`＋字节数＋mtime（写盘时算，不许手填）。
在线 14 发那行文件需先拷进 `runtime/eval/p1_exempt/p1off_rows_copied_r1.jsonl`（脚本里**不出现**
仓库外绝对路径，缺了就如实写 `online_rows: absent`）。

跑法：`python -X utf8 tools/probes/p1_exempt_probe.py`
"""
from __future__ import annotations

import hashlib
import json
import math
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve()
ROOT = HERE.parents[2]                      # tools/probes/x.py → 仓库根（禁止硬编机器路径）
sys.path.insert(0, str(ROOT))
from RAG import config                       # noqa: E402  只要阈值与 runtime 路径，不开库不联网

EVAL = config.RUNTIME_DIR / "eval"
B1 = EVAL / "c6_accept" / "b1_rows.jsonl"
ONLINE = EVAL / "p1_exempt" / "p1off_rows_copied_r1.jsonl"
OUTDIR = EVAL / "p1_exempt"
THS = (float("inf"), 8.0, 6.5, 6.0, 5.5, 5.0, 4.5, 4.0, 3.5, 3.0)
TH_P1 = float(config.ANSWER_REFUSE_P1_BELOW)


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for blk in iter(lambda: fh.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def next_round(prefix: str) -> Path:
    n = 1
    while (OUTDIR / "{0}_r{1}.json".format(prefix, n)).exists():
        n += 1
    return OUTDIR / "{0}_r{1}.json".format(prefix, n)


def softmax_max(vals):
    if not vals:
        return None
    m = max(vals)
    ex = [math.exp(v - m) for v in vals]
    s = sum(ex)
    return max(ex) / s if s else None


def main() -> int:
    if not B1.exists():
        print("FAIL 找不到 {0}（b1_rows.jsonl 不在＝无法离线复算，别拿摘要数字当结论）".format(B1))
        return 1
    rows = [json.loads(l) for l in B1.open("r", encoding="utf-8") if l.strip()]
    print("读入 {0} 行".format(len(rows)))

    deltas, recs = [], []
    for r in rows:
        sc = r.get("scores")
        if not isinstance(sc, list):
            sc = []
        vals = [float(v) for v in sc if isinstance(v, (int, float))]
        p1_now = softmax_max(vals)
        p1_stored = float(r["p1"]) if r.get("p1") not in (None, "") else None
        if p1_now is not None and p1_stored is not None:
            deltas.append(abs(p1_now - p1_stored))
        recs.append({"qid": str(r.get("qid")), "p1": p1_stored,
                     "lmax": max(vals) if vals else None,
                     "reachable": int(r.get("rrf_hit") or 0) == 1})
    mad = max(deltas) if deltas else None
    selfcheck = {"n_rows": len(rows), "n_p1_compared": len(deltas),
                 "p1_delta_median": round(statistics.median(deltas), 8) if deltas else None,
                 "p1_delta_max": mad,
                 "verdict": "MATCH" if (mad is not None and mad < 1e-4) else "MISMATCH＝读法不一致，结论作废"}
    print("自证读法：比对 {0} 行｜Δ 中位 {1}／最大 {2} ⇒ {3}".format(
        selfcheck["n_p1_compared"], selfcheck["p1_delta_median"], selfcheck["p1_delta_max"],
        selfcheck["verdict"]))
    if selfcheck["verdict"] != "MATCH":
        print("FAIL softmax 复算与存盘 `p1` 对不上 ⇒ 后面的 θ 扫描没有意义")
        return 1

    reach = [x for x in recs if x["reachable"] and x["p1"] is not None]
    unre = [x for x in recs if (not x["reachable"]) and x["p1"] is not None]

    def rule(x, th):
        return x["p1"] < TH_P1 and (x["lmax"] is None or x["lmax"] < th)   # 缺 lmax ⇒ 不豁免

    base_fk = sum(1 for x in reach if x["p1"] < TH_P1)
    base_ca = sum(1 for x in unre if x["p1"] < TH_P1)
    sweep = []
    for th in THS:
        fk = sum(1 for x in reach if rule(x, th))
        ca = sum(1 for x in unre if rule(x, th))
        sweep.append({"theta": (None if math.isinf(th) else th),
                      "false_kill_reachable": fk,
                      "false_kill_pct": round(100.0 * fk / len(reach), 2) if reach else None,
                      "caught_unreachable": ca,
                      "catch_pct": round(100.0 * ca / len(unre), 2) if unre else None,
                      "rescued_vs_baseline": base_fk - fk,
                      "released_vs_baseline": base_ca - ca,
                      "exchange_rate": (round(float(base_ca - ca) / float(base_fk - fk), 2)
                                        if (base_fk - fk) > 0 else None)})
    print("\n分母：可及 {0}／不可及 {1}｜基线（θ=0＝等价现规则）误杀 {2}（{3}%）拦住 {4}（{5}%）".format(
        len(reach), len(unre), base_fk, round(100.0 * base_fk / len(reach), 1),
        base_ca, round(100.0 * base_ca / len(unre), 1)))
    print("\nθ（logit_max 豁免线）扫描｜拒 ⟺ p1<{0} 且 lmax<θ".format(TH_P1))
    for s in sweep:
        print("  θ={0:<6} 误杀 {1:>3}/{2}＝{3:>5}%（{4:+d}）｜拦住 {5:>3}/{6}＝{7:>5}%（{8:+d}）｜兑换率 {9}".format(
            "inf" if s["theta"] is None else "{0:g}".format(s["theta"]),
            s["false_kill_reachable"], len(reach), s["false_kill_pct"], -s["rescued_vs_baseline"],
            s["caught_unreachable"], len(unre), s["catch_pct"], -s["released_vs_baseline"],
            s["exchange_rate"] if s["exchange_rate"] is not None else "—（没救回题）"))

    online = {"status": "absent", "path": str(ONLINE.relative_to(config.RUNTIME_DIR))}
    if ONLINE.exists():
        orows = [json.loads(l) for l in ONLINE.open("r", encoding="utf-8") if l.strip()]
        online = {"status": "read", "n": len(orows),
                  "rows": [{"tag": o.get("tag"), "query": o.get("query"), "p1": o.get("p1"),
                            "lmax": o.get("lmax") if "lmax" in o else o.get("logit_max"),
                            "refused_offline_run": o.get("refused"), "verdict": o.get("verdict")}
                           for o in orows]}
        over = [r for r in online["rows"] if isinstance(r.get("lmax"), (int, float)) and r["lmax"] >= 6.0]
        under = [r for r in online["rows"] if isinstance(r.get("lmax"), (int, float)) and r["lmax"] < 6.0]
        online["theta6_split"] = {"ge6": [r["query"] for r in over], "lt6": [r["query"] for r in under]}
        print("\n在线 14 发落点：θ=6.0 之上 {0} 发／之下 {1} 发".format(len(over), len(under)))
        for r in online["rows"]:
            print("   lmax={0} p1={1} verdict={2}｜{3}｜{4}".format(
                r.get("lmax"), r.get("p1"), r.get("verdict"), r.get("tag"), r.get("query")))
    else:
        print("\n在线 14 发文件不在（{0}）⇒ 该项标 absent，不编数".format(ONLINE.name))

    OUTDIR.mkdir(parents=True, exist_ok=True)
    out = next_round("p1_exempt")
    payload = {"question": "高 logit_max 豁免能否只放行『证据强但被摊薄』的题",
               "th_p1": TH_P1, "selfcheck_p1_recompute": selfcheck,
               "denominators": {"reachable": len(reach), "unreachable": len(unre),
                                "definition_reachable": "rrf_hit==1（金标进 25 槽 RRF 注入集）"},
               "baseline": {"false_kill_reachable": base_fk,
                            "false_kill_pct": round(100.0 * base_fk / len(reach), 2),
                            "caught_unreachable": base_ca,
                            "catch_pct": round(100.0 * base_ca / len(unre), 2)},
               "theta_sweep": sweep, "online_rows": online,
               "closed_alternative": ("『合并近重复再算 p1』已量并关闭：每题平均只并掉 1.2 段、"
                                      "误杀 111→108、重标后阈值 0.1573→0.1589 误杀仍 21.7% ⇒ 不是杠杆"),
               "lineage": {"b1_rows.jsonl": {"sha256": sha256_of(B1), "bytes": B1.stat().st_size,
                                             "mtime": time.strftime("%Y-%m-%d %H:%M:%S",
                                                                    time.localtime(B1.stat().st_mtime))}},
               "generated_at": time.strftime("%Y-%m-%d %H:%M:%S")}
    if ONLINE.exists():
        payload["lineage"][ONLINE.name] = {"sha256": sha256_of(ONLINE), "bytes": ONLINE.stat().st_size}
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n落盘 {0}（血缘含 {1} 个输入文件 sha256）".format(out, len(payload["lineage"])))
    pick = [s for s in sweep if s["theta"] == 6.0]
    if pick:
        s = pick[0]
        print("选定 θ=6.0 ⇒ 误杀 {0}/{1}＝{2}%（基线 {3}）｜拦住 {4}＝{5}%（基线 {6}）".format(
            s["false_kill_reachable"], len(reach), s["false_kill_pct"], base_fk,
            s["caught_unreachable"], s["catch_pct"], base_ca))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
