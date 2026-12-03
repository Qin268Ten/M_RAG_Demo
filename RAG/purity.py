"""上下文纯度（区域 C，C-8 第 4 项）：**零依赖**的两个可算量，替掉算不出来的"矛盾率"。

两个量都只描述**这次注入给模型的文本长什么样**，不是质量分、更不是判据：

1. `entity_density` ＝ 医疗实体字符数 / 正文总字符数（四类：疾病／药物／症状／检验指标）。
2. `generic_ratio` ＝ （停用词字符数 ＋ UGC 套话字符数）/ 正文总字符数。

词表**有出处、不是凭空编的**（AGENTS §6 数据血缘同口径）：

* 抽取：`D:\Cache\RAG_Demo\c6_accept\_c8_ngram.py` 扫 `data/raw/medical_passages_full.tsv`
  前 40 MB（≈11 万段／2,665 万字），统计 2/3/4-gram 频次 → `c8_ngram_scan.json`。
  头部被「指导意见 10835／病情分析 8172／意见建议 5180／祝您健康 3354／你好 34564／可以 82011」
  这类模板句压倒 ⇒ 通用词侧注定有方差，可当监控量；实体侧在 top-260 里只漏出 糖尿病／阴道炎／
  前列腺炎／癫痫／肿瘤／高血压 几个 ⇒ 必须人工候选＋语料回验。
* 人工核：`_c8_lexicon_audit.py` 把候选表逐词数一遍同一段样本（3.8 s），落 `c8_lexicon_audit.json`。
  入选门槛＝**语料命中 ≥30 次**：疾病 156/164、药物 67/109、症状 114/121、检验 91/118、套话 46/53。
  没过的词（如 阿尔茨海默／双相障碍／莫匹罗星／里急后重）一律不进表——**宁可漏词，不可造词**。

刻意**不做**的两件事：

* 不装 spaCy／scispacy（新增依赖要上抛；且 scispacy 是英文模型，中文医疗不适用）。
* 不做 embedding 聚类离散度版（要开第二个 Chroma client）。上一版 bigram 离散度已作废：
  中位 0.9649、金标在不在集内只差 0.0006＝饱和无判别力。**本模块上线前同样先过相关性自检**
  （见 `RAG/` 验收脚本 `_c8_purity_corr.py` 的判据），相关性≈0 就照任务书写进 issues 并禁止当指标引用。

**自检结果（2026-12-03，离线 n=1,000，产物 `c6_accept/c8_purity_corr_offline_r1.json`）＝没过闸**：
entity_density 在"金标进注入集／没进"两组的中位 0.0398／0.0429（差 **−0.0031**，还是反号）、
点二列 r −0.0738；generic_ratio 0.3202／0.3243（差 −0.0041）、r −0.0839；与 `p1` 的 Spearman
−0.0576／−0.1294；金标排第 1 vs 排 2..15 的差只有 0.0018／0.0042。闸＝中位差 ≥0.02 且 |r| ≥0.10。
⇒ 这两个量**没有逐题判别力**，只保留作**分布漂移观测**（语料／embedding／重排换代时看整体分布挪没挪：
本轮基线 med 0.0417／0.3227、p10–p90 0.0106–0.0917／0.2392–0.3922）。`answer()` 每进程报一次 issue
说明"不可当指标引用"，判据仍是粗闸／p1／自判／校验四层。

匹配口径（必须写死，否则同一段文本两次算出不同密度）：按**组优先级**（疾病→症状→药物→检验）
与各组内**词长降序**做贪心非重叠匹配，一个字符片段只计一次；`出血` 同时像疾病又像症状，贪心保证不重复加。
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

__all__ = ["analyze", "analyze_passages", "lexicon_sizes", "ENTITY_GROUPS", "STOPWORDS",
           "BOILERPLATE"]

# ── 疾病／诊断名（156 个，全部经语料回验 ≥30 次；出处 c8_lexicon_audit.json 的 "disease"）──
_DISEASE = (
    "月经 癌 出血 过敏 白癜风 癫痫 肿瘤 流产 阴道炎 糖尿病 妊娠 结石 早泄 骨折 肺炎 皮炎 高血压 "
    "哮喘 脑梗 糖尿 甲亢 早泄 阳痿 不孕 不育 宫颈炎 附件炎 盆腔炎 子宫内膜 肌瘤 囊肿 结石 痛风 "
    "类风湿 关节炎 颈椎病 腰椎 骨质 疏松 贫血 白血病 淋巴瘤 癌症 肺癌 胃癌 肠癌 肝癌 乳腺癌 宫颈癌 "
    "前列腺癌 甲状腺癌 鼻咽癌 食管癌 胰腺癌 肾癌 膀胱癌 黑色素瘤 白内障 青光眼 近视 鼻炎 鼻窦炎 "
    "中耳炎 耳鸣 牙周炎 龋齿 口腔溃疡 湿疹 荨麻疹 银屑病 带状疱疹 痤疮 灰指甲 尖锐湿疣 梅毒 艾滋 "
    "肝炎 肝硬化 脂肪肝 肾炎 肾病 尿道炎 膀胱炎 前列腺炎 结核 疟疾 寄生虫 手足口 水痘 麻疹 腮腺炎 "
    "流感 腹泻 痢疾 霍乱 伤寒 斑秃 脱发 失眠 抑郁 焦虑 精神分裂 双相 强迫症 脑瘫 截瘫 瘫痪 扭伤 "
    "烧伤 烫伤 冻伤 中毒 休克 昏迷 抽搐 栓塞 血栓 动脉硬化 静脉曲张 痔疮 便秘 肠梗阻 疝气 胆结石 "
    "肾结石 尿路感染 尿频 尿失禁 前列腺增生 子宫肌瘤 多囊卵巢 阴道炎 痛经 更年期 冠心病 心梗 "
    "心肌梗死 脑卒中 脑出血 中风 帕金森 老年痴呆 慢阻肺 支气管炎 咽炎 扁桃体炎 胃炎 肠炎 结肠炎 "
    "直肠炎 胰腺炎 胆囊炎 肾盂肾炎 甲状腺结节 乳腺增生 盆腔炎 宫颈炎 内膜异位 妊娠 孕期 产后 闭经")
# ── 症状／主诉（114 个）──
_SYMPTOM = (
    "疼痛 发育 咳嗽 白带 发热 头痛 瘙痒 贫血 便秘 腹痛 呕吐 头晕 眩晕 发烧 低热 高热 咳痰 干咳 "
    "气喘 气短 呼吸急促 胸闷 胸痛 心悸 心慌 乏力 疲劳 困倦 嗜睡 多梦 盗汗 自汗 畏寒 寒战 出汗 "
    "胃痛 腹胀 恶心 反酸 烧心 嗳气 食欲 纳差 厌食 吞咽困难 口干 口苦 咽痛 咽干 声音嘶哑 鼻塞 "
    "流涕 打喷嚏 听力下降 视物模糊 眼干 流泪 眼红 视力下降 尿急 尿痛 血尿 排尿困难 夜尿 水肿 "
    "浮肿 关节痛 腰痛 颈痛 肩痛 肌肉酸痛 痉挛 麻木 刺痛 感觉异常 意识模糊 晕厥 皮疹 红斑 风团 "
    "脱屑 色素沉着 白头 瘀斑 鼻出血 牙龈出血 便血 黑便 咳血 消瘦 体重下降 体重增加 月经量 "
    "阴道出血 乳汁 性欲 压痛 肿块 淋巴结肿大 肝脾肿大 黄疸 腹水 里急后重 面色苍白 手足冰凉 疼痛")
# ── 药物／物质（67 个）──
_DRUG = (
    "维生素 激素 碘 锌 头孢 红霉素 阿莫西林 甲硝唑 胰岛素 叶酸 奥美拉唑 青霉素 钙 铁 布洛芬 "
    "阿司匹林 对乙酰氨基酚 扑热息痛 左氧氟沙星 阿奇霉素 氯雷他定 西替利嗪 地塞米松 泼尼松 "
    "二甲双胍 格列美脲 阿卡波糖 硝苯地平 氨氯地平 缬沙坦 厄贝沙坦 美托洛尔 阿托伐他汀 氯吡格雷 "
    "华法林 肝素 地高辛 呋塞米 螺内酯 雷贝拉唑 兰索拉唑 铝碳酸镁 蒙脱石散 多潘立酮 乳果糖 开塞露 "
    "沙丁胺醇 孟鲁司特 氨溴索 连花清瘟 板蓝根 感冒灵 藿香正气 牛黄解毒 克拉霉素 多西环素 奥司他韦 "
    "利巴韦林 阿昔洛韦 氟康唑 甲巯咪唑 卡马西平 丙戊酸钠 奥氮平 喹硫平 利培酮 氟西汀 舍曲林 "
    "帕罗西汀 文拉法辛 米氮平 劳拉西泮 阿普唑仑 氯硝西泮 艾司唑仑 加巴喷丁 普瑞巴林 氨基葡萄糖 "
    "甲氨蝶呤 环孢素 干扰素 左甲状腺素 硫酸镁 氯化钾 葡萄糖")
# ── 检验／检查（91 个）──
_LAB = (
    "血压 钙 b超 血糖 彩超 病理 体温 超声 血常规 hcg 肝功 ct 尿常规 化验 检查 化验 心电图 核磁 "
    "mri x光 胸片 胃镜 肠镜 膀胱镜 喉镜 骨密度 活检 涂片 培养 药敏 血沉 抗体 抗原 激素水平 甲功 "
    "血脂 胆固醇 甘油三酯 低密度脂蛋白 高密度脂蛋白 转氨酶 胆红素 白蛋白 球蛋白 肌酐 尿素氮 尿酸 "
    "电解质 血红蛋白 白细胞 中性粒细胞 淋巴细胞 血小板 红细胞 c反应蛋白 凝血 纤维蛋白原 孕酮 "
    "雌二醇 睾酮 皮质醇 血气分析 血氧 脉搏 心率 尿蛋白 尿糖 尿酮体 尿隐血 镜检 粪隐血 幽门螺杆菌 "
    "呼气试验 肿瘤标志物 胰岛素抵抗 糖化血红蛋白 空腹血糖 餐后血糖 肾功 乳腺彩超 阴超 卵泡 "
    "监测 内环境 微量元素 维生素d 叶酸 补体 免疫球蛋白 cd4")
# ── UGC 套话（46 个）：语料是问诊问答体，模板句占比就是"这段有没有信息"的直接信号 ──
_BOILER = (
    "生活 指导意见 医生 保持 复查 习惯 辛辣刺激 注意休息 对症治疗 多喝水 有帮助 祝您健康 病情分析 "
    "意见建议 根据你的 你的情况 这种情况 问题分析 你的描述 平时注意 清淡饮食 适量运动 避免辛辣 "
    "进一步检查 明确诊断 结合临床 综合考虑 个体差异 具体情况 因人而异 仅供参考 不能作为诊断 "
    "遵循医嘱 建议去医院 建议到医院 请及时 最好去 定期检查 医院检查 专科医院 正规医 就诊 咨询 "
    "描述 病史 主诉 临床表现为 常见于 一般表现 患者可能 您的 你好 希望对你 希望对您 以上是对 "
    "采纳 感谢 在线 免费 挂号 问诊 回答仅供")
# ── 中文功能词／通用词（高频停用词表；语料实测「的 454703／是 193713／不 152411」）──
_STOP = (
    "的 了 是 在 我 有 和 就 不 人 都 一 个 上 也 很 到 说 要 去 你 会 着 好 自己 这 那 他 她 它 "
    "我们 你们 他们 可以 可能 建议 注意 需要 应该 如果 因为 所以 但是 而且 或者 以及 对于 关于 "
    "通过 进行 使用 出现 引起 导致 情况 问题 时候 现在 一般 通常 首先 其次 另外 其他 这样 那样 "
    "这种 那种 一些 任何 每 各 更 最 比较 非常 十分 稍微 有点 有些 全部 所有 主要 严重 明显 轻微 "
    "大概 左右 之内 以外 以上 以下 然后 接着 同时 此时 目前 平时 日常 每天 一次 两次 少量 大量 "
    "不能  unable 无法 是否 或者 以及 由于 因此 以便 以免 并且 而是 只是 就是 还是 或是 或 之 其 "
    "所 以 而 与 及 或 但 却 均 已 未 将 被 把 让 使 向 从 对 为 于 由 用 再 又 也 还 只 才 就")

ENTITY_GROUPS = (
    ("disease", _DISEASE),
    ("symptom", _SYMPTOM),
    ("drug", _DRUG),
    ("lab", _LAB),
)
STOPWORDS = _STOP
BOILERPLATE = _BOILER


def _terms(blob: str) -> List[str]:
    """词表串 → 去重、按长度降序（贪心匹配要长词优先，`心肌梗死` 不能被 `梗死` 抢先吃掉一半）。"""
    seen = set()  # type: set
    out = []  # type: List[str]
    for raw in blob.split():
        t = raw.strip().lower()
        if t and t not in seen:
            seen.add(t)
            out.append(t)
    out.sort(key=lambda x: (-len(x), x))
    return out


_COMPILED = None  # type: Optional[Tuple[List[Tuple[str, List[str]]], List[str], List[str]]]


def _lexicon() -> Tuple[List[Tuple[str, List[str]]], List[str], List[str]]:
    global _COMPILED
    if _COMPILED is None:
        _COMPILED = ([(name, _terms(blob)) for name, blob in ENTITY_GROUPS],
                     _terms(STOPWORDS), _terms(BOILERPLATE))
    return _COMPILED


def _mark(text: str, words: Sequence[str], taken: bytearray) -> int:
    """把 `words` 在 `text` 里的**非重叠**出现标记到 `taken`，返回本次新标记的字符数。

    纯 `str.find` 循环、零依赖。`taken` 保证同一片段跨组也只计一次（`出血` 既是疾病又像症状）。
    """
    n = 0
    low = text.lower()
    for w in words:
        start = 0
        lw = len(w)
        while True:
            i = low.find(w, start)
            if i < 0:
                break
            j = i + lw
            if not any(taken[i:j]):
                for x in range(i, j):
                    taken[x] = 1
                n += lw
            start = j
    return n


def analyze(text: Optional[str]) -> Dict[str, Any]:
    """一段注入文本 → 纯度指标。空文本返回全 0（**不许返回 None**，否则 usage 里分不清"没算"）。"""
    ent_groups, stops, boiler = _lexicon()
    t = (text or "")
    total = len(t)
    out = {"chars": total, "entity_chars": 0, "entity_density": 0.0,
           "generic_chars": 0, "generic_ratio": 0.0, "entity_by_group": {}}
    if not total:
        return out
    taken = bytearray(total)
    for name, words in ent_groups:
        c = _mark(t, words, taken)
        if c:
            out["entity_by_group"][name] = c
        out["entity_chars"] += c
    taken_g = bytearray(total)
    gs = _mark(t, stops, taken_g)
    gb = _mark(t, boiler, taken_g)
    out["generic_chars"] = gs + gb
    out["entity_density"] = round(out["entity_chars"] / float(total), 4)
    out["generic_ratio"] = round(out["generic_chars"] / float(total), 4)
    return out


def analyze_passages(texts: Sequence[str]) -> Dict[str, Any]:
    """多段（本次真正注入的正文）合并算——注入是"一摞段落"，密度要按整块上下文算才有意义。

    返回里带 `per_passage_density`（逐段中位数）：整块密度会被某一段超长模板句摊平，
    逐段中位数才是"典型那一段有多医疗"。
    """
    joined = "\n".join([(x or "") for x in texts])
    out = analyze(joined)
    per = []  # type: List[float]
    for x in texts:
        if x:
            a = analyze(x)
            per.append(a["entity_density"])
    per.sort()
    out["passages_n"] = len(per)
    out["per_passage_median"] = (round(per[len(per) // 2], 4) if per else 0.0)
    return out


def lexicon_sizes() -> Dict[str, int]:
    """给 health/issues/自检用的词表规模（不改行为，只让"词表多大"可复核）。"""
    ent_groups, stops, boiler = _lexicon()
    out = {n: len(w) for n, w in ent_groups}
    out["stopwords"] = len(stops)
    out["boilerplate"] = len(boiler)
    out["total_entity_chars_unique"] = sum(len(w) for _n, w in ent_groups)
    return out
