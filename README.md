# RAG_Demo — 中文医疗段落检索与本地问答（全本地，无云 API）

一个**跑在自己机器上的中文医疗知识库**：96 万条 UGC 医疗段落 → bge-m3 向量化 → Chroma 向量库 →
向量检索 → cross-encoder 重排 → RRF 注入 → `qwen3.5:4b` 生成 → **四层拒答判据** → 页面作答。
链路是 `Web（原生 HTML+CSS+JS）→ HTTP → Flask → RAG 引擎 → Ollama`，四区严格隔离，接口有 OpenAPI 契约与自检闸门。

**当前状态**：契约 **v0.6.0**，4 条路由（`/api/health`、`/api/index/rebuild`、`/api/search`、`/api/ask`），
两个页面（运维工作台 `/`、普通用户页 `/user.html`），自检 `python tools/check_contract.py` → OK。

## 这个项目的重点不是"能答"，是"知道什么时候不该答"

医疗 UGC 语料里检索出来的段落**本身就可能互相矛盾**，而纯向量检索**没有"无关"这个概念**——
问「今天天气怎么样」它也会返回 10 条看着很像样的医学段落。所以作答侧有四层＋一个降级提示：

```
① 急症词表命中  → 置顶"立即就医/拨 120"（排在拒答之前：急症问句不能只得到一句"没查到"）
② 余弦粗闸 top1_score < 0.60 → 直接拒，连重排都不跑（省钱路径，实测 450 ms）
②.5 重排 p1 < 0.1573 **且** 池内 logit_max < 6.0 → 生成前就拒（双条件；p1 ＝ 池内重排 logits 的 softmax 最大值）
③ 模型自判 NO_EVIDENCE → 拒（"标记出现即拒"，防泄漏式脏输出）
④ 第二发支撑校验 UNSUPPORTED → 拒（抓"金标在场但答案编内容"）
⑤ 肯答但 top1_score < 0.70 → 作答，但挂"参考段落相关度较低"
```

第 ②.5 层为什么是**双**条件：`p1` 量的是**证据集中度**，不是相关性——「糖尿病有什么症状」这种
语料里答案又多又齐的常见问题，池里挤进 6～8 条同等高分段落会把概率摊平（实测 `p1=0.1412` 而
`logit_max=6.0992`，模型根本没被问过）。所以池内确有强相关段落时放行，交给第 ③④ 层判。
另外第 ④ 层看到的候选文本**已剥掉**答案尾部的「依据不足：…」自我声明（显示侧同批剥离，原草稿留在
`raw_answer` 里可审计，剥了几句写进 `issues`）——不剥的话模型自己的谨慎会被校验层误当成"这说法没依据"。

判据全部来自实测而不是直觉：**单一距离阈值不能当拒答判据**（最近的一条 OOD 问句 top1 距离 0.2065，
比 65.2% 的真命中题还近），**重排分是未归一化 logits**（实测 −11.03～+8.90，80.8% 为负），
所以页面上永远看不到百分比，只给名次或三档标签。

## 快速开始

```
pip install flask chromadb requests          # 其余（numpy/onnxruntime/tokenizers）随 chromadb 带入
ollama pull bge-m3                           # 1.2 GB，embedding
ollama pull qwen3.5:4b                       # 3.3 GB，生成
python Flask/app.py                          # 起服务，然后开 http://127.0.0.1:8090/
```

### ⚠ 自备清单（**这三样都不随仓库分发**，缺了会静默降级或跑不起来）

| 需要的东西 | 放哪 | 缺了会怎样 |
|---|---|---|
| **天池 Multi-CPR 数据集**（`medical` 域，511 MB） | `data/datasets/Multi-CPR/…/data/medical/` | **检索评测跑不了**。本仓库**只放评测集的消费代码，不放评测集本身**：`dev.query.txt` / `qrels.dev.tsv` 属第三方数据，**既不入库、也不二次分发**（qrels 一旦进了知识库等于自测作弊，指标全废）。`tools/tests/exam01_v0.5.0_test/build_bank.py` 需要你自己有这份数据才能生成题库 |
| 语料副本 | `data/raw/medical_passages_full.tsv`（960,526 行，从上面的 `corpus.tsv` 复制） | 建不了索引。`/api/index/rebuild` 是**先删后建、约 5 小时**的高危操作，已加 `confirm="DROP_INDEX"` 闸 |
| **cross-encoder 重排权重** `bge-reranker-v2-m3` int8 ONNX（约 570 MB） | `runtime/reranker/bge-reranker-v2-m3-int8/` | **不是报错，是换尺子**：`rerank.available()` 返回 False → `answer()` 自动退回纯余弦注入并写进 `issues`，**但第 ②.5 层的 `p1` 判据整层失效**（`p1` 由重排分算出），阈值 0.1573 不再适用。因 GitHub 单文件 100 MB 上限，权重只能自行下载后放进 `runtime/` |

