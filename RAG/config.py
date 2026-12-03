"""区域 C（RAG 引擎）配置。禁止在此出现 flask 依赖。"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"


def _dir_from_env(name: str, default: Path) -> Path:
    """环境变量可覆盖的落盘目录；**不设 env 时返回值与硬编码逐字相同**（零行为变化）。

    存在理由＝96 万条全量建库要先落到仓库外的暂存区（`RAG_DEMO_INDEX_DIR` /
    `RAG_DEMO_META_DIR`），那 4~5 小时里现役 10k 库和两个页面照常服务，验收过了再由
    总汇报者整目录搬家切库（实测 Chroma 持久库改名/搬家安全：copytree 后 count、
    schema_str、检索都正常）。暂存与正式库**不能同进程混用**：`vectorstore._CLIENTS`
    按目录缓存 client，换 env 要换进程，否则拿到的是旧目录的 client。
    """
    raw = os.environ.get(name, "").strip()
    return Path(raw) if raw else default


# 三处落盘位置按"生命周期不同"划分，判据与格式见 AGENTS.md 第 5.3 节。
RAW_DIR = _dir_from_env("RAG_DEMO_RAW_DIR", DATA_DIR / "raw")  # 用户原始语料：永久，属用户资产，任何代码不得删除或原地改写。
INDEX_DIR = _dir_from_env("RAG_DEMO_INDEX_DIR", DATA_DIR / "index")  # Chroma 向量库本体（chroma.sqlite3 + 每个 collection 一个 UUID 子目录）：可再生，可整目录删除重建。
META_DIR = _dir_from_env("RAG_DEMO_META_DIR", DATA_DIR / "meta")  # 元数据（documents.jsonl / chunks.jsonl / chunks.sqlite3 / build.json）：可再生，与 INDEX_DIR 同生命周期、一起删一起重建；只存映射不内嵌向量数组。运行时产物一律不落 docs/。

# ── 项目内运行时件（2026-12-03 由总汇报者从 `D:\Cache\RAG_Demo\` 移植进来，用户指令＝
#    「把需要 cache 内的依赖项移植到项目内」）──
# `runtime/` 整目录在 .gitignore 里：里面既有 570 MB 的重排权重（GitHub 单文件 100 MB 上限，
# 本来也进不去），也有探针/评测的复现输入。**项目自带 = 换机器 clone 下来补齐数据文件就能跑，
# 不再依赖某台机器的 D:\Cache**。移植对账：两份 model_int8.onnx 与 tokenizer.json SHA256 逐位相同，
# 文件数 159 == 159（`docs/API_CHANGELOG.md` 12-03 14:4x 那节留了数字）。
RUNTIME_DIR = _dir_from_env("RAG_DEMO_RUNTIME", ROOT / "runtime")
CACHE_DIR = RUNTIME_DIR   # 兼容别名：旧 env `RAG_DEMO_CACHE` 仍能整体改址，新代码一律用 RUNTIME_DIR
if os.environ.get("RAG_DEMO_CACHE"):   # 设了旧变量就整体听它的（暂存建库/多实例那套用法）
    CACHE_DIR = Path(os.environ["RAG_DEMO_CACHE"])
    RUNTIME_DIR = CACHE_DIR


_FALSE_VALUES = ("0", "false", "no", "off", "none", "")   # 小写比较


def _flag_from_env(name: str, default: bool) -> bool:
    """布尔开关。**只有明确写假才算假**（`0/false/no/off/none/空串`），其余一律按 `True` 处理。

    为什么这样设计而不是严格校验取值：这个开关管的是"支撑校验"这一层安全闸，把
    `RAG_DEMO_ANSWER_VERIFY=Flase`（拼错）静默当成"关掉"，等于悄悄把闸门拆了；宁可让
    写错的人得到默认值，再由他自己发现没生效。真要关掉必须显式写 `false`/`0`，注释里写清。
    """
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() not in _FALSE_VALUES


def _ollama_base() -> str:
    raw = os.environ.get("OLLAMA_HOST", "127.0.0.1:11434").strip()
    if raw.startswith(("http://", "https://")):
        return raw.rstrip("/")
    return "http://" + raw.rstrip("/")


OLLAMA_BASE_URL = _ollama_base()

# 均为本机已实测存在的模型（ollama list, 2026-11-30）
EMBEDDING_MODEL = os.environ.get("RAG_DEMO_EMBED_MODEL", "bge-m3:latest")
# 2026-11-30 定案落地：qwen3.5:4b 已 pull 到本机（d8b0f5e9760c，3.3 GB，blob 全在 D:\Ollama\models）。
# 冒烟实测 ollama ps＝3.1 GB / 100% GPU / ctx 4096 / llamacpp，36.8~37.0 tok/s，冷加载 3.7 s（KEEP_ALIVE=5m）。
# 换默认值与"模型真在本地"必须同一次改动，否则 RAG/api.py 的存在性校验会把 /api/health 判成 FAIL。
LLM_MODEL = os.environ.get("RAG_DEMO_LLM_MODEL", "qwen3.5:4b")

# ── ingest 相关（2026-12-01 第一版入库，落盘布局见 AGENTS.md 5.3、语料口径见 5.4）──
# 只认纯文本语料：其他后缀（将来可能是 PDF/DOCX）计入 skipped_files 并回报，不猜格式、不报错。
INGEST_SUFFIXES = (".tsv", ".txt")
MIME_BY_SUFFIX = {".tsv": "text/tab-separated-values", ".txt": "text/plain"}
DOC_ID_LEN = 12                 # doc_id = 源文件 sha256 前 12 位（5.3 对齐规则 2）
COLLECTION = os.environ.get("RAG_DEMO_COLLECTION", "medical_full")  # 2026-12-01 切库：10k 那套退到 data/index_10k 基线对，默认 collection 换成 96 万全量
EMBED_BATCH = int(os.environ.get("RAG_DEMO_EMBED_BATCH", "64"))   # 实测 32 条 0.30 s；批越大请求数越少
EMBED_TIMEOUT = float(os.environ.get("RAG_DEMO_EMBED_TIMEOUT", "180"))
EMBED_TRIES = 3                 # 单批失败按 1/2/4 s 退避重试；三度仍失败则整次 ingest 中止（不留半套元数据）
CLEAN_TEXT = False              # 5.4 表第 3 条的 HTML/实体/URL 清洗**尚未拍板** → 默认关闭、原文照存，状态记进 build.json 的 clean
CONTRACT_VERSION_FALLBACK = "0.6.0"   # 仅在读不到 OpenAPI/openapi.yaml 时兜底；真源是契约 info.version（该文件归 B/总汇报者写，RAG 只读不写）
# 2026-12-03 总汇报者同步：契约 0.5.0 → **0.6.0**（新增 POST /api/ask，非破坏性；paths 条目与
# Flask/config.py:CONTRACT_VERSION 由区域 B 在同一批改动里落）。本处由总汇报者先改，
# 依据＝2026-12-01 那条"三处版本号"教训：漏第三处不报错、只会让 build.json 写进脏版本号。
# 2026-12-01 任务 b 顺带同步：契约已 0.2.0 → 0.3.0（新增 POST /api/search，B 层的
# Flask/config.py:CONTRACT_VERSION 早就是 0.3.0），本兜底值漏改会让 ingest() 在
# 读不到 yaml 时把旧版本号盖进 build.json，且每次重建都多一条"不同步"issue。
SOURCE_CORPUS_TOTAL = 960526    # medical 域全量 passage 数（逐行实测，出处 data/datasets/SOURCE.txt），用来在 build.json 标明本次是部分索引
# 2026-12-01 任务 C-3：ingest() 已改成**按批流式**（任何时刻内存里只有当前批的行），
# 原先那条"整表驻留超过 20 万行直接 RuntimeError"的死闸已删除——它在 96 万行上是必炸的。
# 这个常量保留下来，语义换成**单批驻留上限**的护栏：batch_size 超过它 = 你在一次性拽太多行，
# 是调用方写错而不是规模超限，所以 ingest() 会拒绝并要求改小批次（不炸在 96 万这个总数上）。
IN_MEMORY_ROWS_LIMIT = int(os.environ.get("RAG_DEMO_IN_MEMORY_ROWS_LIMIT", "200000"))

# ── search 相关（2026-12-01 第二版：检索落地）──
SEARCH_K_DEFAULT = int(os.environ.get("RAG_DEMO_SEARCH_K", "20"))  # 2026-12-01 由用户拍板 10→20：96 万候选口径实测 hit@10 43.90 → hit@20 47.00（+3.1pp）
SEARCH_MAX_K = 100              # 单次检索硬上限：k 再大属"把整库拽出来"，需要就显式改这里
SEARCH_DEDUP_DEFAULT = False    # 5.4 表第 6 条要求先报"不去重"的原始指标 → 默认关，去重是可选项

# ── 问答（2026-12-02 任务 C-4 落地三层；同日任务 C-5 把注入规模提到 k=25 档并加"支撑校验"层）──
# 口径出处＝AGENTS.md 第 8 节第 11/12 条（C-4）+ 本任务的四层口径；k 与预算的全部实测数字来自
# 总汇报者 2026-12-02 的探针（脚本 $SCRATCH\k25_probe.py / k25_analyze.py /
# k25_paired.py，产物 D:\Cache\RAG_Demo\k25_probe\{phase1,phase2_rows,coverage,paired2025}.json）。
#
# 为什么是 25（不是 20 也不是 30）——现役 medical_full、ef_search=400、全量 dev 1,000 题、每档独立检索：
#   hit@10 438 / hit@20 470 / **hit@25 481–482** / hit@30 492 / hit@50 515 / hit@100 548
#   金标名次分布：rank 11–15 ＝16 题、16–20 ＝15 题、**21–25 ＝12 题**、26–30 ＝10 题 ⇒ 用户拍板取 25、否掉 30。
#   paired A/B（金标恰在 21–25 的那 12 题，同问句分别跑 k=20/k=25 的"草稿+校验"）：可用答案 6 → **9** 题，
#   净增 3、净减 0；端到端增益 ≈+0.3pp of 1,000（**样本仅 12 题，1 题＝8.3pp，属噪声带**）⇒ 取 25 的理由是
#   "无一下降 + 每发只多约 250 token"，不是指标提升。
#
# 预算必须跟着提，否则 k=25 是空提（1,000 题全量算注入段数与 prompt 字数，系数 0.647 tok/字，真值 0.67）：
#   2,600/220（C-4 现行）：只有 **435/1000** 题能注满 25 段，中位注入 22 段，max 2,450 字≈1,585 tok（39% ctx）
#   4,600/140：1,000/1,000 注满，max 3,965 字≈2,565 tok（63%），段内截断 4,422 次
#   **5,200/160（本任务采用）：1,000/1,000 注满，max 4,445 字≈2,876 tok（70% ctx），段内截断 3,334 次**
#   6,100/220：能注满、只截 1,528 次，但 max≈3,487 tok（85%），叠加校验调用与输出后逼近 92% ⇒ **不安全，弃**
# 服务端真值账（120 题实测 prompt_eval_count，方案 4,600/140）：草稿 prompt med 1,583／p95 2,011／**max 2,663**；
#   校验 prompt med 1,634／**max 2,722**（第二次调用只多约 51 token）；草稿输出 eval_tokens **med 46／max 100**
#   ⇒ ANSWER_NUM_PREDICT=220 够用且没触发截断，**保持 220 别下调**；整链（检索+草稿+校验）**2.9 s/题**。
# ⚠ **C-7（2026-12-03 10:2x，用户拍板，覆盖我 10:1x 那版）：默认槽位 10 → 15。**
# 背景事实（仍然成立）：25 当初只落在 `ANSWER_MAX_K`（天花板），默认值却是另一把键 ⇒ 线上传不进 k 时
#   `slots = min(k_eff, ANSWER_RRF_SLOTS) = min(10, 25) = 10`（`RAG/answer.py:419`），线上跑的是
#   一档从没标定过的口径。本次把默认值往上抬，抬到 **15** 而不是 25＝用户在"误杀"与"交付"之间取的折中。
# ⚠ **口径必须写清（否则后人会以为判据跟着变了）**：
#   * **全部判据标定都是在 25 槽上做的**——可及 **507**／池深拐点 **100**／`p1` 阈值 **0.1573**
#     （出处 `$SCRATCH/restandardize_p1.py` ＋ `c6_accept/b1_rows.jsonl`，n=1,000、batch=1）。
#   * 默认 **15** 槽的同尺实测（n=1,000，`c6_accept/slot_sweep.json` 的 `"15"` 档）：
#     **可及 492／th@70 0.1588／误杀 21.54%（106 题）／交付 38.6%（386 题）**；注入字数中位 1,242／
#     p90 1,695／max 2,303＝超 5,200 字预算 **0%**；RRF 命中 492（vs 10 槽 475／25 槽 508）。
#   * ⇒ **阈值不改、也不必因为改默认而重标**：槽位 10/15/20/25 四档实测 th@70 只差 **≤0.0016＝噪声内**
#     （0.1583／0.1588／0.1582／0.1572），**0.1573 在 15 槽下直接适用**。要重标只在改
#     池深／temperature／量纲／库 这四件事时（见下面 `ANSWER_REFUSE_P1_BELOW` 的绑定块）。
#   * 逐档边际（同尺＝各档自己的 th@70）：10→15 交付 **+3 题**（383→386）、15→20 **+5**、20→25 **+5**；
#     若统一按旧阈值 0.1546 比则 15→25 是 **+8 题**（392→400）——两个数都真，分别是两把阈值下的账。
# 自测口径：`want_pool = max(15, RERANK_POOL=100) = 100 = SEARCH_MAX_K`，**正好等于上限、不触发**
#   `answer.py` 里那条「一级池被截到 SEARCH_MAX_K」的 issue（把 `RERANK_POOL` 调大才会触发）。
ANSWER_K_DEFAULT = int(os.environ.get("RAG_DEMO_ANSWER_K", "15"))   # C-7：10→15（用户拍板的折中档；判据标定仍在 25 槽）
ANSWER_MAX_K = int(os.environ.get("RAG_DEMO_ANSWER_MAX_K", "25"))   # C-5：10→25（天花板＝hit@25 481）
# 两个相似度阈值都**不是判据**，判据是"模型自判 NO_EVIDENCE"+"第二发支撑校验"。依据（96 万库实测）：
# 最近的一条 OOD「心情不好怎么办」top1 距离 0.2065 ⇒ score 0.7935，比 65.2% 的 rank1 命中题还近；闸门抬到
# 0.72 才拦得住 90% 无关句，但那会误拒 33.4% 真命中（我在 1,000 题上独立复算过这两个数，逐位吻合）。
# ⇒ 0.60 只做"明显离谱就别调模型"的省钱粗筛（实测只拦 11/1000 域内题），0.70 只负责挂降级提示
#   （[0.60,0.70) 覆盖 310/1000 ⇒ 横幅约 1/3 频率，这是产品要预期的）。换库/换模型必须重标。
ANSWER_SIM_GATE = float(os.environ.get("RAG_DEMO_ANSWER_SIM_GATE", "0.60"))
ANSWER_CAVEAT_BELOW = float(os.environ.get("RAG_DEMO_ANSWER_CAVEAT", "0.70"))
ANSWER_NUM_PREDICT = int(os.environ.get("RAG_DEMO_ANSWER_NUM_PREDICT", "220"))  # 120 题实测输出 med 46/max 100，别下调
ANSWER_GEN_TIMEOUT = float(os.environ.get("RAG_DEMO_ANSWER_TIMEOUT", "120"))
ANSWER_GEN_TRIES = int(os.environ.get("RAG_DEMO_ANSWER_TRIES", "2"))   # 只重试连接/超时/5xx；404"模型不存在"重试也变不出来
ANSWER_PASSAGE_MAX_CHARS = int(os.environ.get("RAG_DEMO_ANSWER_PASSAGE_CHARS", "160"))   # C-5：220→160，给 25 段腾预算
ANSWER_PROMPT_MAX_CHARS = int(os.environ.get("RAG_DEMO_ANSWER_PROMPT_CHARS", "5200"))    # C-5：2600→5200，实测 max 2,876 tok＝70% ctx
# ── 第二发"支撑校验"（C-5 新增，AGENTS 第 8 节第 11 条由本任务扩成四层）──
# 实测价值（120 题分层，方案 4,600/140）：r1 桶 24 SUPPORTED / **0 UNSUPPORTED（零误杀）**；
#   35 道 UNSUPPORTED 里 17 道与"长拒答"重叠、**18 道是净拦下的真无据作答**（其中 qid 409 编造禁忌、
#   qid 754 跨部位移植＝确凿幻觉拦对；qid 719 逐字复述被引段落＝**确认误杀 1 例**，整体误杀量级 1–2/120）。
# 残留风险（别把它当闸门）：SUPPORTED 桶仍有 20/78 的字面覆盖度 <15%，miss 桶 18 题被放行（qid 622 覆盖
#   2.3% 也放行）⇒ 校验层**降低**无据作答，不消除。
ANSWER_VERIFY_ENABLED = _flag_from_env("RAG_DEMO_ANSWER_VERIFY", True)
ANSWER_VERIFY_NUM_PREDICT = int(os.environ.get("RAG_DEMO_ANSWER_VERIFY_NUM_PREDICT", "8"))  # 只输出一个英文词

# ── 重排 + RRF 注入选择 + `p1` 判据（2026-12-03 任务 C-6 落地）──
# 全部数字口径＝**n=1,000 全量 dev、离线复算自已落盘的 200 维分数向量**，不是我这轮在线跑的。
#   产物：D:\Cache\RAG_Demo\rerank_probe\{full1000_rows.jsonl, cos200_scores.jsonl, rrf_summary.json,
#         pool_depth_summary.json, three_path_summary.json, cascade_summary.json, gate_summary.json}
#   脚本：$SCRATCH\{rerank_full1000.py, rrf_full.py, pool_depth_sweep.py,
#         three_path_probe.py, cascade_probe.py, gate_probe.py}
# 注入选型（槽位一律 25，池深 200 口径）：cos25 **482**／纯重排 rr25 515（丢 15 道 cos25 原有命中）／
#   配额 10+15 518（丢 7）／配额 15+10 514／20+5 504／**RRF k=30＝517、只丢 2**；k∈[4,30] 全稳 515~517。
#   518 vs 517 差 1 题＝0.1pp，在 ±0.2pp 噪声带内不可分辨 ⇒ 选 RRF 的理由是**损失面最小＋免旋钮＋只吃名次**。
# 池深 100（已定档）：**RRF30＝506／rr25＝509／cos25＝482**；rr25 反超 3 题属"1~3 题不可分辨"，
#   但它丢 9 道 cos25 原有命中而 RRF 只丢 2 ⇒ 仍取 RRF，别因为命中数改成纯重排。
RERANK_ENABLED = _flag_from_env("RAG_DEMO_RERANK", True)
# 权重是**环境件**（570 MB int8 onnx + tokenizer.json），**不进 git**（见上面 `RUNTIME_DIR` 那段）；
# 缺失时 `rerank.available()` 返回 False ⇒ answer() 自动退回"纯余弦 cos-k"口径并在 issues 里写明，不抛异常打死问答。
# ⚠ 但退回之后**第 2.5 层 `p1` 判据整层失效**（`p1` 由重排分算出），阈值 `ANSWER_REFUSE_P1_BELOW` 不再适用
#    ——降级不是无损的，这条写在 AGENTS §8 第 20 条的表里。
RERANK_MODEL_DIR = _dir_from_env("RAG_DEMO_RERANK_DIR", RUNTIME_DIR / "reranker" / "bge-reranker-v2-m3-int8")
# 一级重排池深。用户 2026-12-03 拍板＝100（否掉 200）：边际兑换率＝无→100 每 1pp 交付花 2.21 s，
# 100→200 花 5.33 s（翻倍）⇒ 拐点在 100。池深扫描（命中／AUC／误杀／阈值／外推秒）：
# 50→497／0.828／21.5／0.219／3.2；75→504／0.831／19.8／0.175／4.8；**100→506／0.835／19.4／0.1546／6.4**；
# 150→513／0.840／18.5／0.126／9.6；200→517／0.836／18.8／0.1096／12.8。
#   ⚠ 这张表的**阈值列出自 batch=24 那把尺**，只用来读池深的边际兑换率；池深 100 的终值见下面
#   `ANSWER_REFUSE_P1_BELOW`（batch=1 重标＝**0.1573**）。
# ⚠ 上面那张表的秒数是**线性外推**：batch=1 实测中位 **5.88 s/题**（n=299）＝6.4 的 −8.2%（在 ±20% 内，
#   量级不用改）。⚠ 阈值列（0.219/0.175/0.1546…）是 **n=1,000 全量**标的，我在 qid 前缀样本上算到的
#   数齐低 11~13%，那是**样本口径差**、不是池深尺子变了（同样本配对下批形只差 ±0.005）。
RERANK_POOL = int(os.environ.get("RAG_DEMO_RERANK_POOL", "100"))
# ⚠ **192 不要顺手调大**：已量收益上限＝4 题＝0.4pp（39 道"金标在池里但重排没排进 top-25"里金标
# 真被 192 截断的只有 4 道），代价≈2× 重排时间，低于噪声带，2026-12-03 已关闭该方向。
RERANK_MAX_LEN = int(os.environ.get("RAG_DEMO_RERANK_MAX_LEN", "192"))
# ⚠ **批形默认＝1，不是探针里的 24**（2026-12-03 复工定案）。**两条实测理由**：
#   ① **确定性**：batch=1 时每条序列只按自身长度过图 ⇒ 分数只依赖 `(query, passage, max_len)`，
#      与池深、批组成无关 ⇒ **一次打分可同时给池深 50/75/100 各档用（取前缀即可）**，不必每档重标；
#   ② **更快**：实测中位 **5,878 ms/题**（n=299，p95 8,590／max 12,210）＝比按 CPU 线性外推的 6,400 ms
#      低 **8.2%**、比 batch=24@池深100 快约 **20%**（3 题对照 `D:\Cache\RAG_Demo\c6_accept\batch_shape.json`：
#      ms100＝4,864/8,674/6,695 vs ms_batch1＝4,271/6,972/5,408）。
# 背景事实（**不许再写成"不用 batch=1 阈值就复现不出来"**）：int8 ONNX 图确有 **padding 泄漏**——同一对
# 文本单跑 vs 右补到 192（mask 正确）Δ＝+0.013~−0.219，mask 全给 1 再变 −0.72~−1.19
# （`c6_accept/_pad_mechanism.py`）；batch=24@池深200 与 batch=24@池深100 的单题分数最大差 1.07 logit、
# top-25 名次差约 3 条。**但同样本配对实测：批形对"拒 70% 阈值"的影响只有 ±0.005、符号还随样本翻
# ＝落在噪声里**（n=100：0.1372 vs 0.1426；n=200：0.1421 vs 0.1395——总汇报者 2026-12-03 复核），
# 且 RRF 命中数逐题相同（138 vs 138）。⇒ 选 batch=1 是"**挑一把固定尺**"（确定性＋更快），
# 不是"batch=24 就算错"。改回 24 仍是换量具，要重标 `ANSWER_REFUSE_P1_BELOW`。
RERANK_BATCH = int(os.environ.get("RAG_DEMO_RERANK_BATCH", "1"))
# onnxruntime 的 intra 线程数。她台账（12.8 s/题@pool200）就是 14 线程量出来的，写死会让换机器复算
# 对不上；比 8 键台账多出的第 9 个键，属我这轮加的（已在回传里点明）。
RERANK_THREADS = int(os.environ.get("RAG_DEMO_RERANK_THREADS", "14"))
# RRF 融合常数与槽位数：`score = 1/(k+cos_rank) + 1/(k+rr_rank)`，名次＝**各自排序里的位置（1 起）**。
ANSWER_RRF_K = int(os.environ.get("RAG_DEMO_ANSWER_RRF_K", "30"))
ANSWER_RRF_SLOTS = int(os.environ.get("RAG_DEMO_ANSWER_RRF_SLOTS", "25"))
# ── C-8 第 2 项：注入前修剪（**默认关闭**，开了就是换判据口径，必须重跑 c7 那批对照）──
# 语义：RRF 选出 slots 段之后，按题内 softmax 概率 `p_i` 丢掉 `p_i < FLOOR` 的段；
#   若剩余不足 `MIN_KEEP` ⇒ **按分数强行补回到 `MIN_KEEP`**（安全阀：医疗场景宁可多给噪声、
#   不可漏关键证据）。注入序仍按 RRF 名次，修剪只删不换序（`RAG/rerank.py:prune()`）。
# 总汇报者离线数（n=1,000、池深 100、**15 槽起**，`c6_accept/prune_probe.json`＋`purity_probe.json`）：
#   不修剪可及 **491**／floor=0.01 → 平均 **9.98** 段、可及 **483**／＋min_keep=8 → **11.07** 段、**484**
#   ⇒ **min_keep 在 23.4% 的题上触发，只兜回 1 题**；同段数对照 floor 483 ＞ 纯重排名次截断 476
#   ＞ RRF 名次截断 474（＝按概率筛比按名次筛留得更准）。
# ⚠ 这层是**判据无关、但与生成有关**的：c7-15 轮已观测到"上下文变短 ⇒ 第三发支撑校验多拒 2 题
#   （qid 35／8）"，所以开启前必须先量校验层 UNSUPPORTED 的变化（任务书 C-8 第 2 项必测项）。
#   实测若交付数下降 ⇒ 结论写"该层不得上线"、保持默认关，**不要因为"它能去噪"就打开**。
# ── C-8 第 1 项：生成端提示词的两条互斥分支（默认开）＋截断告知 ──
# `ANSWER_PROMPT_BRANCHING=false` ⇒ 退回 12-02 那版单出口提示词（`answer.SYSTEM_PROMPT_LEGACY`），
# 属**可回退的 A/B 杠杆**：本轮验收就是靠它在同一进程里跑 before/after 两轮（同环境、同 qid）。
# 关掉以后第 4 层（模型自判 NO_EVIDENCE）行为与 C-6/C-7 逐字一致，`REFUSE_RESIDUE_MAX` 那套判据不动。
ANSWER_PROMPT_BRANCHING = _flag_from_env("RAG_DEMO_ANSWER_PROMPT_BRANCHING", True)
# 独立一把开关：告知模型"部分段落已被裁到 160 字"。今日实测 38 题里 17 题有裁断、最多 11 段，
# 不告知就会让模型把"段落没写到"读成"资料自相矛盾"⇒ 这条是分支二能成立的前提，但仍可单独关。
ANSWER_PROMPT_TRUNC_NOTE = _flag_from_env("RAG_DEMO_ANSWER_TRUNC_NOTE", True)
RERANK_PRUNE_ENABLED = _flag_from_env("RAG_DEMO_RERANK_PRUNE", False)
RERANK_PRUNE_FLOOR = float(os.environ.get("RAG_DEMO_RERANK_PRUNE_FLOOR", "0.01"))
RERANK_PRUNE_MIN_KEEP = int(os.environ.get("RAG_DEMO_RERANK_PRUNE_MIN_KEEP", "8"))
# ── C-8 第 4 项：上下文纯度（`RAG/purity.py`，零依赖、纯正则＋词典）──
# 用途是**监控**（这批注入到底有多"医疗"），不是判据；上线前先做相关性自检，
# 相关性≈0 就按任务书写进 issues 并禁止当指标引用（bigram 离散度已踩过：中位 0.9649、
# 金标在不在集内只差 0.0006＝饱和无判别力，作废）。
# ⚠ **自检结果（12-03 离线 n=1,000，`c6_accept/c8_purity_corr_offline_r1.json`）＝没过闸**：
#   entity_density 金标在/不在注入集的中位差 **−0.0031**（反号）、点二列 r −0.0738；
#   generic_ratio 差 −0.0041、r −0.0839；与 `p1` 的 Spearman −0.058／−0.129。
#   （36 题小样本那轮给出的 gap 0.0206／r 0.285／generic r −0.496 **不复现**＝分桶过采 miss 的假象。）
#   ⇒ 保留计算只作**分布漂移观测**（语料/embedding/重排换代看整体挪没挪），`answer()` 每进程报一次
#   issue 说明"不可当指标引用"；要关掉置 `RAG_DEMO_PURITY=false`（两个键仍在 usage 里，值为 null）。
PURITY_ENABLED = _flag_from_env("RAG_DEMO_PURITY", True)
# ── C-8 第 3 项追加的根因修复：查询期 `count()` 的 TTL 缓存（0＝关，退回每调一次）──
# 依据（`c6_accept/c8_search_instrument_r1.json`，同进程 24 题逐次计时）：96 万集合上
# `col.count()` 稳态中位 **≈353 ms**、轮中偶发 **8,867.9 ms**、进程首调 **52,193 ms**；
# 而 12-01 记的 ≈0.8 ms 是 **1 万集合**的旧尺，已在 `vectorstore.count()` 文档串里作废。
# ⇒ 检索热路径的长尾在**集合级 count()**，不在"取 100 条正文"（那半段实测 ≈45 ms，见
#   `c8_docs_cost_probe.json`）。TTL 取 300 s 是"一次突发只付一次 count"与"跨进程重建最坏
#   5 分钟读到旧条数"的折中；本进程 ingest 结束会显式 `vectorstore.clear_count_cache()`。
SEARCH_COUNT_TTL_S = float(os.environ.get("RAG_DEMO_SEARCH_COUNT_TTL", "300"))
# ⚠⚠ **`p1` 阈值绑死四件事，换任一必须重标**（重标办法＝在 `b1_rows.jsonl` 这类离线分数上跑
# `$SCRATCH/restandardize_p1.py`／`three_path_probe.py` 那套分位点口径，不要在线拍脑袋）：
#   1. **池深**——`p1 = softmax(池内重排分).max()`，分母项数随池深变：
#      **池深 100 ↔ 0.1573（本键当前值，n=1,000 全量、batch=1 终标）**；
#      ⚠ 旧表里的「池深 200 ↔ 0.1096」是**旧尺口径（batch=24@池深200）标的、从没在 batch=1 上重标过，
#      已作废**——真要用池深 200，必须先在 batch=1 上重打一遍分再标，不许把 0.1096 当同级值搬过来；
#   2. **softmax temperature＝1**（原始 logits 直接进 softmax，没有任何缩放）；
#   3. **int8 分数量纲**——换成 fp16/fp32 权重或换 reranker 型号，logit 的离散度就变，`p1` 全变；
#   4. **当前 collection（medical_full 96 万）＋embedding（bge-m3）**——换库/换模型＝换分布。
#   ＋ **槽位数**：槽位 10/15/20/25 四档实测 th@70 只差 **≤0.0016＝噪声内**（`c6_accept/slot_sweep.json`）
#     ⇒ **改默认槽位不必重标这把阈值**（变的只是"可及/命中"的定义，不是 `p1` 的分布）。
# 语义：它是"打到**拒答召回＝70%**"反解出来的分位点（`np.percentile(p1[不可及], 70)`），
# **不是**一个绝对质量线；跨样本迁移实测拒答率有 **±6pp 抖动**（前半标→后半 62.7%/74.9%）。
# 同尺实测操作点（**n=1,000 全量 dev、batch=1、池深 100、25 槽**；出处＝总汇报者
# `$SCRATCH/restandardize_p1.py`，数据 `D:\Cache\RAG_Demo\c6_accept\b1_rows.jsonl` 满 1,000 行）：
#   可及 **507**／AUC **0.826**／**误杀可及 21.9%**／**交付 39.6%**；1 题＝0.1pp，±0.2pp 是建图噪声带。
# 互验：我的 `_slot_sweep.py` 在同档独立算到 **0.1572**，与她 0.1573 差 **0.0001** ⇒ 两套实现一致。
# ⚠ 早期文档里的 0.1546／0.1096 都出自 batch=24@池深200 那把尺，**别再引用**（那把尺对同池深只差
#   ±0.005＝噪声内，但既然换了一把就应当用新尺的数）。
ANSWER_REFUSE_P1_BELOW = float(os.environ.get("RAG_DEMO_ANSWER_P1_MIN", "0.1573"))
# ── C-10 第 1 项：`p1` 判据的**高 logit_max 豁免线**（用户现场撞出来的误杀）──
# 现象：问「糖尿病有什么症状」被第 2.5 层拦下（`p1=0.1412 < 0.1573`、`generate_ms=0`＝模型
# 从没被问过），而来源第 1 条 pid 231624 就是正确段落。机制：`p1 = softmax(池内 100 条重排
# logits).max()` 量的是**证据集中度**——这题 `rr_logit_max=6.0992`、`median=2.9494`，池里有
# 十来条同样强的正确段落并列第一，概率被摊薄。**越常见、语料里答案越多且质量相当的问题，`p1` 越低**，
# 方向与"该不该答"相反。同义翻转实测：「糖尿病有什么症状？」p1=0.1475 拒／「糖尿病的症状有哪些」
# p1=0.2498 答。
# 于是第 2.5 层改双条件：**拒 ⟺ p1 < 0.1573 且 rr_logit_max < 本键**。
# ⚠⚠ **本键是未归一化 logits 的绝对量，不是质量线**，也不是概率——它只是 12-03 定下的一个操作点。
#   绑定前提（换任一必须重标，与 `ANSWER_REFUSE_P1_BELOW` 那四件事**同一批**再加一条）：
#   reranker 型号＋量化方式（int8）＋池深 100＋softmax temperature=1＋当前 collection
#   （medical_full 96 万）＋embedding（bge-m3）。取不到 `rr_logit_max`（None／非数值／重排
#   没生效）时**不豁免**＝退回单条件行为，禁止把 None 当 0 比较（那会让所有题都被豁免＝整层失效）。
# 取值依据（出处＝`tools/probes/p1_exempt_probe.py`，产物 `runtime/eval/p1_exempt/p1_exempt_r1.json`）：
#   离线 n=1,000（`runtime/eval/c6_accept/b1_rows.jsonl`，softmax 复算与线上 `p1` 逐行一致）扫
#   θ∈{8,6.5,6,5.5,5,4.5,4,3.5,3}——**θ=6.0 时误杀可及 111 题（与现规则一字不变）、拦住未命中
#   345→342（−3 题）**；θ=4.0 救 10 题但放走 17、θ=3.0 救 28 放 69 ⇒ 兑换率不划算，**定 6.0**。
#   在线 14 发实测（总汇报者 `RAG_DEMO_ANSWER_P1_MIN=0` 关闸跑的 `_dbg/p1off_rows.jsonl`）：
#   糖尿病 6.0992／糖尿病？6.2969／高血压 6.5139 三发放行后都是 SUPPORTED 且答案可用；
#   而 8 道 dev 误杀题 `lmax` 全部 ≤4.12、感冒了怎么办 3.19 ⇒ 6.0 恰好只放行这一类。
ANSWER_REFUSE_LOGIT_MAX_EXEMPT = float(os.environ.get("RAG_DEMO_ANSWER_LMAX_EXEMPT", "6.0"))
# ── C-10 第 2 项：把答案尾部的**缺口声明**剥掉（显示侧与校验侧同一份文本）──
# 分支提示词（`answer.py:93`）要求模型在答案末尾另起一行写「依据不足：…」，有冲突再加一句
# 「段落X与段落Y不一致：…」。这两句是给**判据层**看的自我声明，原样显示就成了页面上的
# "答案＋我不确定"（12-03 试卷一实测：17/100 题草稿含此句、**8 题直接挂在放行答案尾部**）。
# 已量收益（`tools/probes/gap_note_probe.py` 同尺配对）：6 题里剥掉那句 **5/6 从 UNSUPPORTED
# 翻回 SUPPORTED**（对照 6/6 复现）⇒ 校验层拿到的候选不再包含模型自己的免责声明。
# 三条硬边界（写在 `answer.strip_gap_notes()` 里）：只剥**行首**匹配的整行；含 `NO_EVIDENCE`
# 标记的行**绝不剥**（不许影响 `kind=="embedded"` 判定与 `REFUSE_RESIDUE_MAX=20`）；
# 剥完若为空则**不剥**。`raw_answer` 永远保留未剥的原草稿＝审计真源；`citations` 正文一字不动。
ANSWER_STRIP_GAP_NOTES = _flag_from_env("RAG_DEMO_ANSWER_STRIP_GAP", True)

# ── 建库参数（2026-12-01 任务 b：修 HNSW 近似损失，实测压低每档 ≈2.6pp）──
# 判据：`collections.schema_str` 里的 hnsw 参数是**建库那一刻**写进去的，不是查询期旋钮；
# 默认 ef_search=100，且它**不随 n_results 涨**（n_results=20/50/100 都取不到真最近邻）
# → 要改只能重建 collection。空间距离必须保持 cosine，理由见 vectorstore 的 docstring。
HNSW_SPACE = "cosine"
HNSW_EF_SEARCH = int(os.environ.get("RAG_DEMO_HNSW_EF_SEARCH", "400"))

# ── 元数据文件名（2026-12-01 任务 C-3 新增 chunks.sqlite3 / ingest_progress.json）──
# chunks.jsonl 是 5.3 口径下的"可 diff 元数据"（格式与字段一字未改）；chunks.sqlite3 只是
# **查询期索引**，由同一次 ingest 的同一批行写出，供 search() 逐条回查字偏移，
# 避免 96 万行 ×197 B ≈ 180 MB 的 JSON 全量载入。两者行数必须相等（一致性自检在 search 里）。
CHUNKS_JSONL_NAME = "chunks.jsonl"
CHUNKS_DB_NAME = "chunks.sqlite3"
DOCS_JSONL_NAME = "documents.jsonl"
BUILD_JSON_NAME = "build.json"
INGEST_PROGRESS_NAME = "ingest_progress.json"   # 追加式建库的提交点（行数 + 字节水位），见 RAG/ingest.py

# ── dev 评测（只读数据集，绝不入库；口径见 AGENTS.md 5.4 与第 9 节那条"不把 qrels 当语料"）──
MEDICAL_DIR = DATA_DIR / "datasets" / "Multi-CPR" / "Multi-CPR" / "data" / "medical"
DEV_QUERY_FILE = MEDICAL_DIR / "dev.query.txt"   # 1,000 行 qid<TAB>query
DEV_QRELS_FILE = MEDICAL_DIR / "qrels.dev.tsv"   # 1,000 行 qid<TAB>0<TAB>pid<TAB>1，每 qid 恰好 1 个金标
EVAL_OUT_DIR = RUNTIME_DIR / "eval"               # 评测产物落**项目内 `runtime/eval/`**（12-03 从 `D:\Cache\RAG_Demo` 移植；整目录 .gitignore，不写 data/ 也不写 docs/）

