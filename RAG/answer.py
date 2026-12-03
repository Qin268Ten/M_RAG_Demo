"""问答（区域 C 内部模块）：一次检索 +（可选）重排融合选段 + 草稿生成 + 第二发支撑校验 ⇒ 总结输出。

**层序（2026-12-03 任务 C-6 之后）**：急症 → 粗闸（省钱）→ **重排 + RRF 选段 + `p1`（第 2.5 层）** →
模型自判 `NO_EVIDENCE` → 支撑校验 → 降级提示。探针出处见 `RAG/config.py` 的重排段注释与
`D:\Cache\RAG_Demo\rerank_probe\`；顺序与分工都是定案，别自创、也别把任何一层当"可选"。
1. **省钱粗闸**（`top1_score < ANSWER_SIM_GATE(0.60)`）：命中就**连重排都不跑**（`generate_ms=0`、
   `raw_answer=None`）。它**不是判据**——实测最近的一条 OOD top1 距离 0.2065（score 0.7935）比 65.2%
   的 rank1 命中题还近，抬阈值会误拒 33.4% 真命中；在 dev 1,000 题上也只拦得到 11 题。
1.5 **`p1`（C-6 新增；C-10 起改**双条件**）**＝`softmax(池内重排分).max()`，
   **拒 ⟺ `p1 < ANSWER_REFUSE_P1_BELOW(0.1573)` 且 `rr_logit_max < ANSWER_REFUSE_LOGIT_MAX_EXEMPT(6.0)`**
   ⇒ 生成前就拒，`refuse_reason="low_rerank_p1"`（**枚举值不变**，B 层契约里就这一个）。
   为什么要加第二个条件：`p1` 量的是**证据集中度**，池里并列第一的强相关段落越多概率越摊薄 ⇒
   「糖尿病有什么症状」（`p1=0.1412`／`lmax=6.0992`，来源第 1 条就是正确段落）会被误杀，
   同义句「糖尿病的症状有哪些」（`p1=0.2498`）却放行——方向与"该不该答"相反。
   取不到 `rr_logit_max`（None／重排没生效）＝**不豁免**，退回单条件；禁止把 None 当 0。
   它**绑四件事**（池深／temperature=1／int8 分数量纲／当前库＋embedding，见 config 注释），
   语义是"她按 拒答召回＝70% 反解出的分位点"，不是绝对质量线，跨样本迁移有 ±6pp 抖动；
   豁免线 6.0 是**未归一化 logits 的绝对量**、同样不是质量线（`tools/probes/p1_exempt_probe.py`）。
   注入选择同时从"纯余弦 top-k"换成 **RRF(余弦名次, 重排名次) k=30 取 25 槽**——实测买的是**注入召回**
   （n=1,000、池深 100：cos25 命中 482 → RRF 506），**不是判别力**（免费余弦 `best−中位` AUC 0.832 vs
   `p1` 0.835，几乎追平）。`RERANK_ENABLED=False` 或权重缺失 ⇒ 整段退回今天的 cos-k 行为。
2. **草稿自判**：System Prompt 要求"只能依据【参考段落】回答；能答就简洁作答并在句末标
   （依据段落编号）；答不了就**只输出 `NO_EVIDENCE`**"。本模块把它翻成固定话术 `NO_EVIDENCE_TEXT`
   ＝「语料中未找到相关内容」。解析**禁止 `startswith`**（实测脏输出 `依据段落编号：NO_EVIDENCE`）。
   ⚠ **C-6 起改成"标记出现即拒"**：`parse_refusal` 的 `embedded` 形态处理 60–90 字长拒答，
   原来那三条泄漏样本（qid 343／546／33）会把字面 `NO_EVIDENCE` 显示成答案。
   ⚠ **C-10 起"先剥后判"**：答案尾部那两句自我声明（「依据不足：…」／「段落X与段落Y不一致：…」）
   由 `strip_gap_notes()` 只按**行首**剥掉，剥离后的同一份文本才进 `parse_refusal` 与第 3 层校验；
   含 `NO_EVIDENCE` 的行绝不剥，`raw_answer` 保留未剥原稿，剥离句数进 `issues`。
3. **支撑校验**（C-5 新增，`VERIFY_SYS` 第二次调用）：草稿被判为"作答"后再问一次"这答案站得住吗"，
   输出 `SUPPORTED`/`UNSUPPORTED`；`UNSUPPORTED` ⇒ 同样回固定话术，`refuse_reason=
   "unsupported_by_evidence"`。实测（120 题分层）r1 桶 **0 误杀**、35 道 UNSUPPORTED 中 **18 道是净拦下
   的真无据作答**（含 qid 409 编造禁忌、qid 754 跨部位移植），确认误杀 1 例（qid 719）。
   ⚠ 它**降低**无据作答、不消除：SUPPORTED 桶仍有 20/78 字面覆盖度 <15%，miss 桶 18 题被放行。
4. **降级提示**（`top1_score < ANSWER_CAVEAT_BELOW(0.70)` 且肯答 ⇒ `caveat="low_confidence"`）：
   探针实测 dev miss 的 4 题有 3 题在没检索到金标时照样编出看着合理的答案 ⇒ 模型自判保护不了
   "没查到"，只能由前端挂"参考段落相关度较低"。实测该带覆盖 310/1000 题（横幅约 1/3 频率）。

**规矩（C-5 定死、C-6 重申）：拒答措辞只作 issue 记录、绝不作判据。**实测 113 道"作答"草稿里有 19 道
（16.8%）其实是"参考段落未提及……无法回答"这种长拒答——但**不许靠抬 `REFUSE_RESIDUE_MAX=20` 解决**
（会把 qid 343 那种"先给结论再说明依据不足"的正解误杀），C-6 的解法是"含标记即拒"（上面第 2 层），
**没标记**的纯措辞长拒答仍然只记 issue，最终由第三层那次校验调用定夺。

**优先级是格状的，不来回翻**：解析器已判拒（clean/dirty）的，校验层**只能记录、不能翻案成作答**；
校验层只允许把"作答"改成"拒答"。这样同一个草稿不会既被解析器拒、又被校验救回，对外行为可预测。

**急症先判、拒答后判**（第 12 条）：急症判定只依赖问句本身，所以放在检索之前；这样即便检索或生成
抛异常，`emergency` 也已算出（异常对象上会带上它，见 `_attach`）。实测「突然胸口压着一样疼还出
冷汗怎么办」在 k=5 下会被判 `NO_EVIDENCE`——若顺序反过来，急症问句就只剩一句"没找到相关内容"。

口径继承 `search()`：`ok=True` ＝通路跑通（**拒答也算跑通**，此时 `refused=True`）；`ok=False` ＝
检索层根本没跑通。`EmbeddingError` / `GenerationError` **原样上抛**（B 层映射 503），不在这里兜——
校验那一发失败同样上抛，因为"校验没跑成"绝不能被读成"校验通过"。
"""
from __future__ import annotations

import re
import time
from typing import Any, Dict, List, Optional, Tuple

from . import config, embedding, emergency, generation, purity, rerank, retrieval

__all__ = ["answer", "parse_refusal", "parse_verdict", "build_prompt", "citations_of",
           "select_passages", "NO_EVIDENCE_TOKEN", "NO_EVIDENCE_TEXT", "SYSTEM_PROMPT", "VERIFY_SYS",
           "REFUSAL_WORDS", "CTX_LIMIT_TOKENS",
           # C-8 新增导出：A/B 与自检要能在**不改文件**的前提下切两版提示词（`RERANK_PRUNE_ENABLED` 同理）
           "SYSTEM_PROMPT_LEGACY", "active_system_prompt",
           # C-10 新增导出：剥离函数要能被探针直接单测（`tools/probes/` 里那条"剥完仍能判出 3 类残留"）
           "strip_gap_notes"]

