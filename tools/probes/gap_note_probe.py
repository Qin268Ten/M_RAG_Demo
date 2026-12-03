# -*- coding: utf-8 -*-
"""探针：支撑校验是不是被分支提示词自己写的「依据不足：…」吓死的？

做法（同尺配对，只差那句缺口声明）：
  1. 从 `grade_pack.json` 取出被 `unsupported_by_evidence` 拒掉的题的 `cited_pids` ＋段落原文，
     用**生产函数** `RAG.answer.build_prompt()` 重建 user prompt（出处＝`RAG/answer.py:205` 起，
     段落序＝citations 序，`_passage_text` 自带 160 字裁断）；
  2. **对照组**：原文草稿进校验 ⇒ 必须复现 UNSUPPORTED（否则我这个重建的 prompt 不算同一把尺，作废）；
  3. **实验组**：只把「依据不足：…」「段落X与段落Y不一致…」两句剥掉，其它一字不动，再进校验。
系统提示词与 `num_predict` 一律取生产值（`VERIFY_SYS`／`ANSWER_VERIFY_NUM_PREDICT`＝`RAG/answer.py:103`、
`RAG/config.py:148`）。**只读 `RAG/`，一行不改。**
"""
import io
import json
import re
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # 仓库根＝按目录深度算，不硬编机器路径
sys.path.insert(0, _ROOT)
from RAG import api, answer, config, generation   # noqa: E402
from pathlib import Path

pk = json.load(io.open(Path(__file__).resolve().parents[2] / "runtime" / "eval" / r"exam\grade_pack.json", encoding="utf-8"))["pack"]
cands = [p for p in pk if p.get("reason") == "unsupported_by_evidence" and p.get("draft")]
print("待测 UNSUPPORTED 题数 %d｜VERIFY_SYS 长度 %d 字｜num_predict %d" % (
    len(cands), len(answer.VERIFY_SYS), config.ANSWER_VERIFY_NUM_PREDICT))

CUT = re.compile(u"\n*\s*(?:依据不足|缺口)[:：][^\n]*|段落\s*[\d、,，]+\s*(?:与|和)\s*段落\s*[\d、,，]*\s*不一致[:：]?[^\n]*")


def verdict(text, prompt):
    g = generation.generate(prompt + "\n\n【候选答案】" + text.strip(),
                            system=answer.VERIFY_SYS,
                            num_predict=config.ANSWER_VERIFY_NUM_PREDICT)
    return answer.parse_verdict(g.get("text")), (g.get("text") or "").strip()[:16]


ok_ctrl = 0
flips = []
for p in cands:
    results = [{"pid": pid, "text": (p["cited_texts"] or {}).get(pid, "")} for pid in (p["cited_pids"] or [])]
    prompt, injected = answer.build_prompt(p["query"], results)
    if not injected:
        print("  %s 无段可建，跳过" % p["id"])
        continue
    v1, t1 = verdict(p["draft"], prompt)
    stripped = CUT.sub("", p["draft"]).strip()
    same = stripped == p["draft"].strip()
    v2, t2 = verdict(stripped, prompt)
    ctrl_ok = (v1 == "UNSUPPORTED")
    ok_ctrl += int(ctrl_ok)
    print("  %-8s 段%2d｜对照=%s%s｜去缺口=%s｜字数 %d→%d%s" % (
        p["id"], len(injected), v1, "" if ctrl_ok else "（**对照不复现，作废**）", v2,
        len(p["draft"]), len(stripped), "｜措辞未变" if same else ""))
    if ctrl_ok and v2 == "SUPPORTED":
        flips.append(p["id"])

print("\n对照复现 UNSUPPORTED %d/%d" % (ok_ctrl, len(cands)))
print("剥掉「依据不足」那句后翻成 SUPPORTED：%d 题 %s" % (len(flips), flips))
