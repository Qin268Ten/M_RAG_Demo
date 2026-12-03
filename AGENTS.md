# RAG_Demo 工程约束（AGENTS.md）

> 本文件是本仓库的**唯一约束源**。任何对话在改动 `D:\RAG_Demo` 之前必须先读本文件，并遵守第 2、3、4 节。
> 与本文件冲突的口头约定无效。要改约定，先改本文件，并在 `docs/API_CHANGELOG.md` 留一行。

## 1. 项目定位与当前状态

**中文医疗**方向的 RAG 知识库骨架（领域 2026-11-30 拍板，语料＝天池 Multi-CPR `medical` 域，见 5.4）。四个部分与四个目录**一一对应**，目录名就是这四件事：

```
Web（原生 HTML+CSS+JS）→(仅 HTTP，按 OpenAPI 契约)→ Flask（HTTP 层）→(进程内，仅 RAG/api.py)→ RAG 引擎 → Ollama
```

| 部分 | 目录 | 内容 |
|---|---|---|
| Web | `Web/` | 原生 HTML + CSS + JS，无框架、无构建 |
| Flask | `Flask/` | HTTP 层：路由、参数校验、状态码、同源静态托管 |
| RAG | `RAG/` | 引擎：解析、切块、向量化、检索、生成编排 |
| OpenAPI | `OpenAPI/` | 契约：`openapi.yaml`（唯一真源）+ `ENDPOINT_QUEUE.md`（未实现设想） |

**当前口径（2026-12-03 14:4x 精简——本节原先堆了 11 条带日期的「状态更新」，共 1.4 万字；逐日时间线、公开更正与人证数字全部在 `docs/API_CHANGELOG.md`，被删的原文另存 `D:\Cache\RAG_Demo\AGENTS_pretrim_1203.md`）**：

| 项 | 现值 |
|---|---|
| 契约 | **0.6.0**；**4 接口 / 4 路由**（health／index/rebuild／search／ask），自检 OK |
| 四区能力 | `health()`／`ingest()`／`search()`／`answer()` **全是真实现**，四条路由都已接上 HTTP；`/api/ask` 的 12 发验收见 `tools/tests/ask_v0.6.0_test/README.md` |
| 现役库 | `data/index` ＝ `medical_full`、**960,526 × 1024、cosine、`ef_search=400`、6.17 GiB**；`data/meta` 三件套 `partial=false / clean=false / n_docs=1`；旧 10k 退为基线 `index_10k`/`meta_10k`；12-01 建库实测 5 h 03 min／18.94 ms/行 |
| 检索指标（唯一可对外） | 全量 dev 1,000 题 hit@1 28.70／hit@5 40.50／hit@10 43.90／hit@20 47.00／**MRR@10 0.3372**，vs 数据集 README 里 medical 最好成绩 DPR-2 **0.3388** ＝ **打平**（零样本 vs in-domain 微调）；10k 那轮 74.70／0.6449 **作废为内部对照** |
| 作答指标 | **现行＝试卷一 run2（12-03 16:11，C-10 之后）**：拒答召回 **88.0%**／召回(可及) 45.0%／交付无支撑 30.3%（**绝对数 8→10，率是靠分母 26→33 变好的**）／**按标签误杀 34.3%**（run1 48.6%；−14.3pp 里 **6 题来自剥离层、只有 1 题来自 θ=6.0 豁免**）。run1（90.0／45.0／30.8／48.6）退为改动前基线，两行文件与我的逐项复算见 `docs/API_CHANGELOG.md` 16:2x 节 |
| 首要原则 | **宁拒答不错答，拒答召回 ≥70%**（用户 12-02 裁定；run2 现 88.0%，仍在闸内）；四条判据定案见 §8 第 17 条 |
| 在途 | **C-11 待发**（`RAG/api.py:params()` 只读门面，为 `GET /api/config/params` 第一步；用户 12-03 拍板走"只读接口回运行时值"＝契约将升 **0.7.0**，链＝C 门面 → B 路由 → A 的 `Web/flow.html` 取数）。A-9（收起/展开 bug）已 15:1x 落地并由我浏览器复验；A-7（`Web/flow.html`＋工作台入口按钮）已落地但**页面参数格子是静态的**，等 0.7.0 那条接口回填。A-6 已落地（`js/api.js` 14:09:01／`js/user.js` 14:09:20 mtime 实测；原写 15:2x 是假时间，已在本文件与变更记录里更正）。**问答链四环全部上线**：C 编排 → B HTTP → A 界面 → 浏览器实测。仍**零真流式**（`generation.py:52 stream:false`，第④层校验跑在草稿之后） |

**四条必须记住的运行事实**（细节与出处在 `docs/API_CHANGELOG.md`，别再沿用 10k 时期的旧认知）：

1. **Ollama 不会开机自起**（`HKCU/HKLM Run`＋Startup＋计划任务四处实测均无条目）⇒ **每次开工先探 `http://127.0.0.1:11434/api/version`**，别假设它在（12-02 08:09 重启后没起，第一次 embedding 直接 `WinError 10061`）。
2. **打开全量库要 ≈4.3 GB 内存**（机器 15.69 GB）⇒ 真·冷启动首调实测 **48.6 s**、低空闲内存（≈2.4 GB）下 **>120 s**；warm 检索 30 ms 级、**整链 9,003 ms/题（重排占 81%）**、粗闸拦下 450 ms。**客户端超时 ≥240 s**，且**延迟数只在同内存条件下可比**。
3. **`/api/index/rebuild` 在默认 collection 上＝删掉 96 万库再同步跑约 5 小时，且 B 层传不到 `offset/append/finalize` ⇒ 断了无法从 HTTP 续跑**＝高危按钮；已有 `confirm="DROP_INDEX"` 必填闸（0.5.0 BREAKING），后续处理见 §8 第 14 条。
4. **重排权重是环境件**：`runtime/reranker/bge-reranker-v2-m3-int8/`（570 MB，**12-03 已从 `D:\Cache` 移植进项目、整目录 `.gitignore`**）。缺失时 `rerank.available()=False` ⇒ `answer()` 自动退回纯余弦并写 `issues`，**但第 2.5 层 `p1` 判据整层失效**（阈值 0.1573 不再适用）。六条 cache 依赖的完整清单见 §8 第 20 条。

## 2. 三个工作区域与写权限（对应目录 `Web/` `Flask/` `RAG/`）

| 区域 | 目录 | 职责 | 可写范围 | 明确禁止 |
|---|---|---|---|---|
| A 前端 | `Web/` | 原生 HTML/CSS/JS，渲染与交互 | 仅 `Web/**` | 禁止出现任何业务判断、禁止直连 Ollama、禁止 `import`/引用 `Flask/` `RAG/` 内文件 |
| B 后端 | `Flask/` | Flask 路由、参数校验、HTTP 状态码、静态托管 | 仅 `Flask/**` | 禁止写检索/切块/模型调用逻辑（一律下沉到 C）；除 `RAG.api` 外禁止 `import RAG.<任何子模块>` |
| C 引擎 | `RAG/` | 解析、切块、向量化、检索、生成编排 | 仅 `RAG/**` 与 `data/**` | 禁止出现 `flask` 依赖、禁止直接读写 `Web/` `Flask/` |

跨区调用只有一条路：`Web → HTTP → Flask → RAG.api`。不存在 `Web → RAG` 或 `RAG → Flask` 的通道，需要就新增契约接口。

其他目录归属：`OpenAPI/`、`docs/` 见第 3、4 节；`data/raw`（用户资产，不得删改）、`data/index`（向量库）、`data/meta`（元数据）归区域 C 独占写；`data/datasets`（第三方数据集原件，用户放置、代码**只读**、不参与 ingest，见 5.3）；`runtime/`（12-03 新增，见 5.3 表末行：权重只读、评测产物可再生，整目录不进 git）；`docs/` **不是数据目录**，只承载人工追加的变更与决策留痕，运行时代码一律不得写入；`tools/` 归总负责对话。**谁在写、怎么派活、什么必须上抛，见第 10 节（总汇报者 + 三个子对话）。落盘布局见 5.3。**

## 3. 契约文件（OpenAPI）

`OpenAPI/openapi.yaml` 是**唯一接口真源**，OpenAPI 3.0.3。（目录已按四个部分命名：`Web/`、`Flask/`、`RAG/`、`OpenAPI/`。）

五条硬规则：

1. **契约里只允许存在"已实现且自测通过"的接口。** 未实现的设想写进 `OpenAPI/ENDPOINT_QUEUE.md`，那里不算契约，前端不得调用。
2. **代码与契约必须同一次改动内一起提交。** 实现了新路由就必须同时写 `openapi.yaml` 的 `paths` + `docs/API_CHANGELOG.md` 的一行记录，缺一项视为该接口不存在。
3. **只增不改，改即升版。** 字段语义变更、路径删除、必填项新增都属破坏性变更：`info.version` 递增 + 在变更记录里标注 `BREAKING`，并在队列文件里留下旧接口弃用说明。
4. 路径统一 `/api/` 前缀，JSON 字段统一 `snake_case`，错误响应统一走 `Error` schema（`{code, message, detail}`），不裸抛 HTML 错误页。
5. **接口写完必须在契约里就地留注释留痕**（2026-11-30 新增）。每个 `paths` 条目的上一行必须有一行 YAML 注释，格式：

   ```yaml
   # getHealth | B: Flask/routes/system.py:health()  C: RAG/api.py:health() | 2026-11-30 | 新增 | 三层连通性自检，Ollama 不可达时 latency_ms=-1
   ```

   五段依次为：operationId；函数名——B 层路由函数与 C 层 `RAG/api.py` 门面函数，都写成 `文件:函数`（不写路由地址）；日期 `YYYY-MM-DD`；变更类型（新增/修改/删除/BREAKING）；改动点一句话。
   写完接口代码的**同一次改动**里补这条注释；一个接口后续每改一次就**在其注释块下按时间正序追加一行**（最新在最下），旧行不得删改。
   `docs/API_CHANGELOG.md` 照旧追加——注释是接口级就地留痕（打开契约就能看到该接口为什么存在、由哪个函数实现），变更记录是全局时间线，**两者缺一视为该接口未记录**。

## 4. 新增一个接口的标准流程（任何后续对话都按这个走）

1. 确认要落在哪个区域（多数是 B 加路由 + C 加能力）。
2. **先改契约**：`OpenAPI/openapi.yaml` 增加 `paths` 条目和 schema，并按第 3.5 条在条目上方写注释行（operationId + 函数名 + 日期 + 改动点）。
   **⚠ 版本号要同步三处（2026-12-01 补，起因是 0.3.0 那次漏了第三处）**：`openapi.yaml` 的 `info.version`（总汇报者写）、`Flask/config.py:CONTRACT_VERSION`（区域 B，收尾时同步）、**`RAG/config.py:CONTRACT_VERSION_FALLBACK`（区域 C）**。第三处漏掉的后果不是报错而是**脏数据**：`ingest()` 每次多报一条"不同步"issue，且 `build.json.contract_version` 写进错误版本号。顺序＝总汇报者先升第一处、子对话最后同步自己那处，中间态才不会把自检弄红给子对话造成误判。
3. 写代码：区域 B 的路由 + 区域 C 的 `RAG/api.py` 函数（其他模块内部自由）。
4. 前端区域 A 用 `Web/js/api.js` 里注册过的名字调用，不在各处硬编码 URL。
5. 跑 `python tools/check_contract.py`，必须输出 `OK`；有漂移就先修齐再汇报。
6. 在 `docs/API_CHANGELOG.md` 追加：日期、接口、变更类型、作者（对话）、对应实现文件。
7. 回查第 3.5 条：该接口块上是否已有对应注释行（新增写一行；改动在原注释下追加一行，旧行保留）。

汇报时必须说明：动了哪几个区、契约是否同步、自检结果。

## 5. 总技术栈与技术基线

### 5.1 总技术栈（2026-11-30 由用户拍板，覆盖原第 8 节"选型未定"）