NO_EVIDENCE_TOKEN = "NO_EVIDENCE"
NO_EVIDENCE_TEXT = "语料中未找到相关内容"
CAVEAT_LOW_CONFIDENCE = "low_confidence"

# refuse_reason 的全部取值（B 层若要按原因分叉，只认这六个字符串；C-5 加了第六个）
REASON_GATE = "low_similarity_gate"        # 粗筛拦下，未调模型
REASON_MODEL = "model_no_evidence"         # 模型自判答不了
REASON_NO_RESULTS = "no_results"           # 检索没返回任何段落
REASON_SEARCH_NOT_OK = "search_not_ok"     # 有段落但检索层判 ok=false（元数据与索引脱钩）
REASON_EMPTY = "empty_generation"          # 模型返回空文本（异常，不是"没查到"）
REASON_UNSUPPORTED = "unsupported_by_evidence"   # C-5：支撑校验判 UNSUPPORTED（作答被第二发推翻）
REASON_LOW_P1 = "low_rerank_p1"                  # C-6：第 2.5 层——题内归一化量 `p1` 低于阈值，生成前就拒

# ── C-8 第 1 项：把"答不了"与"证据不够/互相矛盾"写成**两条互斥分支** ──
# ⚠ 不能把用户要的那句直接追加到旧提示词后面。旧版只有一条出口（「答不了就只输出 NO_EVIDENCE」），
# 叠加「请明确指出矛盾/不足」会把拒答从"输出一个标记"诱导成"写一段解释性拒答"——那正是 12-02
# 量到的 16.8% 长拒答问题（`REFUSE_RESIDUE_MAX=20` 挡不住：它是拒答措辞、不是残留），会直接威胁
# "拒答召回 ≥70%"那根线。所以两条出口必须**互斥且各自有明确的输出形态**：
#   分支一（完全答不了）⇒ 只输出 `NO_EVIDENCE`，不许解释；
#   分支二（部分不足／段间矛盾）⇒ **照常作答**，但要点名"哪几句缺依据／哪几条段落互相打架"，
#          且**不得出现 `NO_EVIDENCE` 字样**（否则 `parse_refusal()` 的"出现即拒"会把整题判死，
#          分支二就白写了）。
# 两分支的分工也就是两层判据的分工：分支一喂第 4 层（自判 NO_EVIDENCE），分支二喂第 5 层（支撑校验）。
SYSTEM_PROMPT_LEGACY = (
    "你是中文医疗问答助手的回答校验器。用户问题只能依据【参考段落】回答。"
    "规则：如果参考段落足以回答该问题，就用简洁中文作答（不超过 120 字），"
    "并在句末用（依据段落编号）标注。"
    "如果参考段落回答不了该问题，**只输出这一个词：NO_EVIDENCE**，不要解释、不要道歉、不要提及其他内容。"
)
SYSTEM_PROMPT = (
    "你是中文医疗问答助手的回答校验器。用户问题只能依据【参考段落】回答，禁止使用段落之外的知识。"
    "按以下两种情况**二选一**处理，不许混合："
    "一、参考段落完全答不了这个问题 ⇒ **只输出这一个词：NO_EVIDENCE**，不要解释、不要道歉、不要提及其他内容。"
    "二、段落能回答，但其中有说法找不到依据、或不同段落之间互相矛盾 ⇒ 照常直接作答（不超过 120 字），"
    "并在答案末尾另起一行写缺口：「依据不足：…」，有冲突再加一句「段落X与段落Y不一致：…」；"
    "每类至多一句。**不要复述本条规则本身**（例如「参考段落能回答，但…」这类条件句不是答案内容），"
    "这种情形**不得输出 NO_EVIDENCE 字样**，也不要用「无法回答该问题」整段推回去。"
    "能答的部分照答，缺依据的部分只点出缺口即可。"
    "凡是作答，句末用（依据段落编号）标注你实际用到的段落编号。"
)

# ── 第二发"支撑校验"（C-5）──
# System Prompt **逐字取自总汇报者探针**（`D:\Cache\RAG_Demo\k25_probe\`，120 题实测），改一个
# 字那批结论就迁移不过来，所以它同样必须留在这里而不是散在调用方。
VERIFY_SYS = (
    "你是中文医疗答案校验器。只依据【参考段落】判断【候选答案】是否站得住。"
    "候选答案里每一条医学说法都能在段落里直接找到依据才算支撑；只要有一条找不到，或段落答不了这个问题，"
    "就算不支撑。输出只允许一个英文词：SUPPORTED 或 UNSUPPORTED。不要解释。"
)
VERDICT_SUPPORTED = "SUPPORTED"
VERDICT_UNSUPPORTED = "UNSUPPORTED"
VERDICT_UNPARSED = "unparsed"      # 第二发返回了但不是那两个字 ⇒ **按作答放行**并记 issue
VERDICT_SKIPPED = "skipped"        # ANSWER_VERIFY_ENABLED=false
VERDICT_NOT_CALLED = "not_called"  # 走到校验之前就已经拒答（自拒／粗筛／无结果），省一发

# 拒答**措辞**表（只用来记 issue，永不参与判定，见模块文档串的"规矩"）。逐条抄自探针
# `k25_paired.py:REFUSAL_WORDS`，保持两边可对照；实测命中 19/113 道作答草稿。
REFUSAL_WORDS = ("未提及", "未明确", "未提供", "未涉及", "没有提及", "未说明", "无法回答", "无法据此",
                 "不足以", "未能回答", "无法判断", "未直接回答", "并未明确")
_REFUSAL_RE = re.compile("|".join(REFUSAL_WORDS))
_VERDICT_STRIP = re.compile(r"[^a-z]+")

# 纯度自检未过闸的提示**每进程只报一次**（用可变容器省掉 `global`，见 usage 组装处的注释）。
_PURITY_GATE_NOTED = {"done": False}

# 运行时上下文上限（实测 Ollama 0.40.19 对 qwen3.5:4b 自动定的 num_ctx，**不是标称 256K**）。
# 改 `OLLAMA_CONTEXT_LENGTH` 要同步改这里——它只进 `usage.ctx_limit` 供运维比对，不参与判定。
CTX_LIMIT_TOKENS = 4096


def parse_verdict(text: Optional[str]) -> str:
    """第二发的输出 → SUPPORTED / UNSUPPORTED / unparsed（**先判 UNSUPPORTED**）。

    顺序是硬的：`"unsupported".find("supported") != -1`——反序会把所有"不支撑"读成"支撑"，
    整层闸当场失效且静默。归一化只留英文字母，所以 "UNSUPPORTED."／" unsupported" 都能命中。
    空输出与乱输出统一成 `unparsed`：**解析失败不许变成拒答**（宁可放行并留 issue）。
    """
    if not text:
        return VERDICT_UNPARSED
    norm = _VERDICT_STRIP.sub("", text.lower())
    if "unsupported" in norm:
        return VERDICT_UNSUPPORTED
    if "supported" in norm:
        return VERDICT_SUPPORTED
    return VERDICT_UNPARSED


def _count_cut_passages(results: List[Dict[str, Any]]) -> int:
    """本次注入里被 `ANSWER_PASSAGE_MAX_CHARS` 裁断的段数（C-5 要求截断不再静默）。"""
    cap = int(config.ANSWER_PASSAGE_MAX_CHARS)
    if cap <= 0:
        return 0
    return sum(1 for r in results if len((r.get("text") or "").strip()) > cap)