`runtime/` 整目录在 `.gitignore` 里；它也可以指到别处——`RAG_DEMO_RUNTIME` 环境变量（或沿用旧名 `RAG_DEMO_CACHE`）
整体改址，`RAG_DEMO_RERANK_DIR` / `RAG_DEMO_INDEX_DIR` / `RAG_DEMO_META_DIR` / `RAG_DEMO_RAW_DIR` 单独改。

## 拿到仓库之后：三种把知识库跑起来的方式

新 `clone` 里 **没有** `data/index` 与 `data/meta`（那是可再生产物）。所以下面三选一。

**① 用随仓库分发的演示库（约 10 秒，推荐先走这条）**

```
python tools/restore_index.py --verify
$env:RAG_DEMO_COLLECTION="medical_10k"; python Flask/app.py     # PowerShell（bash 用 RAG_DEMO_COLLECTION=… python Flask/app.py）
```

包是 `dist/medical_demo_10k.tar.gz`，**49.93 MiB、1 万条 × 1024 维、cosine、`ef_search=400`**，
装完 `health` 就是 `built=true`、`search` 有真命中（本机实测 4.7 s、`collection_count=10000`、top1 pid 1254）。
**作答要分两种条件说**：配了重排权重时 `answer` 能出带依据段落编号的答案（实测 10.4 s）；
**只 clone、不放权重时同一题会拒答**——我拿一份干净的 clone（`runtime/` 不存在、`rerank.available()=False`）
实测过：`refused=true / refuse_reason=unsupported_by_evidence / usage.p1=None / rerank_mode="cos"`、5.7 s，
页面显示「语料中未找到相关内容」。这不是 bug：`p1` 闸与 RRF 注入增益都由重排分算出来，缺权重就整层没有，
退回"余弦前 15 段"后第 ④ 层支撑校验更容易判 UNSUPPORTED（`issues` 里这条降级原因写得很全）。
⚠ **但它只有 1 万候选，本仓库对外的检索指标与拒答阈值全都是绑 96 万库标定的**——在这份库上看到的
拒/答行为只说明链路通，不代表指标；`build.json` 里 `partial=true` 也是真话。细节与许可说明见 `dist/DEMO_PACK.md`。

**② 自己建 96 万全量库（约 5 小时，唯一能复现对外数字的路）**

```
# 1. 去天池数据集 132745 下载 Multi-CPR（511 MB，需登录），解压到 data/datasets/Multi-CPR/…
#    出处与实测行数见 data/datasets/SOURCE.txt；这份原件代码只读、不参与入库扫描
# 2. 把 medical 域的 corpus.tsv 复制成语料（不改内容、不清洗）
cp data/datasets/Multi-CPR/Multi-CPR/data/medical/corpus.tsv data/raw/medical_passages_full.tsv
# 3. 建库（进程内那条最直接；页面按钮是 /api/index/rebuild，要先输口令 DROP_INDEX）
python -c "from RAG import api; print(api.ingest())"
```

实测：**5 h 03 min／18.94 ms 每行／产物 6.2 GB**；打开这份库需要 **≈4.3 GB 内存**，冷启动首调实测 48.6 s，
所以客户端超时建议 ≥240 s。⚠ 中断后**没法从 HTTP 续跑**（`offset/append/finalize` 传不到路由层，已登记在 `AGENTS.md` §8 第 14 条）。

**③ 换成你自己的语料（几分钟，验证格式用）**

`data/raw/` 里放一个 UTF-8（无 BOM）的 TSV，**每行恰好两列 `pid<TAB>text`**（`pid` 是字符串、用来对齐评测），
然后跑上面第 3 步。实测 2 行自建语料 `ingest()` **3.4 秒**跑通、目录自动创建、`search`/`answer` 都正常。

⚠ **两个坑**（都是实测，不是推测）：
① `ingest()` 是**先删后建**——如果目录里混进一个不符合 `pid<TAB>text` 的文件（比如普通 `.txt` 笔记），
整次重建会抛 `CorpusError` 中止，而**旧库此时已经被清空**（实测报错：`bad_notes.txt 一行 passage 都没读出来——不是 5.4 声明的 pid<TAB>text 形态`）。放新文件前先确认格式。
② 生成模型 `qwen3.5:4b` 要求 **Ollama ≥ 0.40**（旧版会在开始下载前就被服务端拒绝），
`ollama pull` 之前先 `ollama -v` 看一眼。

## 数字（都是本机跑出来的，不是页面转述）

**检索**：全量 960,526 条 × 1024 维、`cosine`、`ef_search=400`，建库 5 h 03 min（18.94 ms/行）。
dev 1,000 题（96 万候选，**口径与论文可比**）：

| hit@1 | hit@5 | hit@10 | hit@20 | **MRR@10** |
|---|---|---|---|---|
| 28.70 | 40.50 | 43.90 | 47.00 | **0.3372** |

Multi-CPR 论文里 medical 域的公开最好成绩是 DPR-2（in-domain 微调）MRR@10 **0.3388**——
本项目是**零样本 bge-m3**，差 0.16pp，即打平。这是全仓唯一可以对外引用的检索指标。
（另有 1 万候选口径的 74.70/0.6449，**只作内部对照，不可与论文同列**。）

