# -*- coding: utf-8 -*-
"""§8-11 拒答阈值可标定性分析（一次性探针，产物只落 D:\\Cache，不写仓库）。

两段：
  A) 离线：用昨天全量 dev 1,000 题的 eval_dev_rows.jsonl，按金标 rank 分组看 top1_distance 分布。
  B) 活体：20 条明显无关（OOD）问句走真检索，拿它们的 top1_distance，与 in-domain 对照。
关键问题只有一个：**miss 的题与 OOD 的题，在 top1_distance 上分不分得开**。
分不开＝阈值路线（§8-11 路①）不可行，只能走 LLM 判相关或"低相关改口"。
"""
import json
import os
import sys
from pathlib import Path

_RUNTIME = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "runtime")   # 仓库内运行时件（12-03 从 D:\Cache\RAG_Demo 移植）

ROWS = Path(os.path.join(_RUNTIME, "eval", r"eval_full\eval_dev_rows.jsonl"))
OUT = Path(Path(__file__).resolve().parents[2] / "runtime" / "eval" / r"threshold_probe.json")

OOD = [
    "今天天气怎么样", "帮我写一封请假邮件", "明天几点了", "python 怎么读 json 文件",
    "红烧肉怎么做才好吃", "红楼梦主要讲了什么", "这只股票能不能买", "王者荣耀怎么玩打野",
    "我想去健身房练背", "轮胎气压打多少合适", "心情不好怎么办", "考研和找工作选哪个",
    "12837 是质数吗", "how to say hello in english", "笔记本电脑推荐",
    "驾照科目二怎么过", "空调不制冷是什么原因", "房子首付不够能贷款吗", "猫不吃猫粮怎么办",
    "120",
]


def pct(vals, q):
    if not vals:
        return None
    s = sorted(vals)
    i = min(len(s) - 1, int(round(q / 100.0 * (len(s) - 1))))
    return round(s[i], 6)


def main():
    groups = {}
    with ROWS.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            d = r.get("top1_distance")
            rank = r.get("rank")
            if d is None:
                continue
            if rank == 1:
                g = "hit@1"
            elif rank is not None and 2 <= rank <= 10:
                g = "hit@2-10"
            elif rank is not None and 11 <= rank <= 20:
                g = "hit@11-20"
            else:
                g = "miss@20"
            groups.setdefault(g, []).append(float(d))

    off = {g: {"n": len(v), "p05": pct(v, 5), "p25": pct(v, 25), "median": pct(v, 50),
               "p75": pct(v, 75), "p95": pct(v, 95), "max": round(max(v), 6)}
           for g, v in groups.items()}

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # 仓库根＝按目录深度算，不硬编机器路径
    from RAG import api  # noqa: E402

    ood = []
    for q in OOD:
        res = api.search(q, k=10)  # 默认 collection=medical_full
        rs = res.get("results") or []
        ood.append({"query": q, "ok": res.get("ok"), "n": len(rs),
                    "top1_distance": rs[0]["distance"] if rs else None,
                    "top1_score": rs[0]["score"] if rs else None,
                    "top1_pid": rs[0]["pid"] if rs else None})

    od = [x["top1_distance"] for x in ood if x["top1_distance"] is not None]
    ood_summary = {"n": len(od), "p05": pct(od, 5), "median": pct(od, 50), "p95": pct(od, 95),
                   "min": round(min(od), 6), "max": round(max(od), 6)}

    # 扫阈值：T 越大越宽松（拒得少）。报每档「误拒 in-domain」与「放过 OOD」
    cand = sorted(set([round(v, 3) for v in (od + [x for g in groups.values() for x in g])] ))
    sweep = []
    for T in [round(0.10 + 0.02 * i, 3) for i in range(30)]:
        id_refused = sum(1 for v in groups.get("hit@1", []) + groups.get("hit@2-10", [])
                         + groups.get("hit@11-20", []) if v > T)
        id_total = len(groups.get("hit@1", [])) + len(groups.get("hit@2-10", [])) + len(groups.get("hit@11-20", []))
        miss_refused = sum(1 for v in groups.get("miss@20", []) if v > T)
        ood_refused = sum(1 for v in od if v > T)
        sweep.append({"threshold_distance": T, "score_eq": round(1.0 - T, 3),
                      "refused_indomain_hits_pct": round(100.0 * id_refused / max(1, id_total), 2),
                      "caught_miss_pct": round(100.0 * miss_refused / max(1, len(groups.get("miss@20", []))), 2),
                      "caught_ood_pct": round(100.0 * ood_refused / max(1, len(od)), 2)})

    out = {"offline_groups_top1_distance": off, "ood_rows": ood, "ood_summary": ood_summary,
           "threshold_sweep": sweep,
           "separation_check": {
               "worst_indomain_hit_top1_distance": round(min(groups.get("hit@1", []) + groups.get("hit@2-10", [])), 6),
               "best_ood_top1_distance": round(min(od), 6),
               "gap_exists": bool(min(groups.get("hit@1", []) + groups.get("hit@2-10", [])) < min(od)),
           }}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"offline": off, "ood": ood_summary, "sep": out["separation_check"]},
                     ensure_ascii=False, indent=1))
    print("\n--- sweep（threshold / 误拒有金标题% / 抓住miss% / 抓住OOD%）")
    for s in sweep[::3]:
        print("{0}  score={1}  refused_indomain={2}%  caught_miss={3}%  caught_ood={4}%".format(
            s["threshold_distance"], s["score_eq"], s["refused_indomain_hits_pct"],
            s["caught_miss_pct"], s["caught_ood_pct"]))
    print("\n--- 20 条 OOD 明细")
    for x in ood:
        print("  dist={0}  score={1}  {2}".format(x["top1_distance"], x["top1_score"], x["query"]))
    print("saved:", OUT)


if __name__ == "__main__":
    main()