# "正文极短"的门限：剥掉标记与标点空白后残留多少字符仍算拒答。实测脏样本
# 「依据段落编号：NO_EVIDENCE」残留 6 字；留到 20 字是为了容下「抱歉，根据参考段落，」这类前缀。
REFUSE_RESIDUE_MAX = 20
_KEEP = re.compile(r"[^0-9a-z一-鿿]+")  # 归一化只留汉字与英数，其余（空白/标点/全角符号）全去掉
_MARKER_KEY = "noevidence"               # NO_EVIDENCE 归一化后的样子（下划线也一起消失）


def _norm(text: str) -> str:
    return _KEEP.sub("", (text or "").lower())


def parse_refusal(text: Optional[str]) -> Tuple[bool, str]:
    """模型文本 → (是否拒答, 形态)。形态 ∈ {"clean","dirty","embedded","answer","empty"}。

    - `clean`：归一化后整段就等于标记（"NO_EVIDENCE。"／"no evidence" 都算）。
    - `dirty`：整段包含标记，且剥掉标记后残留 ≤ `REFUSE_RESIDUE_MAX` 字——模型想拒但把标记拼进了
      句子。**必须当拒答**，否则页面上会出现一句"依据段落编号："当答案。
    - `embedded`（**C-6 新增，出现即拒**）：整段包含标记但正文很长。实测 qid 343／546／33 就是这类
      60–90 字的长拒答（「……因此无法回答该问题。NO_EVIDENCE」），旧口径把 `REFUSE_RESIDUE_MAX=20`
      当判据 ⇒ 它们被读成"作答"、**字面 NO_EVIDENCE 会被显示成答案**。残留长度从此**只用来分辨
      dirty/embedded 两种 issue 文案，不再决定拒不拒**；那个常数本身**不许抬**（抬了就会把
      qid 343 那种"先给结论再说明依据不足"的正解误杀，这是 12-02 定案）。
    - `answer`：整段不含标记。是否"其实说了没依据"由措辞 issue＋第三层校验负责，措辞永不作判据。
    """
    if text is None or not _norm(text):
        return True, "empty"
    norm = _norm(text)
    if norm == _MARKER_KEY:
        return True, "clean"
    if _MARKER_KEY in norm:
        if (len(norm) - len(_MARKER_KEY)) <= REFUSE_RESIDUE_MAX:
            return True, "dirty"
        return True, "embedded"
    return False, "answer"


# C-10 第 2 项：缺口声明只认**行首**这两种形态（`answer.py:93` 分支提示词要求模型写的两句）。
# 刻意不放宽成正文里任意位置出现「依据不足」就删——那会吃掉模型正常的限定词（例：dev493 那句
# 「依据不足：1 岁以内是否完全禁食缺乏统一明确结论（段落 1 与段落 7 不一致：…）」整行是一条声明）。
_GAP_NOTE_RES = (
    re.compile(u"^\\s*[（(【「[\\s]*依据不足\\s*[:：]"),
    re.compile(u"^\\s*[（(【「[\\s]*段落[^：:。\\n]{0,24}?不一致\\s*[:：]"),
)


def strip_gap_notes(text: Optional[str]) -> Tuple[str, int]:
    """剥掉答案里**行首**的「依据不足：…」／「段落X与段落Y不一致：…」整行，返回 (剥离后文本, 剥掉的行数)。

    为什么剥（AGENTS §8-18① ＝任务 C-9 欠的那件事）：分支提示词让模型在答案尾部自报缺口，
    这两句 ① 原样显示在放行答案里（12-03 试卷一 8/100 题）＝用户看到"答案＋我不确定"，
    ② 还会把第④层支撑校验带偏（`tools/probes/gap_note_probe.py`：6 题里 5 题剥掉后从
    UNSUPPORTED 翻回 SUPPORTED）。

    三条硬边界（缺一条就别改这里）：
    1. **含 `NO_EVIDENCE` 标记的行绝不剥**——先剥后判时 `kind=="embedded"`／`"dirty"` 的判定与
       `REFUSE_RESIDUE_MAX=20`（此值不许抬）必须与改动前完全一致，剥掉标记＝把拒答洗成作答。
    2. 剥完若只剩空白 ⇒ **不剥**（宁可在页面上留一句声明，也不给出一条空答案）。
    3. 只动模型生成的文本，**绝不碰语料正文**：`citations` 里的原文来自检索侧，本函数不在那条路上。
    """
    if not text or not config.ANSWER_STRIP_GAP_NOTES:
        return text or "", 0
    lines = text.split("\n")
    kept = []  # type: List[str]
    removed = 0
    for ln in lines:
        if any(rx.match(ln) for rx in _GAP_NOTE_RES):
            if _MARKER_KEY in _norm(ln):          # 边界 1：带标记的行留着，交给 parse_refusal
                kept.append(ln)
                continue
            removed += 1
            continue
        kept.append(ln)
    if not removed:
        return text, 0
    stripped = "\n".join(kept).strip()
    if not stripped:                              # 边界 2：剥空了就不剥
        return text, 0
    return stripped, removed

def _passage_text(result: Dict[str, Any]) -> str:
    text = (result.get("text") or "").strip().replace("\n", " ").replace("\r", " ")
    cap = int(config.ANSWER_PASSAGE_MAX_CHARS)
    if cap > 0 and len(text) > cap:
        text = text[:cap]
    return text


def active_system_prompt() -> str:
    """当前生效的 System Prompt（C-8 两条互斥分支版／12-02 legacy 单出口版）。

    **唯一取值点**：A/B、`usage` 记账、验收脚本都读它，避免"注入用了新版、判据按旧版"这种两套分叉。
    """
    return SYSTEM_PROMPT if config.ANSWER_PROMPT_BRANCHING else SYSTEM_PROMPT_LEGACY


def build_prompt(question: str, results: List[Dict[str, Any]]) -> Tuple[str, List[Dict[str, Any]]]:
    """段落 → 提示词，返回 (prompt, 真正注入的段落列表)。

    编号从 1 起、与 `citations[].rank` 同序，模型输出的"（依据段落编号 3）"才能对上来源。
    超出 `ANSWER_PROMPT_MAX_CHARS` 预算时**从最低名次（最不相干）开始丢段**并同步缩窄返回的段落
    列表——`citations` 必须只描述"模型真看过的段落"，否则前端会挂上模型没读到的来源。
    """
    sys_txt = active_system_prompt()
    note_on = bool(config.ANSWER_PROMPT_TRUNC_NOTE)
    # 告知句最长 ~60 字，先按上限预留（预算是硬约束，见 §5b），否则"加了告知"会把最后一段挤出去。
    fixed = len(sys_txt) + len("【参考段落】") + len("【问题】") + len(question) + (80 if note_on else 8)
    budget = int(config.ANSWER_PROMPT_MAX_CHARS)
    lines = []  # type: List[str]
    injected = []  # type: List[Dict[str, Any]]
    used = fixed
    for idx, r in enumerate(results, 1):
        line = "{0}. [pid={1}] {2}".format(idx, r.get("pid"), _passage_text(r))
        if used + len(line) + 1 > budget:
            break                       # 已按 distance 升序，剩下的是更不相干的尾巴
        used += len(line) + 1
        lines.append(line)
        injected.append(r)
    parts = ["【参考段落】"] + lines
    if note_on:
        # C-8 第 1 项的配套：段落真被裁过时如实说明（今日实测 38 题里 17 题有裁断、最多 11 段）。
        # 不告知 ⇒ 模型会把"这段没写到"读成"资料自相矛盾"，分支二就变成假阳性来源。
        cut_n = _count_cut_passages(injected)
        if cut_n:
            parts.append("（注：其中 {0} 段原文更长，已截断于 {1} 字，未显示部分不代表没有。）".format(
                cut_n, int(config.ANSWER_PASSAGE_MAX_CHARS)))
    parts += ["", "【问题】" + question]
    return "\n".join(parts), injected