| 层 | 选型 | 位置 | 现状（2026-11-30 实测） |
|---|---|---|---|
| 前端 Web | **原生 HTML + CSS + JS**，无框架、无构建、无包管理器、无 CDN | `Web/`，由 Flask 同源静态托管（`static_url_path=""` ⇒ 新 HTML 直接可访问，**不需要加路由、不需要动契约**） | **按受众分两页（2026-12-01）**：`/`＝`Web/index.html` 后部人员/运维工作台（分区状态、检索面板含 k/dedup/耗时、**重建索引按钮**、模型与语料）；`/user.html`＝普通用户页（单栏浅色：问题框 + 原文段落 + `pid` + 来源文件名 + 醒目免责句 + 来自响应的条数轻提示；**无重建、无 k/dedup、无契约版本、无模型、无耗时、无 chunk_id/doc_id/字符偏移、无相关度小数、无答案面板**）。请求只走 `Web/js/api.js` 注册名；用户页**刻意不加载 `js/app.js`**（它会无条件调 `health` 并把内部状态带上首屏），代价是 `mk/clearEl/fmtVal` 6 行重复，正解＝抽 `js/dom.js` 两页共用（待点头） |
| 后端 Flask | **Flask 3.1.0**，只做路由/校验/状态码/静态托管 | `Flask/`，127.0.0.1:8090 | 已装；**契约 4 接口 / 代码 4 路由**（`/api/health` + `/api/index/rebuild` + `/api/search`（v0.3.0）+ **`/api/ask`（2026-12-03 新增，契约 v0.6.0，非破坏性）**，自检 OK）。⚠ 平时按用户要求**关停**，起停用脱管方式（AGENTS.md 第 7 节） |
| 引擎 RAG | 进程内包，唯一对外面 `RAG/api.py` | `RAG/` | `health()` / **`ingest()` / `search()` / `answer()` 四个都是真实现**（`answer` 自 12-02 C-4 起不再是桩，**12-03 14:0x 已接上 HTTP `POST /api/ask`**）。dev 全量 1,000 题实测（**`ef_search=400` 重建后口径，2026-12-01 11:36**）hit@1 59.4% / hit@5 70.9% / hit@10 74.7% / hit@20 79.2% / MRR@10 0.6449（**1 万候选口径，不可比论文**；重建前 ef=100 是 57.9/68.8/72.7/77.2/0.6278） |
| 推理运行时 | **Ollama 本地**（不做云端 API） | `http://127.0.0.1:11434` | 6 个模型可枚举，探活 6～8 ms |
| 向量库 | **Chroma（`chromadb` 1.5.9）** | 库落 `data/index/`：一个目录内含 `chroma.sqlite3` + 每个 collection 一个 UUID 子目录（可再生，`.gitignore` 已覆盖） | **2026-12-01 已真接入并按 `ef_search=400` 重建过**：collection `medical_10k`、`space=cosine`、`hnsw:search_ef=400`、显式传 `embeddings=`、`count()=10,000`；live 段目录＝`e8fefd0c-…`（37.82 MiB），`chroma.sqlite3` 31.14 MB，`data/index` 合计 **106.79 MB**（含一个待清理孤儿 `9e7b0039-…`＝重建前的旧索引 37.83 MiB，**它已不再被 `segments` 引用，删前要按第 5.1 那条对账法重新核对**）。RAG 侧代码在 `RAG/vectorstore.py`，**chromadb 只在函数体内 import**（懒加载已实测：`import RAG.api` 0.149 s 且 `health()` 后 `chromadb` 不在 `sys.modules`） |
| Embedding | **bge-m3**（用户写作"bge-3m"，即 BAAI BGE-M3；Ollama 实名 `bge-m3:latest`，1024 维） | `RAG/config.py:25` `EMBEDDING_MODEL` | 已拉取 1.16 GB；默认值与选型一致，**换模型别再自动改这个默认值** |
| LLM | **已定案并已落地（2026-11-30）＝`qwen3.5:4b`**（`ollama list` 实测 3.3 GB，id `d8b0f5e9760c`；标称 256K 上下文但运行时受 `OLLAMA_CONTEXT_LENGTH:4096` 约束，见 5.2；Text+Image 多模态，含 thinking 模式，冒烟实测 `"think": false` 可关） | 默认值 `RAG/config.py:29` `LLM_MODEL`（**已改为 `qwen3.5:4b`**） | **已完成**：Ollama 就地升级 0.12.11 → **0.40.19**（zip 1,639 MB，全程未写 C 盘，旧件改名 `.0.12.11` 保留可回退）→ pull 3.13 GiB 落 `D:\Ollama\models` → `ollama ps` 实测 **3.1 GB / 100% GPU / ctx 4096 / llamacpp**、36.8～37.0 tok/s、冷加载 3.7 s → `RAG/api.py` 存在性校验通过、`check_contract.py` OK。⚠ 官方 **zip 不含桌面 App**（`ollama app.exe` 只在 `OllamaSetup.exe` 里）；**2026-12-01 已用官方安装器补齐托盘**（`/DIR=D:\Ollama` 有效、未写 C 盘，细节见 5.2）。但实测**四处开机自启入口都没注册** → **机器重启后 App 与 serve 都不会自起**，验收前先确认 `http://127.0.0.1:11434/api/version` 有响应 |
| Rerank（重排） | **`bge-reranker-v2-m3` int8 ONNX**（cross-encoder，非向量检索）＝**环境件，不进仓库** | `D:\Cache\RAG_Demo\reranker\bge-reranker-v2-m3-int8\`（`model_int8.onnx` 570,727,094 B ＋ `tokenizer.json` 17,082,900 B，两者 SHA256 与 HF registry 一致） | **2026-12-02 落地**（用户点头"先上 rerank 模型再看数据"后下载）：走 `hf-mirror.com`（huggingface.co 直连超时），**零新增 pip**——用现成的 `onnxruntime 1.19.2` ＋ `tokenizers 0.22.2`（chromadb 连带装的）。⚠ **三条硬事实**：① 本机 onnxruntime **只有 CPU ExecutionProvider**（无 CUDA EP）；② **Ollama 0.40.19 没有 `/api/rerank`**（实测 404），别指望走模型服务；③ 实测**重排 pool-200 ＝ 中位 12.5～12.8 s/题**（p95 18.6／max 26.6，`max_len=192`、batch 24、14 线程）⇒ **只能按需重排，不能进默认检索路**。`/api/search` 目前**未接重排**；是否接入属 §8 第 17 条待拍板。 |
| 语料方向 | **中文医疗**（天池 Multi-CPR `medical` 域，实测 960,526 条 passage） | 原件 `data/datasets/`，唯一入库入口仍是 `data/raw/` | 2026-11-30 用户拍板（见 **5.4**）；原件 511 MB 只读；**2026-12-01 已截取前 10,000 行进 `data/raw/` 并真入库**（`data/index` 10,000 向量、`data/meta/build.json` 记 `partial=true`），已知问题清单在 5.4 |

**依赖已装（2026-11-30，用户点头后 `pip install --cache-dir D:\Cache\pip chromadb`）——数字全是实测**：解析到 **chromadb 1.5.9，连带共 45 个发行版，site-packages 实测占用 232.3 MB**（下载 59.1 MB）。现有 `numpy 2.0.2`、`pydantic 2.13.5`、`httpx 0.28.1`、`requests 2.32.3`、`sqlalchemy 2.0.43`、`flask 3.1.0` **版本一个都没被改动**；`torch` 不在依赖树里。连带进来的 `onnxruntime 1.19.2`、`tokenizers 0.22.2`、`huggingface_hub`、`kubernetes`、`opentelemetry-*`、`sympy` 是 chromadb 1.x 的硬依赖，本地 `PersistentClient` 用不到但躲不开。

**冒烟验证（临时库建在 `D:\Cache\RAG_Demo\`，测完已删，没碰 `data/`）**：`PersistentClient` 初始化 0.15 s；写入 3 条 1024 维向量后 cosine **自匹配距离 0.0、排序 a<b<c 正确**；`where={"src": ...}` 元数据过滤可用；`delete(ids=)` 生效；换一个新 client 指向同一目录后 `count()` 仍为 3（持久化成立）。

**由此产生一条硬约束：`import chromadb` 冷启动实测 5.2 秒。** 所以 **`RAG/` 里禁止在模块顶层 `import chromadb`**，必须在函数内部懒加载、首次调用时才建 client——否则 Flask 启动和 `/api/health` 会白挨 5 秒（`Flask/` 只 import `RAG.api`，会连带承担这个开销）。

**用法规矩**：向量一律由 bge-m3 算好后显式传 `embeddings=`，**不得**用 chromadb 自带的 HuggingFace 默认 embedding（那会在运行时偷偷下载 MiniLM）；collection 距离函数用 `cosine`（bge-m3 向量归一化后点积即余弦）；库目录固定在 `data/index/`。
**2026-12-01 新增两条**：① **检索路径禁止 `get_or_create_collection`**（会让"查一个不存在的库"在 `data/index/` 里凭空建出空集合＝违反只读），只允许 `RAG/vectorstore.py:get_collection()` 只取不建；② **cosine 距离会出现负值**（浮点尾差，实测 -9.5e-07；`ef=400` 重建后自匹配实测 **-2.384e-07**），`score = 1.0 - distance` 原样算、自匹配判定用 `abs(dist) < 1e-6`，**不得写 `distance >= 0` 这类阈值**。
**同日又加三条（都来自 `$SCRATCH\probe_hnsw_ef2.py` 的一次性暂存库探针 + C 的克隆建图实测，不是推测）**：③ **hnsw 参数只能建库那一刻生效**——对**已存在**的集合再传 `metadata`/`configuration`，`schema_str` 纹丝不动＝**静默失败**（不报错、不告警）；要改参数只能"删集合 + 重建"，属写 `data/index/`，走第 10.2 条上抛。④ **chromadb 1.5.9 的键名是 `ef_search`，不是 `search_ef`**（`configuration={"hnsw":{"search_ef":…}}` 直接 `InvalidArgumentError`）；**用 `configuration=` 时 `space` 必须与 `ef_search` 写在同一个字典里**——那个字典是**整体覆盖**，漏写 `space` 会**静默回落成 l2**（同一组向量实测距离 `[0.0, 5.0]`，cosine 应是 `[0.0, 1.0]`），而 l2 一旦进来，`score = 1.0 - distance` 与"距离可为负"两个前提全废、**指标不会报错只会变垃圾**；且 `configuration` 优先级压过 legacy `metadata`，**兜不回来**。本项目走 legacy 那条路（`RAG/vectorstore.py:42 COLLECTION_METADATA = {"hnsw:space": config.HNSW_SPACE, "hnsw:search_ef": config.HNSW_EF_SEARCH}`）。**判别距离函数有没有被改坏的免费办法**：cosine 距离必在 0～2，看到 >2 就是 l2。⑤ **HNSW 建图本身带随机性**：同一批 10,000 向量、同插入顺序、同参数，两次独立建图 65 题里 5 题（7.7%）top-20 不同，全量指标差 **±0.2pp** ⇒ **报任何指标差之前先跟这把噪声带比，小于 0.2pp 不许当结论**；要归因到某个参数，用**配对 A/B**（同一批 query 向量、同一份向量、只差该参数），别拿两次建库的总数直接比。
⚠ **HNSW 近似会白吃 2.6pp 命中率**（2026-12-01 独立复算证实，同一批向量精确暴力 vs Chroma 默认：hit@10 75.30% vs 72.80%、MRR@10 0.6484 vs 0.6279）：默认 `hnsw:search_ef` 不随 `n_results` 涨（内部取 100 仍 72.80%，取 400 才 74.90%，代价 query 2.0 → 14.4 ms）。**→ 将来做任何"全量/可比指标"之前，必须先在建库时显式设 `hnsw:search_ef>=400`**；改它属重建 collection（写 `data/index/`），走第 10.2 条上抛。
  **✅ 已执行（2026-12-01 11:36，子对话 C `11a0acd4` 重建 `medical_10k`）**：`ef_search=400` + `space=cosine` 落盘（我独立只读 `schema_str` 复验：`space=cosine`、`ef_search=400`、`ef_construction=100`、`max_neighbors=16` 未动）。**回收了 2.0pp / 那 2.6pp 的 77%**：hit@10 72.70→**74.70**、hit@1 57.90→**59.40**、MRR@10 0.6278→**0.6449**（精确暴力 75.30/0.6484 是上限，剩下的 0.6pp 属建图近似，拿不回也不值得拿）。**代价比预估小一个数量级：`query_ms` 只从 2.45 涨到 3.24 ms**——先前那句"14.4 ms"是**深取**（`n_results=400`，要搬 400 行 document/metadata）的开销，`ef_search` 只加宽波束、仍只取回 k 行。**⇒ "深取"这条备选路正式关掉**（同级精度、5 倍成本）。活体锚点：问「太溪准确位置」现在 rank 1＝金标 **pid 30000013**（distance 0.409269，与 numpy 暴力算出的 0.4093 六位一致＝两轮 embedding 可复现）；旧库 top1 是 pid 5390（0.592746）。
  **物证（2026-12-01 只读 `data/index/chroma.sqlite3` 的 `collections.schema_str` 实测）**：`medical_10k` 的向量索引配置里写着 `"space":"cosine"`、`"hnsw":{"ef_construction":100,"max_neighbors":16,"ef_search":100,...}`，而同行的 `config_json_str` 是空的 `{}` —— 说明 `ef_search=100` 是**建库那一刻由 chromadb 填的默认值**，不是查询期可调的旋钮，所以"每查一次传一次 `n_results`"永远追不上它。这就是上一句"必须重建 collection 才能改"的出处，也顺带确认了 5.1 的 cosine 口径确实落盘了。

### 5.2 技术基线（以下为 2026-11-30 实测，不是推测）

- 工作区初始为空目录，非 git 仓库。
- `python` = `D:\Python\python.exe`，**Python 3.9.13**，Flask 3.1.0，PyYAML 6.0.3，numpy 2.0.2，requests 2.32.3，ollama 0.6.3，langchain-core 0.3.86 / langchain-ollama 0.3.10。
- Ollama **0.40.19**（`D:\Ollama\ollama.exe -v` 实测），服务在跑：`http://127.0.0.1:11434`（`/api/version` 实测 `{"version":"0.40.19"}`、`/api/tags` 200 且 **7 个模型**）。程序装在 **`D:\Ollama\`**。**托盘桌面 App 已补齐（2026-12-01 08:09）**：官方 `OllamaSetup.exe`（1,953,925,384 B，SHA256 `8b5714e2…43143` 与 release 的 `sha256sum.txt` 一致）以 **`/DIR=D:\Ollama /SILENT /NORESTART`** 安装成功，`D:\Ollama\ollama app.exe` 30,087,048 B 在跑（PID 19140），它派生 `ollama.exe serve`（PID 3216），`server.log` 的 `server config` 行实测 **`OLLAMA_MODELS:D:\Ollama\models`**、`OLLAMA_CONTEXT_LENGTH:0`（＝按显存自动定 4096）、`OLLAMA_KEEP_ALIVE:5m0s`；`$USERPROFILE\AppData\Local\Programs\Ollama` **不存在** → `/DIR` 对这台机器有效（该目录本来就有 2025-06-11 的 `unins000.exe`，说明他当初就是装进 D 盘的）。⚠ **但它并没有注册开机自启**：`HKCU\...\Run`、`HKLM\...\Run`、用户 Startup 文件夹、计划任务四处实测**均无 Ollama 条目** → **重启后托盘 App 与 serve 都不会自己起来**，要么手动双击 `ollama app.exe`，要么由代码侧再起 `serve`。安装全程临时件走 `D:\Cache`（`TMP`/`TEMP` 显式指向 D），`C:` 余量安装前后均 **27 GB** 未变。
- **模型库实测在 D 盘，不在 C 盘**：`OLLAMA_MODELS = D:\Ollama\models`（出处＝`$USERPROFILE\AppData\Local\Ollama\server.log` 里 `msg="server config"` 那行，时间戳 2026-11-30T15:18:43，是今天刚起的进程）。目录实测 **`D:\Ollama\models\blobs` 15 GB / 32 个文件**，`D:\Ollama` 整体 20 GB；对照 `$USERPROFILE\.ollama\models` 递归 **0 个文件**（空目录，只是默认位置留在那儿）。
  ⚠ **这条的判断方法要记住**：`HKCU\Environment`、`HKLM\...\Session Manager\Environment` 两处 `reg query OLLAMA_MODELS` **都查不到**，PowerShell 读 User/Machine/Process 三个作用域也全为空——这个变量是 **Ollama 桌面 App 自己注入给 serve 子进程**的。所以以后要问"模型落哪"，**只能读 serve 进程日志的 `server config` 行**，读当前 shell 的 `echo $OLLAMA_MODELS` 会得出"没设＝走 C 盘默认"的**错误结论**（总汇报者 2026-11-30 就这么错过一次，已在本条留痕）。
  同一行日志还有两条接线时要用得上的实测：`OLLAMA_CONTEXT_LENGTH:4096`、`OLLAMA_KEEP_ALIVE:5m0s`。前者意味着即便 `qwen3.5:4b` 本身支持 256K，**运行时上下文上限仍是 4,096 token** —— RAG 拼 Prompt 的预算必须按 4K 算（medical passage 中位 103 字，top-k=5 连同问题与模板很宽裕，但别按 256K 的设计去做长文塞入）；要放大就得上抛改 App 设置，属环境变更。后者意味着首次 `answer()` 会吃模型加载耗时（冷启动），计时类指标要说清是含加载还是不含。
