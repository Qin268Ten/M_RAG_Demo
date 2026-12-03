"""急症识别（区域 C）：问句里出现危险症状词 ⇒ 返回 `emergency` 与一句固定建议文案。

为什么在 C 而不是前端：AGENTS.md 第 2 节禁止区域 A 做业务判断；第 8 节第 12 条（2026-12-02 用户
拍板）写明"急症识别进区域 C，由 B 在响应里回 `emergency` 字段，前端只渲染置顶提示"。

判定＝**标准库子串匹配**，不分词、不调模型。理由：一次推理 ≈1 s（实测 generate 中位 926.7 ms），
而这里要的只是一个可审计的红旗开关；词表能逐条说出对应急症，模型分类说不清、且会把"没识别出来"
伪装成"没问题"。

两条写进代码的规矩：
1. ⚠ **裸数字不得入表**——实测「120」会检索到"这是一副的计量"（score 0.578）。电话号不是症状。
   `validate_terms()` 会把含数字或长度 <2 的词条报成问题，改动词表后先跑它。
2. 宽严取舍：误报＝页面上多置顶一句"建议立即就医"（代价低、可容忍），漏报＝真急症只得到一句
   冷冰冰的「语料中未找到相关内容」（代价高）。⇒ 取向是**宁可略宽**，但每条词必须能指名对应的
   急症（下表逐条注了）。刻意**不收** 发热/高烧/肚子疼/头痛（无定语的常见慢症，dev 1,000 题里
   会误触一大片），也**不收** 婴儿发烧这类——那需要年龄+体温联合判断，属另一次拍板。
"""
from __future__ import annotations

import os
import re
from typing import List, Sequence, Tuple

__all__ = ["EMERGENCY_TERMS", "ADVICE", "detect", "validate_terms"]

# 每条＝一个公认的"立即就医"红旗（括注是它代表的急症，便于逐条辩护/审计）。
_BASE_TERMS = (
    "胸痛",        # 急性冠脉综合征
    "胸口疼",
    "胸口痛",
    "胸口压",      # "胸口压着一样疼"＝心梗典型主诉（今日实测该句不含"胸痛"二字，必须单列）
    "胸闷",        # 心肌缺血／气道梗阻；注意慢症问句也会命中，属略宽一侧
    "呼吸困难",
    "喘不上气",
    "出冷汗",      # 心梗/低血糖休克的伴随描述，急症问句高频出现
    "冒冷汗",
    "昏迷",
    "晕厥",
    "昏倒",
    "意识不清",
    "神志不清",
    "叫不醒",      # 婴幼儿/老人急症的家属表述
    "抽搐",        # 惊厥、癫痫持续状态
    "惊厥",
    "大出血",
    "大量出血",
    "血流不止",
    "咯血",
    "呕血",        # 上消化道出血
    "口眼歪斜",    # 脑卒中
    "半身不遂",
    "剧烈头痛",    # 蛛网膜下腔出血
    "中毒",
    "服药过量",
    "过量服用",    # C-5 追加：实测「过量服用帕尔克会致命」原表不命中（表里只有"服药过量"这个书面语）
    "安眠药",      # C-5 追加：「吃了20片安眠药」不命中；药名本身即服毒手段的强信号
    "农药",        # C-5 追加：「老公喝了很多农药」不命中（原表只有"中毒"，而问句里没写"中毒"二字）
    "鼠药",        # C-5 追加：同上，鼠药中毒是真实高频问句
    "纽扣电池",    # C-5 追加：「孩子吞了纽扣电池」＝儿科急症天花板（数小时内穿孔），原表完全漏
    "心梗",        # C-5 追加：**病名**层缺口——原表只有症状词，"是不是心梗"这类问句不命中
    "心肌梗塞",    # C-5 追加：同上，全称也要命中（子串匹配不会自动覆盖"心肌梗塞"里的"心梗"）
    "误服",
    "窒息",
    "休克",
    "心脏骤停",
    "心跳停止",
    "呼吸停止",
    "自杀",        # 精神科急症（含未遂表述）
    "自伤",
    "割腕",
    "吞药",
)

# 只允许**追加**（`RAG_DEMO_EMERGENCY_EXTRA_TERMS`，逗号分隔）：线上漏词可以热修，但不能用 env
# 把红旗关掉——关急症提示是对外承诺的降级，必须走代码改动 + 复核。
_ENV_SPLIT = re.compile(r"[,，;；\s]+")


def _terms() -> Tuple[str, ...]:
    extra = os.environ.get("RAG_DEMO_EMERGENCY_EXTRA_TERMS", "")
    add = tuple(t for t in _ENV_SPLIT.split(extra) if t)
    return _BASE_TERMS + tuple(t for t in add if t not in _BASE_TERMS)


EMERGENCY_TERMS = _terms()

# 固定建议文案（渲染归前端，这里只给一句可审计的话）。
ADVICE = ("这个问题包含急症相关描述。若症状是突发的或正在发生，请立即拨打 120 或前往急诊；"
          "以下内容依据语料整理，不能替代医生诊断。")


def detect(text: str, terms: Sequence[str] = None) -> List[str]:
    """返回命中的词（按词表顺序、去重）。非 str 一律视为"没命中"，不抛异常。

    刻意不把"没命中"和"传错了"混在一起：`text` 不是 str 时返回空列表，由调用方的参数校验去管
    （`answer()` 在检索前已校验过 question）。
    """
    if not isinstance(text, str) or not text:
        return []
    table = tuple(terms) if terms is not None else EMERGENCY_TERMS
    seen = set()  # type: set
    hits = []  # type: List[str]
    for t in table:
        if t and t in text and t not in seen:
            seen.add(t)
            hits.append(t)
    return hits


def validate_terms(terms: Sequence[str] = None) -> List[str]:
    """词表自检，返回问题清单（空＝通过）。数字、单字、空白都是不可辩护的词条，别静默收下。"""
    table = tuple(terms if terms is not None else EMERGENCY_TERMS)
    problems = []  # type: List[str]
    for t in table:
        if not t or not t.strip():
            problems.append("空词条")
            continue
        if len(t.strip()) < 2:
            problems.append("单字词条过宽: {0}".format(t))
        if re.search(r"[0-9０-９]", t):
            problems.append("含数字（裸电话号会检索到无关段落）: {0}".format(t))
    dup = [t for t in set(table) if list(table).count(t) > 1]
    if dup:
        problems.append("重复词条: {0}".format(dup))
    return problems