def citations_of(results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """来源列表（只含真正注入给模型的段落）。键固定六个，不给前端猜。

    ⚠ **重排分／`rrf_score`／`p1` 一律不进这里**（AGENTS §6 第 2 条：不得把未归一化的 logits 当
    "相关度百分比"渲染）。`score` 仍是余弦相似度，只是它的名次可能不再等于注入序——
    注入序在 `rank`，余弦名次在候选诊断里另算。
    """
    out = []  # type: List[Dict[str, Any]]
    for r in results:
        out.append({
            "pid": r.get("pid"),
            "doc_id": r.get("doc_id"),
            "rank": r.get("rank"),
            "score": r.get("score"),
            "char_start": r.get("char_start"),
            "char_end": r.get("char_end"),
        })
    return out


def select_passages(question: str, pool_rows: List[Dict[str, Any]], slots: int) -> Tuple[
        List[Dict[str, Any]], Dict[str, Any]]:
    """一级余弦候选 → **RRF(余弦名次, 重排名次) 取前 `slots` 槽**；拿不到重排就退回纯余弦。

    返回 `(rows, info)`。`info` 里一定有 `mode`（`"rrf"` 或 `"cos"`）、`p1`、`pool`、`scored`、
    `overlap_cos` 与 `rerank_ms`／`error`，供 `usage` 记账与 issues 落字——**降级必须是显式的**。

    三条硬口径（都来自 2026-12-03 任务 C-6 的实测，改动前请先读 `RAG/rerank.py` 的文档串）：
    1. 名次＝各自排序里的位置（1 起），写成池内下标会静默退化成纯余弦；
    2. 只有真被打分的候选进融合，未打分的不给默认名次；
    3. `RERANK_ENABLED=False` 或权重缺失/打分失败 ⇒ **逐字回到旧的"取余弦前 slots 段"**，
       这样开关只是一次可回退的 A/B，不会把注入集合、prompt 编号、citations 顺序一起改掉。
    """
    info = {"mode": "cos", "p1": None, "p1_n": 0, "pool": len(pool_rows), "scored": 0,
            "overlap_cos": min(slots, len(pool_rows)), "rerank_ms": 0.0, "error": None,
            "rrf_k": int(config.ANSWER_RRF_K),
            # C-8：分布摘要与修剪计数在**所有**返回路径里都存在（没跑重排＝None/0，不是缺键）
            "rr_logit_min": None, "rr_logit_median": None, "rr_logit_max": None, "rr_logit_std": None,
            "pruned": 0, "kept_n": min(slots, len(pool_rows)), "min_keep_fired": False,
            "backfilled": 0}
    if not pool_rows:
        return [], info
    if not config.RERANK_ENABLED:
        # 关关键的是"整条注入路退回今天的 cos-k"，不是"重排报错的降级"——所以这里不留 error 文本。
        info["disabled"] = True
        return list(pool_rows[:slots]), info
    if not rerank.available():
        info["error"] = "权重缺失（{0}）".format(rerank.model_paths()["dir"])
        return list(pool_rows[:slots]), info
    texts = [(r.get("text") or "") for r in pool_rows]
    # 不在这传 batch/max_len/threads：三把尺**只在 `rerank._prepare()` 里解析一次**并随 session 进缓存，
    # 推理时的批形直接取 `st["batch"]`（见 RAG/rerank.py:_prepare 的注释）——避免出现"缓存 key 按 A
    # 批形、实际喂数据按 B 批形"这种两套取值点分叉。
    res = rerank.score_pairs(question, texts)
    info["rerank_ms"] = res["wall_ms"]
    info["error"] = res.get("error")
    if res.get("error"):
        return list(pool_rows[:slots]), info
    fused = rerank.fuse(pool_rows, res["scores"], slots=slots)
    info["scored"] = fused["diag"]["scored"]
    info["excluded_unscored"] = fused["diag"]["excluded_unscored"]
    info["overlap_cos"] = fused["diag"]["cos_overlap"]
    info["pool_used"] = fused["diag"]["pool_in"]
    info["p1"] = rerank.p1_of(res["scores"])
    info["p1_n"] = fused["diag"]["scored"]
    # C-8 第 5 项：整池 logits 的分布摘要。用途**只有一个是监控漂移**——换库／换 embedding／换
    # reranker 都会把 `p1` 阈值弄失效，而这四个量比 `p1` 更早露馅（中位整体上移＝量纲变了，
    # std 塌缩＝区分度没了）。**不是展示分数**（AGENTS §6：分数不许带绝对语义，禁百分制）。
    info.update(rerank.logit_stats(res["scores"]))
    sel = fused["selected"]
    info["pruned"] = 0
    info["kept_n"] = len(sel)
    info["min_keep_fired"] = False
    # C-8 第 2 项：修剪层（默认关）。开了就在 RRF 选段之后再按题内 `p_i` 丢低证据段，
    # 丢完不足 `min_keep` 按分数补回（安全阀）。**注入序不变**（仍按 `rrf_rank`）。
    if config.RERANK_PRUNE_ENABLED:
        pr = rerank.prune(sel)
        info["pruned"] = len(sel) - len(pr["kept"]) + pr["diag"]["backfilled"]
        info["min_keep_fired"] = bool(pr["diag"]["fired"])
        info["backfilled"] = pr["diag"]["backfilled"]
        info["kept_n"] = len(pr["kept"])
        sel = pr["kept"]
    info["mode"] = "rrf"
    return sel, info



def _attach(exc: BaseException, terms: List[str]) -> None:
    """把已判出的急症结果挂到异常对象上再原样上抛。

    为什么：急症问句撞上"Ollama 没起"时，B 层拿到的只是一个 503；丢了 `emergency` 就等于
    在最危险的那类问句上连"请立即就医"都不显示。这里**没有吞异常**（照样 `raise`），只是不
    让安全信息随栈一起消失；B 用 `getattr(exc, "emergency", False)` 取，取不到也不报错。
    """
    try:
        exc.emergency = bool(terms)  # type: ignore[attr-defined]
        exc.emergency_terms = list(terms)  # type: ignore[attr-defined]
        exc.emergency_advice = emergency.ADVICE if terms else None  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001 - 不能因为附带信息把主异常改掉
        pass


def _add_issue(issues: List[str], msg: str) -> None:
    if msg and msg not in issues:
        issues.append(msg)


def _validate(question: Any, k: Any) -> int:
    """参数错误走异常（B 层→400），与 `retrieval._validate` 同口径：这是调用方写错了。"""
    if not isinstance(question, str):
        raise TypeError("question 必须是 str，收到 {0}".format(type(question).__name__))
    if not question.strip():
        raise ValueError("question 是空串/纯空白：没法检索，也不该让模型瞎答")
    if k is None:
        return int(config.ANSWER_K_DEFAULT)
    if isinstance(k, bool) or not isinstance(k, int):
        raise TypeError("k 必须是 int，收到 {0}".format(type(k).__name__))
    if k < 1:
        raise ValueError("k 必须 >= 1，收到 {0}".format(k))
    if k > config.ANSWER_MAX_K:
        raise ValueError("k={0} 超过问答注入上限 {1}：k=25 档实测 max 注入 4,445 字≈2,876 token，"
                         "已是运行时 4,096 ctx 的 70%，再大就要挤掉草稿与校验两发的输出预算"
                         "（要更大先上抛总汇报者，别改这里）".format(k, config.ANSWER_MAX_K))
    return int(k)


def _shell(question: str, k: int, name: str) -> Dict[str, Any]:
    """所有返回路径共用同一个字段壳，B 层不必为拒答/失败分支写特判。"""
    return {
        "ok": False,
        "question": question,
        "k": k,
        "collection": name,
        "model": config.LLM_MODEL,
        "answer": "",
        "raw_answer": None,
        "refused": False,
        "refuse_reason": None,
        "caveat": None,
        "emergency": False,
        "emergency_terms": [],
        "emergency_advice": None,
        "citations": [],
        # 这两个键是给运维/契约看的（C-5 新增）：B 登记 /api/ask 时由总汇报者统一进契约，
        # 本轮不动 OpenAPI。默认值必须在 _shell 里给全，别只在某条分支塞——否则"没走到校验"
        # 与"校验跑了但 SUPPORTED"在报文里就分不开了。
        "verification": {"ran": False, "verdict": VERDICT_NOT_CALLED, "wall_ms": 0.0,
                         "prompt_tokens": None},
        "usage": {"draft_prompt_tokens": None, "draft_eval_tokens": None,
                  "verify_prompt_tokens": None, "ctx_limit": CTX_LIMIT_TOKENS,
                  # ── C-6 新增（运维/降级提示用；**不得当作"相关度百分比"渲染**）──
                  # 默认值必须在壳里给全：否则"没走重排"与"重排跑了但 p1=None"在报文里分不开。
                  "rerank_mode": None,      # "rrf"｜"cos"（降级）｜None（还没检索）
                  "rerank_ms": 0.0,
                  "rerank_pool": 0,         # 送进重排的候选数（＝RERANK_POOL，被余弦返回数截断时更小）
                  "rerank_scored": 0,       # 真拿到分数的候选数（< pool 即有降级/异常）
                  "p1": None,               # softmax(池内重排分).max()，temperature=1、无缩放
                  "p1_threshold": None,     # 本次生效的 ANSWER_REFUSE_P1_BELOW（None＝没判）
                  "rrf_k": None,
                  "rrf_overlap_cos25": None,  # 注入集与"余弦前 slots"的重叠数；恒等于 slots＝名次写错了
                  # ── C-8 新增（9 个）：分布漂移监控 4 ＋ 修剪计数 3 ＋ 上下文纯度 2 ──
                  # 同样**必须给全默认值**：缺键与"值为 None"在报文里是两件事，B 要按固定 21 键写读法。
                  "rr_logit_min": None,       # 池内重排 logits 的最小值（未归一化，禁止渲染成百分比）
                  "rr_logit_median": None,    # 中位数：整体上移＝换了量纲，该重标 p1 阈值
                  "rr_logit_max": None,       # 最大值（≠p1：p1 是 softmax 之后的概率）
                  "rr_logit_std": None,       # 标准差：塌缩＝这池子区分度没了
                  "pruned": 0,                # 本次被修剪层丢掉的段数（默认关⇒恒 0）
                  "kept_n": 0,                # 修剪后实际进入注入的段数（≤slots）
                  "min_keep_fired": False,    # 安全阀是否触发（丢到不足 min_keep 后按分数补回）
                  "ctx_entity_density": None,  # 注入正文里的医疗实体字符占比（RAG/purity.py，监控量）
                  "ctx_generic_ratio": None},  # 注入正文里的停用词＋UGC 套话占比（同上）
        "timings": {"search_ms": 0.0, "generate_ms": 0.0, "total_ms": 0.0},
        "issues": [],
    }


def _finish(out: Dict[str, Any], started: float) -> Dict[str, Any]:
    out["timings"]["total_ms"] = round((time.perf_counter() - started) * 1000.0, 2)
    return out


def _refuse(out: Dict[str, Any], reason: str, text: str, issues: List[str]) -> None:
    out["refused"] = True
    out["refuse_reason"] = reason
    out["answer"] = text
    if reason in (REASON_GATE, REASON_LOW_P1):
        # 这两层的产出就是"没花那次推理"（粗筛连重排都没跑；p1 只花了重排）。
        out["timings"]["generate_ms"] = 0.0


def answer(question: str,
           k: Optional[int] = None,
           collection: Optional[str] = None,
           dedup: bool = False) -> Dict[str, Any]:
    """检索增强问答主路径。返回体（一律 snake_case、扁平、字段齐全）：

      ok / question / k / collection / model / answer / raw_answer / refused / refuse_reason /
      caveat / emergency / emergency_terms / emergency_advice /
      citations[{pid,doc_id,rank,score,char_start,char_end}] /
      verification{ran,verdict,wall_ms,prompt_tokens} / usage{draft_prompt_tokens,draft_eval_tokens,
      verify_prompt_tokens,ctx_limit} / timings{search_ms,generate_ms,total_ms} / issues

      k       —— **实际注入给模型的段数**（默认 ANSWER_K_DEFAULT=15（C-7 终定），上限 ANSWER_MAX_K=25／槽位键 25；重排开着时
                   再被 ANSWER_RRF_SLOTS=25 截一次；预算超限时会小于请求值并写进 issues，段内被裁也会记一条
                   ——C-5 起不再静默）
      answer  —— 展示用正文：作答时＝模型原话；拒答时＝固定话术「语料中未找到相关内容」
      raw_answer —— 草稿原话，**未调模型时为 None**（粗闸／p1 层拦下／检索就没跑通）。校验拒答时**保留草稿**
      refused —— 是否拒答。`ok=True 且 refused=True` 是正常状态，不是错误
      refuse_reason —— low_similarity_gate / **low_rerank_p1** / model_no_evidence /
                       unsupported_by_evidence / no_results / search_not_ok / empty_generation
                       （未拒答时 None；**C-6 起共七个取值**）
      verification —— 第二发支撑校验：`ran`(是否真调了) / `verdict`(SUPPORTED｜UNSUPPORTED｜unparsed｜
                   skipped｜not_called) / `wall_ms` / `prompt_tokens`。**unparsed 按作答放行**并记 issue；
                   `skipped`＝开关被关，`not_called`＝走到校验前已拒答（省一发）。**键数不变**（B 已按四键读）
      usage   —— token 账 + C-6 的中间量（运维/降级提示用）：`draft_prompt_tokens`／`draft_eval_tokens`／
                   `verify_prompt_tokens`／`ctx_limit`(实测 4,096)，新增 `rerank_mode`(rrf｜cos｜None)／
                   `rerank_ms`／`rerank_pool`／`rerank_scored`／`p1`／`p1_threshold`／`rrf_k`／
                   `rrf_overlap_cos25`。⚠ **`p1` 与重排分都是未归一化 logits 的派生量，禁止当
                   "相关度百分比"渲染**（AGENTS §6 第 2 条）；给前端的只有 `refuse_reason` 与 `caveat`
      caveat  —— "low_confidence"（top1_score < 0.70 且最终肯答）／None
      emergency / emergency_terms / emergency_advice —— 急症置顶提示所需（子串匹配问句，词表与
                   宽严取舍见 `RAG/emergency.py`；判定排在拒答之前，见本模块文档串）
      citations —— 与 prompt 编号同序的来源段（`rank`＝注入序，**开了重排后不再等于余弦名次**）：
                   作答/自判拒答分支＝模型真看过的段；粗闸分支＝余弦前 slots 段（没重排没生成）；
                   p1 分支＝RRF 选出来的 slots 段（没生成）；注入预算不足时只列真被注入的那几段
                   （丢了多少进 issues）。`score` 仍是余弦相似度，六个键一字未增删
      timings —— `generate_ms` 只是**草稿那一发**的往返耗时；校验那发在 `verification.wall_ms`，
                   两者都含在 `total_ms` 里（不新增键，免得 B 已写的读法失效）

    异常口径（B 层照 `search` 那套写即可）：`TypeError`/`ValueError`→400；其他异常→500。
    **拒答不是异常，走 200。** 两个 503 来源：`GenerationError` **已在 `RAG/api.py` 再导出一份**，
    B 可以 `except RAG.api.GenerationError`（草稿与校验**两发**失败都是它，同一口径上抛）；
    `EmbeddingError` 仍受第 2 节限制（C 未对外再导出，那条跨区待办没在本轮做），B 继续用现有
    `_is_embedding_error()` 的结构识别即可命中它。
    """
    k_eff = _validate(question, k)
    name = collection or config.COLLECTION
    started = time.perf_counter()
    out = _shell(question, k_eff, name)
    issues = out["issues"]
    use_rerank = bool(config.RERANK_ENABLED)

    # ── [1] 急症：先判（只依赖问句文本，放在检索之前）──
    terms = emergency.detect(question)
    out["emergency"] = bool(terms)
    out["emergency_terms"] = terms
    out["emergency_advice"] = emergency.ADVICE if terms else None

    # ── [2] 检索：复用 retrieval.search()，全程只此一次 ──
    # 重排开着时按 `RERANK_POOL` 取一级池（她台账＝100）；关掉就按请求槽数取，与 C-5 的行为逐字一致。
    # 池深超过 `SEARCH_MAX_K` 会被截到 SEARCH_MAX_K 并写 issue——**截了就不再接她那把 0.1573**，
    # 因为 p1 绑池深（见 config 注释），所以宁可报出来也不要悄悄换尺子。
    # C-7 之后默认 `ANSWER_K_DEFAULT=15` ⇒ want_pool = max(15, 100) = 100 = SEARCH_MAX_K，**正好不越界**，
    # 所以现网这条 issue 不该出现（出现了就说明有人改了 RERANK_POOL 或 SEARCH_MAX_K）。
    # ⚠ 默认 15 而标定在 25 槽：`p1` 阈值不受影响（四档 th@70 差 ≤0.0016），但 `usage.rrf_overlap_cos25`
    #   这个键名里的"25"指的是**本次实际 slots**（`fuse` 按 `cos_rows[:slots]` 算重叠）⇒ 15 槽下它是
    #   "与余弦前 15 的重叠"。键名不改（B 层已按 12 键写读法），读的时候按上面的口径。
    slots = min(k_eff, int(config.ANSWER_RRF_SLOTS)) if use_rerank else k_eff
    want_pool = max(slots, int(config.RERANK_POOL)) if use_rerank else slots
    fetch_k = want_pool
    if fetch_k > config.SEARCH_MAX_K:
        fetch_k = config.SEARCH_MAX_K
        _add_issue(issues, "RERANK_POOL={0} 超过单次检索上限 SEARCH_MAX_K={1}，本次一级池被截到 {1}："
                           "p1 的分母项数变了，ANSWER_REFUSE_P1_BELOW 必须按新池深重标".format(
                               want_pool, config.SEARCH_MAX_K))
    t = time.perf_counter()
    try:
        # C-8 第 3 项：一级池只回查前 `slots` 条的字偏移（其余等选完段再补）——实测 `lookup(100)`
        # med 29.3 ms、`lookup(15)` ≈4 ms。⚠ **正文不能延后**：重排打分本身就要正文，而
        # `chunks.sqlite3` 里没有正文列（只有偏移），改成"按偏移读 raw TSV"就是第二套正文真源，
        # 属红线。所以第 3 项能落地的只有偏移这一半（≈25 ms/题）。
        res = retrieval.search(question, k=fetch_k, collection=name, dedup=dedup,
                               offsets_for=(slots if config.RERANK_ENABLED else None))
    except embedding.EmbeddingError as exc:
        _attach(exc, terms)
        raise
    out["timings"]["search_ms"] = round((time.perf_counter() - t) * 1000.0, 2)
    for s in (res.get("issues") or []):
        _add_issue(issues, s)

    pool = res.get("results") or []
    out["usage"]["rerank_pool"] = len(pool)
    out["citations"] = [] if not pool else citations_of(pool[:slots])
    out["k"] = min(len(pool), slots)

    if not pool:
        out["ok"] = bool(res.get("ok"))
        out["verification"]["verdict"] = VERDICT_NOT_CALLED
        _refuse(out, REASON_NO_RESULTS, NO_EVIDENCE_TEXT, issues)
        _add_issue(issues, "检索没有返回任何段落，未调用生成模型（collection={0}，built={1}）".format(
            name, (res.get("index") or {}).get("built")))
        return _finish(out, started)
    if not res.get("ok"):
        # 有段落但检索层判"通路不通"（实测唯一来源＝全部命中都回查不到字偏移）＝元数据与索引脱钩。
        out["ok"] = False
        out["verification"]["verdict"] = VERDICT_NOT_CALLED
        _refuse(out, REASON_SEARCH_NOT_OK, NO_EVIDENCE_TEXT, issues)
        _add_issue(issues, "search 判 ok=false（元数据与索引不同步），不调用生成模型")
        return _finish(out, started)

    top1_score = pool[0].get("score")

    # ── [3] 粗筛（省钱用，不是判据）：明显离谱就不花这次推理，**也不花重排的 CPU** ──
    if isinstance(top1_score, (int, float)) and top1_score < config.ANSWER_SIM_GATE:
        out["ok"] = True
        out["verification"]["verdict"] = VERDICT_NOT_CALLED
        _refuse(out, REASON_GATE, NO_EVIDENCE_TEXT, issues)
        _add_issue(issues, "top1_score={0} < 粗筛阈值 {1}，本次未调用重排与生成模型（省钱路径，不代表语料里真没有）".format(
            top1_score, config.ANSWER_SIM_GATE))
        return _finish(out, started)

    # ── [2.5] 重排 + RRF 选段 + `p1` 判据（C-6；放在粗闸之后、生成之前＝省一次 ≈0.93 s 推理）──
    rows, rinfo = select_passages(question, pool, slots)
    usage = out["usage"]
    usage["rerank_mode"] = rinfo["mode"]
    usage["rerank_ms"] = rinfo["rerank_ms"]
    usage["rerank_scored"] = rinfo["scored"]
    usage["p1"] = rinfo["p1"]
    usage["rrf_k"] = rinfo["rrf_k"]
    usage["rrf_overlap_cos25"] = rinfo["overlap_cos"] if rinfo["mode"] == "rrf" else None
    # C-8 第 5 项：整池 logits 分布（**只为监控漂移**）＋第 2 项的修剪计数。降级/关闸路径也必须写，
    # 否则 B 看到 None 分不清"没跑重排"还是"跑了但算失败"。
    for _k in ("rr_logit_min", "rr_logit_median", "rr_logit_max", "rr_logit_std"):
        usage[_k] = rinfo.get(_k)
    usage["pruned"] = int(rinfo.get("pruned") or 0)
    usage["kept_n"] = int(rinfo.get("kept_n") or 0)
    usage["min_keep_fired"] = bool(rinfo.get("min_keep_fired"))
    # C-8 第 4 项：上下文纯度（零依赖，`RAG/purity.py`）。算在**选完段之后**（`rows`）而不是生成之后，
    # 这样被 `p1` 层拦下的题也有监控量——否则"最可疑的那批题"恰好没数据。口径＝本真要注入的段落文本
    # （已按每段上限裁过，与模型看到的一致）。⚠ 只做观测：判据仍是粗闸／p1／自判／校验四层。
    if config.PURITY_ENABLED:
        try:
            pz = purity.analyze_passages([_passage_text(r) for r in rows])
            usage["ctx_entity_density"] = pz["entity_density"]
            usage["ctx_generic_ratio"] = pz["generic_ratio"]
            # 12-03 相关性自检（`c6_accept/c8_purity_corr_offline_r1.json`，n=1,000 独立题、同 15 槽、
            # 同 160 字口径）**没过闸**：entity_density 金标在/不在集内中位差 **−0.0031**（还是反号）、
            # 点二列 r −0.0738；generic_ratio 差 −0.0041、r −0.0839；与 `p1` 的 Spearman 也只有
            # −0.058／−0.129。对照作废的 bigram 离散度版（差 0.0006）＝同一类"饱和无判别力"。
            # ⇒ 这两个量**只能当分布漂移观测**（语料／embedding／重排换代时看整体分布挪没挪），
            #    **禁止当判据、禁止对外引用为指标**。本条每进程只报一次，免得把 issues 刷满。
            if not _PURITY_GATE_NOTED["done"]:
                _PURITY_GATE_NOTED["done"] = True
                _add_issue(issues, "上下文纯度两量未过相关性自检（离线 n=1,000：金标在/不在集内的"
                                   "中位差 −0.0031／−0.0041、|r| 0.074／0.084 均低于闸 0.02／0.10）＝"
                                   "本次及后续只作分布漂移观测，不作判据、不可当指标引用"
                                   "（本条每进程只报一次）")
        except Exception as exc:  # noqa: BLE001 - 监控量不许把问答打死
            _add_issue(issues, "上下文纯度计算失败（{0}: {1}），本次两个纯度键为 null".format(
                type(exc).__name__, exc))
    if usage["pruned"]:
        _add_issue(issues, "修剪层丢掉了 {0} 段（floor={1}／min_keep={2}／安全阀{3}），注入 {4} 段；"
                           "该层默认关闭，开启前后必须重测交付数".format(
                               usage["pruned"], config.RERANK_PRUNE_FLOOR, config.RERANK_PRUNE_MIN_KEEP,
                               "已触发（补回 {0} 段）".format(rinfo.get("backfilled"))
                               if usage["min_keep_fired"] else "未触发", usage["kept_n"]))
    if rinfo["mode"] != "rrf":
        _add_issue(issues, "重排未生效（{0}），本次注入退回「余弦前 {1} 段」＝C-5 口径；"
                           "p1 判据与 RRF 召回增益都没有".format(
                               rinfo.get("error") or "RERANK_ENABLED=false", slots))
    else:
        if rinfo["overlap_cos"] == slots and rinfo["pool"] > slots:
            _add_issue(issues, "RRF 注入集与余弦前 {0} 段完全相同：正常可能是巧合，但若每题都如此＝"
                               "名次被写成了池内下标（融合静默退化成纯余弦），需复核 rerank.fuse()".format(slots))
        if rinfo.get("excluded_unscored"):
            _add_issue(issues, "{0} 条候选没拿到重排分，已按口径**排除**（不给默认名次）".format(
                rinfo["excluded_unscored"]))
    # C-8 第 3 项的后半段：上面只回查了余弦前 slots 条的偏移，而 RRF 选出来的段可能落在余弦
    # 第 16~100 名，所以这里**按选中的 chunk_id 补查**（仍走 `chunksdb` 主键查这同一条既有元数据
    # 路径，不新增正文真源）。补不到就留 null，并由 `citations_of` 如实带出——不猜偏移。
    need = [r.get("chunk_id") for r in rows if r.get("char_start") is None and r.get("chunk_id")]
    if need:
        recs, oinfo = retrieval.fetch_offsets(need)
        if oinfo.get("source") == "sqlite":
            for r in rows:
                rec = recs.get(r.get("chunk_id"))
                if rec:
                    r["char_start"] = rec.get("char_start")
                    r["char_end"] = rec.get("char_end")
        else:
            _add_issue(issues, "字偏移补查未走 sqlite（{0}），本次部分 citations 的 char_start/char_end 为 null".format(
                oinfo.get("error") or oinfo.get("source")))
    out["citations"] = citations_of(rows)
    out["k"] = len(rows)
    if isinstance(usage["p1"], (int, float)):
        usage["p1_threshold"] = float(config.ANSWER_REFUSE_P1_BELOW)
        if usage["p1"] < config.ANSWER_REFUSE_P1_BELOW:
            # C-10 第 1 项：双条件。`p1` 量的是**证据集中度**，池里并列第一的强相关段落越多、
            # 概率越摊薄 ⇒ "语料里答案又多又齐"的常见问题反而 `p1` 低。豁免线＝`rr_logit_max >= θ`
            # （池内确有强相关段落）时**不拒**，放行给第③④层判。取值与绑定前提见 `config.py:274-297`。
            lmax = usage.get("rr_logit_max")
            lmax_ok = isinstance(lmax, (int, float))
            if lmax_ok and float(lmax) >= config.ANSWER_REFUSE_LOGIT_MAX_EXEMPT:
                _add_issue(issues, "p1={0:.4f} < 阈值 {1}，但 logit_max={2:.4f} >= 豁免线 {3}"
                                   "（池内存在强相关段落）⇒ 第 2.5 层放行，改由第③层模型自判＋第④层支撑校验决定；"
                                   "豁免线绑 int8 量纲／池深{4}／temperature=1／collection={5}，换任一要重标".format(
                                       usage["p1"], config.ANSWER_REFUSE_P1_BELOW, float(lmax),
                                       config.ANSWER_REFUSE_LOGIT_MAX_EXEMPT, config.RERANK_POOL, name))
            else:
                if not lmax_ok:
                    # 缺数＝**不豁免**（把 None 当 0 会让所有题都满足 `0 >= θ`＝整层失效，明令禁止）
                    _add_issue(issues, "本次取不到池内 logit_max（值={0!r}）⇒ 豁免判据跳过，按单条件"
                                       "（p1 < 阈值）执行拒答".format(lmax))
                out["ok"] = True
                out["verification"]["verdict"] = VERDICT_NOT_CALLED
                _refuse(out, REASON_LOW_P1, NO_EVIDENCE_TEXT, issues)
                _add_issue(issues, "p1={0:.4f} < 阈值 {1}（池内证据集中度，第 2.5 层）：本次未调用生成模型。"
                                   "该阈值绑 池深{2}／temperature=1／int8 分数量纲／collection={3}，换任一必须重标".format(
                                       usage["p1"], config.ANSWER_REFUSE_P1_BELOW, config.RERANK_POOL, name))
                return _finish(out, started)

    # ── [4] 主判据：同一次生成调用内由模型自判 ──
    prompt, injected = build_prompt(question, rows)
    dropped = len(rows) - len(injected)
    if dropped:
        _add_issue(issues, "注入预算 {0} 字只容得下前 {1}/{2} 段，丢弃了名次靠后的 {3} 段（citations 与 k 已同步缩窄）".format(
            config.ANSWER_PROMPT_MAX_CHARS, len(injected), len(rows), dropped))
    if not injected:
        out["ok"] = False
        out["verification"]["verdict"] = VERDICT_NOT_CALLED
        _refuse(out, REASON_NO_RESULTS, NO_EVIDENCE_TEXT, issues)
        _add_issue(issues, "提示词预算过小（ANSWER_PROMPT_MAX_CHARS={0}），一段都塞不下".format(
            config.ANSWER_PROMPT_MAX_CHARS))
        return _finish(out, started)
    out["citations"] = citations_of(injected)
    out["k"] = len(injected)
    cut = _count_cut_passages(injected)
    if cut:
        _add_issue(issues, "{0} 段被每段上限 {1} 字裁断（原文更长，正文已按原样保留在元数据侧）".format(
            cut, config.ANSWER_PASSAGE_MAX_CHARS))
    # C-8 第 4 项：上下文纯度（零依赖，`RAG/purity.py`）。算的是**模型真看到的那几段**（`injected`，
    # 已按预算丢过尾段、按每段上限裁过），不是候选池——否则"密度低"就分不清是语料问题还是预算问题。
    # ⚠ 这两个量**只做监控**：判据仍然只有粗闸／p1／模型自判／支撑校验四层，一个都不许换成纯度。
    # 相关性自检未通过前（见 c8_purity_corr.json）不许对外当指标引用，故这里只进 usage、不进 issues。

    t = time.perf_counter()
    try:
        # C-8 接线修正：这里**必须**读 `active_system_prompt()`。上一版硬编 `SYSTEM_PROMPT`，
        # 结果是 `ANSWER_PROMPT_BRANCHING=false` 时预算按旧版算、**发出去的还是新版**
        # （r1 验收轮实测：legacy 轮 qid 45 草稿逐字复述了新版分支一的句子）⇒ A/B 对比作废、重跑。
        gen = generation.generate(prompt, system=active_system_prompt())
    except generation.GenerationError as exc:
        _attach(exc, terms)
        raise
    out["timings"]["generate_ms"] = round(gen["wall_ms"], 2)   # 用服务端往返实测值，不用本地重算
    out["usage"]["draft_prompt_tokens"] = gen.get("prompt_tokens")
    out["usage"]["draft_eval_tokens"] = gen.get("eval_tokens")
    raw = gen.get("text")
    out["raw_answer"] = raw        # 审计真源＝**未剥**的原草稿（C-10 红线：显示侧剥、raw 不剥）
    if gen.get("done_reason") == "length":
        _add_issue(issues, "生成被 num_predict={0} 截断（eval_tokens={1}），正文可能不完整".format(
            config.ANSWER_NUM_PREDICT, gen.get("eval_tokens")))

    # C-10 第 2 项：**先剥后判**。缺口声明（「依据不足：…」／「段落X与段落Y不一致：…」）
    # 是模型写给判据层看的自我声明，原样显示＝页面上出现"答案＋我不确定"，还会把第④层带偏
    # （`tools/probes/gap_note_probe.py`：6 题里 5 题剥掉后从 UNSUPPORTED 翻回 SUPPORTED）。
    # 剥离结果同时喂给 parse_refusal 与支撑校验⇒ 不许一边剥一边不剥。
    shown, gap_removed = strip_gap_notes(raw)
    if gap_removed:
        _add_issue(issues, "已剥离缺口声明 {0} 句（显示与校验均用剥离后文本，原草稿见 raw_answer）".format(
            gap_removed))
    refused, kind = parse_refusal(shown)
    if kind == "dirty":
        _add_issue(issues, "模型把 NO_EVIDENCE 拼进了句子（残留 ≤{0} 字），按拒答处理，原话见 raw_answer".format(
            REFUSE_RESIDUE_MAX))
    if kind == "embedded":
        # C-6「出现即拒」：长拒答以前会被读成作答，页面上就会出现一句带字面 NO_EVIDENCE 的"答案"。
        _add_issue(issues, "正文含字面 NO_EVIDENCE 标记（残留 {0} 字＞{1}），C-6 口径按拒答处理；原草稿：{2}".format(
            len(_norm(shown)) - len(_MARKER_KEY), REFUSE_RESIDUE_MAX,
            (raw or "").strip()[:200] + ("…" if len(raw or "") > 200 else "")))
    if kind == "empty" or not (shown or "").strip():
        out["verification"]["verdict"] = VERDICT_NOT_CALLED
        out["ok"] = True
        _refuse(out, REASON_EMPTY, NO_EVIDENCE_TEXT, issues)
        _add_issue(issues, "模型返回空文本（不是「语料里没有」，属生成异常，需复核）")
        return _finish(out, started)

    # ── [4b] 支撑校验：草稿被读成"作答"时再问一发。措辞一律不参与判定（见模块文档串）──
    if refused:
        # 解析器已判拒（clean/dirty）⇒ 省一发；校验只能加拒，不能把解析器的拒答救回。
        out["verification"]["verdict"] = VERDICT_NOT_CALLED
    elif not config.ANSWER_VERIFY_ENABLED:
        out["verification"]["verdict"] = VERDICT_SKIPPED
        _add_issue(issues, "支撑校验已由 ANSWER_VERIFY_ENABLED=false 关掉，本次只剩「自判＋粗筛＋降级」三层（安全降级，运维需知情）")
    else:
        if _REFUSAL_RE.search(shown or ""):
            _add_issue(issues, "草稿含拒答措辞（「未提及/无法回答」一类）但解析器判为作答："
                               "措辞只记录、不作判据，最终以支撑校验 verdict 为准")
        # user 侧＝草稿那一次用的**同一个 prompt 原文** + 候选答案，段落不许重排或再截断。
        # C-10：候选答案用**剥离后**的文本（与显示同一份），否则校验层会因为模型自报缺口而多拒。
        vprompt = prompt + "\n\n【候选答案】" + (shown or "").strip()
        try:
            gverify = generation.generate(vprompt, system=VERIFY_SYS,
                                          num_predict=config.ANSWER_VERIFY_NUM_PREDICT)
        except generation.GenerationError as exc:
            _attach(exc, terms)
            raise   # 校验没跑成 ≠ 校验通过；上抛让 B 映射 503
        verdict = parse_verdict(gverify.get("text"))
        out["verification"] = {"ran": True, "verdict": verdict,
                               "wall_ms": round(gverify["wall_ms"], 2),
                               "prompt_tokens": gverify.get("prompt_tokens")}
        out["usage"]["verify_prompt_tokens"] = gverify.get("prompt_tokens")
        if verdict == VERDICT_UNPARSED:
            _add_issue(issues, "支撑校验返回无法解析（原话「{0}」），按作答放行——解析失败不许变成拒答".format(
                (gverify.get("text") or "").strip()[:40]))

    # ── [5] 组装：解析器优先，校验层只允许把"作答"改成"拒答" ──
    out["ok"] = True
    if refused:
        _refuse(out, REASON_MODEL, NO_EVIDENCE_TEXT, issues)   # 固定话术即 answer，原话留在 raw_answer
    elif out["verification"]["verdict"] == VERDICT_UNSUPPORTED:
        _refuse(out, REASON_UNSUPPORTED, NO_EVIDENCE_TEXT, issues)
        _add_issue(issues, "支撑校验判 UNSUPPORTED：草稿里有说法在【参考段落】里找不到依据，改口为固定话术（草稿全文见 raw_answer）")
    else:
        out["refused"] = False
        out["answer"] = (shown or "").strip()    # C-10：显示侧＝剥离后文本（raw_answer 仍是原草稿）
        # ── [6] 降级提示：模型肯答不等于证据够硬（探针实测 4 道 miss 题里 3 道照编）──
        if isinstance(top1_score, (int, float)) and top1_score < config.ANSWER_CAVEAT_BELOW:
            out["caveat"] = CAVEAT_LOW_CONFIDENCE
    return _finish(out, started)