**作答（试卷一 n=100 ＝ 80 道分层 dev ＋ 20 道自写无信息噪声题）**：

| 拒答召回 | 召回(可及) | 交付无支撑 | 误杀（按标签） |
|---|---|---|---|
| **90.0%**（45/50，噪声 18/20） | 45.0%（36/80） | 30.8%（8/26） | 48.6%（17/35），其中 `p1` 层只占 22.9% |

误杀里剩下的 9 题来自离线标定看不见的三层（支撑校验 6／模型自判 2／粗闸 1），
根因是**层间耦合**：分支提示词要求模型写的「依据不足：…」被第 ④ 层当成"这条说法没依据"，
同尺配对里剥掉那句就能救回 5/6。这类"错误为什么发生"的记录在 `docs/API_CHANGELOG.md`。

**延迟**：warm 整链 **9.0 s/题**（重排占 81%，纯 CPU onnxruntime），粗闸拦下 450 ms；
真·冷启动首调 48.6 s（打开 96 万库需要 ≈4.3 GB 内存），**所以客户端超时建议 ≥240 s，没有流式**。

## 目录

```
Web/       原生 HTML+CSS+JS，无框架无构建。/ =工作台，/user.html =普通用户页
Flask/     HTTP 层：路由、参数校验、状态码、同源静态托管（只 import RAG.api）
RAG/       引擎：解析/向量化/入库/检索/重排/RRF/拒答编排（对外只有 RAG/api.py，禁依赖 flask）
OpenAPI/   openapi.yaml＝唯一接口真源；ENDPOINT_QUEUE.md＝未实现的设想（前端不得调用）
docs/      人工追加的留痕：API_CHANGELOG（时间线）/ PARAM_CHANGELOG（参数台账）/ RETRIEVAL_SPEC（口径）
tools/     check_contract.py（四区边界闸门）+ probes/（证据留档）+ tests/<项目>_<契约版本>_test/
data/      raw（用户语料，代码不得删改）/ index（Chroma，可再生）/ meta（元数据）/ datasets（第三方原件，只读）
runtime/   环境件与复现输入（权重、评测产物），整目录不进 git
```

## 刻意的取舍（这些"没做"是设计，不是遗漏）

不做鉴权、不做公网暴露（只绑 `127.0.0.1:8090`）；**不做切块**（passage 是上游切好的段落，
一条一向量，`chunk_id = doc_id:pid` 才与 qrels 对得上）；不做混合检索（BM25 净上限已量＝33 题＝3.3pp，
优先级排在召回侧问题之后）；不做流式输出（第 ④ 层支撑校验跑在草稿之后，边吐边显示会出现"答案上屏又撤回"）；
不在契约里放未实现接口；不让分数带绝对语义；不让部分索引伪装成全量（`build.json` 的 `partial` 键删不得）。

## 已知问题（诚实边界）

语料是 UGC 医疗问答，**不是权威医学指南**，页面与作答都必须带"不构成医学建议"；急症词表是 44 条子串匹配，
口语变体（「呼吸不上来」「一直在吐」）会漏；`/api/ask` 目前不校验请求体编码，非法 UTF-8 会被洗成乱码后
照常返回 200 并被粗闸拒答（等于把客户端错误伪装成语料缺失，已登记待修）；`p1` 阈值绑
「当前库＋embedding＋reranker＋池深＋temperature」，换任一都要重标。

## 变更记录与规则

`AGENTS.md` 是本仓库的唯一约束源（分区权限、契约流程、技术基线、禁止事项）。
`docs/API_CHANGELOG.md` 是全局时间线，含**大量我自己推翻的结论**（"两段取回省 22%"实测只有 0.8%、
"重排买的是判别力"换真尺后不成立等）——保留它们是因为一个可复现的工程应该留得下试错过程。
本项目使用天池 Multi-CPR 数据集（需自行下载）与 BAAI bge-m3 / bge-reranker-v2-m3、Qwen qwen3.5 模型。

## 许可与第三方边界

- **本仓库自己写的代码**（`Web/`、`Flask/`、`RAG/`、`tools/`、`OpenAPI/` 与这份 README）＝ **MIT License**，全文见 [`LICENSE`](LICENSE)。
- **语料与模型权重不在 MIT 覆盖范围内，本仓库也无权授权它们**：Multi-CPR 版权归其发布方（天池），取用需自行遵守数据集条款；`bge-m3`／`bge-reranker-v2-m3` 出自 BAAI，`qwen3.5:4b` 经 Ollama 分发并按其模型页条款。**本仓库只调用、不重分发任何权重**，`runtime/` 整目录不进 git。
- **评测口径**基于 Multi-CPR 的 dev 问句与 `qrels.dev.tsv` 离线计算；qrels 只在本地读取、**绝不入库**（把标准答案掺进检索集＝自测作弊，见 `AGENTS.md` 第 9 节）。
- MIT 那句 **"AS IS / 无任何担保"** 在这个项目里不只是法律格式：语料是 UGC 医疗问答而非权威指南，检索会命中、模型会作答，**输出不构成医学建议**，突发或持续症状请立即就医或拨打急救电话。