- 已拉取模型（**7 个**，实测 `ollama list`）：`bge-m3:latest`(1.2 GB，1024 维，中文首选 embedding)、`nomic-embed-text:latest`(274 MB)、`qwen2.5:3b-instruct`(1.9 GB)、`qwen2.5-coder:7b`(4.7 GB)、`deepseek-r1:7b`(4.7 GB)、`qwen2.5vl:3b`(3.2 GB)、**`qwen3.5:4b`(3.3 GB，id `d8b0f5e9760c`，2026-11-30 23:01 落地＝现役生成模型)**。
- **磁盘实测（2026-11-30，`df -h`）**：`C:` 261 GB 已用 90%、**剩 28 GB**；`D:` 444 GB 已用 289 GB、**剩 156 GB**。Ollama 的程序与模型库都在 D 盘 → **后续下载不受 C 盘那 28 GB 约束**（我 11:00 一度把模型库误判成在 C 盘、据此夸大了升级代价，已按上面的实测更正）。
- **磁盘复测（2026-12-03 17:4x，全程只读；起因＝用户问「C 盘为什么突然多了 10 G 左右」）**：`C:` 已用 **243 GB／剩 18 GB**（12-01 记的是剩 28 GB ⇒ 确实掉了约 10 GB，与他的观察一致）。构成按实测从大到小：
  ① **系统自管文件＝主因**：`C:\pagefile.sys` **20.34 GB**（`AutomaticManagedPagefile=True`，WMI 报峰值占用 **14,002 MB**／当前 3,028 MB）＋ `hiberfil.sys` **6.28 GB**（今天 07:40 开机写的）＋ `swapfile.sys` 16 MB。这两天同时开过两个 4.3 GB 的 Chroma 进程并按 96 万库跑评测，提交量逼着页面文件扩张，而 **Windows 一般要重启才会把 pagefile 缩回去**。
  ② `AppData\Local\NVIDIA\DXCache\206ea9383e54cb31.nvph` **4.00 GB**（mtime 12-02 12:01）＋另两个各 0.25 GB。
  ③ `AppData\Local\Temp` 中 mtime≥12-01 的 **5.03 GB／969 个文件**，但**今天（12-03）新增 0 个**——大头是 12-02 10:15 前后那批 VS 扩展缓存（Azure Functions／IntelliCode／GitHub Copilot 的 vsix ＋ dotnet sdk msi）。
  ④ **`AppData\Local\Ollama` 2.55 GB ＋ `AppData\Roaming\ollama app.exe` 0.31 GB ＝ 2.86 GB 落在 C**：`updates_v2\0x8DF4CCA0EF0BB19\OllamaSetup.exe` **1.82 GB**（11-30 装的托盘安装包一直没清）＋ `server-2.log` **0.64 GB**（12-01 19:36）等日志。**这条违反第 6 节「缓存/临时文件不落 C 盘」，是我 12-01 装托盘时的漏项**（**12-03 18:0x 已清**：先抽出三天的 `server config` 行留档到 `D:\Cache\RAG_Demo\ollama_server_config_extract_1203.log`，删掉安装包与 `server-1/2.log` ⇒ 该目录 2,550 MB → **10 MB**，`C:` 剩余 18 GB → **20.4 GiB**；`server.log` 是在写的活文件、刻意留着；删后复验 `api/version` 0.40.19、`api/tags` 7 个模型、`D:\Ollama\models\blobs` 18 GB／34 个文件未动。**`pagefile.sys` 仍是 20,830 MB＝重启才缩**，与本次清理无关）——当时我只核了模型库在 `D:\Ollama\models`、`$USERPROFILE\.ollama` 为空，没核桌面 App 自身的更新缓存与日志目录。
  ⑤ 回收站 1 MB（不是它）；`java_error_in_pycharm.hprof` 2.95 GB 是 8 月的旧文件，不属本轮增量。
  **本轮发布工作本身在 C 上写得很少**：`.qoder-cn` 合计 1.32 GB（logs 465／bin 374／projects 200／plugins 188 MB，其中今天的会话 jsonl 34 MB、run 日志 37 MB）＋ `.qodersec\bin\qoderclicn.exe` 0.21 GB（16:30，工具自拉的二进制）。**git 仓库、50 MB 演示包、`runtime/` 权重、评测产物、临时脚本全在 D 盘**，第 6 节与 `RAG_DEMO_*` 的落盘口径没被破坏。**清理动作一律等用户点名**（要写 C 盘，部分要管理员权限）。
- **2026-11-30 升级 + 拉取已完成（实测）**：先前 0.12.11 拉 `qwen3.5:4b` / `qwen3.5:0.8b` 都在**下载前**就被服务端拒（`requires a newer version of Ollama`），无半成品残留；就地升级后 23:01 模型注册成功。该 tag 的 manifest 实测：`model.gguf` 2,648,593,216 B（切成 **16 段 × 165,537,076 B**）+ `mmproj.gguf` 675,569,120 B（**7 段 × 100 MB**）≈ **3.13 GiB**，全部落 `D:\Ollama\models\blobs`（15 GB → **18 GB**），**`D:` 现剩 154 GB**（11-30 夜里下载后一度剩 147 GB，12-01 按用户指令清掉升级 zip/分片与 `.0.12.11` 旧版共约 **12 GB** 后回到 154 GB），**C 盘零写入**（用户硬约束）。三条要记住的操作事实：
  ① **回退路径**＝把 `D:\Ollama` 里改名保留的 `ollama.exe.0.12.11` / `ollama app.exe.0.12.11` / `lib.0.12.11` 改回原名，`models` 目录全程未动。**2026-12-01 更新：这三个备份已按用户指令删除**（官方安装器已用同版本 0.40.19 覆盖 `ollama.exe`/`lib` 并补上 `ollama app.exe`，`ollama -v` 与 `/api/tags` 7 个模型复验通过后才动手）→ **`D:\Ollama` 现在只存在一个版本**，回退方式＝重新下载官方 `OllamaSetup.exe` 覆盖安装（⚠ 12-03 18:0x 已把 `AppData\Local\Ollama\updates_v2\` 里那份 1,953,925,384 B 的缓存删了，删除前算得 SHA256 前缀 `8b5714e2516809bd`，与第 5.2 节记的官方值 `8b5714e2…43143` 一致），不再有 0.12.11 本地副本。
  ② **新版校验通过即不删旧 blob**，日志证据 `total unused blobs removed: 0`；但复验模型库仍在 D 盘的依据是 **`/api/tags` 升级后仍返回原来那 6 个模型**（若 `OLLAMA_MODELS` 被回退成 `$USERPROFILE\.ollama\models`，那里是空的、`ollama list` 会立刻变 0 个且**不报错**）。
  ③ **下载进度不能用 `stat -s` 看 `*-partial`**——Ollama 预分配稀疏文件，长度恒等于该层全长（我第一次就误读成"已下完"）。要看 `du` 的真实占块差值，或分片 marker `{"N","Offset","Size","Completed"}` 的 `Completed` 之和；`*-partial` 消失＝该层校验完成，两层都校验完 `ollama list` 才多一个模型。**速率随并发段数走**：16 段并发 3～5 MB/s、7 段约 1 MB/s、段数掉到 1～2 就塌到 70～80 KB/s，所以别拿某一个窗口的速率外推 ETA（外网单连接限速是本机既有特性，与 registry 无关）。
- **已安装（2026-11-30）**：`chromadb 1.5.9`（连带 `onnxruntime 1.19.2`、`tokenizers 0.22.2`、`huggingface_hub`、`kubernetes`、`opentelemetry-*`、`sympy`、`uvicorn`、`rich`、`typer` 等，共 45 个发行版 / 232.3 MB，详见 5.1）。
- **仍缺**（`importlib.util.find_spec` 复测）：`faiss`、`sentence_transformers`、`torch`、任何 PDF/DOCX/XLSX 解析库（`pypdf`/`PyPDF2`/`fitz`/`docx`/`openpyxl` 全无）→ 装任何一个都属第 6 节"新增依赖"。已装且可复用的周边：`werkzeug 3.1.3`、`jinja2`、`sqlite3`、`sqlalchemy 2.0.43`、`pydantic 2.13.5`、`httpx 0.28.1`。
- 改名前实测（Python 3.9.13 + Windows，大小写不敏感文件系统）：importlib 的模块名查找**区分大小写**。含 `__init__.py` 的 `Flask/` 目录不会顶掉第三方 `flask` 包，`import flask` 仍解析到 site-packages；反向结论是引用本工程内部包也必须严格大写，写小写 `rag` / `server` 直接 ModuleNotFoundError。

### 5.3 落盘布局（2026-11-30 总汇报者定案，回答"元数据放哪"）

划分判据是**生命周期不同**，不是"看起来像文档还是像数据"：

| 目录 | 内容 | 谁写 | 生命周期 | 可否删 |
|---|---|---|---|---|
| `data/raw/` | 用户原始语料 | 用户 | 永久 | **任何代码不得删除或原地改写** |
| `data/index/` | Chroma 向量库本体：`chroma.sqlite3` + 每个 collection 一个 UUID 子目录 | C | 可再生 | 可整目录删重建 |
| `data/meta/` | 元数据：文档清单、chunk 映射、构建摘要 | C | 可再生，**与 index 同生命周期** | 与 index 一起删 |
| `data/datasets/` | 第三方数据集原件（当前＝Multi-CPR，511 MB，用户 2026-11-30 放入） | 用户放、C 只读 | 名义可重下，**实际当场保留不删** | 任何代码不得删除；重下要登录天池 |
| `runtime/` | **项目内运行时件（12-03 从 `D:\Cache\RAG_Demo` 移植）**：`runtime/reranker/`＝570 MB 重排权重（用户放、代码只读）；`runtime/eval/`＝评测/探针的复现输入与产物 | 权重＝用户放；产物＝C 写 | 权重名义可重下；`eval/` 可再生 | **整目录 `.gitignore`，绝不进 git**（GitHub 单文件 100 MB 上限）。改址走 `RAG_DEMO_RUNTIME`（或兼容旧名 `RAG_DEMO_CACHE`）；**权重缺失不是报错，是第 2.5 层 `p1` 判据整层失效**，见 §8 第 20 条 |
| `dist/` | **发布分发件（12-03 新增，是上一条"产物不进 git"的唯一例外）**：`dist/medical_demo_10k.tar.gz`＝1 万条演示库快照（**49.93 MiB**，卡在 GitHub 的 50 MiB 告警线之下），配 `tools/restore_index.py` 与 `dist/DEMO_PACK.md` | 总汇报者写（打包过程在 scratch，不落仓库） | 名义可由 ② 的建库路径重生成 | **进 git**，但内容受两条硬约束：① SHA256 冻结在 `tools/restore_index.py:PACK_SHA256` 且必须与 `dist/DEMO_PACK.md` 逐字一致，重建包必须**同时改两处并重新验收**；② 包里含**天池语料正文**（Chroma 的 `documents` 字段），分发范围＝研究演示，见 §8 第 21 条；**禁止把 96 万全量库或任何 `data/index` 现役内容打进 `dist/`** |

`docs/` 不参与：它只装 `API_CHANGELOG.md` 这类**追加式人工记录**，而元数据每次重建索引都会被**整体覆写**，两者生命周期相反。原"元数据保存在 `docs/`"的口径作废（第 8 节第 4 条已结）。

**`data/datasets/` 的四条规矩（2026-11-30 路 B 定案）**：

1. **不参与 ingest 扫描**。`data/raw/` 才是"待入库语料"的唯一入口；数据集原件里只有被挑中的文件**复制**进 `data/raw/` 才会被索引。原因：天池包内除 `corpus.tsv` 还有 `evaluate.py`/`modeling.py`/`run_train.sh` 等训练代码，且 queries/qrels 是评测集——一旦当语料入库就是把标准答案掺进知识库，检索指标全部失真。
2. **代码只读**，不得在该目录下写任何产物（含解压、缓存、日志）。要预处理就在内存里流式读。
3. **`git init` 之前必须确认 `.gitignore` 已覆盖 `data/datasets/*`**（已加）。否则一次 `git add -A` 就把半 GB 二进制永久写进 git 历史。
4. **`/api/health` 看不见它**：`RAG/api.py:_user_files()` 只 `iterdir()` 一层、不递归，且 `data/raw/` 与 `data/datasets/` 是兄弟目录。所以"页面显示 `raw_documents: 0`"与"数据集已到位"可以同时为真，不是 bug。出处必须记在 `data/datasets/SOURCE.txt`（已落，含实测行数）。

元数据文件格式（区域 C 按此实现；字段一律 `snake_case`，UTF-8 无 BOM，JSONL 一行一条，先写 `.tmp` 再 rename，避免半截文件）：

- `data/meta/documents.jsonl` —— 每个源文件一行：`doc_id, path, name, bytes, sha256, mtime, mime, n_chunks, embedded_at, embedding_model, dim`
- `data/meta/chunks.jsonl` —— 每个分块一行：`chunk_id, doc_id, seq, char_start, char_end, text_len, embedding_model, dim`
- `data/meta/build.json` —— 每次重建覆盖一份摘要：`built_at, contract_version, vectorstore, collection, embedding_model, dim, chunker{name,params}, n_docs, n_chunks`，**外加两个 2026-12-01 由总汇报者收下的键**：`clean`（bool，是否清洗过；5.4 表第 3 条尚未拍板，现恒 `false`，但状态必须可查）与 `partial`（bool，本次是否只是全量的一部分；判据＝`n_chunks < 960526`）。**`partial` 是"不得让部分索引伪装成全量"那条的代码化，今后删不得**；这两个键也出现在 `POST /api/index/rebuild` 的响应里。

- `data/meta/chunks.sqlite3` —— **2026-12-01 任务 C-3 新增，查询期索引**（标准库 sqlite，表 `chunks(chunk_id PRIMARY KEY, pid, doc_id, seq, char_start, char_end, text_len)`）。存在理由＝`chunks.jsonl` 在全量规模下是 **180 MB**，而旧 `chunk_records()` 每次进程首调整个读成字典：**实测 96 万行首调解析 11.91 s + 常驻 1,164 MB**，会把 `/api/search` 的 45 ms 打死；新路径按命中的 `chunk_id` 逐条主键查，**实测 0.24 ms/次（k=10）**。口径：**jsonl 仍是 5.3 的可 diff 真源，sqlite 只是它的查询期影子**，两者必须由同一次 ingest 的同一批行写出；不一致（`chunks.sqlite3` 行数 == `chunks.jsonl` 行数 == `col.count()`）进 `issues`，不许静默。它**不是**第二份元数据设计，禁止拿它替代 jsonl。
- `data/meta/ingest_progress.json` —— 同批新增，**分段建库的提交点水位**（`rows / next_seq / jsonl_bytes / segments[] / doc_id`）。只有分段（`append=True`）才写；用途是崩了能重跑同一段——按水位把 `chunks.jsonl` 截回字节位、`chunks.sqlite3` 删到 seq 水位，向量侧靠同 `chunk_id` 的 `upsert` 覆盖收敛。**先删后建模式进来会删掉它**，否则下一段拿错水位。
- ⚠ **暂存目录对 `data/index_full` + `data/meta_full`（2026-12-01 启用）**：`RAG/config.py` 的 `INDEX_DIR` / `META_DIR` 现支持环境变量 `RAG_DEMO_INDEX_DIR` / `RAG_DEMO_META_DIR` 覆盖（`RAW_DIR` 同理 `RAG_DEMO_RAW_DIR`），**不设 env 时默认值与旧版逐字相同**。规矩：正式全量建库先写这一对暂存目录，跑完按下面的对齐规则验收，通过后才由总汇报者切库（`data/index`↔`data/index_full` 重命名互换）。**这么做的依据是实测：Chroma 持久库整目录搬家安全**（937 MB `copytree` 后 `count()=200,000`、`schema_str` 仍是 `space=cosine`/`ef_search=400`、检索 7.35 ms）——所以那 4~5 小时里现役库和两个页面一秒都不停。`.gitignore` 已覆盖 `data/index_full`/`data/meta_full`/`data/index_10k`/`data/meta_10k`/`data/raw/*.tsv`（语料副本与 `data/datasets` 里那份逐字节相同，进 git 等于存两遍）。 **已按本条执行完毕（12-01 切库）**：验收通过后 `data/index`↔`data/index_full`、`data/meta`↔`data/meta_full` 重命名互换（四步纯 rename，实测 0.02 s，零复制零删除），10k 落 `index_10k`/`meta_10k`。

三条硬对齐规则：

1. **向量本体只存在 `data/index/`**，元数据里不得内嵌向量数组——两边各存一份必然漂移。
2. **`chunk_id` 必须等于 Chroma 的 `ids`**，检索结果靠它回查原文。建议 `doc_id` = 源文件 `sha256` 前 12 位、`chunk_id` = `doc_id:seq`，这样重建后仍可 diff。
3. `data/index/` 与 `data/meta/` **要么都空、要么都有 `build.json`**；只有一半视为"索引未构建"，`/api/health` 的 `index.built` 按此判定。
   **该判定的版本处理归总汇报者（2026-11-30 已裁）**：收紧 `built` 的判定条件属第 3.3 条的**字段语义变更**，但当前语料为空、`built` 从未为 `true`，所以**不单独空升版**；随 `ingest` 落地那一版一起 `info.version` 0.1.0 → 0.2.0、标 `BREAKING`、同步 `Flask/config.py` 的 `CONTRACT_VERSION`，并把契约里 `index.built` 的 description 改成"`data/index` 与 `data/meta` 均有产物"。

为什么不把元数据塞进 `data/index/` 里：那个目录归 Chroma 自己管，混入我们的文件会让"整目录删除重建"变成两件事，也会被 chromadb 版本升级波及。为什么不落 `RAG/`：包目录是代码，不该被运行时写。

### 5.4 语料方向与数据源（2026-11-30 用户拍板＝医疗）

**方向定案：本知识库做中文医疗段落检索与问答，语料＝天池 Multi-CPR 的 `medical` 域。** `ecom` / `video` 两域不入库，原件留在 `data/datasets/` 备查。选 medical 的理由属工程判断（不是事实）：三域里只有它是"完整自然语言问句 + 解释性段落"，跟 `检索 → 拼 Prompt → 生成` 这条链对得上；ecom 的 query 是型号词，video 短且噪声最高。

**零新增依赖**：语料是 UTF-8 TSV，标准库即可读，**不需要 `pypdf` / `python-docx`** —— 第 8 节原第 2 条（解析库装不装）就此结案。

入库口径（区域 C 按此实现，实现任务仍需单独下达）：

- 只从 `data/raw/` 读。要入库的内容是从 `data/datasets/Multi-CPR/Multi-CPR/data/medical/corpus.tsv` **复制或裁剪**出来的文件；原目录代码只读（5.3 规矩 1）。
- **不切块**：passage 本身就是上游切好的段落。`build.json` 记 `chunker={"name":"none","params":{"source":"multi-cpr-medical-passage"}}`，一条 passage 一向量。
- 两层元数据模型在这个数据源上会退化，口径定死：**doc ＝ 源文件本身**（`documents.jsonl` 一个文件一行，带 sha256），**chunk ＝ 一行 passage**；`chunk_id` 用 `doc_id:pid` 而不是 `doc_id:seq`——seq 会丢掉 pid，而 **pid 是与 qrels 对齐做检索评测的唯一钥匙**。`chunks.jsonl` 因此额外带一个 `pid` 字段。本条是对 5.3 建议式写法 `doc_id:seq` 的**针对性替换**，仅限该数据源。
- 第一版建议只入库前 5,000～10,000 条：全量 960,526 条 × bge-m3 在本机是小时级任务。`build.json` 必须如实记 `n_docs` / `n_chunks`，**不得让部分索引伪装成全量**。
  **2026-12-01 语料已就位（总汇报者本人复制，区域 C 的代码不写 `data/raw/`）**：`data/raw/medical_passages_10k.tsv` —— 10,000 行、恰好 2 列、3,567,968 B、sha256 前 16 位 `e179a22be7dbd1ef`、UTF-8 无 BOM，内容＝`corpus.tsv` 的**前 10,000 行原样**（未清洗、未截断、未补省略号）。字数 中位 101 / max 512，含 U+FFFD 的行 **0**（全量的 87 行都在别处），含 dev 金标块 1,000 行（见下表第 11 条）。
- **取多少条不是随便取：前 1,000 行是 dev 金标块。** 实测 `pid >= 30,000,001` 的行在 corpus 里恰好 1,000 条、且**全部排在文件最前面**，它们的 pid 集合与 `qrels.dev.tsv` 引用的 1,000 个 pid **完全相同**（dev 金标 pid 范围 30,000,001～30,001,000，<30,000,000 的金标为 0 个）。所以"前 10,000 行"＝1,000 条人工标注评测段 + 9,000 条普通段，比例 10%。

**数据集已知问题（2026-11-30 逐行实测，数字是跑出来的，不是页面转述）：**

| # | 问题 | 实测值 | 对我们的影响 |
|---|---|---|---|
| 1 | README 的行数表其实是 ecom 域，极易被误当全量 | medical 真实 **960,526** 行（README 写 1,002,822） | 任何数字以本地逐行扫描为准，并已记进 `data/datasets/SOURCE.txt` |
| 2 | passage 被上游按长度截断 | 最长**恰好 512 字**，中位 103，p95 277 | 截断点可能落在句中；照原样入库，**不得二次截断、不得补省略号**（污染 embedding） |
| 3 | 含 HTML 标签 / 实体 / URL / 4+ 连续空白 | **52,995 行（5.52%）** | 清洗与否由 C 提案；清洗会改变文本 → sha256 与可复现性受影响，必须写进 `build.json` |
| 4 | 文本内已带 U+FFFD 替换符 | 87 行 | 上游就丢了字，无法还原；命中这些块时答案带怪字符 |
| 5 | 含 emoji（码点 > U+1F000） | 316 行 | bge-m3 能编码，前端展示需注意字体 |
| 6 | 文本完全重复（pid 不同、内容相同） | 165 行 | top-k 会出现同文不同 pid；**去重放结果侧，不放索引侧** |
| 7 | pid 空间稀疏 | 范围 1 ～ 30,001,000，仅 96 万条 | 不能拿 pid 当下标或算 seq；一律按字符串拼 `chunk_id` |
| 8 | 语料性质＝UGC 医疗问答（夸克搜索场景），**不是权威医学指南** | — | 存在错误与口语化医学表述；页面与 `answer()` 输出必须带"不构成医学建议"类免责文案，这是对外声明、不是可选项 |
| 9 | 无文档级结构（无标题、无章节、无层级） | — | "引用来源"只能引到 pid + 原文片段；前端别做成"第几章第几节"那种它给不出的样子 |
| 10 | 评测集泄漏风险 | dev 的 1,000 个 pid **100% 命中 corpus**（miss=0），且这 1,000 个 pid 恰好＝corpus 的**前 1,000 行**（pid 30,000,001～30,001,000 是一个独立高值块，全量里 `pid>=30,000,000` 的行数正好 1,000） | `train.query.txt` / `dev.query.txt` / `qrels.*.tsv` **一律不得入库**；也正因为全部命中，dev 集可直接当检索评测基准用 |
| 11 | **取样口径决定评测口径**（2026-12-01 实测，派 ingest 前查出） | 已入库的 `data/raw/medical_passages_10k.tsv` 里 **1,000/10,000＝10% 是 dev 金标段** | 用它跑 dev 得到的命中率是"**1 万候选集内的 recall**"，与论文 960,000 候选的口径不可比，**不得对外引用成论文指标**；反过来若剔掉那 1,000 行，dev 评测就一条都测不出。要拿可对外说的数字只能在全量 960,526 条上跑（小时级） |
| 12 | **长段落向量有「头重尾轻」偏置**（2026-12-01 配对探针 `$SCRATCH\tail_probe2.py`：取 10k 库里 137 条 ≥450 字的段，各用**头/中/尾**的 12 个连续汉字当 query 查同一批向量） | top-10 命中率 头 **50.4%** / 中 27.0% / 尾 **21.9%**；配对：只有头能查到 56 题、只有尾能查到 17 题（χ²≈19.8，p<0.001＝不是噪声）；**整段原文自匹配 137/137＝rank1 100%** ⇒ bge-m3 没截断 512 字输入 | 稀释是真的，但**规模实测封住了它的上限**：全量 ≥450 字只有 **14,816 行＝1.54%**（≥300 字 3.7%、中位 103 字），dev 金标 1,000 行里 ≥450 字只有 **12 行** ⇒ 对 hit@10 的最坏影响 ≤1.2pp。**不足以推翻「不切块」**：qrels 标的是 pid，切子块会让一个 pid 变成多张彩票、指标就不再是 Multi-CPR 那个口径了。要治走第 8 节第 13 条的**追加式子块**，不需要重建 |

格式上可依赖的事实：三域 `corpus.tsv` 全部 UTF-8 无 BOM、逐行严格解码 0 失败行、恰好 2 列、**无嵌入换行**（行式读取安全，不必引入 CSV 解析库）；medical 域无空文本、无 <5 字的行，pid 全唯一。

⚠ 方向定案 ≠ 能力上线（**2026-12-01 已推进两轮**）：`ingest` 与 `search` 都已真实现并建出 10,000 条向量的索引（`ef_search=400` 重建，见 5.1），HTTP 层 **`POST /api/index/rebuild`（契约 v0.2.0）与 `POST /api/search`（契约 v0.3.0）都已登记**，前端两个页面也已上线（工作台 `/`、普通用户页 `/user.html`）。做这类前端时的三条硬规矩已在实践中定下：① 重建客户端超时 ≥10 分钟（实测 172.5 s）且**按钮点击后立刻禁用**，连点会触发多次"先删后建"；② 语料正文一律 `createElement` + `textContent`，**禁止 `innerHTML`**（实测 5.52% 行含 HTML 标签/实体）；③ `ok=false` 也是 HTTP 200，意思是"通路没跑通"而不是"没查到"，两者文案必须分开。**仍禁止**：答案面板与 `/api/ask`——`answer()` 还是抛 `RagNotImplemented` 的桩、契约里没有它。

## 6. 编码与变更约束

- 兼容 Python 3.9：不用 `X | None` 联合类型语法（用 `Optional[X]`）、不用 `match` 语句、不用 3.10+ 标准库特性。
- **import 大小写是硬约束**：本工程内部包一律写 `from Flask.xxx import` / `from RAG import api`；第三方照旧小写 `from flask import`。`RAG/` 包内部用相对导入 `from . import config`，不受目录改名影响。
- 目录名首字母大写偏离 PEP8 的小写包名约定，是为了让四个部分在文件树里一眼可读（用户明确要求）；代价由上一条 + 自检脚本兜住。
- **默认零新增依赖。** 需要新依赖（含向量库、解析库）必须在对话里说明理由与体积，取得确认后再装；装完在变更记录里记一行。
- 服务只绑 `127.0.0.1`，端口 `8090`。这是本地工具，不做鉴权、不做公网暴露。
- 前端由 Flask 静态托管（`Web/` → `/`），同源，因此**不引入 flask-cors**。跨区调试是唯一例外，需明确决策。
- 缓存/临时文件不落 C 盘，统一 `D:\Cache`；**探针与测试的仓库内落点（2026-12-03 由用户拍板「精简文件、代码分类」后定案，修订本条旧口径）**：
  ① **回答过某个问题、且结论被写进 `AGENTS.md`/`docs/` 的探针** → 进 `tools/probes/`（**证据留档**，不是 CI，一脚本一问、结论冻结、要改就新写 `_v2` 不覆盖旧的；`tools/probes/README.md` 是索引表，逐条写清"问什么／公布的数字／需要哪些仓库外输入"）。
  ② **测试与验收** → 进 `tools/tests/<项目>_<契约版本>_test/`，例：`tools/tests/exam01_v0.5.0_test/`、`tools/tests/ask_v0.6.0_test/`。版本号用**当时生效的契约版本**，这样"这个数字是在哪一版行为上测的"永远查得到。
  ③ **其余一次性脚本**（文书补丁、冒烟、读日志、跟本项目无关的试验）仍留 `$SCRATCH`，**不写进本仓库**。
  ④ **产物一律不进仓库**：`tools/tests/**/*.jsonl`、`bank.json`、整个 `runtime/` 已被 `.gitignore` 挡掉，统一落 **`runtime/eval/`**（12-03 已从 `D:\Cache\RAG_Demo\` 移植进项目），并按第 9 节的血缘规矩带轮次后缀、摘要内嵌原始文件 sha256。⚠ 因此 clone 下来 `runtime/eval` **不存在**，探针重跑前要自己建目录（属设计如此，不是 bug）。
  ⑤ **脚本里禁止硬编仓库根与缓存根**（`r"D:\RAG_Demo\…"` / `r"D:\Cache\RAG_Demo\…"`）：一律由 `__file__` 推导。
     **12-03 发布前复核把这条落实了两轮，第一轮是假完工**：首轮只改了 `sys.path.insert` 那 7 处就写下"全部改掉并复验"；本轮扫代码行（排除注释）又抓出 **14 个文件 / 22 处**字面量，含 `Path(r"D:\RAG_Demo\data…")` 与 `io.open(r"D:\Cache\RAG_Demo…")`，现已全改为 `Path(__file__).resolve().parents[N] / …`。**层数差一档是实测出来的**：`tools/probes/*.py` 是 `parents[2]`，`tools/tests/<项目>_test/*.py` 是 `parents[3]`——我一开始按前者套了后者，`validate_schema.py` 首跑直接 `FileNotFoundError: D:\RAG_Demo\tools\OpenAPI\openapi.yaml`（`py_compile` 当时是过的 ⇒ **编译通过不等于路径对，改写脚本必须真跑一发**）。改后 22 处表达式逐条 stat：**15 个输入全部命中 `runtime/eval/**`，7 个是写目标（当场不存在属正常）**。
     注释与文档串里指认"某个数字出自哪个脚本"的历史路径属**留痕**，不在此列（判据：那行会不会真的被求值）。
  ⑥ **发布前脱敏口径（12-03 定）**：只脱"能认出这台机器/这个人"的字段，**Markdown 与 .py 注释同步做**——
     `C:\Users\<用户名>` → `$USERPROFILE`；个人实验目录（在本仓库之外、与项目无关的那条路径）→ `$SCRATCH`。
     **不脱** `D:\Cache`、`D:\RAG_Demo`、`D:\Ollama`、`D:\Python`：磁盘布局是无身份的复现信息，为了"看起来干净"去改它，既漏进代码字面量又要重写台账，收益≈0。
     数字、日期、结论、pid、sha256 一律不动；脱敏只允许行内替换，替换后**行数必须与替换前相等**（脚本已内置该断言）。
     ⚠ 真正洗不掉的暴露面是 **commit 元数据**（author 名与邮箱会永久写进历史），文件脱敏挡不住它——要换得在 commit 前定。
- `data/index/` 属可再生产物，随时可删重建；`data/raw/` 属用户资产，任何代码**不得删除或原地改写**。
- 单文件建议 < 400 行；路由按资源拆到 `Flask/routes/*.py`，引擎按阶段拆到 `RAG/*.py`，但对外只暴露 `RAG/api.py`。
- **参数改动必须进台账（2026-12-02 新增）**：凡改动 `RAG/config.py` 里**带判据或预算含义**的参数（阈值、k、池深、prompt 预算、开关类），要在 `docs/PARAM_CHANGELOG.md` 追加一行，格式固定为：`时间 | 参数名 | 改动前数据 | 改动后数据 | 是否改善 | 改善值 | 值不值得（含代价落点）`。**没有实测数字的那两列不许填空话**（"应该更好"这类），拿不到数就写"未测，待探针"并把改动留在分支上。缺记录的参数改动视为未完成。**闸门只查结构不查数字**：`tools/check_contract.py:check_param_ledger()` 校验表头是固定七列、每个数据行恰好七格、时间与参数名两格非空、并统计标「未测，待探针」的行数（12-02 双向实测：塞入三格坏行 → FAIL 并指到行号，还原 → OK，台账 20 行）；**数字真假仍靠人复核**。
- **分数一律不许带绝对语义（2026-12-02 新增）**：`search` 的 `score`（1 − cosine 距离，实测可为负）与重排分（**bge-reranker-v2-m3 int8 实测是未归一化 logits，范围 −11.03～+8.90、80.8% 为负**）都只能作**序内相对量**使用；前端**禁止渲染成百分比或任何"相关概率"措辞**，只给名次或三档标签。阈值绑"当前 collection ＋ embedding ＋ reranker ＋ 池深 ＋ temperature"，换任一要件都要重标（见 5.1 与 §8 第 17 条）。

## 7. 自检

```
python tools/check_contract.py      # 契约 ↔ 代码 ↔ 留痕 ↔ 四区边界，全过才 OK
```

检查：openapi 可解析；`Flask/` 里每条路由都在契约里；契约里没有未实现的路由；`Flask/config.py` 的 `CONTRACT_VERSION` 与契约 `info.version` 一致；每个 `paths` 条目上方有含其 `operationId` 的留痕注释且 `B:`/`C:` 指向的文件真实存在（第 3.5 条）；`Flask/` 只从 `RAG.api` 导入；`Web/` 无硬编码地址、无非 `api.js` 的 `fetch` 或接口路径字面量（**2026-12-03 起：整行就是注释的行放行**，否则第 3.5 条要求写明接口名的留痕注释会被自己判成越界；代码行行尾跟注释仍照查）；`RAG/` 无 flask 依赖；`docs/` 下只允许 `DOCS_WHITELIST` 在册文件（第 10 节）；`docs/PARAM_CHANGELOG.md` 若存在则表头须为固定七列、每个数据行须恰好七格且时间与参数名非空（第 6 节倒数第二条，**只查结构、不查数字**）。

启动验证：`python Flask/app.py`（后台跑，停止用 `taskkill //F //PID <pid>`，pid 见 `netstat -ano | grep :8090`），访问 `http://127.0.0.1:8090/`。页面应显示四行状态：Web→Flask、Flask→RAG.api、RAG→Ollama、data 语料与索引；最后一行在语料入库前保持 PENDING 属正常。

**长跑服务的启动方式（2026-11-30 实测踩坑）**：`app.run(debug=False)` 没有热重载，改完代码必须重启才生效；而用会话后台任务直接跑 `python Flask/app.py` 会在 **10 分钟上限**被自动停掉，页面随即打不开。需要长时间开着验收时改用脱离任务系统的启动方式，日志落 `D:\Cache`（不落仓库、不落 C 盘）：

```
powershell -NoProfile -Command "Start-Process -FilePath 'D:\Python\python.exe' -ArgumentList 'Flask/app.py' -WorkingDirectory 'D:\RAG_Demo' -WindowStyle Hidden -RedirectStandardOutput 'D:\Cache\RAG_Demo\server.out.log' -RedirectStandardError 'D:\Cache\RAG_Demo\server.err.log'"
```

停止仍是 `taskkill //F //PID <pid>`。断电/重启后不会自启，这是本地工具，刻意不做开机自启。

**冷启动的内存前提（12-03 13:0x 实测，推翻"首查 25.7 s"的无条件写法）**：Flask 起来后第一发 `/api/search` 在**整机空闲内存只剩 2.0~2.3 GB 时耗时 ≈200 s**（页面 120 s 客户端超时被打穿，但服务端仍在跑并最终 200 返回），同进程第二发 **warm 407 ms**（curl 442 ms）。原因不是代码而是打开 96 万库需要 ≈4.3 GB（AGENTS §1 那条运行事实），机器只有 15.69 GB。**⇒ 验收前先 `Get-CimInstance Win32_OperatingSystem` 看 free 内存，别在刚跑完建库/评测的机器上按 25 s 预期判超时**；要给页面用就把检索客户端超时从 120 s 抬到 ≥240 s（属区域 A，见 §8 第 18 条②）。

2026-11-30 首轮验收（实测，当时目录还是小写旧名）：`/api/health` 返回 200，Ollama 探测 9～25 ms、6 个模型；页面四行渲染正常、控制台 0 报错；自检脚本对"未登记路由"和"`from rag import config`"两类越界均能报 FAIL。
改名后复验（实测）：`/api/health` 200 且 `rag.module=RAG.api`、Ollama 6～8 ms / 6 模型、页面四行标签为 Web→Flask / Flask→RAG.api / RAG→Ollama / data、控制台 0 报错；自检脚本新增的留痕检查对"删掉注释行"和"`B:` 指向不存在文件"两类问题均能报 FAIL。细节见 `docs/API_CHANGELOG.md`。

## 8. 未决事项（需要用户拍板，别自行实现）

> 2026-11-30 更新：**向量库选型已定案 = Chroma、embedding = bge-m3**（见 5.1）。原候选 `faiss-cpu`+自建元数据、`numpy` 暴力点积**作废，后续对话别再重提**。本节只留真正待拍板的事。

1. ~~**知识库领域方向**未定~~ **已结（2026-11-30 用户拍板＝医疗）**：方向＝中文医疗段落检索与问答，语料＝天池 Multi-CPR 的 `medical` 域，定案与数据源问题清单见 **5.4**。`ecom` / `video` 不入库。
2. ~~**解析库装不装**取决于第 1 条~~ **已结**：语料是 UTF-8 TSV，标准库直读，**`pypdf` / `python-docx` 都不需要**，本条不再占未决位。由此冒出的新待拍板是 5.4 表第 3 条——**入库前要不要清洗 HTML/实体/URL**（清洗会改变文本，连带影响 sha256 与可复现性）。
3. ~~**LLM 最终选型**暂定~~ ~~**已结但落地受阻**~~ **已结且已落地（2026-11-30）**：定案＝`qwen3.5:4b`，本机已升级 Ollama 0.12.11 → 0.40.19 完成 pull（3.3 GB，D 盘），`RAG/config.py:29` 的 `LLM_MODEL` 默认值**已同步改为 `qwen3.5:4b`**，与"模型真在本地"是同一次改动——这条顺序（升级 → pull → 冒烟 → 改 config → 复跑自检）是 `RAG/api.py` 存在性校验倒逼的，反过来做就是把 `/api/health` 弄红。冒烟与 `ollama ps` 实测见 5.1 / 5.2，留痕在 `docs/API_CHANGELOG.md`。**本条不再占未决位**；由它引出的"桌面 App 缺失"也**已结（2026-12-01 官方安装器补齐，见 5.2）**——真正留下的事实是"四处自启入口均未注册，重启后需手动起 App 或 `serve`"，以及"是否给他加一条开机自启"属新的待表态项（本仓库第 7 节口径原本就写着刻意不做自启）。
4. ~~元数据落盘位置口径冲突~~ **已结（2026-11-30 总汇报者定案）**：向量库 → `data/index/`，元数据 → `data/meta/`，`docs/` 不装运行时产物；格式与对齐规则见 **5.3**。
5. 上传通道形态（网页上传 vs 直接往 `data/raw/` 放文件再点"重建索引"）未定。
6. 是否 `git init`：目前边界违规只能靠静态扫描，有 diff 才查得出"改了别人区域的文件"。
7. 前端留痕是否并入约束源：区域 A 已按第 3.5 条同构建了 `Web/TRACE.md`，提案新增第 3.6 条并决定是否让 `tools/check_contract.py` 机器校验（见 `Web/TRACE.md` 第 5 节）。
8. **要不要派 B 做 `GET /api/index/status`**（2026-12-01 新增，前置已满足）：普通用户页现在只能在首次检索后从 `counts.collection_count` 拿条数，**首屏拿不到**（`/api/health` 的 `index` 实测只有 `built` 与 `raw_documents`）。做了这个只读接口，用户页首屏就能显示准确条数、也能区分"服务没起来"与"没查到"。代价＝一次 B 派发 + 契约新增一条路径。另一条路是给 `Health` 加 `n_chunks`/`partial`，那属**破坏性字段新增**（要升版 + 标 BREAKING），不推荐。
9. 要不要给工作台检索面板加 `collection` 输入框（2026-12-01 A 上抛）：加了才能在页面上手工构造 `ok=false` 与换集合场景做验收；不加就少一个可演示的边界态，只能靠 curl 验后端状态码。属新增交互，未擅自实现。
10. 要不要把 `mk/clearEl/fmtVal` 抽成 `Web/js/dom.js` 供两页共用（2026-12-01）：现状是用户页自带 6 行重复。抽取要动 `index.html` 与 `app.js`，与"工作台保留不动"冲突，需点头。
11. **`answer()` 之前必须先定"无关问句怎么办"**（2026-12-01 由 47 题多样化实测暴露，AGENTS 5.4 表第 8 条的延伸）：纯向量检索**没有"无关"概念、没有阈值、不会拒答**——实测「今天天气怎么样」返回 10 条、top1 score 0.6158，「120」抓到"这是一副的计量"。只做检索展示无害，一旦 `answer()` 上线，它会拿无关段落编出一段看着很像样的医学答案。可选路：① 距离/`score` 阈值（但 5.1 已证 cosine 距离可为负、且阈值在不同库规模上口径会变，得在全量库上标定，不能拍脑袋）；② 让 LLM 判相关（多一次推理，ctx 4096 预算紧）；③ 只做"低相关时改口"（把无关变成"语料里没有相关内容"的固定话术）。**这条不定，`/api/ask` 就不该实现**。
12. **要不要给急症问句加"立即就医/拨 120"级提示**（2026-12-01 同一批实测）：手写问句「突然胸口压着一样疼还出冷汗」返回的是 UGC 段落、score 0.6912，页面只有底部那句"不构成医学建议"。急症与免责句在对外声明里是两个量级的事。代价＝需要一份急症词表或一次分类，属新增能力且**是对外承诺**；我没有自行实现，交用户拍板。

13. **要不要给那 1.54% 长段补「子块 append」**（2026-12-01，由 5.4 表第 12 条的探针暴露）：做法＝只遍历 ≥450 字的 14,816 行，每行**额外**写 2～3 个子块向量（`chunk_id` 用 `doc_id:pid:s1/s2`；`pid` 字段本来就在 `chunks.jsonl` 与 `chunks.sqlite3` 里，不用动 schema），走**已有的 append 水位**，现役 96 万条一条不动。代价 ≈4 万条向量 ≈ **15～20 分钟**，**不是重建**。两个真实成本：读侧要新增「按 pid 归并子块」（现在 `dedup` 只按 text，同 pid 的多个子块会被当成两条占掉 top-k 名额，**不修就是净亏**）；`ingest` 要加一个「只处理长行、一行多 chunk」的模式（属 C 的任务，且 `offset` 水位语义要重新对一遍）。**我的建议是先不做**：等全量 dev 1,000 题跑完，看 miss 里到底有几题落在 ≥450 字的金标上（上界 12 题＝1.2pp），再决定要不要为它付一次改动。用户点头前不实现。 **已结案（12-01 18:55 全量 dev 出数）**：561 道 miss 题的金标长度**中位 91 字、均值 104.8**，而全库中位 103 ⇒ 失分与长度无关；≥450 字金标总共 12 条（4 命中 / 8 miss）⇒ **收益上限 0.8pp**。不做，也不为此重建。

14. **`/api/index/rebuild` 要不要加分段字段与二次确认**（2026-12-01 切库后新增，属区域 B + 契约）：现役库换成 96 万条之后，这个接口的语义从"172 秒的运维动作"变成"**先 drop 全量库、再同步跑 5 小时，且 HTTP 传不到 `offset/append/finalize` ⇒ 断了没法续**"。可选路：① 请求体加 `confirm: "DROP_FULL_INDEX"` 必填字段（破坏性，需升版）；② 把分段三字段接进契约（`rebuild_mode` 的 enum 也要容下 `"append"`）；③ 前端把按钮改成"仅当 collection≠默认时才可用"。我按第 10.2 条没自己动，等拍板。


15. **`docs/` 的写权限要不要机器校验**（2026-12-02 新增）：今天 15:22:07 出现一份我、A、B 都没写、C 全程 cold 的 `docs/RETRIEVAL_SPEC.md`（内容抽查大体准确，出处待用户指认）。第 10 节把 `docs/**` 划归总汇报者独占写，但 `tools/check_contract.py` 只扫 `Web/Flask/RAG/OpenAPI` 四区，**管不到 `docs/` 被谁写**。可选路：① 自检脚本加一条"`docs/` 下只允许 `API_CHANGELOG.md`＋已登记文件"的白名单检查（零依赖，几行代码，属我这一区）；② 就此打住，靠人工 `find -newermt` 对账。要不要做请拍板——现状是"规矩写了但没有闸门"。 **已结案（12-02 用户拍板）**：选路①并更进一步——不是"只允许 API_CHANGELOG.md"的一刀切，而是**白名单制**（便于用户多会话共享文档），已实现进 `tools/check_contract.py:DOCS_WHITELIST` 并双向实测；规矩全文见第 10 节。

16. **工作台页面要写"RAG 知识库参数说明"（尤其检索策略、切块策略）——已登记，未实现，等用户点名才动**（2026-12-02 新增）。用户原话：「帮我记住，在前端页面中的后台页面需要写上RAG知识库中的参数说明尤其是检索策略，切块策略。先暂时记入，稍后我说了再进行添加。」范围＝**工作台 `/`（`Web/index.html`）**，不是普通用户页（用户页按 5.1 的口径刻意不显示内部参数）。
    - 内容真源已在册，实施时**照抄不要另写一套**：检索策略＝`docs/RETRIEVAL_SPEC.md` 第 2/3 节（单路稠密 bge-m3 1024 维 → Chroma HNSW `cosine`、`ef_search=400`/`ef_construction=100`/`max_neighbors=16`；`score=1-distance`；无稀疏路、无 rerank、**β 不存在**；结果侧去重默认关闭）；切块策略＝**不切块**（一条 passage 一向量，`chunker={"name":"none","params":{"source":"multi-cpr-medical-passage"}}`，`chunk_id=doc_id:pid`，见 5.4）。
    - ⚠ **实施前必须先定的岔路（这条是本次登记的核心，别跳过）**：带数值的参数**不许写死在 HTML**——`SEARCH_K_DEFAULT` 12-01 就从 10 改成 20、collection 从 1 万换成 96 万，写死的数字下一次改动即成假话（同 12-01 用户页那条"条数禁止写死"的规矩）。所以二选一：**① 只写不随时间漂移的策略性描述**（纯 A 区，零契约变更）；**② 新增只读接口回运行时实际值**（`RAG/config.py` 的当前取值 → 属 B + C 门面 + 契约新增，是 §8 第 8 条 `GET /api/index/status` 的扩展版，要占一次跨区派发，按第 10.2 条上抛）。我倾向 **①＋②的混合**：文字说明走 ①，凡是要显示具体数字的格子走 ②。
    - 状态：`Web/` 零改动、未派 A、未动契约；等用户说"加"时再按上面二选一拍板后派发。
17. **拒答判据与注入策略：四条全部定案（12-03 瘦身——n=1,000 的完整证据链与逐档数字已整段搬进 `docs/RETRIEVAL_SPEC.md` 第 7 节，原文一字未改；本节只留结论与「别再提议」清单）**：
    - **定案四条**：① 单一距离阈值、bge-m3 语义覆盖度**都不能**当拒答判据（前者见第 11 条实测，后者六桶重叠且反向）；② 判据用**题内量 `p1`** ＝ softmax(池内重排 logits).max()，**归一化只做在判据上、绝不做在展示上**（展示禁百分制，Platt 也弃）；③ 注入用 **RRF k=30、25 槽**（`1/(30+cos_rank)+1/(30+rr_rank)`，免旋钮＋损失面最小＋只吃名次）；④ 池深 **`RERANK_POOL=100`**，与 `ANSWER_REFUSE_P1_BELOW=0.1573` **绑死**，改一个必须改另一个。
    - **重排买的是注入召回（482→507＝+25 题），不是判别力**：同尺配对下误杀 21.9% vs 免费余弦 21.4%＝打平；旧「19.4%／40.8%」作废。代价 5.67 s/题（batch=1、CPU int8）。
    - **已量、已关闭，别再提议**：更聪明的融合（加权 RRF／LTR）可改善上限 **10 题＝1.0pp**；`RERANK_MAX_LEN` 192→384 只 4 题＝0.4pp 且耗时翻倍；池深 200→400 边际转化率 **28%**；级联（免费闸先拒再重排）最优档只省 0.36 h/千题且 stage1≥30% 即反转。
    - **唯一还没量、又正打在问题上的杠杆**：**413 题（41.3%）的金标根本不在 cos top-200 里** ⇒ 只有召回侧能碰；查询扩展／多查询并集／HyDE 未量过（探针 ≈15 min），稀疏/BM25 净上限已量＝33 题＝3.3pp。换 embedding／微调属另一个项目规模，§9 已钉死选型。
    - ⚠ `p1` 阈值绑**当前 collection＋embedding＋reranker＋池深＋temperature** 五件事，换任一必须重标；槽位 10~25 四档 th@70 差 ≤0.0016 ⇒ **改默认 `ANSWER_K_DEFAULT` 不必重标**。
    - ⚠ 拒答措辞只作 issue 记录、绝不作判据；`NO_EVIDENCE` **出现即拒**（含 embedded 形态），`REFUSE_RESIDUE_MAX=20` 不许抬。
18. **试卷一暴露的五件待办（12-03 13:1x 登记，均未自行实现）**：
    - **① C-9＝送支撑校验前剥掉「依据不足／段落X与Y不一致」两句（显示侧不动）**：收益已量＝5 题/100（`gap_note_probe.py` 同尺配对，对照 6/6 复现）；代价＝校验层看到的候选比用户看到的少一句自我声明 ⇒ **必须在 `answer()` 的 `issues` 里如实记一条"已剥离缺口声明"**，否则审计对不上。属区域 C 一处小改＋台账一行；**要不要派，等用户点头**（它动的是第 5 层的输入，不是阈值）。
    - **② ~~页面两处硬编文案已成假话＋120 s 客户端超时偏短~~ 已结案（12-03 14:0x，任务 A-6；原写 15:2x 有误）**：`Web/index.html`「当前阶段」两处假话已删（版本号改走 `getHealth` 回显、问答描述改为分层现状，且**没有新增任何带数字的字符串**），`TIMEOUTS.search/ask` 已抬到 **240 s**（`js/api.js:35-43`）。：`Web/index.html`「当前阶段」写着"契约 v0.3.0"（运行时 0.5.0，页头自己显示 0.5.0）与"问答（answer）仍未实现"（`answer()` 已实现，缺的只是 `/api/ask` 路由）；检索客户端超时 120 s 在低空闲内存下会被冷启动打穿（实测服务端 ≈200 s 才回）。**这正是 §8-16 那条"带数值/状态的字符串禁止写死 HTML"的又一例**，修的时候一并决定走①纯描述还是②只读接口回值。
    - ~~**③ 生成端没钉 `temperature`/`seed`**~~ **已更正（12-03 13:3x，我上一版写错了）**：`RAG/generation.py:55` **早就钉了 `temperature: 0`**（12-02 15:34 那版就有，注释写着"贪心：同问同答，可复核"）⇒ 我说的"不传 options ⇒ 走 Ollama 默认"是假话。**真正没钉的只有 `seed`**，而贪心解码下 seed 基本不起作用；实测 34/36 逐字一致但那 **2 题差异另有来源**（候选＝Ollama 批处理浮点尾差／`num_predict` 截断位置，未归因）。**残留的敞口因此小得多**：换模型或升 Ollama 仍可能换答案，但不存在"随机采样"这一层。要不要补 `seed` 并入台账，优先级降到最后。
    - **④ 纯度两量的相关性闸门：已跑、没过闸（12-03 12:45 由 C 跑完，我上一版"未跑"是找了错文件名）**：产物 `D:\Cache\RAG_Demo\c6_accept\c8_purity_corr_r1.log` ＋ `c8_purity_corr_offline_r1.json`（**不是我写的 `c8_purity_corr.json`**，所以我 13:1x 判成"没跑"）。离线 n=1,000 实测 `usable_as_metric=false`——分组中位差 **−0.0031（entity_density）／−0.0041（generic_ratio）** vs 闸 0.02；点二列相关 **|r| 0.074／0.084** vs 闸 0.10（方向还都是反的：金标不在集内的题纯度反而略高）。⇒ 这两个量**永久只进 `usage` 作分布漂移观测，禁止当判据、禁止出现在任何对外文档或页面**；且符号相反说明"上下文越纯越容易命中"这个前提在这份数据上不成立。
    - **⑤ 急症层在试卷一＝零覆盖，且词表有口语漏配（12-03 13:3x 实测）**：本轮 100 题 `emergency` 命中数 **0**（不是"没触发"，是**我的题库里就没放急症题**——四个桶 g_rank1/g_rank2_15/g_in_pool_not_inj/g_not_in_pool 全取自 dev，噪声桶 20 题写的是无关句）。同时直读 `RAG/emergency.py:detect()`（44 条子串，无 I/O）探了几个说法：**「120」不命中**（词表没有裸"120"）、**「呼吸不上来」不命中**（只有"呼吸困难""喘不上气"）、**「我刚才吃错了东西一直在吐」不命中**（有"误服"但没有"呕吐/一直在吐"），而「突然胸口压着一样疼还出冷汗」命中两词、「孩子高烧抽搐怎么办」命中。⇒ ~~急症层从未被测过~~ **此句已于 14:0x 更正（说过头）**：试卷一确实 0 道急症题（分母侧成立），但**运行时这一层已被 `/api/ask` 验收 c10 在线验过一次**（「突然胸口压着一样疼还出冷汗怎么办」→ `emergency=true` 且 `refused=true reason=low_rerank_p1`，证明"先判急症、再判拒答"的顺序在 HTTP 层也成立）。**真正剩下的缺口只有两条：样本量＝1，以及词表偏窄**。要对外演示问答，仍应补一组急症题（≥10 题、含口语变体）走一次 `answer()`，并按实测决定是否给词表加"呼吸不上来/想吐/120"这类说法——**加词表属对外行为变更，等拍板**。

19. **`/api/ask` 不校验请求体编码：非法 UTF-8 会被洗成乱码后照常 200 拒答（12-03 14:0x 由 B 上抛、我 c12 复现，均未自行实现）**：Werkzeug 对无法解码的字节替换成 U+FFFD，`question` 变成乱码串 ⇒ 检索必然命中不到 ⇒ **落到粗闸 `low_similarity_gate` 拒答**，HTTP 仍是 200。实测同一句话：**UTF-8 字节 `top1_score=0.8111` → 作答 SUPPORTED；GBK 字节 `top1=0.5496` → 拒答**。危害不是崩而是**把"客户端编码写错"伪装成"语料里没有相关内容"**——与本项目一贯"不许把服务故障说成语料缺失"（`GenerationError`→503 同族理由）冲突，而且客户端永远得不到提示，只会以为自己问法不对。可选路：**① B 层加 charset 守卫**——`Content-Type` 声明了非 utf-8、或 body 严格 UTF-8 解码失败 → **400 `invalid_encoding`**（一处小改 ＋ 契约里补一个 400 码值说明，非破坏性；代价＝以前能"侥幸跑通"的畸形请求会开始报错，那正是我们要的）；**② 不守，只在 C 层把"粗闸拒答"与"检索空命中"文案分开**（治不了根，乱码题面本来就是空命中）；**③ 什么都不做**，把它记进已知边界。我倾向 **①**，因为它和 `/api/health` 暴露 Ollama 不可达是同一类"把环境错误如实回给调用方"的处理，且改动只落在 B 的一个校验函数＋契约一行。**要不要派，等用户点头**（属新增错误码＝对外行为变更）。

20. **仓库对 `D:\Cache` 的依赖清单＝发布边界（12-03 14:2x 为 GitHub 第一版做的只读审计，均未自行修）**：审计判据＝**运行时真的去读/写那个路径**才算依赖，注释里"某数字出自 `D:\Cache\...\xxx.py`"属留痕、不算。逐条 file:line：

    | # | 位置 | 依赖什么 | 缺了会怎样 | 判定 |
    |---|---|---|---|---|
    | 1 | `RAG/config.py:29` `CACHE_DIR` | 默认 `D:\Cache\RAG_Demo`（`RAG_DEMO_CACHE` 可覆盖） | 只是默认值 | 可移植，但默认值是硬编机器路径 |
    | 2 | `RAG/config.py:167` `RERANK_MODEL_DIR` | cache 里 **570 MB bge-reranker int8 权重** | **有降级且已实测三档**（目录空／权重坏／开关关 ⇒ 退回纯余弦、写 `issues`、不抛异常），但 **`p1` 判据整层随之失效**（`p1` 由重排分算出）⇒ 阈值 0.1573 不再适用，拒答只剩粗闸＋模型自判＋校验 | **最要紧一条：换机器＝静默换尺子** |
    | 3 | `RAG/config.py:284` `EVAL_OUT_DIR` | 评测产物**写**进 cache | 设计如此（§5.3：产物不落仓库） | 保留 |
    | 4 | `tools/tests/exam01_v0.5.0_test/run_exam.py` `--bank` 默认值 | cache 里的 `exam_01_bank.json` | 题库不在仓库 ⇒ 直接跑会找不到文件 | **已缓解**：20 道自写噪声题题面已收进同目录 `build_bank.py:87 NOISE`，dev 那 80 题由脚本从本机 `data/datasets` 复现（**故意不提交 `bank.json`＝不再分发第三方评测集的评测部分**，见该目录 README） |
    | 5 | `tools/probes/*.py` 各文件头 | 多数读 cache 里的 `eval_full/`、`rerank_probe/`、`c6_accept/` 产物 | 探针跑不动（**它们本来是一次性证据留档，不是可重跑测试**） | 已在 `tools/probes/README.md` 逐条标注"需要哪些仓库外输入" |
    | 6 | `RAG/purity.py` | **无运行时外部依赖**（六组词表内联在 .py 里，`grep open(`/`Path` 零命中） | — | 干净；只有重建词表才需要 cache 里的 `_c8_ngram.py` |

    `Flask/`、`Web/`、`OpenAPI/` 三个区**零绝对路径**（已 grep 复核）。**待拍板的处理路**：② 是主问题——(a) 只在 `README`/页面显式报告"重排未就绪"（现状：`issues` 里有，`/api/health` 不暴露）；(b) 给 `/api/health` 加只读 `rerank.ready`（字段新增，非破坏性，但要再派一次 B）；(c) **权重缺失时直接判定 `answer()` 的拒答口径不可用**（`ok=false`＋说明），把"静默换尺子"变成"明确不可用"。我倾向 **(a)＋(c) 的轻版**（不动契约、不派跨区），(b) 留到真要做多 collection 时再说。用户 12-03 已说「后续重排权重再说」⇒ 本条**只登记不实施**。

21. **发布形态：演示库快照已随仓库分发，全量库永不（12-03 用户拍板＝方案 A 清孤儿版 ＋ README 写 C 复现路径 ＋ push 上线）**：我先量了硬约束再给路——现役 `data/index` 6.2 GB，最大单文件 `93c5b2fd…/data_level0.bin` **3,879 MB**，而 GitHub 的公开口径是**单文件 >100 MiB 直接拒 push、>50 MiB 警告、仓库建议 <1 GB（强烈建议 <5 GB）**，Release 附件才是 **<2 GiB/文件、总量与带宽不限**；gzip 抽样压缩率＝向量 92.5%／sqlite 40.1%／`chunks.jsonl` 10.0% ⇒ 全量包约 4.5 GB 且**仍需分卷**。**关键事实不只是体积**：`RAG/vectorstore.py:163` 是 `col.add(..., documents=list(documents))`，**原文就存在 `chroma.sqlite3` 里**，所以"打包索引"＝"二次分发语料正文"，用户知情后仍选 A（只 1 万条，作研究演示）。落盘＝`dist/medical_demo_10k.tar.gz`（49.93 MiB，SHA256 `1da647e3e420e1728bfd50f2aadd15512df2ab40744300a78356a865869fc80f`）＋ `tools/restore_index.py`（校验哈希→拒覆盖→解到 `data/index`+`data/meta`→`--verify` 子进程真开库）＋ `dist/DEMO_PACK.md`。**打包三步都有物证**：① 孤儿身份**当场重跑**（只读 `data/index_10k/chroma.sqlite3` 的 `segments` 表：live＝`e8fefd0c`，故剔除 37.83 MB 的 `9e7b0039`，包从 85.9 MiB 降到 49.93 MiB）；② VACUUM＋清 `acquire_write`（61 行）**只在副本上做**，随后 `health`/`search`/`answer` 三连复验库没坏（`issues=[]`、`collection_count=10000`、答案正常 10.4 s）；③ 用 `RAG.chunksdb.build_from_jsonl` 现补 `chunks.sqlite3`（1.09 MB），否则演示者每次检索都吃一条"退回整表载入"issue。**已写进 README 的口径限制**：这份包是 1 万候选，`p1 0.1573`／粗闸 0.60／caveat 0.70 全绑 96 万库标定，换库即失效，`build.json` 的 `partial=true` 是真话；对外指标仍只有 96 万那一组可比。**遗留**：全量库不提供下载，走 README 的自建路径（天池 132745 → 511 MB → `data/raw/medical_passages_full.tsv` → `ingest()` 5 h 03 min）。要不要挂 GitHub Release（把 10k 包挪出 git、或将来放全量分卷）＝等用户下次点名。

### 2026-12-02 用户拍板（三条，覆盖上面第 11 / 12 / 14 条的"待点头"状态）

- **第 14 条：已结案并已实现。** `POST /api/index/rebuild` 新增**必填** `confirm: "DROP_INDEX"`（大小写敏感、不 strip；缺失或值不符 → 400 `confirmation_required`；非字符串 → 400 `invalid_field_type`；**不透传给 `RAG.api.ingest()`**）。契约 `info.version` 0.4.0 → **0.5.0 / BREAKING**，三处版本号已同步。统一必填而非按 collection 分流的原因：B 层拿不到默认 collection，分流要跨区给 C 加只读门面。**今后同类写接口的验收红线：禁止用"真跑一次成功的 ingest"验正例**（一次成功返回即整体覆写 `data/meta/` 三件套）；正例只能用 `test_client()` + monkeypatch `RAG.api.ingest`。区域 A 跟进＝任务 A-5 **已完成并复核**（口令只在 `js/api.js:22` 定义一处、`window.prompt` 逐字比对、错口令零副作用；红线守住＝全程没真提交过一次带正确口令的重建）。
- **第 11 条：口径已定＝三层组合，不是一道阈值。** ① **主判据**在同一次生成调用内完成：Prompt 要求"参考段落答不了就只输出 `NO_EVIDENCE`"，C 层翻译成固定话术「语料中未找到相关内容」；② `top1_score < 0.60` 只作**省钱粗筛**（明显离谱就不调模型），**不当判据**——实测最近的一条 OOD 问句 top1 距离 **0.2065**，比 65.2% 的 rank1 命中题、75.1%（353/470）的全部命中题都更近，单一阈值想拦 90% 无关句就要误拒 33.4% 真命中；③ 探针新暴露的第二层（**必须做，见下**）。阈值绑当前 collection 与 bge-m3，换库/换模型要重标。
- **第 12 条：已批准一起做。** 急症识别**进区域 C**（前端不许做业务判断，AGENTS §2），由 B 在响应里回一个 `emergency` 字段（契约新增字段属非破坏性，可随 `/api/ask` 同版落地），前端只渲染置顶提示。⚠ 实现顺序要点：**先判急症、再判拒答**——实测「突然胸口压着一样疼还出冷汗」在 k=5 下会被判 `NO_EVIDENCE`，若顺序反过来，急症问句会得到一句冷冰冰的"语料中未找到相关内容"。
- **`NO_EVIDENCE` 的两条探针实测修正**（脚本 `$SCRATCH\noevidence_probe.py`，产物 `D:\Cache\RAG_Demo\noevidence_probe.json`，17 例，真 `medical_full` 检索 + 真 `qwen3.5:4b`）：① **解析判据不能用 `startswith("NO_EVIDENCE")`**——出现过 `依据段落编号：NO_EVIDENCE` 这种泄漏式脏输出仍被判成"未拒"，要用"剥离后等值或整段含该标记"的宽松匹配并回记原始文本；② **dev_miss 4 题里 3 题在检索没命中金标时照样编出看着合理的答案**（还引用了非金标段落编号）⇒ 光靠 LLM 自判**不足以**保护"没查到"的情形，所以第 ② 层不可省：当 `top-k` 最大 `top1_score` 低于阈值或 `rank` 证据不足时，即便模型肯答也要在答案上挂"参考段落相关度较低"降级提示。生成延迟实测 median **926.7 ms**（min 292.6 / max 5,460.8＝首发含模型冷加载），加 warm 检索 ⇒ `/api/ask` 端到端约 **1.2~2 s**。
- **排队顺序（单线）**：**`answer()`＝任务 C-4 已派给 C `11a0acd4`（在途）** → `POST /api/ask`（区域 B + 契约 **0.6.0**，含 `emergency`/`refused`/`caveat` 字段）→ 用户页答案化改造（区域 A：答案为主 + 可折叠来源，来源仍只引到 pid）。一次只派一个子对话、只派一件事。

## 9. 禁止事项汇总（给后续对话的"别再提议"清单）

- 不在契约里塞未实现接口。
- 不让接口在 `OpenAPI/openapi.yaml` 里没有"operationId + 函数名 + 日期 + 改动点"注释就完工（第 3.5 条）；也不删既有注释行。
- 不让前端调 Ollama 或 `RAG/` 内部函数。
- 不在 `RAG/` 里 `import flask`、不写 HTTP 层代码。
- 不用小写 `rag` / `server` 写本工程 import（改名后直接 import 失败）。
- **验收产物数据血缘（2026-12-03 新增，起因是我自己吃了亏）**：① **每轮验收的原始行文件带轮次后缀保留，禁止原地覆写**——12-03 C-7 重跑 k=15 时把 `c7_online.json` 从 38 行冲成 4 行，我对账只剩二手摘要；② **摘要文件必须内嵌它所汇总的那个原始文件的哈希**（`source_file` + `sha256`，落盘时算，不许手填）——这样"拿摘要对账"一旦与磁盘现状不符就能自动发现，杜绝误把旧摘要当本轮证据引用。两条对总汇报者与三个子对话同效。
- 不删改契约留痕注释的旧行，只追加。
- 不绕过 `tools/check_contract.py` 汇报"已完成"。
- 不在依赖未装好、未实测跑通前实现或登记依赖它的接口（第 3.1 条 + 5.1）：先装包 → 冒烟 → 再进契约。
- 不在 `RAG/` 的模块顶层写 `import chromadb`（实测冷启动 5.2 s，会连累 Flask 启动与 `/api/health`）；chromadb 只允许出现在 `RAG/` 内部，不得进入 `Flask/` 或 `Web/`。
- 不让 chromadb 使用它自带的 HuggingFace 默认 embedding（运行时会偷偷下载 MiniLM）；向量必须由 bge-m3 显式算好后传 `embeddings=`，collection 距离用 `cosine`。
- 不重开向量库 / embedding 选型：已定 Chroma + bge-m3（5.1），`faiss-cpu`、`numpy` 暴力点积、其他 embedding 模型都属"已被替换"的提案。
- 不让运行时代码往 `docs/` 写任何产物：元数据只落 `data/meta/`，向量库只落 `data/index/`，`docs/` 只承载人工追加的变更与决策留痕（5.3）。
- 不在元数据里内嵌向量数组、不让 `chunk_id` 与 Chroma 的 `ids` 不一致（5.3 三条对齐规则，违反即索引不可信）。
- **不把 Multi-CPR 的 `train.query.txt` / `dev.query.txt` / `qrels.*.tsv` 或 `retrieval/`、`rerank/` 里的训练代码当语料入库**（5.4 第 10 条）：qrels 是评测答案，掺进检索集等于自测作弊，指标全部失真。
- **不混域入库**：只索引 `medical`；要支持 `ecom`/`video` 必须先给 Chroma 加 `domain` 元数据并让检索支持过滤（属新增字段，走第 3.3 条），别直接把三域 `corpus.tsv` 倒进同一个 collection。
- **不把数据集页面或 README 的数字当实测值**写进任何文档（5.4 第 1 条：README 的 1,002,822 是 ecom 行数，medical 实为 960,526）；一律以 `data/datasets/SOURCE.txt` 的逐行扫描为准。
- 不重开领域方向：已定中文医疗（5.4）。再提"做代码知识库/多模态"属新方向，需用户重新拍板。
- **不让子对话改本文件、`docs/`、`tools/`**：子对话只写自己区域代码 + 本区留痕 +（实现了接口时）自己在 `openapi.yaml` 的 `paths` 条目（第 10 节）。
- **不让子对话自行 `pip install` / `ollama pull` / 任何下载**：一律上抛总汇报者，由总汇报者向用户说明体积与理由（第 10.2 条）。
- **不并发派发任务**：同一时刻只让一个子对话写盘；总汇报者正在改 `AGENTS.md` 时不派发（今天已被并发写撞坏过两次）。
- 不靠标题认对话：标题可改可重名，跨对话引用与派发一律用 `sessionId`（第 10 节）。
- 不动 `D:\RAG_Demo` 之外的目录；不清理、不重构其他工作区。
- **`dist/` 只允许那一份演示库快照**（12-03 新增）：任何 >50 MiB 的二进制不得 `git add`——GitHub 的硬数是**单文件 >100 MiB 直接拒 push**、>50 MiB 警告、网页上传限 25 MiB、仓库建议 <1 GB（现役 96 万库最大单文件实测 3,879 MB，是上限的 38 倍，物理上进不来）。重建演示包必须**同时**改 `tools/restore_index.py:PACK_SHA256` 与 `dist/DEMO_PACK.md` 的哈希并重新跑 `--verify` 三连；只改包不改哈希＝下载者被脚本中止（这是设计意图，不是 bug）。
- **不把 96 万全量库、`data/index`／`data/meta` 现役内容、或任何评测行文件打包分发**（见 §8 第 21 条：打包索引＝二次分发语料正文，许可口径已由用户限定为"研究演示、只此 1 万条"）。

## 10. 协作拓扑：总汇报者 + 三个子对话（2026-11-30 用户定案）

用户只在**总汇报者对话**里下达任务。三个子对话不自行改规则、不直接找用户，接总汇报者下发的实现任务，把结果和待确认事项回传给总汇报者。

| 角色 | sessionId（唯一身份） | cwd | 可写 | 不可写 |
|---|---|---|---|---|
| **总汇报者** | `5e024a9a-9ab7-40ab-9bf3-826f63798ac4` | `D:\RAG_Demo` | `AGENTS.md`、`docs/**`、`tools/**`、`OpenAPI/ENDPOINT_QUEUE.md`、`openapi.yaml` 的 `info.version` 与破坏性变更说明；必要时跨区代写代码 | — |
| 子对话 A「前端页面设计」 | `c87b3bbe-1885-43a6-988a-fd5342eab7d3` | `D:\RAG_Demo\Web` | 仅 `Web/**`（含 `Web/TRACE.md` 本区留痕） | 规则、`docs/`、`tools/`、其他区 |
| 子对话 B「OpenAPI记录规则」 | `8f6ef7d1-7248-4ddb-9707-b58c3609896b` | `D:\RAG_Demo\Flask` | 仅 `Flask/**` + 自己实现接口在 `openapi.yaml` 的 `paths` 条目与第 3.5 条留痕注释 | 规则、`docs/`、`tools/`、其他区 |
| 子对话 C「RAG知识库配置记录」 | `11a0acd4-8752-4d07-81ba-41725691f2eb` | `D:\RAG_Demo\RAG` | 仅 `RAG/**` 与 `data/**` + 同上契约登记 | 规则、`docs/`、`tools/`、其他区 |

认人只认 **sessionId**，不认标题；跨对话引用写前 8 位（如 `c87b3bbe`）。

**`docs/` 白名单制（2026-12-02 由用户拍板，改本节前先读这段）**：起因是用户要**同时在多个会话里问本项目的事**、并让那些会话往 `docs/` 落说明，所以原来的"`docs/**` 归总汇报者独占写"收敛为**按文件白名单放行**：

- 允许存在的文件＝`tools/check_contract.py:DOCS_WHITELIST`，现登记 `API_CHANGELOG.md`（全局时间线，总汇报者落笔）、`RETRIEVAL_SPEC.md`（检索/评分口径参考，跨会话共享）、**`PARAM_CHANGELOG.md`（参数变更台账，12-02 新增，格式见第 6 节倒数第二条）**。**未登记的文件出现在 `docs/` 会让自检 FAIL**（12-02 已实测双向：塞入 `_unregistered_probe.md` → exit 1，删掉 → exit 0）。
- 白名单内的文件，**任何被用户授权的会话都可以追加**；追加规矩与第 3.5 条同构：**只在文末或对应小节末尾追加、不得删改他人已写的段落**；带日期与作者（如「复核：总汇报者 `5e024a9a` 2026-12-02」）。
- **新建一个 `docs/` 文件必须由总汇报者登记**：改那一行元组 + 在 `docs/API_CHANGELOG.md` 留一行（谁建的、用途），二者缺一即视为该文件不该存在。
- 本节的白名单**不改变子对话 A/B/C 的边界**：三个子对话仍只写自己区 + 本区留痕，`docs/` 对它们仍不可写（要上文档就把文案回传给总汇报者落笔）。放宽的是**用户自己另开的会话**，不是分区职责。
分区职责仍按第 2 节，本节只规定"谁有权写哪类文件"。

### 10.1 一条任务的完整回路

1. 用户在总汇报者对话下达 → 我先审查：落在哪个区、要不要新增依赖、动不动契约、跟既有规则是否冲突。
2. 审查通过才下发：`send_message_to_chat_session` + `callbackMode: "supervise"`，目标写 sessionId。**一次只派一个子对话、只派一件事。**
3. 子对话只做：本区代码 + 本区留痕 +（实现了接口）契约 `paths` 条目；跑 `python tools/check_contract.py` 必须输出 `OK`。
4. 子对话回传：动了哪些文件、自检结果、契约是否同步、**并附上要写进 `docs/API_CHANGELOG.md` 的那一行文案**（由总汇报者落笔，子对话不碰 `docs/`）。
5. 总汇报者复核：读实际文件（不信"它说它做了"）、必要时重启服务/开页面实测、写变更记录、复跑自检。
6. 向用户汇报：动了哪几个区、契约是否同步、自检结果、遗留风险。

### 10.2 必须上抛用户确认才能做的事

- 任何新增依赖或下载：`pip install`、`ollama pull`、HuggingFace 模型、向量库文件之外的二进制。子对话一律不得自己执行。
- 破坏性契约变更（第 3.3 条）、`info.version` 递增。
- 一个任务要动两个以上区域（跨区改动）。
- 删除或原地改写 `data/raw/`、清空 `data/index/`。
- 修改本文件任何规则条目、`git init`、改端口/绑定地址/加鉴权。

### 10.3 权限确认的实际通路（别误解成什么）

子对话运行中弹出的权限请求或提问，回调**先到达总汇报者**；总汇报者在本对话向用户转述并拿到答复，再用 `respond_chat_session_interaction` 回给该子对话。用户也可以直接去那个子对话窗口点，两条路等价，但不要同时点。本节不改变 Qoder 自身的权限模式：总汇报者"有权编写任务规则"指的是本仓库文件，不等于能替子对话批准工具执行。

### 10.4 历史遗留（记账，不追溯改文件）

- 第 3.5 条（契约留痕）当初是子对话 B 自己写进本文件的；第 3.6 条前端留痕被子对话 A 写入后自行回退。**自本节起此类行为禁止**；既有第 3.5 条保留（内容有效且已被自检脚本执行）。
- 前端留痕是否并入（原 3.6 条）、自检脚本是否机器校验前端留痕：仍是未决项，见第 8 节第 7 条，由用户拍板。
