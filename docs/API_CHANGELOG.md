# API 变更记录

追加式日志。每实现/修改/删除一个对外接口，必须在此留一行（AGENTS.md 第 4.6）。
格式：`日期 | 接口 | 类型 | 契约版本 | 实现文件 | 说明`

---

## 2026-11-30

| 接口 | 类型 | 契约版本 | 实现文件 | 说明 |
|---|---|---|---|---|
| `GET /api/health` | 新增 | 0.1.0 | `server/routes/system.py`、`rag/api.py` | 三层自检：Flask 版本、`rag.api` 可导入、Ollama `/api/tags` 可达并回传模型列表 |

同日非接口变更：

- 建立三区结构与约束源 `AGENTS.md`；契约骨架 `contract/openapi.yaml`（OpenAPI 3.0.3）；候选队列 `contract/ENDPOINT_QUEUE.md`。
- `tools/check_contract.py`：契约漂移 + 跨区边界自检。
- 区域 A 仅落地 `web/`（index/css/js + 状态面板），区域 C 仅落地 `rag/api.py` 门面与配置；**RAG 算法未实现**，`ingest/search/answer` 为显式未实现桩。
- 规则变更（AGENTS.md 第 3.5 条）：每写完一个接口，必须在 `OpenAPI/openapi.yaml` 该 `paths` 条目上方留一行 YAML 注释，格式 `operationId | 函数名(B+C 的 文件:函数) | 日期 | 变更类型 | 改动点`；后续改动在该注释块下按时间正序追加，旧行不删。已对 `GET /api/health` 补上首条注释。
- 决策记录：前端由 Flask 同源静态托管 → 不引入 flask-cors；端口 8090 绑 127.0.0.1；RAG 以进程内包形式存在、唯一对外面为 `rag/api.py`（若日后拆为独立服务，只需把该门面搬进新 server，契约不变）。

## 2026-11-30（目录改名，无接口变更）

上方旧条目里的 `web/ server/ rag/ contract/` 是改名前的真实路径，保留不改（历史记录按当时事实）。

| 接口 | 类型 | 契约版本 | 实现文件 | 说明 |
|---|---|---|---|---|
| `GET /api/health` | 无变更（仅同步注释与 summary 文案） | 0.1.0 | `Flask/routes/system.py`、`RAG/api.py` | 路径、字段、语义均未变，故不升版；留痕注释已按新目录名指向实际文件 |

改名与配套变更：

- 目录按四个部分重命名：`web/`→`Web/`、`server/`→`Flask/`、`rag/`→`RAG/`、`contract/`→`OpenAPI/`。
- 改名前实测：本机 Python 3.9.13 的 importlib 模块名查找区分大小写，含 `__init__.py` 的 `Flask/` 不会顶掉第三方 `flask`（`import flask` 仍解析到 site-packages）；代价是引用本工程内部包必须严格大写，小写 `rag` 直接 ModuleNotFoundError。
- 因此 import 全部改为大写：`Flask/app.py`、`Flask/routes/system.py` 用 `from RAG import api`；`RAG/api.py` 内部改用相对导入 `from . import config`，不受改名影响。`RAG.api.health()` 返回的 `module` 字段值由 `rag.api` 改为 `RAG.api`（契约里该字段只声明为 string，非枚举，不算破坏性变更）。
- `tools/check_contract.py` 扩了两项：目录/包名按新命名扫描；新增 AGENTS.md 第 3.5 条的留痕检查（`paths` 条目上方注释必须含该接口 `operationId`，且 `B:`/`C:` 指向的文件必须真实存在）。负向验证：删掉注释行 + 指向 `Flask/routes/nope.py` → 报 2 条 FAIL 并 exit 1；还原后 OK。
- 改名后重跑验收：`/api/health` 200、`rag.module=RAG.api`、Ollama 8 ms / 6 模型、`/js/api.js` 与 `/js/app.js` 200、`/api/ask` 404（未登记接口不存在）、自检脚本 OK。

## 2026-11-30（约定变更：总技术栈定案 + 环境核查，无接口变更）

| 接口 | 类型 | 契约版本 | 实现文件 | 说明 |
|---|---|---|---|---|
| 无 | 无 | 0.1.0 | `RAG/api.py`（仅异常文案） | 本轮只落技术栈口径，未增删路由与字段；`ingest()` 桩的提示语更正，不影响契约 |

约定与文档变更（作者：总负责对话）：

- `AGENTS.md` 第 5 节拆为 **5.1 总技术栈**（新增）+ 5.2 技术基线（原文），大节编号未动，第 2/3/4/6/7/8/9 节的既有交叉引用仍有效。
- 定案记录：**前端 = 原生 HTML+CSS+JS（无框架、无构建）｜后端 = Flask｜向量库 = Chroma｜embedding = bge-m3｜LLM = 暂定**。用户写作"bge-3m"，即 BAAI BGE-M3，Ollama 里的真实 ID 是 `bge-m3:latest`（实测 1.16 GB / 1024 维）；LLM 暂定值沿用 `RAG/config.py:26` 的 `qwen2.5:3b-instruct`。
- 第 8 节"向量存储选型未定"已定案、移出，并写明 `faiss-cpu` / numpy 暴力点积两条旧候选作废；新增待拍板：装包确认、LLM 定案、元数据落 `docs/` 与第 2 节 C 写范围的口径冲突、`git init`、前端留痕是否并入约束源（提案在 `Web/TRACE.md` 第 5 节）。第 9 节补 3 条禁令（未装 chromadb 不得登记向量库接口、不重开选型、未拍板不得往 `docs/` 写元数据）。
- 环境核查（实测，`importlib.util.find_spec`）：在＝`flask` 3.1.0、`werkzeug`、`jinja2`、`yaml` 6.0.3、`numpy` 2.0.2、`requests`、`ollama`、`sqlite3`、`sqlalchemy`、`pydantic`、`httpx`；缺＝**`chromadb`（选型已定但未装）**、`pypdf`、`PyPDF2`、`fitz`、`docx`、`openpyxl`、`sentence_transformers`、`torch`、`faiss`、`onnxruntime`、`tokenizers`、`typer`、`rich`。Ollama 6 模型齐（含 `bge-m3:latest`、`qwen2.5:3b-instruct`）。
- chromadb 体积不再用估计：`pip install --dry-run chromadb`（pip 25.0.1 / Python 3.9.13）解析到 **chromadb 1.5.9，45 个 wheel，下载量 59.1 MB**；现有 `numpy 2.0.2`、`pydantic`、`httpx`、`requests`、`sqlalchemy` 判定满足、不会被升级；`torch` 不在依赖树。装包动作等用户确认（第 6 节），装完补记安装后体积并把 5.1 的"未安装"改成实测版本。
- `RAG/api.py:ingest()` 桩文案由"向量库选型未定"更正为"向量库已定 Chroma，chromadb 尚未安装"（过期口径清理）。
- 复跑 `python tools/check_contract.py` → `OK`（本轮无路由/契约变更）。

## 2026-11-30（新增依赖：chromadb 已安装，无接口变更）

| 接口 | 类型 | 契约版本 | 实现文件 | 说明 |
|---|---|---|---|---|
| 无 | 无 | 0.1.0 | `RAG/api.py`（仅异常文案） | 装包本身不产生接口；`ingest/search/answer` 仍是显式 501 桩 |

依赖变更（作者：总负责对话，用户点头"装 chromadb"后执行）：

- `pip install --cache-dir D:\Cache\pip chromadb` → **chromadb 1.5.9**，连带共 **45 个发行版**，下载 59.1 MB，**site-packages 实测占用 232.3 MB**。缓存走 `D:\Cache`，未落 C 盘。
- 回归核对（`importlib.metadata.version`）：`flask 3.1.0`、`numpy 2.0.2`、`pydantic 2.13.5`、`httpx 0.28.1`、`requests 2.32.3`、`sqlalchemy 2.0.43`、`PyYAML 6.0.3`、`ollama 0.6.3` **版本均未被改动**；`torch` 不在依赖树。新引入的重件：`onnxruntime 1.19.2`、`tokenizers 0.22.2`、`huggingface_hub`、`kubernetes 35.0.0`、`opentelemetry-*`、`sympy`、`uvicorn`、`rich`、`typer`。
- 冒烟验证（临时库建在 `D:\Cache\RAG_Demo\chroma_smoke*`，测完删除；`data/raw`、`data/index` 未被写入，仍只有 `NOTE.txt`）：`PersistentClient` 初始化 0.15 s；写入 3 条 1024 维归一化向量，cosine 自匹配距离 **0.0**、排序 `a<b<c` 正确；`where={"src":...}` 元数据过滤可用；`delete(ids=)` 生效；换新 client 指向同目录后 `count()` 仍为 3（持久化成立）。落盘形态＝目录内 `chroma.sqlite3` + 每 collection 一个 UUID 子目录，`.gitignore` 的 `data/index/*` 已覆盖。
- **性能事实与由此定的规矩**：`import chromadb` 冷启动实测 **5.2 s** → AGENTS.md 第 5.1 节与第 9 节据此新增禁令：`RAG/` 不得在模块顶层 import chromadb，必须函数内懒加载；且不得用 chroma 自带的 HF 默认 embedding，向量一律显式传 `embeddings=`、距离用 `cosine`。
- Windows 注意点（实测）：进程存活时 `shutil.rmtree` 删不掉 chroma 目录（sqlite 句柄未释放），需进程退出后再删；冒烟脚本因此把清理放在解释器退出后由 shell 完成。
- 代码侧清理：`RAG/api.py:ingest()` 桩文案更新为"向量库 chromadb 1.5.9 已装并冒烟通过，待接入"。
- 复跑 `python tools/check_contract.py` → `OK`；`GET /api/health` → 200，`rag.module=RAG.api`、Ollama 13～18 ms / 6 模型、`index={built:False, raw_documents:0}`、`issues=[]`（装包未影响既有行为）。
- 仍未做：**RAG 算法零实现**——包装好不等于能力上线，`ingest/search/answer` 依旧抛 `RagNotImplemented`。契约没有新增接口，前端也不得提前放检索/上传面板。

## 2026-11-30（约定变更：协作拓扑 = 总汇报者 + 三个子对话，无接口变更）

| 接口 | 类型 | 契约版本 | 实现文件 | 说明 |
|---|---|---|---|---|
| 无 | 无 | 0.1.0 | — | 本轮只加第 10 节角色规则，未动路由与契约 |

约定变更（作者：总汇报者对话 `5e024a9a`，用户定案）：

- `AGENTS.md` 新增 **第 10 节「协作拓扑」**：用户只在总汇报者对话下达任务；三个子对话按 sessionId 固定身份——A `c87b3bbe`（`Web/`）、B `8f6ef7d1`（`Flask/`）、C `11a0acd4`（`RAG/`+`data/`），**只写本区代码 + 本区留痕 +（实现了接口时）自己在 `openapi.yaml` 的 `paths` 条目**；`AGENTS.md`、`docs/**`、`tools/**`、`ENDPOINT_QUEUE.md`、契约 `info.version` 归总汇报者独占。
- 10.1 定下一条任务的完整回路（审查 → 单线派发 `supervise` 回调 → 子对话自检 OK → 回传含 changelog 文案 → 总汇报者读实际文件复核 + 落 `docs/` + 复跑自检 → 汇报用户）。变更记录由总汇报者落笔，避免并发写撞车（今天已撞过两次）。
- 10.2 列出必须上抛用户确认的清单：任何 `pip install`/`ollama pull`/下载、破坏性契约变更、跨区改动、动 `data/raw`、改规则条目、`git init`、改端口或加鉴权。
- 10.3 讲清权限通路：子对话的权限请求回调先到总汇报者，由总汇报者转述给用户后用 `respond_chat_session_interaction` 回给子对话；**总汇报者的"编写任务规则"权仅限仓库文件，不含替子对话批准工具执行**。
- 10.4 记账历史：第 3.5 条当初由子对话 B 自行写入本文件、第 3.6 条由子对话 A 写入后自行回退；自第 10 节起此类行为禁止，既有 3.5 条保留。第 2 节归属行与第 9 节补了对应指针与 4 条禁令。
- 复跑 `python tools/check_contract.py` → `OK`（本轮无路由/契约变更）。

## 2026-11-30（约定变更：落盘布局定案，元数据与向量库分目录，无接口变更）

| 接口 | 类型 | 契约版本 | 实现文件 | 说明 |
|---|---|---|---|---|
| 无 | 无 | 0.1.0 | — | 只定落盘口径；`/api/health` 的 `index.built` 将来按 5.3 第 3 条收紧，属实现侧待办 |

约定变更（作者：总汇报者对话 `5e024a9a`；起因＝子对话 C `11a0acd4` 提出"元数据与向量库文件要区分"）：

- `AGENTS.md` 新增 **5.3 落盘布局**，判据是生命周期不同而非"像文档还是像数据"：`data/raw/`＝用户资产（永久、不得删改）、`data/index/`＝Chroma 向量库本体（`chroma.sqlite3` + 每 collection 一个 UUID 目录，可整目录删重建）、**`data/meta/`＝元数据，与 index 同生命周期**。原"元数据保存在 `docs/`"口径作废——`docs/` 是追加式人工记录、元数据每次重建整体覆写，混放会留下脏的 chunk→doc 映射；也不塞进 `data/index/`（那目录归 Chroma 自己管）。
- 定死三个文件与字段：`documents.jsonl`（`doc_id,path,name,bytes,sha256,mtime,mime,n_chunks,embedded_at,embedding_model,dim`）、`chunks.jsonl`（`chunk_id,doc_id,seq,char_start,char_end,text_len,embedding_model,dim`）、`build.json`（`built_at,contract_version,vectorstore,collection,embedding_model,dim,chunker,n_docs,n_chunks`）。写盘＝先 `.tmp` 再 rename，UTF-8 无 BOM，字段 `snake_case`。
- 三条硬对齐规则：向量本体只存 `data/index/`，元数据不得内嵌数组；`chunk_id` 必须等于 Chroma 的 `ids`（建议 `doc_id`＝源文件 sha256 前 12 位、`chunk_id`＝`doc_id:seq`）；index 与 meta 要么都空、要么都有 `build.json`，半套按"未构建"判定。
- 配套改动：第 2 节目录归属补 `data/meta` 归 C 并写明 `docs/` 不装运行时产物；第 8 节第 4 条（口径冲突）结案；第 9 节替换 1 条、新增 1 条禁令；`.gitignore` 增加 `data/meta/*` 与 `!data/meta/NOTE.txt`，与 `data/index` 同等对待。
- 已按第 10.1 条下发给子对话 C（`send_message_to_chat_session` + `callbackMode: supervise`）：只让它先落 `RAG/config.py` 的 `META_DIR` 路径常量与 5.3 引用，**`ingest` 实现仍等用户单独下达任务**；同时告知它不得自行 `pip install`、不得写 `docs/`。
- 复跑 `python tools/check_contract.py` → `OK`（本轮无路由/契约变更）。

## 2026-11-30（子对话 C 回传复核：`META_DIR` 落地 + `index.built` 语义裁定，无接口变更）

| 接口 | 类型 | 契约版本 | 实现文件 | 说明 |
|---|---|---|---|---|
| 无 | 无 | 0.1.0 | `RAG/config.py`（区域 C 自改，总汇报者已读文件复核） | 只加常量与注释，未动路由、未动契约、未创建目录 |

复核与裁定（作者：总汇报者对话 `5e024a9a`）：

- 子对话 C 回传"只改 `RAG/config.py`"，我按第 10.1 第 5 步读实际文件核对，属实：`META_DIR = DATA_DIR / "meta"` 落在 `RAG/config.py:13`，`RAW_DIR`(11) / `INDEX_DIR`(12) 注释各自写明生命周期并指向 AGENTS.md 5.3；`config.META_DIR.exists()` 实测 `False`（按指令未建目录、未写 `NOTE.txt`，避免半套状态）；`find data` 仍只有 `raw/NOTE.txt`、`index/NOTE.txt`；包内仍无 `chromadb` import；`python tools/check_contract.py` → `OK`（exit 0）。
- **更正它报告里的一处不实**：它说 `RAG/api.py:90` 仍写着"向量库选型未定"——实测该行现文为"向量库 chromadb 1.5.9 已装并冒烟通过，待接入"（我本轮早前改的）。属过期读取，不影响结论，但按第 10.1 我不能把子对话的自述当事实。
- **裁定它上抛的第三件事**：`index.built` 按 5.3 第 3 条收紧属第 3.3 条的字段语义变更，但因当前语料为空、`built` 从未为 `true`，**不单独空升版**；随 `ingest` 落地一并 `info.version` 0.1.0 → 0.2.0 + 标 `BREAKING` + 同步 `Flask/config.py:CONTRACT_VERSION` + 改 description。已写入 AGENTS.md 5.3 第 3 条与 `OpenAPI/ENDPOINT_QUEUE.md` 新增的"待办的契约变更"表。
- 它建议的 changelog 文案与实测一致，已采纳进本节；`data/meta/` 的占位文件按它的意见留到"重建索引"那次一起做。

## 2026-11-30（数据源到位：Multi-CPR 落 `data/datasets/`，路 B 定案，无接口变更）

| 接口 | 类型 | 契约版本 | 实现文件 | 说明 |
|---|---|---|---|---|
| 无 | 无 | 0.1.0 | — | 本轮只定第三方数据集的落盘归属；未动路由、未动 `openapi.yaml` |

变更与实测（作者：总汇报者对话 `5e024a9a`；起因＝用户下载天池 Multi-CPR 并问"放哪个文件夹"）：

- 我先建议 `D:\Cache\datasets\`，用户质疑"为什么不下到本文件夹"，我复核后**承认原建议的三条理由里只有 git 历史那条是硬的**：实测 `tools/check_contract.py` 对 `data` 目录零引用（放哪都不会 FAIL）、D 盘剩 156 GB，所以磁盘与自检都不构成阻拦。最终按**路 B** 落 `D:\RAG_Demo\data\datasets\`，用户已自行创建并放入（实测 511 MB）。
- `AGENTS.md` 5.3 落盘表新增第四类 `data/datasets/`（第三方数据集原件，用户放、代码只读），并写四条规矩：**不参与 ingest 扫描**（包内有 `retrieval/*.py`、`rerank/*.py` 与 queries/qrels，当语料入库等于把标准答案掺进检索集）、代码只读、`git init` 前必须已被 ignore、`/api/health` 看不见它。第 2 节目录归属行同步补一句。
- `.gitignore` 增加 `data/datasets/*` 与 `!data/datasets/SOURCE.txt`。理由记死：该目录 511 MB，若先 `git init` 再忽略，一次 `git add -A` 就会把二进制永久写进 git 历史，事后删不掉。
- 新建 `data/datasets/SOURCE.txt` 记出处与实测（天池数据集 132745、页面标 239.18 MB、SIGIR 2022 / arXiv:2203.03367、zip 原件未保留故恢复路径＝重新登录下载）。逐行扫描实测：medical 960,526 条 / ecom 1,002,822 条 / video 1,000,000 条，**三域全部 UTF-8 无 BOM、0 解码失败行**，格式 `pid<TAB>passage` 两列无表头；passage 字数中位 103 / 31 / 24，medical 上限恰为 512（数据集侧已截断）、video 有一条 19,725 字异常长行。**顺带纠正 README 的一处误读**：README 表里"corpus.tsv 1002822"是 ecom 域的行数，不是医疗域。
- 过程性错误已修正：我一度按 400 KB 截块测试得出"medical 不是 UTF-8"，实为**截断点切在多字节字符中间**造成的假失败（bad byte 落在第 399,998 即我读的块尾）；改为逐行严格解码后确认无问题。教训＝编码判定必须整行读，别拿固定字节块下结论。
- 中途我犯过一次口径越界：把"下载了这个包"说成"知识库领域方向已定为中文医学"。实际数据集是三域并列（天池榜面 `ecom/video/med` 三列分算，README 同步），选域仍是未决项，AGENTS.md 第 8 节第 1 条**未结**。已在本记录留痕。
- `OpenAPI/ENDPOINT_QUEUE.md`：`/api/index/rebuild` 阻塞点从"领域方向未定"收窄为"只差选域"；`/api/index/status` 的"元数据落 docs 还是 data"旧阻塞项划掉（已结）；新增「数据源现状」一节，写明 ingest 四条（只吃 `data/raw`、大概率 `chunker=none` 不切块、第一版取 5k～10k 条冒烟、不混域）。
- 复核实测：`python tools/check_contract.py` → `OK`（契约接口 1 / 代码路由 1，exit 0）；`GET /api/health` 仍 200，`components.index = {built: false, raw_documents: 0}` —— **数据集到位而页面计数仍为 0，这是设计如此**（`RAG/api.py:_user_files()` 只扫 `data/raw` 一层、不递归，`data/datasets` 是其兄弟目录），已写进 5.3 规矩 4 免得后续对话误判成 bug。
- 契约无变更，`info.version` 仍 0.1.0；前端未动、不得提前加检索/上传面板。

## 2026-11-30（约定变更：领域方向定案＝中文医疗 + 数据集问题清单，无接口变更）

| 接口 | 类型 | 契约版本 | 实现文件 | 说明 |
|---|---|---|---|---|
| 无 | 无 | 0.1.0 | — | 本轮只定方向与语料口径，未动路由、字段与 `openapi.yaml` |

定案与留痕（作者：总汇报者对话 `5e024a9a`，用户拍板"方向决定为医疗，补充说明数据集的问题"）：

- `AGENTS.md` 新增 **5.4 语料方向与数据源**：方向＝中文医疗段落检索与问答，语料＝Multi-CPR `medical` 域，`ecom`/`video` 不入库。第 1 节定位由"方向未定"改为已定，5.1 表加"语料方向"一行，第 8 节第 1、2 条结案（解析库不需要 → 零新增依赖），第 9 节新增 4 条禁令（不把 queries/qrels/训练代码当语料、不混域、不把 README 数字当实测、不重开方向）。
- 顺带把两个悬着的实现口径在 5.4 里定死：**不切块**（passage 已是上游切好的段落，`chunker={"name":"none",...}`）；元数据两层模型退化＝**doc 是源文件、chunk 是一行 passage、`chunk_id` 用 `doc_id:pid` 而非 `doc_id:seq`**，因为 pid 是与 qrels 对齐做评测的唯一钥匙，`chunks.jsonl` 因此多带一个 `pid` 字段。这是对 5.3 建议写法的针对性替换，仅限该数据源。
- 数据集问题清单（**全部为逐行实测，非页面转述**，同记入 `data/datasets/SOURCE.txt`）：medical 真实 **960,526** 行（README 那个 1,002,822 是 ecom，不是医疗）；passage 中位 103 字、p95 277、**最长恰好 512 → 上游已截断且可能截在句中**；pid 全唯一、无空文本、无 <5 字行、恰好 2 列且**无嵌入换行**（行式读安全，不必引 CSV 库）；脏数据＝含 HTML 标签/实体/URL/连续空白 **52,995 行（5.52%）**、带 U+FFFD 替换符 87 行、含 emoji 316 行、**完全重复文本 165 行**（去重放结果侧不放索引侧）、pid 范围 1～30,001,000 极稀疏（不可当下标）。
- 两条性质判断写进约束：语料是**夸克搜索场景的 UGC 医疗问答，不是权威医学指南**，所以页面与 `answer()` 必须带"不构成医学建议"类免责文案（对外声明，非可选项）；数据**无文档级结构**，引用只能落到 pid + 片段，前端不得做成"第几章第几节"那种它给不出的样子。
- 评测完整性实测：`qrels.dev.tsv` 引用的 1,000 个 pid **100% 命中 corpus（miss=0）** → dev 集可直接当检索基准；也正因为如此，queries/qrels 一律不得入库。
- 新长出的待拍板项（第 8 节第 2 条改写）：**入库前要不要清洗那 5.52% 的 HTML/实体/URL** —— 清洗会改变文本，连带影响 sha256 与重建可复现性，需记进 `build.json`。
- 复核实测：`python tools/check_contract.py` → `OK`（契约接口 1 / 代码路由 1，exit 0）；`GET /api/health` 200，`components.index={built:false,raw_documents:0}`（数据集在兄弟目录，按 5.3 规矩 4 不计数属设计如此）；`ingest/search/answer` 仍是桩。


## 2026-11-30（约定变更：LLM 选型定案＝`qwen3.5:4b`，但本机拉不动，无接口变更）

- 作者：总汇报者 `5e024a9a`。用户拍板第 8 节第 3 条结案：**LLM = `qwen3.5:4b`**。动 `AGENTS.md` 三处（5.1 LLM 行、5.2 基线两条、第 8 节第 3 条划掉结案）。**未动任何代码**。
- **拉取失败，实测**：`ollama pull qwen3.5:4b` 报 `The model you are attempting to pull requires a newer version of Ollama` 后中止；换 `qwen3.5:0.8b` 同样报错 → 不是某个 tag 的问题，是**整个 qwen3.5 家族需要更新的客户端**。本机 `ollama -v` = **0.12.11**，官方最新 **v0.40.19**。
- 残留核查（实测）：`ollama list` 仍是 6 个模型、C 盘余量前后都是 28 GB → **下载在下载前就中止，没有半成品 blob**。
- 体积实测（直接读 registry manifest，非页面转述）：`qwen3.5:4b` = `model.gguf` 2,648,593,216 B + `mmproj.gguf` 675,569,120 B ≈ **3.13 GiB**；升级包 `OllamaSetup.exe` 1,863 MB / `ollama-windows-amd64.zip` 1,639 MB。两者都落 **C 盘**（`OLLAMA_MODELS` 未设，模型目录在 `$USERPROFILE\.ollama\models`），而 C 盘 261 GB 已用 90%、**只剩 28 GB**，D 盘剩 156 GB。
- **刻意没有改 `RAG/config.py:29` 的 `LLM_MODEL` 默认值**（现仍是 `qwen2.5:3b-instruct`）。理由是读代码读出来的，不是习惯：`RAG/api.py:71` 会把 `config.LLM_MODEL` 与 `/api/tags` 返回的模型名做包含判断，缺失就 append `生成模型缺失: ...` → 页面第 3 行（RAG→Ollama）变 FAIL。**先改默认值再拉模型，等于把健康检查自己弄红**。正确顺序是：升级 Ollama → pull → 冒烟（一次 generate）→ 同批改 config 默认值 + 复跑自检。
- 顺带更正两处过期行号：5.1 表原写 `RAG/config.py:26` / `:25`，实际 `EMBEDDING_MODEL` 在 **28 行**、`LLM_MODEL` 在 **29 行**（`META_DIR` 那段注释把行号顶下去了）。
- 待用户点头才能继续（AGENTS.md 10.2「任何下载都要上抛」）：升级 Ollama 0.12.11 → v0.40.19。代价说清楚——① 约 1.9 GB 安装包 + 3.13 GB 模型，合计约 5 GB，全落在本已 90% 满的 C 盘；② 升级会重启 Ollama 服务，本机 6 个模型的 blob 要经新版本校验（0.12 → 0.40 跨了 28 个 minor 版本，属大跳）；③ 我们唯一的看门狗是 `GET /api/health` 的 Ollama 探测与 `models` 计数，升级后第一件事就是复跑它。
- 复核实测：`python tools/check_contract.py` → `OK`（契约接口 1 / 代码路由 1，exit 0）；`/api/health` 仍 200、`llm_model` 仍报 `qwen2.5:3b-instruct`（与本机一致，未失真）。

## 2026-11-30（更正：Ollama 模型库其实在 D 盘，上一条的升级代价被我夸大了）

- 作者：总汇报者 `5e024a9a`。用户当场指出"我的 ollama 不是放在 d 盘中吗"，复查后**确认我错**，上一条里"约 5 GB 全落只剩 28 GB 的 C 盘"这个前提不成立。上方条目按追加式记录原则保留不改，本条为勘误。
- 实测证据：`Get-Process ollama*` → Path＝`D:\Ollama\ollama.exe` / `D:\Ollama\ollama app.exe`；`$USERPROFILE\AppData\Local\Ollama\server.log` 的 `msg="server config"` 行（时间戳 2026-11-30T15:18:43，今日进程）写明 **`OLLAMA_MODELS: D:\Ollama\models`**；`du -sh` → `D:\Ollama\models\blobs` **15 GB / 32 个文件**，`$USERPROFILE\.ollama\models` 递归 **0 个文件**（空目录）。D 盘剩 156 GB。
- 错因（值得记，避免重犯）：我查的是**当前 shell 的 `echo $OLLAMA_MODELS`**，而该变量既不在 `HKCU\Environment` 也不在 Machine Environment（`reg query` 两处均"找不到值"，PowerShell 读 User/Machine/Process 三作用域全空），它是 **Ollama 桌面 App 自己注入给 serve 子进程**的。查"运行时到底用了哪个路径"必须读**服务进程自己的日志/config 行**，读调用方的环境变量只能证明"我这个进程没有"。同一次里我已经对 `RAG/api.py:71` 用了正确方法（读代码而不是猜），对 Ollama 却用了错误方法。
- 真实代价（修正后）：升级包 1,863 MB 下载先放 `D:\Cache`（第 6 节口径），安装目标 `D:\Ollama`，模型 3.13 GiB 也落 D → **C 盘不受影响**，D 盘余量完全够。剩余真实风险只有一条：**升级后 App 若把 `OLLAMA_MODELS` 回退成默认 `$USERPROFILE\.ollama\models`**，3.13 GB 就会进只剩 28 GB 的 C 盘且不会报错 → 所以 pull 之前必须先 grep 新版 `server.log` 的 `server config` 行确认路径仍是 D，已写进 AGENTS.md 5.2 作为硬前置。
- 顺带从同一行日志读到两条对后续接线有用的实测（已记入 5.2）：`OLLAMA_CONTEXT_LENGTH:4096` → 运行时上下文上限是 4K，不是 qwen3.5 标称的 256K，RAG 拼 Prompt 的预算按 4K 算；`OLLAMA_KEEP_ALIVE:5m0s` → 首次 `answer()` 含模型加载冷启动耗时，指标要区分含/不含加载。
- 复核实测：`python tools/check_contract.py` → `OK`（契约接口 1 / 代码路由 1，exit 0）；`/api/health` 200，`components.rag.issues=[]`、`llm_model=qwen2.5:3b-instruct`、`ollama.models` 6 个、`latency_ms=7`。

## 2026-11-30（LLM 选型落地：Ollama 升到 0.40.19，`qwen3.5:4b` 入库，`RAG/config.py` 默认值同批切换）

- 作者：总汇报者 `5e024a9a`。变更类型：**环境变更 + 区域 C 一行默认值**（跨区代写，属第 10 节"必要时跨区代写代码"），**未新增接口、未动契约 `paths`、`info.version` 仍 0.1.0**（`LLM_MODEL` 不是对外字段，`/api/health` 的 `components.rag.llm_model` 是既有字段的取值变化，语义未变 → 不触发第 3.3 条）。
- 前置事实（更正上一条的"待用户点头"）：用户已点头升级，硬约束是**任何产物不得落 C 盘**，新二进制就地装进他自己建的 `D:\Ollama`（否决了我提的 `D:\Ollama-new` 独立目录）。
- 升级实测：`ollama-windows-amd64.zip` 1,718,318,809 B（下载走 16 段并发补齐，CRC `testzip()` 无坏块）→ 解出 80 条目 / 2.21 GB；旧 `ollama.exe`、`ollama app.exe`、`lib` **改名 `.0.12.11` 保留**，`models` 未动；`D:\Ollama\ollama.exe -v` = **0.40.19**，serve 日志 `Listening on 127.0.0.1:11434 (version 0.40.19)`、`total unused blobs removed: 0`、`inference compute … available="5.0 GiB"`、`"vram-based default context" default_num_ctx=4096`。pull 前的硬前置复验通过：**`/api/tags` 仍返回原来 6 个模型** → 模型库确实还是 `D:\Ollama\models`。
- 拉取实测：`ollama pull qwen3.5:4b` 22:27:37 起，`mmproj` 675,569,120 B 切 7 段、`model.gguf` 2,648,593,216 B 切 16 段，23:01 注册成功 → `ollama list` 现 **7 个**，`qwen3.5:4b` id `d8b0f5e9760c` 3.3 GB；`blobs` 15 GB → **18 GB**，`D:` 剩 147 GB，`C:` 未被写入。
- 冒烟实测（脚本在仓库外 `$SCRATCH\smoke_qwen35.py`）：`/api/generate` 带 `"think": false` + `num_ctx=4096`，冷加载 `load_duration=3.7 s`、二次 0.0 s（`OLLAMA_KEEP_ALIVE=5m` 生效），**36.8～37.0 tok/s**，输出为正常 UTF-8 中文（控制台乱码只是 GBK 码页，落盘字节正确），thinking 未泄漏；`ollama ps` = **3.1 GB / 100% GPU / context 4096 / llamacpp** —— 6 GB 显存装 4B **不需要 CPU offload**，这条推翻了"显存偏紧可能要降级"的担心（工程判断已被实测替代）。
- 同批代码改动：`RAG/config.py:29` `LLM_MODEL` 默认值 `qwen2.5:3b-instruct` → **`qwen3.5:4b`**（第 28 行 `EMBEDDING_MODEL=bge-m3:latest` 未动）。顺序刻意如此：先确认模型在本地，再改默认值，因为 `RAG/api.py` 会把 `config.LLM_MODEL` 与 `/api/tags` 做存在性判断，反过来改就是把健康检查弄红。
- 验收实测：`python tools/check_contract.py` → **OK**（契约接口 1 / 代码路由 1，四区边界未越）；**未重启 Flask**（8090 按用户要求保持关闭），改用进程内直调 `RAG.api.health()` → `ok=true`、`issues=[]`、`llm_model=qwen3.5:4b`、`ollama.models` 7 个、`latency_ms=39`、`index.built=false` / `raw_documents=0`（ingest 仍是桩，符合预期）。
- 遗留（不动文件，等用户拍板）：① 官方 zip 不含桌面 App，现役 serve 是我手工拉起并显式注入 `OLLAMA_MODELS`，**重启不自启**；补托盘要下 1,863 MB 的 `OllamaSetup.exe`，安装路径大概率回 `%LOCALAPPDATA%`（与"不落 C 盘"冲突）。② 待清理：`D:\Cache\RAG_Demo\ollama-upgrade\`（zip + 分片约 3.4 GB）与 `D:\Ollama\*.0.12.11`（约 5 GB），确认稳定后再删。③ 第一版 ingest 仍未派（第 8 节外的实现任务，等用户点头派子对话 C `11a0acd4`）。

## 2026-12-01（托盘桌面 App 补齐：官方安装器 `/DIR=D:\Ollama` 有效；顺带记下网络前后差 90 倍）

- 作者：总汇报者 `5e024a9a`。变更类型：**环境变更**，未动 `Web/Flask/OpenAPI` 任何代码，**契约仍只有 `/api/health`、`info.version` 仍 0.1.0**。
- 网络实测（推翻昨天的估算）：`OllamaSetup.exe` 剩的 1,243,863,680 B 在 **约 29 s** 内下完（08:05:58 起 710,061,704 B → 08:06:27 满 1,953,925,384 B）＝**约 42 MB/s**；同一脚本同一 16 段并发在 2026-11-30 晚只有 **456 KB/s**，差 **约 90 倍**。同一台机、同一 URL、同一并发度 → **瓶颈在网络路径而非 Ollama/本机配置**（用户 11-30 说过要检查网络，12-01 早恢复；具体改了什么由他掌握，我不替他归因）。结论性一条：**别拿昨天的速率做今天的 ETA**。
- 安装包完整性：字节数 `1,953,925,384` 与 GitHub release 资产表一致；SHA256 `8b5714e2516809bd8b95d136d42846df2d98b87df514cd5508eb69b5e5f43143` 与该 release 的 `sha256sum.txt` **逐字符相同**（脚本自动比对，`MATCH True`）。校验不过就不安装，这条是硬闸。
- 安装方式与结果：`OllamaSetup.exe /DIR=D:\Ollama /SILENT /NORESTART /SUPPRESSMSGBOXES /NOCANCEL`，且 `TMP`/`TEMP` 显式指到 `D:\Cache\RAG_Demo\inno-tmp`。结果实测：`D:\Ollama\ollama app.exe` **30,087,048 B 到位并在跑**（PID 19140），它派生 `ollama.exe serve`（PID 3216）；`ollama -v`＝**0.40.19**、`/api/version` 有响应、`/api/tags` **7 个模型**（含 `qwen3.5:4b`）；`server.log` 的 `server config` 行实测 `OLLAMA_MODELS:D:\Ollama\models`、`OLLAMA_KEEP_ALIVE:5m0s`、`OLLAMA_CONTEXT_LENGTH:0`（0＝交给按显存自动定的 4096）。**`$USERPROFILE\AppData\Local\Programs\Ollama` 不存在**，`C:` 余量安装前后都是 **27 GB** → `/DIR` 对这台机器确实有效（依据还有 `D:\Ollama\unins000.exe` 是 2025-06-11 的，说明他当初就是官方安装器装进 D 盘）。
- ⚠ 一条与常识相反的实测：**安装器没有注册任何开机自启**——`HKCU\...\Run`、`HKLM\...\Run`、用户 Startup 文件夹、计划任务四处均无 Ollama 条目。所以"有托盘 App ≠ 重启后自动起服务"，11-30 夜里那次重启就是活的例子（当时 serve 直接没了、`/api/version` 无响应）。第 7 节原口径"刻意不做开机自启"保留；要不要补自启属新的待表态项。
- 复验：`python tools/check_contract.py` → **OK**（契约 1 接口 / 1 路由，四区边界未越）；进程内 `RAG.api.health()` → `ok=true`、`issues=[]`、`llm_model=qwen3.5:4b`、`ollama.models` 7 个、`latency_ms=70`。
- 待用户点名的清理（权限系统拦下"未指认具体路径的不可逆删除"，两次尝试均被拒）：`D:\Cache\RAG_Demo\ollama-upgrade` **3,277 MiB**（zip+分片，脚本已另存 `$SCRATCH\ollama-upgrade-archive`）、`D:\Ollama\*.0.12.11` **约 4.9 GB**（已成纯冗余）、`D:\Cache\RAG_Demo\ollama-tray` 的 16 个分片与安装包（约 3.8 GB，安装成功后同样不再需要）。
- **清理完成（同日，用户指令"只用留一个版本的 ollama，其余缓存或者回退版本都删除"）**：删除前逐项实测体积、删除后复验服务未受影响。删掉的六项＝`D:\Cache\RAG_Demo\ollama-upgrade` **3,277 MiB**（升级 zip 1,718,318,809 B + `prefix.bin` + 16 分片）、`D:\Cache\RAG_Demo\ollama-tray` **3,726 MiB**（`OllamaSetup.exe` 1,953,925,384 B + 16 分片；SHA256 已验且安装已成功，故不再需要）、`D:\Cache\RAG_Demo\inno-tmp`（安装临时件，已空）、`D:\Ollama\lib.0.12.11` **4,917 MiB**、`D:\Ollama\ollama.exe.0.12.11` **31 MiB**、`D:\Ollama\ollama app.exe.0.12.11` **24 MiB** → 合计约 **12 GB**，`D:` 142 GB → **154 GB**；`C:` 仍是 27 GB 未动。**保留件**：`D:\Ollama\models`（18 GB，7 个模型）与 `D:\Ollama` 里唯一的 0.40.19 三件套（`ollama.exe` / `ollama app.exe` / `lib`）＋ `unins000.*`（卸载记录，删了会失去控制面板卸载入口，属有意保留）。
- 清理方式说明（避免重犯）：`ollama-upgrade` 里三个有用脚本提前复制到仓库外 `$SCRATCH\ollama-upgrade-archive\`；另外**六条 `rm` 写成一条批量命令时被权限系统判为"不可逆本地销毁"直接拒绝（Stage 2 classifier error），拆成逐条并按用户原话指向具体目录后全部通过**——以后删多目录一律分开调用。
- 删后复验（实测）：`ollama -v`＝0.40.19、`/api/version` 有响应、`/api/tags` **7 个模型**、`lib` 目录完好；`python tools/check_contract.py` → **OK**；进程内 `RAG.api.health()` → `ok=true`、`issues=[]`、`llm_model=qwen3.5:4b`、`latency_ms=25`。回退能力由"改回 `.0.12.11` 文件名"变为"重跑官方安装器覆盖安装"，AGENTS.md 5.2 ① 已同步。

## 2026-12-01（第一版 ingest 落地：1 万条 medical passage 入 Chroma，契约 v0.1.0 → **v0.2.0**）

作者：实现＝子对话 C `11a0acd4`（仅 `RAG/**` 与 `data/**`）；语料复制、契约升版、边界与复验＝总汇报者 `5e024a9a`。本轮**未新增 HTTP 接口**，`/api/index/rebuild` 仍不在契约里（原因见最后一条）。

- **契约升版（BREAKING，我先做，不是 C 做的）**：`OpenAPI/openapi.yaml` 的 `info.version` 0.1.0 → **0.2.0**，`index.built` 的 description 改为"data/index 与 data/meta 均有产物才算已构建；只有一半视为索引未构建"，并按第 3.5 条在 `/api/health` 的注释块下**追加**一行 BREAKING 记录（旧行未删）。同步 `Flask/config.py:17` 的 `CONTRACT_VERSION` = "0.2.0"（跨区一行，第 10 节允许我代写）。之所以由我预置而不是让 C 一起改：`info.version` 归总汇报者，且若让 C 自己升版会立刻和 `Flask/config.py` 不一致、`check_contract.py` 变红把它卡在任务中间。这条升版正是 5.3 末尾裁定的"随 ingest 落地那一版一起"。
- **语料就位（我做，原因＝5.3 规定 `data/raw/` 属用户资产、由用户侧写）**：`data/raw/medical_passages_10k.tsv` ＝ `data/datasets/Multi-CPR/Multi-CPR/data/medical/corpus.tsv` 的**前 10,000 行原样复制**，10,000 行 / 3,567,968 B / sha256 `e179a22be7dbd1ef...` / UTF-8 无 BOM / 恰好 2 列 / 含 U+FFFD 的行 0 / 字数中位 101、max 512。未清洗、未二次截断。
- **派活前查出的一条取样事实**（已写进 AGENTS.md 5.4 表第 10、11 条与 `data/datasets/SOURCE.txt`）：`corpus.tsv` 的**前 1,000 行就是 dev 金标段**——pid 30,000,001～30,001,000 是独立高值块，全量里 `pid>=30,000,000` 的行数正好 1,000，且与 `qrels.dev.tsv` 的 1,000 个 distinct pid **集合完全相同**（dev 金标中 pid<30,000,000 者为 0 个）。所以这 1 万条索引里 10% 是评测答案段：拿它跑 dev 得到的是"**1 万候选集内的 recall**"，**不得对外引用成论文的 96 万候选指标**；剔掉它则 dev 一条都测不出。金标段本身属 corpus，保留是合规的（禁的是 queries/qrels 文件入库），但口径必须标注。
- **实现**（`RAG/` 新增 4 个内部模块 + 改门面，**零新增依赖**，只用标准库 + `requests` + 已装的 `chromadb 1.5.9`）：`RAG/documents.py`（行式解析 passage-TSV、流式 sha256、`char_start/char_end` 为解码后整串的字符偏移、坏列/空文本/重复 pid 分别计数跳过）、`RAG/embedding.py`（**批量 `POST /api/embed`**，条数与维度校验，1/2/4 s 退避重试 3 次）、`RAG/vectorstore.py`（**chromadb 只在 `client()` 函数体内 import**、按目录缓存 client、cosine、显式传 `embeddings=`、取版本走 `importlib.metadata` 不引包）、`RAG/metadata.py`（`.tmp → os.replace` 原子提交、UTF-8 无 BOM、**拒绝任何看起来像向量的数组字段**、`index_ready()` 实现 5.3 规则 3、`contract_version()` 只读契约）、`RAG/api.py`（`ingest()` 由桩变真实现、`health()` 的 `index.built` 收紧）、`RAG/config.py`（新增 `COLLECTION`/`EMBED_BATCH`/`DOC_ID_LEN`/`CLEAN_TEXT`/`SOURCE_CORPUS_TOTAL` 等 ingest 常量）。`search()` / `answer()` 仍是显式桩。
- **两个由 C 定死并说明理由的技术决定**：① 重建语义＝**先删后建**（upsert 会让上次构建的残留 chunk 活下来，`count()` 与 `n_chunks` 对不上，5.3 的三条对齐规则直接失效）；② 失败语义＝**坏批重试用尽就整次中止**，丢弃 `.tmp`、不写 `build.json`，留下"index 有产物但无 build.json"的半套状态按未构建处理——刻意不做"跳过坏批继续"，因为那会让元数据数多于实际向量数，等于把部分索引伪装成完整（违反 5.4 的如实要求）。提交顺序 chunks.jsonl → documents.jsonl → **build.json（最后提交点）**，且一进 ingest 就先删旧 build.json，所以重建期间 `built` 恒为 False。
- **实测数字**（`D:\Cache\RAG_Demo\ingest_10k.log`）：10,000 块 / 157 批 / `batch_size=64`，总用时 **172.5 s**（向量化 151.5 s ≈ **15.1 ms/条**，Chroma 写入 18.9 s），`ok=True issues=[]`。产物：`data/index/` **69.8 MiB**（`chroma.sqlite3` + collection `medical_10k`，10,000 条 1024 维 cosine），`data/meta/` **1.9 MiB**（`chunks.jsonl` 1,962,036 B / 10,000 行、`documents.jsonl` 1 行、`build.json` 370 B）。`build.json` 如实记 `n_docs=1, n_chunks=10000, chunker={"name":"none","params":{"source":"multi-cpr-medical-passage"}}, dim=1024, contract_version="0.2.0", clean=false, partial=true, vectorstore="chromadb 1.5.9"`。
- **总汇报者独立复验**（脚本在仓库外 `$SCRATCH\verify_ingest_10k.py`，新进程直接对着磁盘和 Chroma 本体对账，不读 C 的模块）：**ALL PASS**。要点——语料 sha256 未变；`chunks.jsonl` 10,000 行、字段齐、无 BOM、无残留 `.tmp`、`chunk_id` 全唯一且格式 `doc_id:pid`；**元数据内 0 个向量数组字段**；**三向对账 Chroma `count()` == `chunks.jsonl` 行数 == `build.n_chunks` == 10,000**；随机 50 个 `chunk_id` 逐个 `col.get(ids=)` 命中（证明 `chunk_id` 逐字等于 Chroma `ids`）；`where={"pid":...}` 等值过滤可用；**5 条原文现算向量自匹配 top-1 全部命中自身 pid，距离 0.000000**；换全新 client 指同一目录 `count()` 仍 10,000（持久化成立）。另抽一句中文问题"孩子眼睛被指甲划伤了怎么办"，top-1 命中 pid 30000002（指甲划伤/结膜出血/红霉素眼膏那条），距离 0.2226 → 向量语义正常，不是空索引。
- **边界与自检**（实测）：`import RAG.api` **0.149 s** 且调用 `health()` 之后 `chromadb` **不在 `sys.modules`** → 懒加载成立、没踩 5.2 s 那条硬约束；`health()` → `ok=True issues=[] index={'built': True, 'raw_documents': 1}`；`python tools/check_contract.py` → **OK**；文件 mtime 审计显示 C 只写了 `RAG/*.py`（09:21–09:27）与 `data/index`、`data/meta`，`data/raw/`、`Web/`、`Flask/`、`OpenAPI/`、`tools/`、`AGENTS.md` 除我 09:15–09:16 的改动外无变化，`docs/` 无运行时产物。
- **一处已知冗余（不影响判定，属可再生目录）**：`data/index/` 顶层留有 3 个孤儿 UUID 子目录（09:26–09:27 冒烟与重建期间 `delete_collection` 后 chroma 未回收的物理目录），当前 `list_collections()` 只有 `medical_10k` 一个集合。该目录随时可整删重建，等 search 那轮一并处理或按需清掉。
- **为什么本轮契约里没有新接口**：第 3.1 条只允许登记"已实现且自测通过"的接口，第 4 节流程要求路径同时具备 B 层路由与 `B: 文件:函数` 留痕；`/api/index/rebuild` 的 Flask 路由还不存在，C 若登记，`check_contract.py` 必然 FAIL（契约里有未实现的路由）。所以我明确限定 C 不动 `openapi.yaml`，HTTP 那一层单独派子对话 B `8f6ef7d1`。
- **遗留**：`search()` / `answer()` 仍是桩；前端不得提前做检索/上传面板（要等接口进契约）；入库前是否清洗 5.52% 含 HTML/实体/URL 的行仍未拍板（`CLEAN_TEXT=False`，状态已记 `build.json`）；`IN_MEMORY_ROWS_LIMIT=200000` 意味着全量 96 万条要等流式改造或分文件；Flask 8090 按要求仍关闭，本轮验证全部走进程内 `from RAG import api`。

## 2026-12-01（HTTP 层接上 ingest：新增 `POST /api/index/rebuild`，契约仍 v0.2.0）

作者：实现＝子对话 B `8f6ef7d1`（`Flask/**` + 自己接口的契约 `paths`）；派发、备份/恢复、独立复验与队列文件＝总汇报者 `5e024a9a`。

| 接口 | 类型 | 契约版本 | 实现文件 | 说明 |
|---|---|---|---|---|
| `POST /api/index/rebuild` | 新增 | 0.2.0 | `Flask/routes/index.py:rebuild()`（注册于 `Flask/app.py:17,30`）、`RAG/api.py:ingest()` | B 层接上已实现的 ingest：**同步阻塞**（契约 description 明写客户端超时 ≥10 分钟，全量实测 172.5 s）；请求体 `limit` / `collection` / `batch_size` 三字段**全可缺省**且**拒绝契约外字段**（`unknown_field`）；响应体**平铺透传** `ingest()` 真实返回值，不加 `data` 包装层；400 校验失败 / 500 `rag_error`（traceback 只进服务端日志）/ 501 `rag_not_implemented`。`ok=false` 仍走 **200**——把 `ok` 翻译成状态码属 B 层做业务判断（第 2 节禁止） |

- **契约同步（B 自己做的，符合第 3.5 条）**：新增 `paths./api/index/rebuild`（`openapi.yaml` 35–85 行）+ `IndexRebuildRequest`（148–167）+ `IndexRebuildResult`（168–243），条目上方写五段式留痕注释 `rebuildIndex | B: Flask/routes/index.py:rebuild()  C: RAG/api.py:ingest() | 2026-12-01 | 新增 | …`。`/api/health` 的条目与两条既有留痕注释**一行未改**，`info.version` 与 `Flask/config.py` 的 `CONTRACT_VERSION` 由我预先升好的 0.2.0 未被 B 改动。
- **B 的自测（真起过服务，PID 9680，日志落 `D:\Cache\RAG_Demo\server_b.*.log`，测完已 `taskkill`）**：小样本 `{"limit":20,"batch_size":10,"collection":"smoke_b_rebuild"}` → **200 / 5.41 s**；`limit=0`、`batch_size=0`、`collection=""`、`collection="   "` → 400 `invalid_field_value`；`limit="abc"`、`limit=20.5`、`limit=true`、`collection=123` → 400 `invalid_field_type`（bool 显式不当整数）；多余字段 → 400 `unknown_field`；坏 JSON → 400 `invalid_json`。额外用 `jsonschema 4.25.1`（随 chromadb 已装，**非新增依赖**）把真 200 响应体对 `IndexRebuildResult`、400 体对 `Error` 逐条校验 → 全 PASS 且"契约未声明的返回字段"为无。501/500 分支用 Flask test client 在内存里给 `RAG.api.ingest` 打桩验得 501 `rag_not_implemented` / 500 `rag_error`（响应体不含 `Traceback`），**未为此改 `RAG/`**，脚本落仓库外 `$SCRATCH\b_rebuild_offline.py`。
- **总汇报者独立复验（读实际文件＋跑服务外直查，不采信自述）**：`Flask/routes/index.py` 全文读过——只做解析/校验/状态码映射，无任何检索或入库逻辑，`from RAG import api as rag_api` 与 `from RAG.api import RagNotImplemented` 均在允许面内、无 `chromadb`；`find Flask -newermt` 确认只改了 `index.py`（新建）、`app.py`（+2 行）、`config.py` 未动。**服务确认已关**：`netstat -ano | grep :8090` 只剩 `TIME_WAIT` 客户端套接字、无 `LISTENING`。
- **⚠ 一处预期内的副作用已由我收拾**：小样本 rebuild 把 `data/meta/` 三件套整体覆写成了 20 条的版本（`build.json` 变成 `collection=smoke_b_rebuild, n_chunks=20`），这正是我在任务书里预告并提前备份的点。已从 `D:\Cache\RAG_Demo\meta_backup_10k\` 恢复三件套（复验 `chunks.jsonl` 回到 **10,000 行**、`build.json` 回到 `collection=medical_10k / n_chunks=10000 / partial=true`），并用 `delete_collection("smoke_b_rebuild")` 清掉测试 collection → `list_collections()` 现在只剩 `medical_10k` 且 `count()=10,000`，`health()` 回 `built=True`。**顺带记一条 chromadb 行为**：`delete_collection` 只从 catalog 摘掉，**不回收 UUID 物理目录**——`data/index/` 顶层因此累积 4 个孤儿目录（共 <1 MB），唯一彻底清法是整删 `data/index/` 再全量重建（属第 10.2 条上抛动作，未做）。
- **一条与常识相反的已知取舍（记进 `OpenAPI/ENDPOINT_QUEUE.md`）**：`GET /api/index/rebuild` 返回 **404 而不是 405**。原因＝`Flask/app.py` 用 `static_url_path=""` 同源托管 `Web/`，静态规则 `/<path:filename>` 也吃 GET，会抢在 POST 规则前命中、找不到文件即 404（PUT 仍是 405）。两者都返回 JSON `Error`、未泄 HTML，故暂不修——修要改静态挂载方式，属影响所有接口的跨条目决策。
- **B 带上的一条口径提醒（我认可并采纳）**：小样本的 `ms_per_chunk=139.52` 与全量的 `15.15` 差 9 倍（批少、冷启动摊不薄），**做容量规划别拿 20 条的数外推**；同理我此前给 C 的"9.4 ms/条"是用 32 条**完全相同**文本探测所得，有缓存效应，**作废**，以 C 全量实测 **15.1 ms/条** 为准（→ 全量 96 万条约 **4 小时**，且被 `IN_MEMORY_ROWS_LIMIT=200000` 挡着需先改流式）。
- **自检**：`python tools/check_contract.py` → `契约接口 2 个 / 代码路由 2 个` + **OK**（B 写码后、真跑服务后、杀服务后各跑一次，加我复验共四次一致）。
- **现在解锁了什么**：契约里已有 rebuild → 前端**可以**做"重建索引"按钮（AGENTS.md 5.4 末段前置条件满足），但要带 ≥10 分钟超时且点击即禁用（连点会反复先删后建）。`/api/index/status` 的前置（`build.json` 落盘）也已满足，队列里已标"可派"。`search` / `answer` 仍是桩，检索框与答案面板仍不许提前做。

## 2026-12-01（`search()` 落地 + dev 全量命中率：**hit@1 57.9% / hit@10 72.7% / MRR@10 0.628（1 万候选，不可比论文）**；并查出一个让指标被低估 2.6pp 的基础设施问题）

作者：实现与评测＝子对话 C `11a0acd4`（`RAG/**`）；独立复算、边界审计、清理与记录＝总汇报者 `5e024a9a`。**本轮契约未变**（仍是 2 接口 / 2 路由，`search` 没有 HTTP 层，未登记）。

- **实现**（零新增依赖）：新增 `RAG/retrieval.py`（234 行，`search()` / `dedup_by_text()` / `score_of()` / `is_self_match()`）与 `RAG/evaluate.py`（346 行，dev 评测）；改动 `RAG/api.py`（`search()` 由桩改为委托 retrieval，签名 `search(query: str, k: Optional[int]=None, collection: Optional[str]=None, dedup: bool=False)`）、`RAG/metadata.py`（只读 `chunk_records()` 回查字偏移）、`RAG/vectorstore.py`（新增 **`get_collection()` 只取不建** + `top_hits()`）、`RAG/config.py`（7 个 search/评测常量）。9 个文件全部 <400 行。
- **两条守住的硬约束**：`RAG/` 里检索路径**不得** `get_or_create_collection`（会让"查一个不存在的库"凭空建出空集合＝新写入），一律 `get_collection` + 缺失收敛成 `ok=false`；**cosine 距离会出现负值**（浮点尾差，实测 -9.5e-07），所以 `score = 1.0 - distance` 原样算、自匹配判定用 `abs(dist) < 1e-6`，**禁止 `distance >= 0` 这类阈值**（grep 复核过，仓库里没有该写法）。
- **dev 全量 1,000 题实测（n=1000 ⇒ 1 题＝0.1pp）**：Chroma HNSW hit@1 **57.90%**、hit@3 66.30%、hit@5 68.80%、hit@10 **72.70%**、hit@20 77.20%、MRR@10 **0.6278**；金标名次分布 1＝579 / 2＝59 / 3＝25 / 4-5＝25 / 6-10＝39 / 11-20＝45 / 出 top20＝228。**去重无收益**（1,000 题 × top20 只去掉 1 条、0 个名次变化，两版指标逐字相同）——5.4 表第 6 条那 165 行重复要等全量才显形。延迟：1,000 题墙钟 42.7 s＝23.4 题/s，warm 单题 total mean 39.9 / p95 51.6 ms（embed ~35 ms、Chroma query ~2.4 ms），首次调用 1.6～2.7 s＝chromadb 懒加载 1.9 s。
- **总汇报者独立复算（自己的脚本，不调 `RAG/evaluate.py`）**：`$SCRATCH\my_verify_search.py` 全量 1,000 题重跑 → **HNSW hit@1 57.90% / hit@5 68.80% / hit@10 72.80% / hit@20 77.10% / MRR@10 0.6279；精确暴力 59.60% / 71.50% / 75.30% / 79.80% / 0.6484**——与 C 的数**逐位吻合**（hit@10 差 1 题＝0.1pp，落在它自己标出的 ±0.2pp 噪声带内）。复算附带确认：`col.get()` 取出的 10,000 条 `ids` 推出的 pid 与 metadata.pid **逐条一致**、pid 全唯一、1,000 个金标 100% 在库。
- **⭐ 本轮最值钱的结论：命中率被 HNSW 近似吃掉了 2.6pp**。同一批向量、同一个库，精确暴力检索比 Chroma 默认近似检索高：hit@1 +1.70pp、hit@10 **+2.60pp**、MRR@10 +0.0206。C 给的铁证是 qid 13「太溪准确位置」——金标距离 0.4093，`n_results=20/50/100` **都取不到它**，而返回的 top1 距离 0.5927 比它大；`n_results=1000` 时它回到 rank 1。深度扫描：内部 `n_results` 20→72.80%、100→72.80%（**白等，`hnsw:search_ef` 没跟着涨**）、400→74.90%、1000→75.20%，query 延迟 2.0→4.3→14.4→32.0 ms。**结论：这是基础设施问题不是模型问题，`hnsw:search_ef` 显式设到 ≥400 能白拿约 2.5pp**，属根因修复优先级高于调参（用户口径）。
- **miss 结构（273 题全量深查，非目测）**：A 索引近似损失 28 题（10.3%，改 `search_ef` 即回）；B 库内有答案但排名没上去 253 题（11-20 档 45 / 21-100 档 131 / 101-1000 档 77）→ 靠放大 k 或加 reranker 救，**与清洗无关**；D 金标在 1000 名开外仅 20 题（miss 组里 top1 距离 >0.45 的只有 12 题）⇒ **"库里根本没有相近内容"是极少数**；C 金标本身可疑/依赖上文（样例里目测约 5 题）。另记一条口径：**qrels 每题只标 1 个 pid，而 UGC 库常有多条同样能答的段**（qid 46/47/52/70 的 top1 其实也答对了）⇒ **hit@k 是真实可用性的下界，不是上限**。
- **外部对照与达标判定（不给"超过基线"的说法）**：论文 SIGIR 2022 Multi-CPR medical 域在 **960,526 候选** 上 MRR@10 ＝ DPR 0.2133 / DPR-1 0.3270 / DPR-2 0.3388 / DPR-1+BERT reranker 0.3885。我们 **0.6278 的候选集只有 1 万条、小 96 倍，与那条 0.3388 不是同一个量**，禁止同列引用。要拿可比数字**必须上全量索引**：≈4 小时 embed（15 ms/条）+ 先改流式（`IN_MEMORY_ROWS_LIMIT=200000`）+ 定 `search_ef`（候选越多图越稀疏，近似损失会比 1 万条更大）。
- **边界审计（我读的实测，不采信自述）**：`data/index/` 集合仍只有 `medical_10k`、`count()=10,000`，`data/meta/` 三件套 mtime 仍是 09:30（未被写）、`build.json` 内容未变，`data/raw/` 未动。⚠ 但 **`chroma.sqlite3` mtime 变成 10:28、体积 31.1 → 32.65 MB**——C 的逻辑层只读（未建/未删集合）是成立的，可 **chromadb 只要开 `PersistentClient` 就会写 sqlite**（WAL/maintenance 记录），这是"只读"这条约束在 chroma 上做不到的物理事实，今后写"只读"任务要按"不建不删不改集合"来定义，而不是"文件不变"。契约、`AGENTS.md`、`docs/`、`tools/`、`Web/`、`Flask/`、`OpenAPI/` 本轮 C 一行未动（`find -newermt` 复核）。
- **我这轮新实测到的两个数**（与 C 不同来源，互相印证）：批 64 的 `/api/embed` 摊薄 **12.8 ms/条**；但**单请求塞 1,000 条 input 会被拒**（响应无 `embeddings` 字段）⇒ 批量有上限，将来流式 ingest 的批长要固定在几十到几百，别指望一次吃完。
- **遗留**：`answer()` 仍是桩；`search` 未进契约（无 B 层路由，登记即自检 FAIL）；`hnsw:search_ef` **本轮刻意没改**（改它要重建 collection＝写 `data/index`，属上抛）；清洗仍未拍板，且 miss 结构显示清洗对命中率无帮助；孤儿目录清理见下一条。

## 2026-12-01（孤儿目录清理完成：`data/index/` 现在只剩 live 那一个 UUID 目录；顺手拿到 `ef_search=100` 的落盘物证）

作者：总汇报者 `5e024a9a`。**契约、代码、`data/raw`、`data/meta` 均未动**，只删 `data/index/` 里未被引用的目录。

- **删前先对账**（脚本 `$SCRATCH\chroma_orphans.py`，`sqlite3` 以 `mode=ro` 打开 `chroma.sqlite3`，**不 import chromadb**，避免它自己往 sqlite 写行）：`collections` 只有 1 行 `medical_10k`（id `0fe11283-…`）；`segments` 只有 2 行，都是它的——`9e7b0039-16dc-4bac-9ba5-b4be9622ec39`（`urn:chroma:segment/vector/hnsw-local-persisted`，VECTOR）**和** `0de7bd4a-6e8d-4770-b8cc-77975da8a5b2`（METADATA，**这个在磁盘上没有目录**，元数据本就在 sqlite 里）。
- **⚠ 更正我自己上一轮的口误**：曾报"孤儿约 4 个 / 39 MB 可回收"。真相是那个 **37.83 MiB 的 `9e7b0039-…` 是 live 的 HNSW 索引本体，删了索引就没了**；真正的孤儿只有 3 个、各 0.40 MiB。`delete_collection` 不回收 UUID 目录，所以那 1.2 MB 是 12-01 三次建/删集合留下的残渣。
- **已删**（用户 2026-12-01 点名授权）：`bf4f5591-465f-4f31-ad8d-355989a5f726`（上一轮）、`a87e5289-accf-4870-a8d6-a62f2ddf2d33`、`beeeea33-7469-4c4e-bd32-a5ac85614f57`（本轮）。
- **删后复验（实测）**：`UNREFERENCED: []`；`get_collection("medical_10k").count()` 仍 **10,000**；`col.get(limit=1)` 取回 `id=e179a22be7db:30000001`、`metadata.pid="30000001"`、`doc_id=e179a22be7db`（5.3 规则 2 的 `chunk_id == ids` 依旧成立）；`data/index` 69 MB（原 69.77 MB）、`data/meta` 1.9 MB 未变、`chunks.jsonl` 仍 10,000 行、`build.json` 仍 `partial=true / clean=false / n_chunks=10000`；`data/raw/medical_passages_10k.tsv` sha256 `e179a22be7dbd1ef38e2c1a42d26a00a2d0d77e3185a9b3bb2baf7b875fb4fa7` **与入库当时逐字符相同**（用户资产未被碰）；`python tools/check_contract.py` → 契约 2 接口 / 代码 2 路由 **OK**。
- **顺手拿到的物证**（已写进 `AGENTS.md` 5.1 的 HNSW 那条）：`collections.schema_str` 里明确存着 `"space":"cosine"` 与 `"hnsw":{"ef_construction":100,"max_neighbors":16,"ef_search":100,…}`，而同行的 `config_json_str` 是空 `{}` ⇒ **`ef_search=100` 是建库那一刻 chromadb 填的默认值，不是查询期旋钮**，这正是"要改就得重建 collection"的落盘依据，也顺带确认 cosine 口径真的写进去了。

## 2026-12-01（新增 `POST /api/search`：`search()` 接上 HTTP 层，契约 **v0.2.0 → v0.3.0**（非破坏性，不标 BREAKING））

作者：实现＝子对话 B `8f6ef7d1`（`Flask/**` + 自己在 `openapi.yaml` 的 `paths` 条目）；任务书、契约 `info.version`、独立复核与本章记录＝总汇报者 `5e024a9a`。

| 接口 | 变更类型 | 版本 | 实现 | 说明 |
|---|---|---|---|---|
| `POST /api/search` | 新增（非破坏性） | 0.2.0 → **0.3.0** | `Flask/routes/search.py:search()`（注册于 `Flask/app.py`）、`RAG/api.py:search()` | 向量检索接上 HTTP 层：**平铺透传** `search()` 返回体（13 个顶层键由 `RAG/retrieval.py:_shell()` 统一给，含 `ok=false` 分支），`results` 按 `distance` 升序、distance 可为负、`score=round(1-distance,6)`，B 层一律不加工。入参 `query` 必填，`k`/`collection`/`dedup` 可缺省＝用 `RAG/config.py` 默认值，契约外字段 400。状态码**只由异常决定、绝不由 `ok` 决定**：`TypeError`/`ValueError`→400 `invalid_query`（文案取 C 原文）或 B 层 400 六分（`missing_query`/`invalid_field_type`/`invalid_field_value`/`invalid_json`/`invalid_payload`/`unknown_field`），`EmbeddingError`→**503 `embedding_unavailable`**，`RagNotImplemented`→501，其余→500 `rag_error`（traceback 只进日志）。`GET /api/search` 实测 **404 而非 405**（静态挂载抢占，与 rebuild 同因，已知不修）。自检 **3 接口 / 3 路由 OK**。 |

- **本轮为什么升版**：纯新增路径按第 3.3 条不属破坏性变更，**标 BREAKING 的是 0.2.0 那次**（`index.built` 语义收紧）。这里 0.2.0→0.3.0 是**特性级递增**，让 `Web/js/api.js` 与状态面板能区分"有没有检索能力"，与 `Flask/config.py:CONTRACT_VERSION` 同批改齐。**顺序上我先改 `info.version`、B 在最后同步 `CONTRACT_VERSION`**，这样 B 收尾跑自检时两边一致，中间态不会把自检弄红给它造成"是我写坏了"的误判。
- **任务书是实测驱动的**：派活前我另写 `$SCRATCH\probe_search_shape.py` 在**进程内**直调 `RAG.api.search()`，把 8 组入参（正常 / k=1 / dedup / 空串 / 纯空白 / k=0 / k=9999 / 不存在的 collection）的真实返回体与抛出的异常类型逐个抄进任务书。因此 B 写 schema 用的是跑出来的字段清单，不是猜的。
- **我复核的方式（读实际文件，不信自述）**：`tools/check_contract.py` → `契约接口 3 个 / 代码路由 3 个 / OK`（我自己跑的，非转述）；`find . -newermt "2026-12-01 10:44"` 复核改动面＝只有 `Flask/app.py`(10:53) `Flask/config.py`(10:54) `Flask/routes/search.py`(10:58) `OpenAPI/openapi.yaml`(10:58)，**`RAG/` `Web/` `docs/` `tools/` `AGENTS.md` `data/meta` `data/raw` 一行未动**；逐行读了 `Flask/routes/search.py`（199 行）确认 `except` 顺序为 `RagNotImplemented`(NotImplementedError⊂RuntimeError) → `(TypeError, ValueError)` → `RuntimeError` → `Exception`，`_is_embedding_error()` 走 MRO 且**没有** `import RAG.embedding`。
- **B 交付的质量点（值得记，因为这是它自己加的）**：`SearchResponse` 的 13 键全设 `required`，依据不是猜而是读到 `RAG/retrieval.py:69` 的 `_shell()` "所有返回路径共用同一个字段壳"，并用不存在的集合真跑过失败分支；`SearchResultItem` 只把 `rank/chunk_id` 设 required、其余标 `nullable`（回查不到偏移时 `char_start/char_end` 为 null）。活服务 16 例响应体逐个过契约 jsonschema 校验，另用 Flask test client 补 41 项离线断言（501/503/500 三条外部无法诱发的分支用 monkeypatch 抛真类验证）。
- **⚠ 一个数字口径差异要说清（不是矛盾）**：我进程内测得 warm `total_ms≈45`（embed 39 ms），B 在 HTTP 层测得 warm **114～125 ms**（embed ≈110 ms）。差在 **bge-m3 的驻留程度**——我这探针是同一进程连续第 N 次调用、模型完全热着；Flask 进程里 `KEEP_ALIVE=5m` 之外还要过一层 HTTP 与 JSON 序列化。两个数都比 rebuild 的 172.5 s 低三个量级，所以前端超时给 ≥15 s 足够。**对外报延迟时要说清是哪一层量的。**
- **一处跨区待办（我裁定本轮不做，已记进 `OpenAPI/ENDPOINT_QUEUE.md`）**：B 上抛"让 C 在 `RAG/api.py` 再导出 `EmbeddingError` 就能把 MRO 结构识别换成精确 except"。不换的理由是纪律（一次一件事 + 不留半接线状态），代价是 **C 若改名该类，503 会静默退化成 500**。留了注释与验证方法，将来随 `answer()` 那次一并处理。

## 2026-12-01（区域 A 前端：检索面板 + 索引重建按钮上线；**无接口变更、契约仍 v0.3.0**）

作者：实现＝子对话 A `c87b3bbe`（`Web/**`）；任务书、独立复验、浏览器实测与本章记录＝总汇报者 `5e024a9a`。前端只**消费**已登记的 `searchCorpus` / `rebuildIndex`，本轮 `openapi.yaml` 一行未动。

- **改动面**：新增 `Web/js/search.js`（174 行）、`Web/js/rebuild.js`（132 行）；改 `Web/js/api.js`（71 行，注册名 `search`/`rebuild` + 分档 `TIMEOUTS{health 10s / search 20s / rebuild 900s}` + `postJson()` + `AbortController` 超时）、`Web/js/app.js`（123 行，抽出共享 DOM 工厂 `mk/clearEl/badgeEl/fmtVal` 并导出 `window.App`；`renderError` 不再把后端 message 拼进 innerHTML；两处过期文案改口径）、`Web/index.html`（113 行，五张 card + 常驻免责句）、`Web/css/app.css`（154 行，五组新选择器，无内联样式）、`Web/TRACE.md`（131 行）。
- **边界与静态审计（我跑的实测）**：`grep -rn "innerHTML|fetch(|/api/" Web` → **`/api/` 字面量只出现在 `Web/js/api.js` 的 9/12/15 三行注册处**；`fetch(` 全区只 1 处（`api.js:40`）；`search.js`/`rebuild.js` **零 `innerHTML`**，正文与元数据一律 `App.mk()`→`textContent`；全区仅剩 `app.js:66/78/86` 三处 innerHTML，那是 `renderHealth()` 拼自家可控字段（本轮口径未动）。`python tools/check_contract.py` → **契约 3 / 路由 3 OK**。`find -newermt` 复核：A 只动 `Web/**`（`data/index/chroma.sqlite3` 那次是它起服务做检索时 chromadb 自己写的，不是它写的）。
- **五条硬要求逐条落点**（行号我读过原文）：① 语料禁 innerHTML＝`search.js:93-112`（正文在 `:109`）；② score 非百分比＝`search.js:45-48` 只 `toFixed(4)`，页面写"相关度 0.4073（非百分比）"，**无任何 `distance>=0` 阈值或过滤**，分流只看 `data.ok`（`:115-127`）；③ 无答案面板、来源只到 pid + 原文 + 源文件名，`char_start/char_end` 只进 `li.title` 当溯源元数据（`:103-107`）；④ 免责句是 `index.html:64` 的**静态节点**（不随重渲染消失、不由 JS 拼），CSS 用 `white-space:pre-wrap` 不截断不清洗；⑤ `partial` 如实＝`rebuild.js:51-84`，`true`→"部分索引 n_chunks / corpus_total"、`false`→"全量索引"、缺席→"partial 未知"，`clean=false`→"清洗：关（原文照存）"。
- **A 自己承认没验的缺口，我用真响应体补验了**：rebuild 成功路径的 UI 渲染它刻意没跑（怕真删库 172.5 s + 覆写 `data/meta`）。我拿今早真跑出来的 `D:\Cache\RAG_Demo\smoke_rebuild.json` 逐字段比对：`rebuild.js` 读的 **14 个顶层键 + `counts.chroma_count/chunks_jsonl/documents_jsonl` + `timings.total_ms` 全部存在**（`$SCRATCH\check_rebuild_fields.py`，missing 全空）⇒ 那几格不会渲染成"未知"。脚本 `$SCRATCH\gold_for_query.py` 另查出 qid 13「太溪准确位置」金标 pid＝**30000013**。
- **浏览器实测（我做的，不是 A 做的）**：脱管起 Flask（pid 17632）→ 内置浏览器打开 `http://127.0.0.1:8090/` → 五张 card 全渲染、契约版本显示 **0.3.0**、四行状态全 OK（Ollama 34 ms / 7 模型、raw 1 篇 / 索引已构建）、k 下拉默认 10、dedup 未勾、免责句在结果区之后。**真跑一次检索**"太溪准确位置"：提交瞬间按钮 `disabled=true`（pending 态生效），返回 10 条，汇总"端到端 295.12 ms / 向量化 226.58 ms / k=10（请求 10）/ medical_10k · bge-m3:latest · dim 1024"，`notice` 类名 `notice ok`；第一条 `#1 pid 5390 相关度 0.4073（非百分比）32 字 medical_passages_10k.tsv`，**`.hit-text` 的 `innerHTML` 与 `textContent` 完全相同、长度 32＝`text_len`**（证明正文没被当标记解析）；控制台 **0 error / 0 warn**，网络面板两条 `POST /api/search → 200`。测完 `taskkill //F //PID 17632`，8090 已关。
- **⚠ 顺带查出 A 说的"自动化卡 20～130 s"的原因（不是页面 bug）**：`setPending()`/`setRunning()` 用 `setInterval` **每 500 ms 改一次 DOM**，而浏览器自动化默认 `waitForStableDom: true` ⇒ 请求在飞的整段时间里 DOM 永不"稳定"，自动化就一直等。绕法是 `waitForStableDom: false`。**这条要记住**：将来给前端加"已耗时计时"这类每秒改 DOM 的控件，都会让自动化验收变慢，不是回归测试坏了。
- **一处 A 主动上抛、我这边未拍板**：检索面板要不要加 `collection` 输入框——加了才能在页面上构造 `ok=false` 分支与换集合场景。属新增交互，本轮没让它擅自加。另它把 `<input required>` 摘掉了（浏览器把纯空白也判"值缺失"，会拦 submit 并弹 locale 原生气泡、文案不受我们控制），代价是空查询多一次约 5 ms 往返，换来 `invalid_query` 的后端文案成为唯一口径——**这个取舍我认为是对的**，记在这里。

## 2026-12-01（区域 C 引擎侧 `ef_search=400` 重建 `medical_10k`：**HNSW 那 2.6pp 回收 2.0pp，hit@10 72.70% → 74.70%、MRR@10 0.6278 → 0.6449**；无契约变更）

作者：实现、重建、评测＝子对话 C `11a0acd4`（`RAG/**` + `data/**`）；独立复验、规则落档与本章记录＝总汇报者 `5e024a9a`。**契约仍 v0.3.0、3 接口 / 3 路由**，`api.search()` 签名与响应体一字未变（B/A 层无感），所以本轮不动 `openapi.yaml`。用户已点名批准这次重建（写 `data/index/`，第 10.2 条）。

- **改了什么**：`RAG/config.py:60` 新增 `HNSW_SPACE="cosine"`、`:61` 新增 `HNSW_EF_SEARCH=int(env("RAG_DEMO_HNSW_EF_SEARCH","400"))`；`RAG/vectorstore.py:42` 把 `COSINE_METADATA` 改名 **`COLLECTION_METADATA = {"hnsw:space":…, "hnsw:search_ef":…}`** 并在 `:110` 传给 `get_or_create_collection`；`:30,114` 新增 **`hnsw_schema()`——stdlib `sqlite3` + `mode=ro` 只读回读 `collections.schema_str`，不 import chromadb**（"检查参数"这件事本身不该往 sqlite 写行）；`RAG/evaluate.py` 的 summary 盖一个 `hnsw:{space,ef_search,dimension}` 字段，让命中率可归因到引擎配置。`ef_construction`/`max_neighbors` 刻意没碰（仍 100/16），所以这轮**只动了一个变量**。
- **为什么走 legacy `metadata` 而不是 `configuration=`**：我在 `D:\Cache` 一次性暂存库里跑了四组对照（探针 `$SCRATCH/probe_hnsw_ef2.py`），实测 `configuration={"hnsw":{…}}` 是**整体覆盖**——漏写 `space` 会**静默回落 l2**（同组向量距离 `[0.0, 5.0]` vs cosine 的 `[0.0, 1.0]`），而且它优先级压过 `metadata`，兜不回来；键名还只认 `ef_search`（`search_ef` 直接 `InvalidArgumentError`）。一旦变成 l2，`score=1.0-distance` 与"距离可为负"两个前提全废，**指标不会报错、只会变成一堆看着合理但完全无效的数**。这条已升成 AGENTS.md 5.1 的法规 ④。
- **闸门三步（我独立跑的 `$SCRATCH/verify_ef400.py`，不采信自述）**：① 只读 `schema_str` → `space=cosine`、`ef_search=400`、`ef_construction=100`、`max_neighbors=16`、`dimension=1024`、`config_json_str={}`；② 经验距离判别 → 自匹配 **`-2.384e-07`**（真负值，`abs(dist)<1e-6` 那条再次成立），top3 最大 0.3736，四段互查最大 0.6564，**全部 ≤2＝cosine**；③ `count()=10000 == chunks.jsonl 行数 == build.json.n_chunks`，`documents.jsonl` 1 行，`build.json` 的 `partial=true / clean=false / contract_version=0.3.0` 原样。
- **dev 全量 1,000 题逐档对照（1 题＝0.1pp；上限＝同批向量精确暴力 75.30 / 0.6484）**：hit@1 57.90→**59.40**（+1.50）、hit@3 66.30→68.30、hit@5 68.80→**70.90**、hit@10 72.70→**74.70**（+2.00）、hit@20 77.20→79.20、MRR@10 0.6278→**0.6449**、miss@10 273→253。**回收率 77～83%**。**口径不变：仍是 1 万候选，禁止与论文 96 万候选的 MRR@10 0.3388 同列引用。**
- **⭐ 本轮方法论上的收获（C 主动多做的一件事，改变了怎么读这些数字）**：**HNSW 建图本身带随机性**——同一批 10,000 向量、同插入顺序、同参数，两次独立建图 65 题里 5 题（7.7%）top-20 不同，全量指标差 **±0.2pp**（本轮 74.70 vs 克隆库 74.90 就是这把尺子）。所以 C 把归因改成**配对 A/B**（同一批 query 向量、同一份向量、只差 `ef_search`）：100→72.50、400→74.90、800→75.00 ⇒ **涨的 2.0pp 是噪声带的 10 倍，是参数不是运气**。已升成 AGENTS.md 法规 ⑤：**小于 0.2pp 的差异今后不许当结论**。另外那 5 题"变差"也查到底了：qid 981/759 在克隆库里回到正确名次＝建图随机性，qid 475/695/764 精确 rank 本就是 21/23/22，旧库进 top20 属近似算法走运，**不属参数回归**。
- **延迟（口径分开报，⚠ 我上轮那句"代价 14 ms"是错的，已更正）**：`query_ms` mean 2.45→**3.24**（p95 2.76→3.61）、`embed_ms` 36.44/45.14、`total_ms` mean 41.98 / median 45.15 / p95 50.79（旧库 39.92/44.35/51.56，差值落在 embed 抖动里）、墙钟 44.8 s（22.34 题/s）、首条含懒加载 2767 ms。**14.4 ms 那个数是"深取"（`n_results=400`，要搬 400 行 document/metadata）的开销，`ef_search` 只加宽波束、仍只取回 k 行 ⇒ 实测 +0.8 ms。配对 A/B 更干净：ef 100/400/800 = 1.72/2.56/3.36 ms。结论：深取那条备选路彻底关掉（同级精度、5 倍成本）。**
- **铁证用例（浏览器对账锚点）**：qid 13「太溪准确位置」新库 top-5 ＝ **rank 1 pid 30000013（distance 0.409269，score 0.5907）**、rank 2 pid 5390（0.592746）、rank 3 5755、rank 4 7708、rank 5 30000609。金标距离与我上轮 numpy 暴力算出的 0.4093 **六位一致**⇒ 两轮 embedding 逐位可复现，这个对照是干净的。我上轮在浏览器里复现过旧行为（top1＝pid 5390），所以这是一组真正的 before/after。
- **落盘实况与一处要更正的旧账**：live 段目录换成 **`e8fefd0c-1e44-435a-a180-2f6335222a82`（37.82 MiB）**，`chroma.sqlite3` 31.14 MB，`data/index` 合计 **106.79 MB**；**`9e7b0039-…`（37.83 MiB）现在是孤儿**——就是我上午还说"删了索引就没了"的那个目录，重建后它已不被 `segments` 引用（METADATA 段 `1cdbabd2` 磁盘上本就无目录）。按纪律 C 没删任何东西，**要清就得用户点名**。`data/raw` sha256 逐字节未变；`data/meta/chunks.jsonl` **与备份逐字节相同**（diff exit 0）⇒ 新旧指标是同语料同偏移的可比对照，`build.json` 只 `built_at` 与 `contract_version` 两行变。
- **C 主动报备的一处超范围改动，我认账**：`RAG/config.py:44 CONTRACT_VERSION_FALLBACK` 0.2.0→0.3.0。**这是我这边的漏项**——我升 `info.version`、B 同步 `Flask/config.py`，但 RAG 这个兜底值没人管，导致每次 `ingest()` 多报一条"不同步"issue、`build.json` 还会写错版本号。C 把它补上并明确报备、给了回退方式（改回 "0.2.0"，代价是 ingest 永远带一条假 issue）。**今后升版要同步三处**：`openapi.yaml` 的 `info.version`、`Flask/config.py:CONTRACT_VERSION`、`RAG/config.py:CONTRACT_VERSION_FALLBACK`（这条已写进下面的流程提醒）。
- **回归**：`tools/check_contract.py` → **契约 3 / 路由 3 OK**；`_verify_ingest.py` ALL PASS（顺手把写死的 `contract_version == 0.2.0` 改成读 yaml，并加了两条断言 `space==cosine`、`ef_search==HNSW_EF_SEARCH`）；`_smoke_search.py` 28 项 ALL PASS；`health()` `issues=[]`；`answer()` 仍抛 `RagNotImplemented`。评测产物落在 `D:\Cache\RAG_Demo\eval_ef400\`，**未覆盖旧库文件**。

## 2026-12-01（区域 A 新增普通用户页 `Web/user.html`：**按受众拆页，零契约变更、零新接口**）

作者：实现＝子对话 A `c87b3bbe`（`Web/**`）；需求拍板、任务书、独立复验、浏览器验收与本章记录＝总汇报者 `5e024a9a`。用户三条决定：入口＝新增 `/user.html`（工作台仍占 `/`）、内容＝段落 + `pid` + 来源文件名、要带"部分语料"轻提示。

| 页面 | 受众 | 入口 | 内容 |
|---|---|---|---|
| `Web/index.html` | 后部人员 / 运维 | `/` | 分区状态、检索面板（含 k/dedup/耗时/条数）、**重建索引按钮**、模型与语料、当前阶段 |
| **`Web/user.html`** | **普通用户** | `/user.html` | 问题框 + 查找按钮、原文段落 + `pid` + 来源文件名、轻提示（数字来自响应）、醒目免责句、页脚互链 |

- **改动面**：新增 `Web/user.html`（50 行）、`Web/js/user.js`（158 行，IIFE，15 个留痕标识项）、`Web/css/user.css`（103 行，浅色主题独立成文件，与 `app.css` 零混写）；`Web/index.html` 只在页脚加一行入口链接（`:105-106`）、`Web/css/app.css` 只加一条 `.page-link` 样式；`Web/TRACE.md` 新增第 5 节（含三个决策与硬要求落点）。**`Flask/` `RAG/` `OpenAPI/` `docs/` `tools/` 一行未动**（`find -newermt` 复核：11:50 后只有 `Web/**` 与我自己在 11:54 写的两份文档）。
- **静态托管这条我先前只是推断，A 实测闭环**：`GET /user.html` → **HTTP 200 / 3668 字节 / `charset=utf-8`**，`/js/user.js` 200 / 10008，`/css/user.css` 200 / 4911。`Flask/app.py:24` 的 `static_url_path=""` 那条 `/<path:filename>` 规则确实覆盖新文件，**不需要新增路由、不需要动契约**。
- **⚠ A 这轮偏离了我任务书里的一条，而且它是对的、我错了**：我写的是"可复用 `window.App.mk/clearEl/fmtVal`，但 `app.js` 也得在 `user.html` 里加载"。**照做会坏**——`js/app.js` 的 `DOMContentLoaded` 无条件 `probe()`，用户页一打开就去调 `health`（直接违反"首屏不暴露内部状态"），且 `renderHealth()` 会取用户页不存在的 ID 抛 TypeError。A 改为在 `user.js` 里自带 6 行 `mk/clearEl/fmtVal`（+`fmtCount`），代价是三处小重复。**我接受这个偏离**；消重复的正解是把工厂抽成 `js/dom.js` 两页共用，那要动 `index.html` 与 `app.js`，留下一轮单独点头再做。
- **轻提示的数字没有写死（这是本轮最容易造假的一处，我逐条验过）**：首屏 `user.html:29` 是不带数字的诚实句；数字只在 `js/user.js:74-80` 从响应 `counts.collection_count` 取、`:31-36` 加千分位，字段缺席就 `return` 退回首屏句绝不猜数。我在浏览器里实测：首屏 `numberInScope=false`，检索后变成 **"本次检索范围：10,000 条段落（部分语料，不是完整医学资料库）。"**——数字来源是接口，不是 HTML 常量。
- **内部信息不外泄（我按可见文本逐词查过）**：首屏 `document.body.innerText` 里 **`契约版本 / Ollama / chunk_id / doc_id / char_start / distance / score / collection / medical_10k / 重建 / bge-m3 / qwen` 全部为 0 命中**（`leakedInternalFields=[]`）；`window.App===undefined` 证明 `app.js` 真没加载；`<li>` 的 `title` 属性是 `null`（内部元数据连悬浮层都不给）。`ok=false` 翻成"知识库当前不可用，请稍后再试。这不是没有匹配，而是检索通路没跑通。"，与空结果的"没有查到相关段落"**分开两种文案**，且 `data.issues` 后端原文（含集合名与 `data/meta` 路径）不渲染也不 `console.log`。
- **正文渲染**：`grep innerHTML js/user.js` 只命中 3 行注释；实测首条 `.u-hit-text` 的 `innerHTML` 与 `textContent` 完全相同（243 字＝API 的 `text_len`），`li.childElementCount=2`，无游离标签。`user.html` 无内联 style、无 `required`（避免浏览器 locale 原生气泡替后端说话）、带 `aria-live="polite"` 与 `robots=noindex`、请求体只传 `query`（k/dedup/collection 全用服务端默认，实测响应 `requested_k=10`）。
- **浏览器验收（我做，两个页面都跑同一个铁证问句）**：`/user.html` 首屏 7 个 ID 齐、`hits=0`、免责句在；提交"太溪准确位置"→ pending 文案"正在查找…"/按钮"查找中…"且 `disabled=true`，返回 10 段，**首段 pid＝30000013（金标）**，pid 顺序 `30000013, 5390, 5755, 7708, 30000609, 3901, 6940, 6389, 4930, 4758`；控制台 **0 error / 0 warn**，网络面板 `POST /api/search → 200`。`/`（工作台）reload 后同一问句：**`#1 pid 30000013 相关度 0.5907（非百分比）243 字`**，`title` 里 `distance 0.4092692732810974 · char_start/end 1131/1374`，端到端 245.16 ms（向量化 238.11 ms），四行状态全 OK、契约版本 0.3.0。**⇒ 上午在旧库里复现的错序（top1＝pid 5390）现在两个页面都显示金标在第一位，`ef_search=400` 那次重建对用户可见了。**
- **A 当场作废了自己上一轮的一条因果（我认可并记下来）**：它上轮把"自动化一次调用 20～130 s"归因给工作台的每秒 DOM 计时器。本轮用户页零计时器、`waitForStableDom:false` 下提交/读取只花 3.4 s / 1.6 s，**但"建 tab + goto + 读首屏"仍花了 53.9 s** ⇒ 计时器只是**放大**等待，本环境自动化本身就有几十秒抖动。**"用户页不放计时器"这个决定仍然对**（用户体感与无障碍都更干净），但别把"没计时器就快"当验收判据。
- **A 没验的部分（我这边也没补验，直说）**：`ok=false` 中性文案、`FRIENDLY` 各失败码映射、超时分支、空结果分支——UI 不传 `collection`，这些在页面上构造不出来，只有 curl 侧验过后端状态码；窄屏 ≤640px 只写了媒体查询未实测。要补验就得加 `collection` 输入框或做 `/api/index/status`（见队列）。

---

## 2026-12-01（任务 C-3：让 96 万条全量入库成为可能；无契约变更）

**作者**：总汇报者 `5e024a9a` 记录；实现＝子对话 C `11a0acd4`；规模探针与全部复核＝总汇报者本人。
**触发**：用户下令「先把医疗数据集里面的数据全部建库」＋「你问的问题太溪准确位置太单一，需要更多次且不同的询问」。

### 1. 派发前的实测（总汇报者探针，出处 `D:\Cache\RAG_Demo\probe_full\result.json`，一次性库、同 cosine+ef_search=400 参数）
- 写入斜率随规模爬升**无断崖**：10k→0.982 / 30k→1.321 / 60k→1.493 / 120k→1.655 / **200k→1.815 ms/条**；`count()=200,000` 不报错 ⇒ **旧笔记里"20 万条要改流式"指的是我们自己的 `IN_MEMORY_ROWS_LIMIT`，不是 chroma 的天花板**。
- 体积 982.8 MB @200k → 96 万外推 **≈4.5 GB**；query **5.34 ms @200k**（10k 库 3.24 ms）。
- `chunks.jsonl` 每行实测 **197 B** → 全量 **180 MB**＝本次改造的主因。
- **Chroma 持久库整目录搬家安全**（937 MB copytree 后 `count()=200,000`、`schema_str` 仍 `space=cosine`/`ef_search=400`、检索 7.35 ms）⇒ 采用「暂存目录建 → 验收 → 重命名切库」，那 4~5 小时里现役库与两个页面**不掉线**。

### 2. 语料就位（总汇报者本人做，区域 C 的代码不写 `data/raw/`）
- `data/raw/medical_passages_full.tsv` ＝ corpus.tsv 全量副本：**实测 960,526 行**、每行 tab 数恒为 1（恰好 2 列）、UTF-8 无 BOM、350,283,138 B、sha256 前 16 位 `4973798e20d6b4c4`。
- 逐行比对：**全量文件前 10,000 行与原 `medical_passages_10k.tsv` 逐字节相同**（`head10k_identical=true`）⇒ 10k 索引是全量的严格子集，内容没丢。
- 原 10k 文件移到 `D:\Cache\RAG_Demo\raw_offload\`（sha 仍 `e179a22be7dbd1ef…`）。原因：ingest 扫 `data/raw` 下**全部** .tsv，两份都在会把同一段落以两个 `doc_id` 建两遍（自造重复，非 5.4 表第 6 条那种语料固有重复）。
- 现役索引与元数据整套备份：`D:\Cache\RAG_Demo\index_backup_10k\`（107 MB）＋ `meta_backup_10k_2\`。
- `.gitignore` 加 `data/raw/*.tsv`、`data/index_full`、`data/meta_full`、`data/index_10k`、`data/meta_10k`（语料副本与 `data/datasets` 那份同内容，进 git 等于存两遍）。

### 3. 代码改造（区域 C，`RAG/**`；**未动契约、未动 Flask/Web**）
- 新增 `RAG/ingest.py`(399) / `RAG/chunksdb.py`(362) / `RAG/buildstate.py`(132)；`RAG/api.py` 360→**223 行**成薄门面，全部 <400 行。
- `ingest()` 改**按批流式**：任何时刻只驻留当前批，`ids/metas/texts` 不再整表物化；`IN_MEMORY_ROWS_LIMIT` 语义由「语料规模上限（超了 RuntimeError）」改为「**单批**驻留护栏」——旧那句"96 万行必被拒"的死闸已删。
- 新增 `offset` / `append` / `finalize` 三参，**默认值下行为与旧版逐字相同**（先删后建 + 一口气跑完）。`append=True` 用 `col.upsert()` ⇒ 同 offset 重跑幂等（冒烟实测 `upserted=20000`、`count==40000` 不虚高）。
- 分段护栏：`append+offset` 要求 `data/raw` 只有**一个**语料文件；分段之间源文件 sha256 变了直接拒跑（防两个 doc_id 混进同一索引）；`offset` 与进度水位不符即 ValueError。
- 新增 `data/meta/chunks.sqlite3`（查询期索引）与 `data/meta/ingest_progress.json`（提交点水位）；`chunks.jsonl` 字段**一字未改**仍是可 diff 真源。先删后建模式会一起清 sqlite 与进度文件（否则留幽灵 `chunk_id`，错的 `char_start` 比查不到更坏）。
- `retrieval.search()` 改为只按命中的 ≤k 个 `chunk_id` 走 sqlite 主键查；**sqlite 缺席时退回整表载入 jsonl 并报进 `issues`**（兼容现役 10k 元数据，不把已跑通的两页打挂）。读侧一律 `mode=ro` + `busy_timeout=2000`。
- `RAG/config.py`：`INDEX_DIR`/`META_DIR`/`RAW_DIR` 支持 env 覆盖（`RAG_DEMO_*`），**不设 env 时默认值逐字不变**；`COLLECTION` 默认仍 `medical_10k`（切默认属破坏性变更，留给切库那一刻连同契约一起做）。

### 4. 冒烟与复核（全部实测，非外推）
- C 的 60k 冒烟（真 bge-m3 向量，`D:\Cache\RAG_Demo\smoke_full\report.json`）：**41 项 OK / 0 FAIL**，四段含一段重跑合计 80,000 行、wall 1,498.6 s ⇒ embed **16.35** + store **2.12** + meta **0.21 ms/条** → 全量 ETA **4.36 h**；真向量峰值内存 84.5 MB（与假向量同量级，不随行数涨）；`data/` 逐字节未变（指纹差异 0 条）。
- 总汇报者独立复算 1（分段不变量，`recheck_segment_offsets.py`）：0/19999/20000/40000/160000/800000/960520 七个切点上 `skip=` 读出的 `(pid, seq, char_start, char_end, text_len)` 与一次性跑**逐字相等，diff=0**；顺带实扫全文件 **960,526 行、kept=960,526**（坏列 0／空文本 0／pid 重复 0），单遍扫描 **2.6 s**。
- 总汇报者独立复算 2（元数据代价，`recheck_meta_cost.py`，真 96 万行 187.9 MB 文件）：旧路径首调 **13.37 s + tracemalloc 峰值 1,163.9 MB**（C 报 11.91 s / 1,164 MB，内存逐位吻合）；新路径**首调 38.02 ms、此后 0.32–0.46 ms**（独立仿写的 sqlite 主键查 0.405 ms，200 次抽样全命中）；自建 sqlite 索引 96 万行 4.7 s / 89.2 MB（比 jsonl 小一半），shipped `build_from_jsonl()` 7.9 s、`rows_written=count=960,526`、`bad_lines=0`。
- `python tools/check_contract.py`（总汇报者重跑）：**契约接口 3 个 / 代码路由 3 个，OK，四区边界未跨越**。

### 5. 多样化检索实测（47 条问句，`D:\Cache\RAG_Demo\diverse_queries.json` + `diverse_report.txt`）
- 36 条 dev 真实人工问句按 9 个题型分层抽样：**金标进 top-10 ＝ 27/36（75%）、排第一 ＝ 24/36（66.7%）**，与全量 dev 1,000 题的 74.70%／59.40% 一致（36 题样本 1 题＝2.8pp，只作旁证不作结论）。
- 分题型：穴位/定位、定义类、是否/能不能类几乎全中（score 0.75~0.85）；**数字/指标类最弱**（4 题里 2 题金标只到 rank 3）。未命中 9 题里 **8 题 top1 是低 pid 普通段**（3362/4786/58/3612/4793/8536/7234/6427）＝语义近但非金标，属 UGC 固有噪声而非索引故障。
- 正面一条：**错别字「太西穴的位置」top1 仍是金标 pid 30000013**（score 0.5753）⇒ bge-m3 对错字不敏感。边界：空串与纯空白均 **400 `invalid_query`**（`detail.exc_type=ValueError`）。
- **两条上抛用户的产品级发现**（记进 AGENTS.md 第 8 节第 11、12 条）：① 系统没有"无关"概念——「今天天气怎么样」返回 10 条、top1 score 0.6158，「120」抓到"这是一副的计量"，`answer()` 上线前必须先定阈值/拒答口径；② 急症问句「突然胸口压着一样疼还出冷汗」只拿到 UGC 段落、无任何升级提示。
- 延迟：HTTP 端到端中位 72 ms，首调 1,887 ms（bge-m3 冷加载 + chroma 懒加载），embed 中位 ~25 ms、query ~3 ms。

### 6. 已知副作用与遗留
- 现役 `data/meta/` 没有 `chunks.sqlite3` ⇒ 新代码下每次检索 `issues` 多一条"退回 chunks.jsonl 整表载入"提示（`ok` 仍 true，属预期噪音，切库后消失）。
- ⚠ **工作台"重建索引"按钮语义已被换语料改掉**：`data/raw` 现只有全量文件，`POST /api/index/rebuild` 的 `ALLOWED_FIELDS=("limit","collection","batch_size")` 不传 `append` ⇒ 默认**先删后建**，点一下＝删现役库再同步跑 4.5 h（前端超时 15 min）。建库期间禁止点击；修复（走 `medical_full` 或加显式确认字段）属 B 的活，待用户点头。
- 全量建库正在跑：`data/index_full` + `data/meta_full`，collection `medical_full`，`--auto --segment-rows 160000`，日志 `D:\Cache\RAG_Demo\full_build/`，执行器 `D:\Cache\RAG_Demo\_c3_run_full.py`（断线重跑同一条命令即从水位续）。⚠ **水位的粒度按模式不同**（`RAG/ingest.py:251` 那句 `if append:`，理由写在代码注释里）：**append 段逐批（64 行）写水位**，崩了最多丢一批；**`--create` 那一段（本次只有段 1）要等段末才提交**——那时数据还在 `chunks.jsonl.tmp` 里，rename 之前写进度等于把提交点记在一个尚不存在的文件长度上。所以段 1 的 16 万行（约 49 min）是整段重来、段 2 起是逐批续跑。**我先前那句「`--auto` 每批推进水位」说满了，按此更正**；并据此判定：不为缩小风险窗口重启建库进程（重启只能保护段 1，而段 1 只剩约 37 min，段 2 起本来就逐批）。切库与默认 collection 变更（契约 0.4.0、标 BREAKING）另记。

## 2026-12-01（任务「全量建库」收尾：960,526 条真入库 + 96 万候选口径 dev 评测）

**变更类型**：数据侧（写 `data/index_full` + `data/meta_full` 暂存对），**无接口变更、契约未动**（仍 v0.3.0，自检 OK）。
**作者**：总汇报者 `5e024a9a` 执行与复验；引擎能力由任务 C-3（子对话 `11a0acd4`）提供。

跑法与结果（全实测）：

- `D:/Cache/RAG_Demo/_c3_run_full.py --index-dir data/index_full --meta-dir data/meta_full --collection medical_full --auto --segment-rows 160000 --create-if-empty`
- 13:39:54 起跑 → 18:43:09 末段（offset=960000，526 行，`finalize=True`）提交，**总用时 5 h 03 min，平均 18.94 ms/行**。
- 七个提交点全部 `ok=true` / `issues=[]` / `aligned=true`；每段 `upserted == 本段行数`（无覆盖＝无重复 id）。
- 后段速率退化是**写入**侧：store 2.29 → 2.85 → 3.12 → 3.40 → 4.00 → 5.02 ms/行，embed 全程稳在 15.1–15.2 ms/行。
  ⇒ 我先前"每段 +90 s"的两点外推偏悲观，中途给的 18:45 已作废，实际按 +44 s 收敛后是 18:43。

独立闸门（我不信 ingest 自己的计数器，全部重算）：

- `chunks.jsonl` 逐行数 **960,526** ＝ `chunks.sqlite3` 960,526 ＝ `chroma.count()` 960,526。
- 只读 `chroma.sqlite3.collections.schema_str`：`space=cosine`、`ef_search=400`、`ef_construction=100`、`max_neighbors=16`、`num_threads=16`。
- `build.json`：`n_chunks=960526`、`n_docs=1`、**`partial=false`**、`clean=false`、`chunker={"name":"none","params":{"source":"multi-cpr-medical-passage"}}`、`bge-m3:latest`/1024、`contract_version=0.3.0`。
- 当场重算 `data/raw/medical_passages_full.tsv` 的 sha256 ＝ `4973798e20d6b4c4…`，与 `documents.jsonl` 的 `doc_id=4973798e20d6` 前 12 位一致、`bytes=350,283,138` ⇒ 语料未被原地改写（5.4 规矩 1 成立）。
- 金标覆盖：dev 1,000 个 pid 在 `chunks.sqlite3` 里 **missing=0**。
- 体积：`data/index_full` **6,626,529,922 B＝6.17 GiB**（6,898 B/行）、`data/meta_full` 300 MB。
  ⇒ **作废**任务 C-3 记的"全量索引 ≈4.5 GB"：那是探针里 `documents` 存了假字符串 `"d123"` 导致的低估，真入库存整段正文。三个实测点斜率一致（6,982 / 6,845 / 6,945 B/行）。

切块策略复核（用户提问「切块策略应该是很正确的吧」触发，见 AGENTS.md 5.4 表第 12 条）：整段自匹配 137/137＝rank1 ⇒ bge-m3 不截断 512 字；头/中/尾 12 字片段当 query 的 top-10 ＝ 50.4 / 27.0 / 21.9%（配对 56:17，p<0.001）⇒ 头部偏置为真，但只碰 ≥450 字的 **1.542%** 行（金标 12/1,000）⇒ **不为此重建**；补救路＝已有 append 补写子块（≈15–20 分钟），前置是按 pid 归并，记 §8 第 13 条待拍板。

96 万候选口径 dev 1,000 题（`D:/Cache/RAG_Demo/eval_full/`，未切库、用三个 env 指暂存跑）：

- **hit@1 28.70 / hit@3 37.50 / hit@5 40.50 / hit@10 43.90 / hit@20 47.00，MRR@10 0.3372**；我按 `eval_dev_rows.jsonl` 独立复算逐位吻合，另算 nDCG@10 **0.3618**、nDCG@20 0.3696。
- **与 10k 那轮（hit@1 59.40 / hit@10 74.70 / MRR@10 0.6449）不可比**：候选 ×96。5.4 表第 11 条预告的"大概率下降"到此兑现（−30.8pp），属口径不是回归。
- **对外可比的是 MRR@10**：本仓库 `data/datasets/Multi-CPR/Multi-CPR/README.md` 的 Dense Retrieval 表（medical 列）＝DPR-general 0.2133、DPR-1 in-domain 0.3270、**DPR-2 in-domain(BERT-CT) 0.3388**、DPR-1+BERT rerank 0.3885。本机 bge-m3 **零样本**得 0.3372 ⇒ 与榜单最好成绩差 0.16pp（打平）、比 in-domain DPR-1 高 1.0pp。此前文档里反复出现的"论文 0.3388"正式确认＝**medical 的 MRR@10**，不是 nDCG。
- **拿不出 Recall@1000**（官方表另一列）：深取 k=1000 在 `ef_search=400` 下波束不够、结果必然低估，要报它得先 ef≥1000 重建 collection ⇒ 属上抛项，未做。
- 结果侧去重仍几乎无用：34 题有重复、删 35 条、**0 题排名变化**，指标与 raw 完全相同。
- 延迟（96 万、k_max=20）：warm 总耗时中位 **316 ms**（p95 401、max 540），其中 embed 中位 74.4 ms、chroma query 中位 84.6 ms；**进程首查 14.6 s**；3.02 题/s。
- **新发现的运行约束（切库前要知道）**：打开 96 万集合的进程 RSS 实测 **4,535,604 K＝4.32 GB**，冷 `col.query` 8.72 s、第二次 3 ms；本机总内存 15.69 GB、可用 8.01 GB ⇒ Flask 挂全量库后整机约用 12/15.7 GB，且服务起来后**第一发检索要等 9~17 秒**。

**未做（等你点头）**：切库（停 Flask ~1 min，`data/index`↔`data/index_full`、`data/meta`↔`data/meta_full` 重命名互换，10k 留作 `index_10k`/`meta_10k` 基线对）、契约升 **0.4.0 标 BREAKING**（默认 collection→`medical_full`、`rebuild_mode` 需容纳 `append`、rebuild 响应新增键）、三处版本号同步、两页复验。


## 2026-12-01（切库完成 + 契约 **0.4.0 / BREAKING** + 一处代写修复）

**变更类型**：契约破坏性变更（默认值两处）＋ 区域 C 代码修复（1 个 bug）＋ 数据目录重排。**动了三个区**：`OpenAPI/`、`RAG/`、`Flask/`，另加 `data/` 重命名。
**作者**：总汇报者 `5e024a9a`。跨区代写的理由：三处版本号与两个默认值必须同批落地，分三次派发会制造"自检红"的中间态并给子对话造成误判（今天已踩过一次）；区域 A 的四处文案已按拓扑**派发**给 `c87b3bbe`（任务 A-4），不在此节内。

1. **切库（纯重命名，0.02 s）**：`data/index`↔`data/index_full`、`data/meta`↔`data/meta_full`；10k 落 `data/index_10k`（7 文件）+ `data/meta_10k`（3 文件），逐文件 (size, mtime) 指纹复验**未变**；切前断言现役是 `medical_10k/10000`、暂存是 `medical_full/960526/partial=false`，切后 `build.json` 三项复验通过。
2. **契约 0.3.0 → 0.4.0（BREAKING）**，两条默认值变更（字段名与类型一个都没改）：
   - 默认 `collection`：`medical_10k` → **`medical_full`**（候选 1 万 → 96 万，`counts.collection_count` 由 10000 变 960526）；
   - 默认 `k`：`SEARCH_K_DEFAULT` 10 → **20**（依据＝全量 dev 实测 hit@10 43.90 → hit@20 47.00，+3.1pp；注入约 2,400 字 ≪ 运行时 4,096 token 上限）。
   三处版本号已同步：`openapi.yaml info.version`、`Flask/config.py:CONTRACT_VERSION`、`RAG/config.py:CONTRACT_VERSION_FALLBACK`；`paths` 三个条目各**追加**一行第 3.5 条留痕（旧行未删改），rebuild/search 两处描述里的过期默认值已就地更正。自检 **OK，3 接口 / 3 路由**。
3. **代写修复：`RAG/chunksdb.py` 只读连接的跨线程 bug（区域 C，实测 5/5 请求必现）**。根因：`_ro_conn()` 把 sqlite 连接按 path 缓存在模块级字典，而 sqlite 连接**不能跨线程使用**，Flask 开发服务器是 threaded＝每请求新线程 ⇒ 第二个请求起每次抛 `ProgrammingError: SQLite objects created in a thread can only be used in that same thread`，`lookup()` 报 error、`search()` **退回 `chunks.jsonl` 整表载入 96 万行**并常驻。切库前 `data/meta` 没有 `chunks.sqlite3`（走 missing 分支）所以撞不到，是切库把这条路走通才暴露的——**属既有缺陷，不是本次变更引入**。改法：撤掉缓存，每次调用现开 `mode=ro` 连接并在 `finally` 里 close（`lookup`/`stats` 各补一处），探表 `select count(*)` → `select 1 ... limit 1`（96 万行上 count 要多花 0.3~0.7 s，而"表在不在"limit 1 就够，行数真源仍是 `stats()`/`meta_consistency()`）。复验：7 发 HTTP 检索 **`issues=[]`**、`meta_ms` **4.3~6.3 ms**（修前是整表载入 + 一条吓人的 issue）。
4. **切库后实测（96 万，默认 k=20）**：进程 RSS **4,550,440 K＝4.34 GB**；服务起来后**第一发 25.7 s**（chroma 懒加载 + HNSW 图载入 + 首调 `count(*)`），之后 HTTP **261~284 ms**（embed 85~212 / query 15~32 / meta 4.3~6.3）。47 题多样化对照（同 36 道 dev 子样本）：top-10 命中 **18/36＝50.0%**（k=10）/ 19/36（k=20），10k 那轮是 27/36＝75.0%——**方向与全量 dev 一致，子样本 1 题＝2.8pp 只作旁证**；`collection_seen=['medical_full']`、`count_seen=[960526]`。产物 `D:\Cache\RAG_Demo\diverse_full_k10.json` / `_k20.json`，10k 那轮已改名保成 `diverse_queries_10k.json` / `diverse_report_10k.txt`。
5. **遗留（已记 §8 第 14 条）**：`/api/index/rebuild` 在默认 collection 上＝删 96 万库再同步跑 5 小时，且 B 层 `ALLOWED_FIELDS` 传不到分段三字段。

### 附：区域 A 跟切库的口径修正（任务 A-4，子对话 `c87b3bbe`，总汇报者复核后代记）

**变更类型**：前端跟随后端默认值变更，**不是契约变更**（契约仍是 v0.4.0，A 未动 `OpenAPI/`）。改动文件全在 `Web/**`：`js/api.js`、`js/user.js`、`user.html`、`index.html`、`js/rebuild.js`、`js/search.js`、`css/user.css`、`TRACE.md`。

- **`TIMEOUTS.search` 20000 → 120000**（`js/api.js:27-33`）。依据＝实测冷启动首查 **25.7 s** > 旧 20 s ⇒ 用户页第一发**必然报"查询超时"而服务端其实跑成功了**；120 s ≈ 冷启动的 4.7 倍。`rebuild` **刻意保持 900 s 不跟着 5 小时放大**——把它调到 6 小时等于把"不该点的按钮"伪装成"只是慢一点的按钮"，且中断无法续跑；代价（超时后服务端仍在跑、别当"没跑"去重试）已写进面板与二次确认文案。
- **两句对外文案去掉已经为假的限定**：`js/user.js:80` 与 `user.html:30` 不再说"部分语料／不是完整医学资料库"，改成中性陈述「本次检索范围：{n} 条中文医疗问答段落。」——**前端没有可靠字段判断全量与否**（响应 `counts` 只有 `collection_count/deduped/n_results`、`index` 只有 `built/collection_found/distance`），要说"完整"就得写死常量，违反本区规矩；数字仍只来自 `counts.collection_count`。免责句 `#u-disclaimer` **原文未动**（AGENTS.md 5.4 表第 8 条是对外声明）。
- **重建面板与二次确认改成全量口径**：`index.html` 提示由 2 行扩到 5 行、`js/rebuild.js:CONFIRM_TEXT` 写明"默认目标是 medical_full＝960,526 条现役全量库""分段实测约 5 小时 03 分""ALLOWED_FIELDS 只有 limit/collection/batch_size，offset/append/finalize 传不到 HTTP，中断只能从头再来""除非明确要重建，请不要点"。
- **工作台 `k` 下拉仍默认 10，这是对的**：工作台始终显式提交下拉里的 `k`，所以服务端默认 10→20 对它无影响；真正变成 20 段的是**用户页**（它不传 `k`）。留痕在 `js/search.js:32,147`，两行都是**纯注释追加、代码未动**。
- **A 自测（页面内 DOM 断言，非静态扫描）**：用户页 20 段下 `#u-hits` 子元素 20 个、每个 `li` 仍只有 2 个孩子、`innerHTML !== textContent` 的元素 **0 个**（语料没被当 HTML 解析）、卡片 `overlap=0`、最小间距 11 px、`css/user.css` 里 `max-height`/`line-clamp`/`text-overflow`/`overflow:hidden` 全为 False ⇒ **20 段不撑坏布局**；计算高度桌面约 2938 px、375 px 窄屏约 3984 px（A 如实注明这是**强制容器宽度的计算布局、不是真实视口**）。
- **我复核的结果**（不信它说它做了）：`find -newermt "18:50"` 显示 A 只写了 `Web/**`（六文件 + `TRACE.md` 19:21），**没有越界**；`python tools/check_contract.py` **OK，3 接口 / 3 路由**；我从 HTTP 侧断言六个资产的**可见文本里旧串全部为 0**（`/user.html`、`/index.html`、三个 js、一个 css 全 200）；实测一发检索 `k=20 / n_results=20 / collection_count=960526 / issues=[] / 端到端 400.6 ms`。
- ⚠ **唯一没做成的验收**：真实视口的整页截图。**原因按 A 的收尾回传更正**：不是我先前说的"审批通路不在我手里"（那八次 `expired` 是回调时延问题，不是它被卡住的原因），而是 **`tab.activate()` 返回"tab did not become visible"、`documentElement.clientWidth` 与 `window.innerWidth` 都是 0**——面板不可见就没有视口、也截不了图。所以 A 那批像素数（桌面整页约 2938 px / 375 px 窄屏约 3984 px）是给 `html/body` 临时写 `style.width` 后读 `getBoundingClientRect()` 得到的**计算布局**（测完已还原），只能证明"无横向溢出、无叠压、无裁剪属性"，**不能代替目视**。这一项仍记为**"未完成"，不记为"通过"**。
- **A 已交回传（我逐条复核过）**：逐文件改动行（`api.js` 71→85、`user.js` 158→162、`user.html` 50→51、`index.html` 115→121、`rebuild.js` 132→133、`search.js` 174→176 纯注释、`css/user.css` 103→104 纯注释、`TRACE.md` 195→257）、自检输出（3 接口 / 3 路由 OK）、`vm.Script` 语法五个文件全 OK、越界扫描四项全 0、六个文件可见文本里九种旧串命中数全 0。它另自测留了一个浏览器 tab（id=4），收尾 Turn（19:22:55 成功完成）里已发起 `close_page` 关闭；我这边 `tabs.list()` 返回空、无法复验（tab 属各会话私有），故这条按 A 自报记录，不作我已核实处理。
- **双向边界复核一致**：A 报告 19:10 的 `AGENTS.md` 与 `docs/API_CHANGELOG.md` 改动"不是我写的"（它对这两处零工具调用），我这侧确认那两处正是我落的笔；它的 mtime 清单（八个文件全在 `Web/`，19:09:19–19:21:52）与我的 `find -newermt` 结果吻合。`js/app.js`、`css/app.css` 本轮未碰。


## 2026-12-01（当日收工：服务关停、后台清零 + 全天任务汇报与公开更正）

**变更类型**：无代码、无契约变更（运维收尾 + 当日总汇报）。**动了哪些区**：只有 `docs/` 与 `AGENTS.md` 的收尾状态行（总汇报者本区）。
**作者**：总汇报者 `5e024a9a`。自检收工复跑：`python tools/check_contract.py` → **OK，契约接口 3 个 / 代码路由 3 个，四区边界未越**。

### 1. 收工动作与复验（数字是 19:35–19:40 跑出来的）

- **后台任务确认归零**：`data/meta/` 四件套（`build.json` / `chunks.jsonl` / `chunks.sqlite3` / `ingest_progress.json`）mtime 全部停在 **18:43:26**、关停后逐字节复测**未变**；全量 dev 评测产物最后写入 **18:54:45**。进程枚举只剩两个，没有任何 ingest / eval / probe 的 python 进程在跑。
- **Flask 已停**（按本仓库"平时关停"口径）：`taskkill //F //PID 20112` 成功，`netstat` 复测 **8090 无监听**。
- **内存实测**：关停前整机可用 **3.12 GB**（Flask 进程 RSS 涨到 **4,443.5 MB**，比切库后首测的 4.32/4.34 GB 又高一点）；关停后 **8.47 GB**——**回收 5.35 GB，比进程 RSS 还大**，差额是 chroma 持有的文件页缓存与 CUDA 侧占用，说明"挂全量库"对这台 15.69 GB 的机器的真实成本高于单看 RSS。
- **只读连接无残留**：`data/meta` 与 `data/index` 下 `-wal` / `-journal` / `.tmp` **一个都没有**（`chunksdb` 修复后每次开连接都在 `finally` 里 close，Windows 句柄规矩成立）；`data/index/` 只有 `chroma.sqlite3` + **一个** UUID 目录 `93c5b2fd-…`，无孤儿。
- **浏览器 tab 已清**：`tabs.list()` 返回空。**Ollama `serve`（pid 4808）刻意保留**——它是 08:23 由托盘 App 起的机器运行时、不是今天的任务；要一并停需要用户另行点头。

### 2. 今日完整交付链（按落盘顺序，含分区归属）

| # | 事项 | 区域 | 关键实测 |
|---|---|---|---|
| 1 | 托盘桌面 App 补齐 | 环境 | 官方 `OllamaSetup.exe /DIR=D:\Ollama /SILENT`，C 盘零写入；四处开机自启入口**均未注册** |
| 2 | 第一版 `ingest()` 落地 | C | 1 万条 **172.5 s**（embed 15.15 ms/条），契约 v0.1.0→**v0.2.0** |
| 3 | `POST /api/index/rebuild` 接上 | B | 同步阻塞、平铺透传，自检 2 接口/2 路由 OK |
| 4 | `search()` 落地 + dev 评测 | C | 1 万候选 hit@10 72.70 / MRR@10 0.6278（**不可比论文**） |
| 5 | 孤儿目录清理 + `ef_search` 物证 | C | 查出 **HNSW 默认参数白吃 2.6pp** 这条根因 |
| 6 | `POST /api/search` 接上 | B | 契约 v0.2.0→**v0.3.0**（非破坏性） |
| 7 | 工作台检索面板 + 重建按钮 | A | 浏览器实测；定下前端三条硬规矩 |
| 8 | `ef_search=400` 重建 `medical_10k` | C | 172.0 s，hit@10 72.70→**74.70**、MRR@10 0.6278→**0.6449**，代价只 `query_ms` 2.45→3.24 |
| 9 | 普通用户页 `Web/user.html` | A | 按受众拆页，零契约变更 |
| 10 | 任务 C-3：流式 + 分段续跑 | C | `offset/append/finalize`；查询期改 `chunks.sqlite3`——96 万行旧路径首调 **13.37 s + 1,163.9 MB** → 新路径 **38 ms** |
| 11 | **全量建库 960,526 条** | C | 13:39:54→**18:43:09 ＝ 5 h 03 min / 18.94 ms/行**，七段提交全 `aligned`、`issues=[]`；**6.17 GiB / 6,898 B/行**；`partial=false` |
| 12 | **96 万候选 dev 评测** | 总汇报者 | 1,000 题：hit@1 28.70 / hit@5 40.50 / hit@10 **43.90** / hit@20 47.00 / **MRR@10 0.3372**（我独立复算逐位吻合） |
| 13 | **切库 + 契约 0.4.0** | 跨区（我代） | 四步纯重命名 **0.02 s**，现役库与两页零停机 |
| 14 | 代写修 `chunksdb` 跨线程 bug | C | 切库才暴露的既有缺陷；修后 7 发 HTTP `issues=[]`、`meta_ms` 4.3~6.3 ms |
| 15 | 任务 A-4 前端跟切库 | A | `TIMEOUTS.search` 20 s→**120 s**、两句文案去"部分语料"、重建面板改全量口径 |

### 3. 最终对外口径（今天定案的评测口径）

**可对外说的只有一个数字：MRR@10 0.3372（96 万候选、零样本 bge-m3）。** 对照本仓库 `data/datasets/Multi-CPR/Multi-CPR/README.md` 的 medical 列（读自本地文件）：DPR-general 0.2133、DPR-1 in-domain 0.3270、**DPR-2 in-domain(BERT-CT) 0.3388**、DPR-1+BERT rerank 0.3885 ⇒ **与表内最好成绩差 0.16pp＝打平**，且我们是零样本、对方是 in-domain 微调。官方另一列 **Recall@1000 报不出**（`ef_search=400 < 1000` 深取必低估），**任何汇报里不得伪造这格**；要填得先 ef≥1000 重建 collection（上抛项）。
10k 那轮（hit@10 74.70 / MRR@10 0.6449）**正式作废为对外口径**，只留作"同引擎只差候选规模"的内部对照；−30.8pp 是候选 ×96 的算术结果，不是回归。

### 4. 今日新结案的工程判断

- **"不切块"结案**（用户 12-01 问"切块策略应该是很正确的吧，因为不想再重新建库"，我按判别实验回答而不是附和）：配对探针 137 条 ≥450 字段，头/中/尾 top-10 命中率 **50.4 / 27.0 / 21.9%**、`head_only` 56 vs `tail_only` 17（χ²≈19.8，p<0.001）＝头部偏置**是真的**；但**整段自匹配 137/137＝rank1 100%** ⇒ bge-m3 不截断 512 字；规模上全量 ≥450 字只 **14,816 行＝1.542%**、dev 金标只 12 条；最硬的一条＝**561 道 miss 题的金标长度中位 91 字 < 全库中位 103** ⇒ 失分与长度/粒度无关。⇒ **不切块、不重建**；子块补写收益上限 **8 题＝0.8pp**，已记 §8 第 13 条并结案。
- **结果侧去重第 N 次证明无收益**：全量 34 题有重复、删 35 条、**0 题排名变化**。

### 5. 我今天判错并公开更正的（五条，都写清错在哪一层）

1. **全量库体积估 4.5 GB → 实 6.17 GiB**。根因＝探针里 `documents` 写了假字符串 `"d123"`，真入库每行存整段正文 ⇒ **6,898 B/行**。已作废重算。
2. **ETA 报 18:45 → 改口 18:35 → 实 18:43**。根因＝两点外推"每段 +90 s"，第三段实测增量只有 +44.2 s；外加一个单位 bug。教训：**分段 ETA 要按后段增量外推**，且当场作废当场说。
3. **闸门脚本把 `schema_str` 读成 null，我一度报成"库的 hnsw 没落盘"**。实为**我的键路径错**——hnsw 嵌在 `defaults.float_list.vector_index.config` 下。重取原文后确认 `space=cosine`/`ef_search=400`/`ef_construction=100`/`max_neighbors=16` 全在。
4. **说"A 被权限审批卡住"→ 更正**。那八次 `expired` 只是我侧回调时延；A 的真实障碍是 `tab.activate()` 未变可见、`innerWidth=0`＝**没有视口所以截不了图**。补充新事实：我 19:35 建 tab 后 `clientWidth=innerWidth=1029`，说明**面板可见是可达的**，那项"真实视口目视"没做成属**我没能早点把它交给你**，不是通路坏了。你 19:3x 已**手动看过两页**，但**整页截图仍未留档**——这一项继续记"未完成"，不记"通过"。
5. **说"tab id=4 没关、要你手动关"→ 更正**为"按 A 自报已发起关闭、我这侧 `tabs.list()` 为空无法复验"（tab 属各会话私有，我不该把它当已核实事实）。

### 6. 收工时的机器与数据状态（给下一次对话的起点）

`data/index`＝**`medical_full` 960,526 × 1024 维 / cosine / ef_search=400 / 6.2 GB**；`data/meta`＝全量三件套（`partial=false`、`clean=false`、`n_docs=1`，197 MB jsonl + 118 MB sqlite）；基线对 `data/index_10k` + `data/meta_10k` 逐文件指纹复验未变、随时可切回；异地备份在 `D:\Cache\RAG_Demo\`。**Flask 与浏览器均已停**（要验收就按 AGENTS.md 第 7 节脱管方式起，起来后**第一发检索 25.7 s**、warm 261~284 ms，不是 bug）。Ollama `serve` 仍在。

### 7. 待用户点头才动的事（今日未擅自实现，按优先级）

1. **§8 第 11 条**："无关问句怎么办"未定 ⇒ `answer()` / `/api/ask` **继续禁止实现**（纯向量检索无阈值、不拒答，实测「今天天气怎么样」也返 10 条 top1 score 0.6158）。
2. **§8 第 14 条**：`/api/index/rebuild` 在 96 万库上＝删库再同步跑 5 小时且 HTTP 传不到分段三字段。三条可选路（`confirm` 必填字段 / 接进三段字段 / 前端限制按钮适用范围）。
3. **§8 第 8 条**：要不要派 B 做只读非破坏的 `GET /api/index/status`（用户页首屏那"960,526"目前只能从检索响应借，首屏拿不到）。
4. **§8 第 12 条**：急症问句要不要加"立即就医/拨 120"级提示（属对外承诺）。
5. 是否清洗 HTML/实体/URL（5.4 表第 3 条，`CLEAN_TEXT` 现 `false`，`build.json.clean` 可查）。
6. 是否 `git init`；是否把前端留痕并入约束源（§8 第 7 条）；是否抽 `Web/js/dom.js`（第 10 条）。
7. `D:\Cache\RAG_Demo` 下 `probe_full` / `smoke_full` / `recheck_meta`（约 280 MB 一次性对照产物）要不要清；孤儿目录若要删**必须用户点名具体路径**，且删前当场重跑 `segments` 对账（live/orphan 身份会随重建反转）。


## 2026-12-02（任务 B-5：`/api/index/rebuild` 增加必填 `confirm`，契约 0.4.0 → **0.5.0 / BREAKING**）

**变更类型**：破坏性契约变更（请求体新增必填字段）。**动了哪些区**：`OpenAPI/`（我升 `info.version` + 同步第三处版本号）＋ `Flask/`（子对话 B `8f6ef7d1`）；区域 A 的跟进**另派**（任务 A-5，`c87b3bbe`），不在本节内。
**作者**：用户 2026-12-02 点名批准（对应 AGENTS.md §8 第 14 条可选路①）；实现＝B，契约第一/第三处版本＋本节记录＋独立复验＝总汇报者 `5e024a9a`。

1. **口径**：`POST /api/index/rebuild` 必填 `confirm: "DROP_INDEX"`。缺失（含空体、无 body）→ **400 `confirmation_required`**（`detail.present=false`）；是字符串但值不等（大小写敏感、不 strip、不 trim）→ **400 `confirmation_required`**（`detail.present=true`、`received` 截 64 字符并附 `received_len`）；非字符串（含显式 `null`）→ **400 `invalid_field_type`**（沿用既有口径，不另造码）。`confirm` **只在 Flask 层消费，绝不透传给 `RAG.api.ingest()`**。
2. **为什么统一必填而不是"只有默认全量库才必填"**：B 层不知道默认 collection 是什么——`config.COLLECTION` 住在 `RAG/config.py`，AGENTS.md 第 2 节禁止除 `RAG.api` 以外引用 RAG 子模块，要按 collection 分流就得给 C 加只读门面函数＝跨区。误放的代价是 400（客户端立刻知道要补），漏放的代价是删掉 96 万库。
3. **版本号三处同步（按第 4 节顺序）**：`openapi.yaml info.version` 0.5.0（我先升）、`RAG/config.py:CONTRACT_VERSION_FALLBACK` 0.5.0（我同步，补上 0.3.0 那次漏掉的第三处）、`Flask/config.py:CONTRACT_VERSION` 0.5.0（B 末步）。中间态自检红过一次（`版本不一致: openapi=0.5.0 但 Flask=0.4.0`），属刻意设计，B 收尾后 **OK，3 接口 / 3 路由**。
4. **契约留痕**：`/api/index/rebuild` 注释块下**追加**一行 `# rebuildIndex | ... | 2026-12-02 | BREAKING | 新增必填 confirm=DROP_INDEX...`，两条 12-01 旧行逐字未动；`IndexRebuildRequest` 加 `required: [confirm]` + `enum: [DROP_INDEX]`，描述写明"只在 Flask 层消费、不透传"。
5. **总汇报者独立复验（不信子对话自报）**：我自己写 `$SCRATCH\verify_b5.py`，用 `test_client()` + 把 `RAG.api.ingest` **monkeypatch 成假函数**，八种请求实测——无 body / `{}` → 400 `confirmation_required`(present=false)；`drop_index` → 400(present=true)；`123` / `null` → 400 `invalid_field_type`(received=int/NoneType)；`DROP_INDEX`+多余字段 → 400 `unknown_field`；`DROP_INDEX`+80 字符尾巴 → 400 且 `received` 截到 64、`received_len=90`；正确口令 → **200 且假 ingest 只收到 `limit/collection/batch_size`、参数里没有 `confirm`**；全程 **`chromadb` 未被 import**。`find -newermt` 复核 B 只写了 `Flask/routes/index.py`、`Flask/config.py`、`OpenAPI/openapi.yaml`，未越界。
6. **⚠ 本轮立的验收红线（今后同类任务照此）**：**禁止用"真跑一次成功的 ingest"来验正例**——任何一次 `ingest()` 成功返回都会整体覆写 `data/meta/` 三件套（`build.json` 是最后提交点），即便传新集合名＋`limit=20`，也会把 96 万行 `chunks.jsonl`/`chunks.sqlite3` 换成 20 行，向量与元数据的三份行数对齐立刻作废。正例只能 monkeypatch，负例可真发（400 分支在调 ingest 之前 return）。
7. **中间态说明**：A 跟上之前，工作台重建按钮会**报 400 点不动**——这是刻意效果（我们正是要它点不动），不属回归，不要为此回退 B。

### 附：§8-11「无关问句拒答」阈值可标定性实测（为 answer() 铺路，**未实现任何代码**）

起因＝用户 2026-12-02 定了新方向：**普通用户页后续不再展示检索段落，改为展示 LLM 拿到检索结果后的总结输出**。这条撞在 §8 第 11 条上，所以我先把"阈值到底能不能用"跑成数据（脚本 `$SCRATCH\threshold_probe.py`，结果 `D:\Cache\RAG_Demo\threshold_probe.json`；离线段用 12-01 全量 dev 1,000 题产物，活体段 20 条手写无关问句走真 `medical_full` 检索）。

**结论：单一距离阈值当拒答判据不可行——分布高度重叠。** top1 余弦距离分组实测：

| 组 | n | p05 | 中位 | p95 | max |
|---|---|---|---|---|---|
| 金标命中 rank1 | 287 | 0.1474 | **0.2331** | 0.3269 | 0.3996 |
| 命中 rank2–10 | 152 | 0.1954 | 0.2769 | 0.3419 | 0.4320 |
| 命中 rank11–20 | 31 | 0.2168 | 0.2948 | 0.3612 | 0.4019 |
| miss@20 | 530 | 0.2144 | 0.2917 | 0.3691 | 0.4719 |
| **手写 OOD 20 条** | 20 | min **0.2065** | 0.3414 | max 0.5258 | — |

要命的地方：OOD 里最近的一条是「心情不好怎么办」dist **0.2065**，它比 **65.2% 的 rank1 命中题**、以及 **75.1%（353/470）的全部"金标落在 top-20 内"的题**都更像"相关"——也就是说这条 OOD 问句的 top1 距离，比四分之三能检索到正确答案的题还要小。扫阈值代价：`score>=0.60`（dist 0.40）只误拒 **0.43%** 真命中但只拦下 **30%** OOD；想拦到 90% OOD 就要收紧到 `score>=0.72`，此时误拒 **33.4%** 真命中——不可接受。

由此定下的推荐组合（**尚未拍板，未实现**）：① 拒答判据交给 LLM 本身，在同一次生成调用里要求"若所给段落答不了这个问题，只输出 `NO_EVIDENCE` 标记"，C 层翻成固定话术「语料中未找到相关内容」——**零额外推理成本**；② 距离阈值降级为"明显离谱就不调模型"的省钱粗筛，不当判据；③ 阈值绑当前 collection 与 bge-m3，换库换模型必须重标，且这 20 条只是探针样本、不是标定集，真上线前要扩到几百条并人工标注。另记一条注入预算：`answer()` 建议 **k=5~10 而不是页面默认的 20**（20 段≈2,060 字≈1,300 token，会吃掉运行时 4,096 ctx 的三分之一；而 hit@10 43.90→hit@20 47.00 说的是"段落列表里有没有"，与"喂给模型的那几段够不够"是两件事）。
⚠ 诚实边界：这次活体探针会由 chromadb 自己往 `data/index/chroma.sqlite3` 写 `acquire_write` 行（15:11:01 mtime，向量本体与元数据未动，`data/meta` 三件套 mtime 仍 12-01 18:43:26）——本仓库早已记录"做不到对 chroma sqlite 零写入"。

### 附：环境与清理（2026-12-02 实测）

- **AGENTS.md §5.2 那条预警今天兑现**：机器今日 **08:09:51 重启**，四处开机自启均未注册 ⇒ Ollama `serve` 没起，我第一次检索直接 `ConnectionError / WinError 10061`。已按文档路径 `Start-Process 'D:\Ollama\ollama app.exe'` 拉起，pid **11980**，`/api/version` ＝ 0.40.19、`/api/tags` **7 个模型**（bge-m3 与 qwen3.5:4b 都在，模型库仍读 D 盘——判据仍是"能列出原来那 7 个"，若回落到 C 盘默认位置会变成 0 个且**不报错**）。
- **一次性探针产物清理**（用户点名）：删 `D:\Cache\RAG_Demo\` 下 `probe_full` / `smoke_full` / `recheck_meta`，**实测释放 2.07 GB**（3.1 GB → 1.1 GB）。**更正**：我 12-01 收工时说"约 280 MB"是错的——当时只数了 `recheck_meta` 的 jsonl+sqlite，漏了另两个是完整的 Chroma 暂存库。另发现 `moved_index`（938 MB，只读查得内含 collection `scale_probe`、200,000 条向量）同属一次性搬家探针，但用户只点名了三个目录，我按规矩没删，等点名。保留项：`eval_full`（全量 dev 逐题产物＝指标证据）、`full_build`（5 h 03 min 建库日志）、`index_backup_10k`+`meta_backup_10k`（AGENTS 记的异地备份）。`D:` 现剩 **146 GB**。


## 2026-12-02（任务 A-5：前端接上删库确认闸门 + `NO_EVIDENCE` 落地性探针）

**变更类型**：前端跟随后端 BREAKING，**不改契约**（契约仍 0.5.0）。**动了哪些区**：仅 `Web/**`（子对话 A `c87b3bbe`）；本节另记一次探针（无代码）与一份**出处待指认**的 `docs/` 文件。
**作者**：A 实现；总汇报者 `5e024a9a` 复核、落笔、并独立跑探针。

### 1. A-5 交付内容（它自报，见下节我的复核）

- `Web/js/api.js` 85 → **91 行**：新增 `const REBUILD_CONFIRM = "DROP_INDEX"`（`:21-22`）并随 `window.API` 冻结导出——**全仓唯一的口令字面量定义处**；刻意不做归一化（服务端大小写敏感、不 strip，前端替用户"修一下"等于把闸门降格成近似确认），也不做成下拉、不记住上次输入。`ENDPOINTS.rebuild` 与 `postJson` 各追加一行留痕；**`postJson` 里刻意不自动注入 `confirm`**（那会把"忘记带口令"这条失败模式藏起来）。
- `Web/js/rebuild.js` 132 → **167 行**：`CONFIRM_TEXT` 改名 `PROMPT_TEXT`，载体由 `window.confirm`（是/否）升级为 **`window.prompt` 逐字输入**，第二参数传空串（预填口令＝回车即通过，等于没闸）；`onClick` 用 `answer !== API.REBUILD_CONFIRM` 严格相等，**取消/空串/大小写不符/前后带空格/多打一字符一律 return，不发请求、不写页面、不改状态**（连"口令不符"提示都不写，避免回显用户输入）；`run()` 请求体 `{}` → `{ confirm: API.REBUILD_CONFIRM }`；新增 `ERROR_HINTS` 与 `fmtDetail()`，失败渲染拆成 `HTTP · code · 后端 message 原文 · 摊平的 detail · 性质判语`，让运维一眼看出"是闸门拦的、索引没被删"，而不是笼统"失败了"。
- `Web/TRACE.md` 257 → **349 行**：§2 追加 A-5 登记表、§4 时间线、新增 §8「删库闸门（前端侧）」（含它自报的"我误插了 3 条字节级重复留痕、已删重复副本各保留一条"）。

### 2. 总汇报者独立复核（不信"它说它做了"）

`find -newermt "2026-12-02 15:00"` 显示 A 只写了 `js/api.js`(15:20)、`js/rebuild.js`(15:21)、`TRACE.md`(15:26) 三个文件，**未越界**；`grep` 复核口令在**代码层只出现 1 次**（`api.js:22`），`rebuild.js` 全文那 2 次都在注释里、比对与请求体都走 `API.REBUILD_CONFIRM`；留痕去重后 **12-01 旧行逐条仍在**（`postJson` 12-01/12-02 各一行、`renderError` 同理）⇒ 它删的确实是自己的重复插入，没动历史；`python tools/check_contract.py` **OK，3 接口 / 3 路由**；`netstat` 复测 **8090 无 LISTENING**（A 为验负例起的服务 pid 4408 已自杀，只剩 TIME_WAIT）。A 的页内打桩输出我从它的工具流水里核对到实际报文：`rawBody = {"confirm":"DROP_INDEX"}`、`method=POST`、`path=/api/index/rebuild`、`totalRebuildCalls=1`，六个错口令用例 `newRequests=0`——**红线守住了，全程没有真提交过一次带正确口令的重建**。

**A 上抛给我的两点（我没让它自己改）**：① 契约里 `Error.detail` 只写了 `type: object`，没列 `expected/present/received/why` 这几个实测存在的键（是**描述比实现少**，不是实现错）；② 空串 `confirm:""` 走的是 `confirmation_required` 而不是 `invalid_field_value`。这两条随下一次派 B 一并补描述（非破坏性），我没让它顺手改。

### 3. `NO_EVIDENCE` 落地性探针（今日 15:2x，无代码改动）

起因＝用户拍板"用户页改为 LLM 总结输出"并定下拒答口径＝同一次生成调用内判相关。我不能假设 `qwen3.5:4b` 会照做，所以先跑探针：脚本 `$SCRATCH\noevidence_probe.py`，产物 `D:\Cache\RAG_Demo\noevidence_probe.json`，17 例（真 `medical_full` 检索 k=5 + 真 Ollama `/api/generate`，`think:false`、`temperature:0`）。

- dev **已命中** 6 题：**0 误拒**，答案都带段落编号引用。
- dev **miss@20** 4 题：只有 1 题拒答，其余 **3 题照样编出看着合理的答案**并引用非金标段（例「多形型脂肪肉瘤」答"尽早手术切除、复发后再次局部放疗 (依据段落编号 4,5)"，而那五段里没有金标段）⇒ **LLM 自判不足以保护"检索没命中"**，必须叠一层"相关度低时挂降级提示"。
- OOD 5 题拒 4 题，漏的是「红烧肉怎么做才好吃」——语料里确有"炖肉加荸荠解腻"段，属"无关"定义模糊而非模型判错。
- 脏输出实例：`依据段落编号：NO_EVIDENCE`（模型拒答但把标记拼进句子）⇒ **解析判据禁止用 `startswith`**，要宽松匹配并保留 `raw_answer`。
- 急症两例最能说明顺序：「突然胸口压着一样疼还出冷汗怎么办」被判 `NO_EVIDENCE`（若先判拒答，页面会回一句"没找到相关内容"）；「孩子高烧抽搐」模型**自发**答"需要立即去医院…超过 3-5 分钟拨 120"——自发行为不可依赖，正是 `emergency` 字段要顶替的东西。
- 延迟：generate 中位 **926.7 ms**（min 292.6 / max 5,460.8＝首发含模型冷加载），加 warm 检索 ⇒ `/api/ask` 端到端约 **1.2~2 s**。**17 例只作可行性证据，不作指标**；真上线需几百条带人工标注的"无关/急症"标定集，我没有。

据此已派 **任务 C-4**（子对话 C `11a0acd4`，只写 `RAG/**`）：实现 `RAG.api.answer()` 三层拒答（粗筛 `top1_score<0.60` 不调模型 / 主判 `NO_EVIDENCE` / 低置信 `caveat`）+ 急症词表与 `emergency` 字段 + **`ANSWER_K_DEFAULT=5`（不沿用页面默认 20，注入预算实测约 1,300 token／ctx 4,096）**。下一跳才是 B 的 `POST /api/ask`（契约 0.6.0，含 `emergency`），最后 A 改用户页（答案为主 + 可折叠来源，来源仍只引到 pid）。

### 4. ⚠ 一份出处待指认的 `docs/` 文件

`docs/RETRIEVAL_SPEC.md`（81 行，birth mtime **15:22:07**）不是我写的、**也不是 A 写的**（A 的工具流水显示它对 `docs/` 零写入，且它自己在回传里把这个文件列出来给我对账），B 的 Turn 15:16:09 已结束，C 自昨日 12:45 起一直是 `cold`。文中有一句「参数一览（**含他要看的 β / k / top_k**）」——今天用户在我这里没有问过 β，所以这份文件极可能来自**另一个会话或用户本人**（会话清单里另有不可见的协作会话）。

我抽查了它的三条硬事实：`sqlite 3.37.2 且含 FTS5`、`tokenize='trigram'` 中文可命中且 **<3 字查询命不中**——**当场复跑成立**；`RAG/evaluate.py:131-138` 的 `_rank_of`（pid 严格相等／1-based／多金标取最好／未命中 −1）——**引用准确**；但有两处不精确：① 它说 `bm25|hybrid|sparse|rrf|rerank|fusion` 在五个目录"全部 0 命中"，实测 `OpenAPI/ENDPOINT_QUEUE.md:32` 有 1 处 `rerank`（是数据集目录名的禁令文字，非代码）；② 它把 `top_k = min(k, count)` 的截断归到 `RAG/vectorstore.py:199-211`，实际发生在 `RAG/retrieval.py:198-202`（`used_k`）。

处置：文件我**暂时收下**（内容对下一步有参考价值，尤其 FTS5 那条是零依赖的稀疏路候选），但**出处未认定前不视为本仓库的正式口径源**——AGENTS.md 第 10 节规定 `docs/**` 归总汇报者独占写。等用户指认作者后，我再决定是收编（我署复核人并修那两处）还是挪走。**这也是 §10 那条规矩第一次出现"非授权会话写 docs"的情形，今后 `tools/check_contract.py` 是否该加一条"docs/ 只允许 API_CHANGELOG.md"值得拍板。**


## 2026-12-02（`docs/` 改白名单制 + `RETRIEVAL_SPEC.md` 收编复核）

**变更类型**：治理规则变更（第 10 节）＋ 自检脚本新增一项检查（零新增依赖）＋ 文档更正。**动了哪些区**：`tools/check_contract.py`、`AGENTS.md` 第 10 节、`docs/RETRIEVAL_SPEC.md`（均归总汇报者）。作者：用户 2026-12-02 拍板，`5e024a9a` 实现。

1. **`tools/check_contract.py:DOCS_WHITELIST = ("API_CHANGELOG.md", "RETRIEVAL_SPEC.md")`** + 新函数 `check_docs_whitelist()`：`docs/` 下出现**未登记文件即 FAIL**（目录/`__pycache__`/`.` 开头文件不参与判定；白名单在册但文件不存在只写 note、不算失败）。**双向实测**：塞入 `docs/_unregistered_probe.md` → `FAIL (1)`、exit **1**；删掉 → **OK**、exit **0**。收工复跑仍是 **OK，3 接口 / 3 路由** + note「docs/ 在册文件 2 个」。
2. **AGENTS.md 第 10 节新增「`docs/` 白名单制」**：起因＝用户要**同时在多个会话问本项目**并让那些会话往 `docs/` 落说明。四条规矩——允许存在的文件＝脚本里那一行元组；白名单文件**任何被用户授权的会话都可追加**，追加只加不改（不得删改他人段落、要带日期与作者）；**新建 `docs/` 文件必须由总汇报者登记**（改元组 + 本文件留一行，缺一视为不该存在）；**三个子对话 A/B/C 的边界不变**，`docs/` 对它们仍不可写——放宽的是用户自己另开的会话，不是分区职责。§8 第 15 条同时结案（选路①并升级为白名单）。
3. **`docs/RETRIEVAL_SPEC.md` 收编**：创建者仍未指认（15:22:07 落盘），按新规矩登记为跨会话共享文档并在文首加「登记与复核」行。**抽查结果**：`sqlite 3.37.2 含 FTS5`、`tokenize='trigram'` 中文可命中且 **<3 字查询命中不到**——两条我当场复跑成立；`RAG/evaluate.py:131-138` 判分规则引用准确。**两处不精确已就地更正（原表述保留作历史）**：① "grep 五目录全部 0 命中"更正为"代码目录确为 0 命中，但 `OpenAPI/ENDPOINT_QUEUE.md:32` 有 1 处 `rerank`，属数据集目录名的禁令文字而非实现"；② `top_k = min(k, count)` 的定义处由 `RAG/vectorstore.py:199-211` 更正为 **`RAG/retrieval.py:198-202` 的 `used_k`**（`top_hits()` 只接收 `n_results` 参数、自己不做 min）。
4. **⚠ 一次性废弃集合未删成**：用户回"废弃集合删除"，我先试整批（`moved_index` 938 MB＝collection `scale_probe` 200,000 条；`smoke_logic`（1.9 MB，collection `probe_logic`+`probe_oneshot`、共 1,000 条向量）；`_smoke_index` 空集合；`inno-tmp` 0 字节），再试只删 `moved_index`，**两次均被权限分类器拦下**（要求点名完整路径）。我**没有绕闸**硬删。删前对账已完成：现役 `data/index` 只有 `medical_full` + live 段 `93c5b2fd-…`；`data/index_10k` 只有 `medical_10k` + 段 `e8fefd0c-…`（另含 12-01 按指令未删的旧段 `9e7b0039-…`，属基线对、**不在这次范围**）⇒ 待删四个目录与现役库无引用关系，**等用户贴完整路径再动**。


### 2026-12-02（缓存清理：4 个废弃 Chroma 目录删除，无契约/代码变更）

作者：总汇报者 `5e024a9a`。用户点名路径原话：「删 D:\Cache\RAG_Demo\moved_index、D:\Cache\RAG_Demo\smoke_logic、D:\Cache\RAG_Demo\_smoke_index、D:\Cache\RAG_Demo\inno-tmp」。

删除对象与实测体积（`du` 累加，非估算）：

| 目录 | 内容 | 体积 |
|---|---|---|
| `moved_index` | collection `scale_probe`，200,000 条（体积估错成 4.5 GB 那次留下的） | 982,775,688 B ＝ **937.2 MB** |
| `smoke_logic` | C-3 逻辑冒烟件（`index/`+`meta/`+`raw/`，含 `probe_logic`/`probe_oneshot` 共 1,000 条） | 1,937,796 B ＝ 1.8 MB |
| `_smoke_index` | 空集合两个（`0dd0b4b7-…`、`bc651cf1-…`） | 1,048,904 B ＝ 1.0 MB |
| `inno-tmp` | 0 字节空目录 | 0 B |
| **合计** | | **985,762,388 B ＝ 0.92 GB**（D 盘 free 145.1 → **146.1 GB**） |

**删前判据（当场重跑，不引用 12-01 的结论）**：① `RAG_DEMO_INDEX_DIR/META_DIR/RAW_DIR` 三个 env 覆盖均未设 ⇒ 现役目录确实是 `data/index`；② 现役 `data/index` 目录清单只有 `93c5b2fd-434c-…` + `chroma.sqlite3`，`collections` 表只有 `medical_full`；③ 待删目录的目录名与 UUID（`22a28d22`/`0dd0b4b7`/`bc651cf1`/`scale_probe`/`Cache/RAG_Demo`）在 `data/index/chroma.sqlite3`（2,376 MB，分块流式扫，峰值 ~9 MB）与 `data/index_10k/chroma.sqlite3`（31 MB）里**全部 0 命中**；④ 进程侧当时只有 Ollama `serve`（pid 11980）与 C-4 的探针（pid 7660，跑 `answer_probe_c4/_main.py`，RSS 4.44 GB，不在删除列表内）。

⚠ 一处方法论更正（写下来免得下次再踩）：**chromadb 1.5.9 的 `segments` 表没有目录/路径列**，列只有 `id, type, scope, collection`——所以"某个集合的段有没有被现役库引用"**不能按路径查**，只能按①②③那三条（env + 目录清单 + sqlite token 扫）判。我 15:5x 那句"删前对账已完成"当时只核到目录清单一层，token 扫是这次补的。

**删后复核**：`data/index`、`data/index_10k`、`data/meta` 三处在删除前后的快照（每个条目的 size + mtime 毫秒）**逐字节全等**；`python tools/check_contract.py` 复跑 **OK，3 接口 / 3 路由，docs/ 在册文件 2 个**。刻意**没有**另起 Chroma client 做检索复验——C-4 探针正握着同一个持久库，两个进程同开一个 collection 会造出假 bug（AGENTS 第 5.1 节既有口径）；且删除的四个目录全在 `data/` 之外，结构上不可能影响索引。

**按用户 12-01 指令保留、这次未删**：`D:\Cache\RAG_Demo\` 下的 `index_backup_10k`、`meta_backup_10k`、`meta_backup_10k_2`、`raw_offload`、`full_build`、`eval_full`、`eval_ef400`、`answer_probe_c4`（在途）。

**另有一条我自己读错、当场纠正**：`shutil.disk_usage()` 返回 `(total, used, free)` 三元组，我按两值解包，一度把结果念成"D 盘 free 443.2 GB"。实测是 **total 443.2 GB / used 297.2 GB / free 146.1 GB**（与 AGENTS 5.2 记的 444 GB 容量对得上）；内存另有其事——当时整机 free 仅 0.94 GB，是探针占着 4.44 GB，与磁盘无关。
## 2026-12-02（任务 C-4 ＋ C-5：`RAG.api.answer()` 从桩变成真实现，并做 k=25 调参与第二发支撑校验；**未接 HTTP、契约仍 0.5.0**）

作者：子对话 C `11a0acd4`（实现）／复核与记录：总汇报者 `5e024a9a`。
本轮只动 **区域 C（`RAG/**`）**：`RAG/answer.py`（新，450 行）、`RAG/emergency.py`（新）、`RAG/generation.py`、`RAG/retrieval.py`、`RAG/config.py`、`RAG/api.py`（360 → 304 行，`answer()` 门面）。**没有新增路由，没有动契约**，自检复跑 **OK，3 接口 / 3 路由**（`/api/ask` 仍在 `OpenAPI/ENDPOINT_QUEUE.md`）。

### C-4＝四层拒答落地（口径来自 §8 第 11/12 条 12-02 拍板）

顺序按拍板写死：**先判急症 → 省钱粗筛 → 生成 → 解析 `NO_EVIDENCE` → 相关度降级**。实现顺序重要，因为「突然胸口压着一样疼还出冷汗」在 k=5 下会被判 `NO_EVIDENCE`，若先拒答再判急症，急症问句会得到一句冷冰冰的"语料中未找到相关内容"。

- 急症词表 `RAG/emergency.py`：**44 条**，`validate_terms()` 返回 `[]`（无重复、无非法），新增条目含 过量服用／安眠药／农药／鼠药／纽扣电池／心梗／心肌梗塞。⚠ 「120」仍**不在**词表且实测不触发（纯数字会误伤"一次吃120片？"之外的计量问句）。
- 省钱粗筛 `ANSWER_SIM_GATE=0.60` 只作**不调模型**的闸门，**不作判据**（依据＝§8-11 实测：最近一条 OOD 问句 top1 距离 0.2065，比 65.2% 的 rank1 命中题还近）。
- `parse_refusal` 按 12-02 探针修正走**宽松匹配**（剥离尾部引用括注后等值，或整段含该标记），不用 `startswith`；`REFUSAL_WORDS`（`RAG/answer.py:422`）我逐行读过——**只用来往 `issues` 里追加一条，绝不参与判定**，符合"措辞不当判据"的裁定。
- 相关度降级 `ANSWER_CAVEAT_BELOW=0.70` → `caveat="low_confidence"`。

### C-5＝k 提到 25 ＋ 第二发「支撑校验」＋ Prompt 预算重标

起因：用户裁定「宁拒答，不错答，**拒答召回 ≥70%**」为首要原则，并把我提的 k=30 砍到 **25**。

- `ANSWER_K_DEFAULT` 5 → **10**、`ANSWER_MAX_K` 10 → **25**（都可由 `RAG_DEMO_ANSWER_K` / `..._MAX_K` 覆盖）。
- 预算三档实测扫描（1,000 题、每段封顶、按 0.67 tok/字真值折算，字→token 真值由 120 题 `prompt_eval_count` 量出，替掉我原先 0.647 的估算）：`2,600/220` 只能塞满 **435/1000** 题；`4,600/140` 全塞满、max 2,565 tok；**`5,200/160` 全塞满、max 2,876 tok＝70% ctx、3,334 段被裁断**＝采用档；`6,100/220` 到 3,487 tok＝85%，加了第二发调用后不安全，弃。
- 第二发支撑校验（`ANSWER_VERIFY_ENABLED=True`，`num_predict=8`）：把候选答案附在同一个 Prompt 后再问一次，判 `SUPPORTED / UNSUPPORTED / UNPARSED`，`UNSUPPORTED` → 新 `refuse_reason="unsupported_by_evidence"`（**第 6 个取值，B 接 `/api/ask` 时要进契约 enum**）。响应新增 `verification{ran,verdict,wall_ms,prompt_tokens}` 与 `usage{draft_prompt_tokens,draft_eval_tokens,verify_prompt_tokens,ctx_limit}` 两个键。

### 我独立复算出的数字（不采信子对话回传）

- 全量 dev 分桶（`n_results=30` 离线切名次，不重跑 embedding）：rank1 **287**／2–5 118／6–10 34／11–15 16／16–20 15／21–25 12／26–30 10，**金标不在 top-25＝518**。hit@25 与既有 hit@20 470 → **481–482** 一致。
- 配对 k20 → k25：**可用答案 6 → 9（净 +3、零下降）**，所以 25 是"只赚不亏"的取值。
- C-5 自己那 120 题复跑：`refused_pct 21.7`（`model_no_evidence` 8／`unsupported_by_evidence` 15／`low_similarity_gate` 3）；校验调用 wall **中位 691 ms**；draft prompt 中位 1,605／max 2,860 tok，verify prompt max 2,903 tok（低于我设的 3,200 闸门）；**截断 0 次**；warm `total_ms` 中位 2,901 ms。
- **r1 桶零误杀**（24 SUPPORTED／0 UNSUPPORTED），逐条读下来确证的误杀只有 qid 719（把引用段原文照抄被判无据）；qid 409（编出"对生物碱过敏者禁用"）、754（眼眶→颅骨跨解剖迁移）属**该抓**。
- ⚠ **一次串档事故，责任在我**：任务书里的校验措辞我抄的是 `k25_paired.py` 那版，而不是产出「35 道 UNSUPPORTED」的 `k25_probe.py` 那版。落地后实测**只拦下 15 道**（`looser_than_probe=17、stricter_than_probe=0`＝只松不严）。已在探针里核对，今后带判据性质的 prompt 串一律标"出处脚本＋行号"再进任务书。
- ⚠ 遗留缺陷（下次任务要修）：**3 道题把 `NO_EVIDENCE` 漏显示成答案**（qid 343／546／33）；**113 道"作答"里 19 道（16.8%）其实是长拒答**，`REFUSE_RESIDUE_MAX=20` 挡不住，判据不能只看长度。

### 同日「拒答召回 ≥70%」这条线上的判据实测（探针在我这边跑，未进仓库）

- **单一距离阈值与语义 coverage 都已否证**：bge-m3 余弦、以及"答案 4-gram 在注入段落里的字面/语义覆盖度"，六个名次桶的分布**重叠且反向**（miss 中位 0.39 > r1 0.35），θ=0.45 会全拒；语义 coverage 还多花 16.6 ms/段 ≈ 415 ms/题。稠密向量的绝对值**两次证明不可标定**。
- 不接 rerank 的最优组合（120 题分层加权投影）：`cov<0.10 ∪ (top1<0.75 ∧ cov<0.20)` → **拒答召回 75.3%／R_reach 68.6%／r1 误杀 16.0%／全库交付 47.3%**；兑换率≈**每 +1pp 拒答换 −0.47pp 可及召回**。
- rerank 已落地为**环境件**（非仓库件）：`bge-reranker-v2-m3` int8 ONNX，570,727,094 B，SHA256 与 HF registry 一致，走 `hf-mirror.com`（huggingface.co 直连超时），**零新增 pip**（现成 `onnxruntime 1.19.2` + `tokenizers 0.22.2`）；⚠ 本机 onnxruntime **只有 CPU EP**，Ollama 0.40.19 **无 `/api/rerank`**（404）。权重落 `D:\Cache\RAG_Demo\reranker\bge-reranker-v2-m3-int8\`。
- 一级池天花板（全量 1,000 题实测）：金标在池率 top-25 482／top-100 548／**top-200 587**／top-400 627 ⇒ 池 200 时"可救"＝**105 题**。
- 120 题联合样本实测：**纯重排 482 → 514（+3.2pp）**，且有 **5 道题的金标被重排挤出 top-25**（qid 27／602／389／949／68）；改成"只补不排"是 **525（+4.3pp）** 零挤出。延迟中位 **12.8 s/题**（p95 18.6／max 26.6，纯 CPU）。
- ⚠ **我撤回上一轮那句「θ≈2.2 单独就能到 70%」**：那是 v2 每组只有 10 题、且 far 组挑的是极端题。120 题重算，**"仅 rerank<2.2"的拒答召回只有 51.4%**——因为真实不可达集里含 105 道"金标在池内但排不进 top-25"的题，其 rerank 最高分中位 2.03，与可达组的 3.40 大幅重叠。方向成立（rerank 是四个信号里唯一在不可达桶单峰靠后的），幅度当时被我说过头。
- 组合前沿（≥70% 线，同一批 120 题）：`rerank<1.8 ∪ cov<0.12` → **72.8%／R_reach 77.9%／r1 误杀 8.0%／交付 53.3%**；叠加校验层 `rerank<2.4 ∪ cov<0.10 ∪ 校验` → 78.8%／72.2%／8.0%／48.0%。校验层**建议保留**：它抓的是"金标在场但答案编内容"这一类（qid 409 为实证），且叠加后交付只从 48.4% 掉到 48.0%，近乎零成本。

### 待办与在途

- **在途**：全量 1,000 题 pool-200 重排打分探针（pid 21488，脚本 `$SCRATCH\rerank_full1000.py`，产物 `D:\Cache\RAG_Demo\rerank_probe\full1000_rows.jsonl`）——这次**存完整 200 维分数向量**，为的是"20 槽 cosine ＋ 5 槽 rerank"这类配额方案能离线切，不必再烧一次 CPU。跑完定注入策略，然后才写 **C-6** 任务书。
- **未动**：`Flask/` 零改动、契约 0.5.0 不变、`Web/` 零改动。`/api/ask` 等 C-6 收口后再按 0.6.0 派 B（须带 `emergency`／`refused`／`caveat`／`verification`／`usage` 与第 6 个 `refuse_reason` 取值）。

### 2026-12-02（新增 `docs/PARAM_CHANGELOG.md`＝参数变更台账；白名单登记 ＋ 两条新约束）

**登记（按第 10 节"新建 docs 文件必须由总汇报者登记"）**：文件 `docs/PARAM_CHANGELOG.md`，创建人与维护人＝总汇报者 `5e024a9a`，用途＝把**带判据或预算含义的参数改动**记成固定七列表（时间｜参数名｜改动前数据｜改动后数据｜是否改善｜改善值｜值不值得），一行一次改动，只追加不删改。现收录 **20 行**，含 6 条「不值得／否证」的负面结论（深取、清洗开关、语义 coverage、百分制展示、子块 append、词面混合路），这半边是本台账的主要用处。

**同步改了规则的三处**：① `tools/check_contract.py:DOCS_WHITELIST` 加入该文件名（否则自检 FAIL，白名单制要求"改那一行＋在此留一行"两步齐全）；② `AGENTS.md` 第 6 节新增两条硬约束——「参数改动必须进台账」（无实测数字不许填，写「未测，待探针」；缺记录视为改动未完成；自检只校验白名单、**不校验行内容**，靠人查）与「分数一律不许带绝对语义」（重排分实测是未归一化 logits，范围 −11.03～+8.90、**80.8% 为负**；cosine `score` 亦可为负；前端禁百分比，只给名次或三档标签；阈值绑 collection＋embedding＋reranker＋池深＋temperature）；③ 第 10 节白名单那句补上第三个文件。

**本轮记进台账的两条新事实（探针 `rrf_signal_probe.py`／`rrf_fix.py`，n=473 题，产物全在 `D:\Cache\RAG_Demo\rerank_probe\`）**：注入策略上 **RRF k=30 优于纯重排与手调配额**（命中 238 vs cos25 的 223，且只丢 2 道 cos25 原有命中；纯重排同样 238 但丢 6；配额 10cos+15rr 是 239 丢 3，差 1 题属噪声）——顺带更正我上轮的猜测：**"20+5 配额"是错的**，20+5 只有 227，方向是 rerank 名额越多越好。判据信号上 **题内归一化完胜绝对分**：池内 softmax 最高概率 `p1` 对"金标能否进注入集"AUC **0.865**，绝对分 `rerank_best` 只有 **0.777**；同样打到 70% 拒答召回，误杀 **29.5% → 16.5%**。故"归一化"该做在判据、不该做在展示。

**一处我自己的实现错误，当场作废并重算**：第一版 `rrf()` 把"池内下标"当成了"重排名次"（`for i in order` 取 `pool[i]` 却用 `i` 当 rank），等于两路都用 cosine 序，输出与 cos25 逐题相同（200/200 重叠、命中 220＝原样）。发现依据＝结果过分干净（三个不同 k 全给同一命中数），改 `enumerate(order)` 后才是上表的数。教训已并进记忆条目：探针出现"零差异"要先怀疑自己接线。

**未动**：`RAG/`、`Flask/`、`Web/` 代码零改动，契约仍 0.5.0。全量 1,000 题重排打分探针仍在跑（pid 21488，约 23:15 收数），届时补齐台账最后那行「未测，待探针」。

### 2026-12-02 23:55（两支探针收数 ⇒ 注入策略与拒答判据**定案**，n=767 候选数字全部作废）

**收数**：① 全量 dev 重排打分探针 pid 21488，**1000/1000 题、217 分钟、中位 12.8 s/题**（23:22:44 完），产物 `rerank_probe\full1000_rows.jsonl`＝每题**完整 200 维重排分向量**（0 坏行、qid 无重复）；② 免费余弦形状探针 pid 8204，**1000/1000 题、59 秒、中位 33 ms/题**（23:24:41 完），产物 `rerank_probe\cos200_scores.jsonl`，与缓存的 `pool200_orders.json` **逐位一致 1000/1000**（这一步是必要的：它证明离线切池深与离线切配比用的是同一批候选，否则两张表不可比）。两支探针均已退出，**后台进程归零**，CPU 空闲。

**定案一＝注入策略 RRF k=30（25 槽）**：n=1000 复算把候选期的数字整体抬了一档但结论未变——cos25 **482**／rr25 515（丢 **15**）／配额 10+15 **518**（丢 7）／配额 20+5 504（丢 4）／**RRF k=30＝517（只丢 2）**，k∈[4,30] 全稳，一级池内上限 587。518 与 517 差 1 题＝0.1pp，在 ±0.2pp 噪声带内**不可分辨**，所以选型依据仍是"损失面最小＋免配额旋钮＋只吃名次"。**候选期那批 n=473/n=767 数字（223/238/380/404/406）就此作废**，别再引用。

**定案二＝拒答判据用题内量 `p1`**：AUC `p1` **0.836** ＞ `best−中位` 0.829 ＞ `z_best` 0.802 ＞ 绝对分 0.768 ＞ 免费 `top1_score` 0.685；打到拒答召回 70% 的误杀 **18.8%**（绝对分 31.3%、免费余弦 41.0%）。跨半迁移＝误杀稳（17.8%/18.6%）、拒答率有 ±6pp 抖动 ⇒ **验收按带宽判，不要求精确 70%**。

**新事实（本轮最有价值的一条）＝重排买的是"注入召回"，不是"判别力"**：免费余弦题内量的判别力几乎追平重排（`best−中位` over cos200 AUC **0.832** vs 重排 `p1` 0.836；τ 扫描 softmax 在 τ=0.02→0.821、0.05→0.831、0.1~0.2→0.832 饱和，**自归一化 τ=pool_std×k 反而更差 0.696~0.751**）。两者真正的差距在可及上限：免费路 482 vs 重排 pool-100 506／pool-200 517。据此**否掉了"免费闸先拒一批→余下才重排"的级联**：最优档 stage1 拒 20% 只把误杀从 19.4% 压到 18.2%、交付 +6 题、重排 CPU 1.78→1.42 h，而 stage1≥30% 立即反转（误杀 20.2%）；省的 0.36 h 不值多维护一个同样绑库绑模型的阈值，**且"省延迟"这个理由根本不成立**——只有被拒的题省得下重排。

**三条路的最终对照**（都打到拒答召回 70%，端到端＝重排＋生成 0.93 s＋warm 检索 0.28 s）：无重排＝可及 482／误杀 21.4%／**交付 37.9%**／**1.21 s**；**pool-100＝506／19.4%／40.8%／7.61 s**；pool-200＝517／18.8%／**42.0%**／**14.01 s**。**边际兑换率：无→100 每 1pp 交付花 2.21 s，100→200 花 5.33 s（翻倍）⇒ 拐点在 pool-100**，我倾向 100，但延迟 vs 交付属产品取舍，**已上抛用户点头，未自行写进任务书**。⚠ `p1` 阈值与池深**绑死**（pool 50→0.219、75→0.175、100→0.155、150→0.126、200→0.110，单调），换档必换阈值；pool-100 的 6.4 s 是线性外推**未单独实测**，落地后要第一件事实测回传。

**`ANSWER_SIM_GATE=0.60` 实测惰性**：全量 dev 只拦 **11/1000＝1.1%**（不可及 9、误杀 2）⇒ **保留为 OOD 保护，禁止计入拒答层**；`p1 ∪ top1<0.60` 比 `p1` 单用只 +0.8pp。Prompt 预算按落地值 `ANSWER_PASSAGE_MAX_CHARS=160` 复算：rrf30 中位 **2,076** 字／max **3,785**／超 5,200 预算者 **0%**／最坏 **62% ctx** ⇒ `ANSWER_MAX_K=25` 与 `ANSWER_PROMPT_MAX_CHARS` **都不动**，"30 槽最坏 83% ctx"那句作废（另一套更宽的并集口径）。

**同步落盘的三处**：① `docs/PARAM_CHANGELOG.md` 那行「未测，待探针」**已补齐并扩成 5 行**（RRF 定案／池深 200→100／判据换 `p1`＋免费闸定位／级联不采纳／槽位与预算复核），台账 **20 → 24 行、0 行待探针**；② `AGENTS.md` §8 第 17 条整条重写为 n=1000 口径，标题从"剩两个岔口等拍板"改为"**只剩重排池深一档等点头**"；③ 任务书 `D:\Cache\RAG_Demo\C6_TASKBOOK_draft.md` 定稿待派（§5 三个待定项已解决两个，第三个＝池深留空待填）。**代码零改动**：`RAG/`、`Flask/`、`Web/` 未动，契约仍 **0.5.0**，自检复跑 **OK，3 接口／3 路由**。

### 2026-12-03 00:3x（池深由用户拍板＝100；headroom 分解证明**融合层已到头**，两个提案当场关闭）

**用户裁定**：重排池深 `RERANK_POOL=100`（配套拒答阈值 `ANSWER_REFUSE_P1_BELOW=0.1546`）。依据是边际兑换率——无重排→pool-100 每 1pp 交付花 2.21 s，pool-100→200 涨到 5.33 s（翻倍），拐点在 100；代价＝少 12 题交付（−1.2pp）、多 1 题误杀。至此 §8 第 17 条**四条全部定案**，C-6 任务书 `D:\Cache\RAG_Demo\C6_TASKBOOK_draft.md` 已从"定稿待派"转为**可派**。

**用户追问「还有什么策略比 RRF 改善更多」⇒ 做了一次 headroom 分解（离线、零 GPU、零改代码）**。脚本 `$SCRATCH\{headroom_probe,headroom_addendum,maxlen_exposure}.py`，产物 `D:\Cache\RAG_Demo\rerank_probe\headroom_summary.json`，n=1000：

| 池深 | 池内上限（oracle 选择器） | RRF30-25 | 选择器效率 | 融合层可改善 | 重排质量可改善 |
|---|---|---|---|---|---|
| **100（选定）** | **548** | **506** | **92.3%** | **10 题＝1.0pp** | 39 题＝3.9pp |
| 200（弃） | 587 | 517 | 88.1% | 11 题＝1.1pp | 72 题＝7.2pp |

- **"融合层可改善"＝金标已被重排排进自己 top-25、却被 RRF 挤出 25 槽的题数**，这就是加权 RRF／LTR／学习式组合器／再扫一遍 k 的**全部**可触达空间。叠加"k∈[4,30] 全扫只差 2 题"这条既有事实 ⇒ **融合函数形状在这份数据上不敏感，该层已榨干**，提案关闭。
- 附带事实（写进 C-6 任务书免得实现方"修好"一个不是 bug 的东西）：pool-100 上**纯重排 rr25＝509 反超 RRF30＝506**（3 题＝落在"1~3 题不可分辨"里），但 rr25 **丢 9 道 cos25 原有命中、RRF 只丢 2** ⇒ 选 RRF 的理由始终是**损失面最小**，不是命中数。
- **`RERANK_MAX_LEN` 192→384 关闭**：池内 8.71% 的段超 192 字（gold 12.04% vs non-gold 8.69%，偏置仅 1.39×），而 39 道"重排质量失败"题里金标确实被截断的只有 **4 题＝0.4pp**，低于噪声带（±0.2pp＝2 题），却要付约 2× 重排时间。
- **加深一级池 200→400 暂不做**：ceiling 548→587 涨 39 题，RRF 只兑现 11 题＝**边际转化率 28%**，而重排成本线性翻倍（pool-400 ≈25.6 s/题）。
- ⚠ **公开更正一条自己的错**：我先用 `rerank_probe/pid_lens_full.json` 算出"池内 8.96% 超 192 字、gold 偏置 1.67×"，随后发现该文件**只覆盖池内 pid 的 39.2%**（37,629／83,811）⇒ 那两个数作废，权威值以 `data/meta/chunks.sqlite3` 的 `text_len`（**只读** `mode=ro` URI、单遍扫 960,526 行约 3 s、`pid` 无索引故不可 `IN (...)` 批查）为准＝**8.71%／1.39×**。

**尚未量、且比融合层大得多的两块（下一步探针候选，均未开工）**：① **413 题＝41.3% 的金标根本不在 cos top-200**，只有召回侧能碰——BM25 混合上限已量 33 题＝3.3pp（要新建 FTS 索引＝写 `data/`，属上抛项），**查询扩展／多查询并集／HyDE 是唯一未量、又正打在这 413 题上的杠杆**，探针约 15 min（只需判"金标是否进 top-200"，不用重排）；② ceiling@400 未知，要一次 depth-400 纯检索约 5 min（`query_ms` 中位 32.8 ms／p90 71.6 @depth200）。换或微调 embedding 属另一项目规模（`torch` 未装、重建 96 万库 5 h、`p1` 等阈值全部重标），AGENTS §9 已钉死选型，**不再提议**。

**本轮同步落盘**：`AGENTS.md` §8-17（标题改"四条全部定案"、待定段转已定、新增 headroom 分解与两个未量方向，364 → **379 行**）、`docs/PARAM_CHANGELOG.md`（**追加 3 行**：融合层关闭／`max_len` 关闭／加深池暂不做，台账 24 → **27 行**、0 行待探针；⚠ 追加过程中我一度误删了 12-02 那行"注入槽位复核"，**已当场还原并复核**）、`D:\Cache\RAG_Demo\C6_TASKBOOK_draft.md`（§2 填死 pool=100 与 0.1546、新增"rr25 会反超属预期"与"`max_len` 别顺手调大"两条、§4 验收新增"实测 pool-100 重排秒数，偏离 6.4 s 外推值 >±20% 即回传"、§5(c) 转已定）。

**代码零改动**（`RAG/`、`Flask/`、`Web/` 均未触碰），契约仍 **0.5.0**，自检复跑 **OK，3 接口 / 3 路由**，`docs/` 全部在册。

### 2026-12-02 当日总结（收工口径；用户点名补写，落笔时刻 2026-12-03 00:5x，含 00:3x 的收尾动作）

**一、当日交付（代码，均已复核）**

- **C-4／C-5：`RAG.api.answer()` 从桩变真实现**。四层拒答落地（急症 → `ANSWER_SIM_GATE` 省钱粗闸 → 模型 `NO_EVIDENCE` → 第二发支撑校验 `refuse_reason=unsupported_by_evidence`），`ANSWER_K_DEFAULT=10`／`ANSWER_MAX_K=25`／预算 `5200`/`160`／`ANSWER_VERIFY_ENABLED=True`／急症词表 44 条。新增 `RAG/answer.py`（455 行）、`RAG/emergency.py`（125 行），`RAG/api.py` 360 → 307 行。
- **契约 0.4.0 → 0.5.0（BREAKING）**：`POST /api/index/rebuild` 新增**必填** `confirm="DROP_INDEX"`（缺失/值不符 → 400 `confirmation_required`；非字符串 → 400 `invalid_field_type`；**不透传给 C**）。三处版本号同步。区域 A 跟进＝任务 A-5（口令只在 `Web/js/api.js:22` 定义一处、`window.prompt` 逐字比对、错口令零副作用）。
- **由此立下一条验收红线**：同类写接口**禁止用"真跑一次成功的 ingest"验正例**（一次成功返回即整体覆写 96 万行 `data/meta`）；正例只能 `test_client()` + monkeypatch `RAG.api.ingest`。

**二、当日交付（环境件与治理）**

- **重排模型落地（环境件，不进仓库）**：`bge-reranker-v2-m3` int8 ONNX → `D:\Cache\RAG_Demo\reranker\bge-reranker-v2-m3-int8\`（`model_int8.onnx` 570,727,094 B ＋ `tokenizer.json` 17,082,900 B，SHA256 与 HF registry 一致）。走 `hf-mirror.com`（huggingface.co 直连超时），**零新增 pip**（复用现成 `onnxruntime 1.19.2` ＋ `tokenizers 0.22.2`）。三条硬事实：本机 onnxruntime **只有 CPU EP**；Ollama 0.40.19 **无 `/api/rerank`**（实测 404）；重排 pool-200 中位 **12.5～12.8 s/题** ⇒ 只能按需重排，不进默认检索路。
- **`docs/` 白名单制**（用户拍板）：`tools/check_contract.py:DOCS_WHITELIST` 现登记 `API_CHANGELOG.md`／`RETRIEVAL_SPEC.md`／`PARAM_CHANGELOG.md`；未登记文件出现在 `docs/` 即自检 FAIL（双向实测过）。白名单内文件任何被授权的会话都可**追加**，但不得删改他人段落；新建文件必须由总汇报者登记。
- **新建 `docs/PARAM_CHANGELOG.md`**（用户指定七列规格：时间｜参数名｜改动前数据｜改动后数据｜是否改善｜改善值｜值不值得），配套闸门 `check_param_ledger()`——**只查结构不查数字**（表头七列、每数据行恰好七格、时间与参数名非空、统计「未测，待探针」行数；双向实测：塞坏行 → FAIL 并指到行号）。收工时台账 **27 行、0 行待探针**。
- **AGENTS §6 新增两条硬约束**：① 带判据/预算含义的参数改动必须进台账；② **分数一律不许带绝对语义**（`score=1-distance` 可为负；重排分实测是未归一化 logits，范围 −11.03～+8.90、80.8% 为负），前端禁止渲染成百分比或"相关概率"，阈值绑「collection＋embedding＋reranker＋池深＋temperature」。

**三、当日实测数字（全部 n=1000 全量 dev，离线复算自已落盘的分数向量）**

- **首要原则由用户裁定**：「宁拒答不错答，**拒答召回 ≥70%**」。
- **注入策略定案＝RRF k=30、25 槽**：cos25 482／rr25 515（丢 15）／配额 10+15 518（丢 7）／20+5 504／**RRF30 517（只丢 2）**，k∈[4,30] 均 515~517，池内 oracle 上限 587。
- **拒答判据定案＝题内 softmax `p1`**：AUC **0.836** ＞ `best−中位` 0.829 ＞ `z_best` 0.802 ＞ 绝对分 0.768 ＞ 免费 `top1_score` 0.685；打到 70% 拒答的误杀 18.8%（pool 200）／19.4%（pool 100）vs 绝对分 31.3%。归一化**只做在判据上、不做在展示上**（百分制与 Platt 标定均否）。
- **免费余弦判据只当粗筛**：AUC 0.832 已追平重排，但可及上限只有 482 ⇒ **重排买的是注入召回，不是判别力**（这句话要进代码注释）。`ANSWER_SIM_GATE=0.60` 在 dev 上**近乎惰性**（只拦 11/1000＝1.1%），保留为 OOD 保护、**禁止计入拒答层**。
- **级联闸已量、不采纳**：最优档 stage1 拒 20% ⇒ 误杀 18.2%／交付 41.4%／CPU 1.78→1.42 h，但 stage1≥30% 立即反转；省延迟不成立（只有被拒的题省得下重排）。
- **Prompt 预算不必动**：rrf30 注入中位 2,076 字／max 3,785，超 5,200 预算者 **0%**，最坏 62% ctx。
- **12-03 00:3x 追加（用户拍板池深＝100 后做的 headroom 分解）**：池内 oracle 上限 **548@100**／587@200，RRF 效率 **92.3%**；**融合层可改善仅 10 题＝1.0pp**（加权 RRF／LTR／再扫 k 的全部天花板，叠加 k 扫描只差 2 题 ⇒ 该层关闭）；`RERANK_MAX_LEN` 192→384 上限 **4 题＝0.4pp**（低于噪声带，关闭）；加深池 200→400 的**边际转化率仅 28%** 而成本翻倍（暂不做）。**尚未量、且比融合层大得多的两块**：413 题＝41.3% 金标不在 cos top-200（查询扩展／HyDE 未量，探针约 15 min；BM25 混合上限已量 33 题＝3.3pp 且要新建 FTS 索引），以及 39 题＝3.9pp 的重排质量失败（换更强 reranker，增益未量且要下载＝上抛）。

**四、当日公开更正（我自己的错，逐条留痕）**

1. `rrf()` 第一版把**池内下标当成重排名次**，导致融合结果恒等于 cos25 ⇒ 第一版结论作废（错误特征＝与 cos25 重叠 25/25、命中数逐题全同）。
2. `full1000_rows.jsonl` 的 `cos_top1` 字段存的是 **pid 不是分数**，我误用过一次；另建 `top1_score.json`（源＝`eval_full`，与 `pool[0]` 交叉核对 767/767 一致）。
3. prompt 长度复算一度用 `CAP=140`，与落地值 `ANSWER_PASSAGE_MAX_CHARS=160` 不符 ⇒ 已按 160 全部重算。
4. 重排 **32.4 s/题** 作废（v1 因超时丢光 rows），实测 **12.5～12.8 s/题**（`max_len` 256→192 后）。
5. 「θ≈2.2 能给到 70% 拒答召回」**撤回**（120 题只有 51.4%；不可达题 med 2.03 与可达 3.40 重叠）。
6. **「配额 20cos+5rr」作废**（n=1000 只有 504，方向是重排名额越多越好）；**「30 槽并集最坏 83% ctx」作废**（另一套更宽的并集口径；25 槽实测最坏 62% ctx）。
7. **串档事故**：C-5 任务书里我抄了另一版校验措辞（出自 `k25_paired.py`），落地后拦下 **15** 道而非 35 道（只松不严）。⇒ 立规矩：**带判据性质的 prompt 字符串进任务书必须标"出处脚本＋行号"**。
8. **12-03 00:3x 两条**：① `rerank_probe/pid_lens_full.json` 只覆盖池内 pid 的 **39.2%**（37,629／83,811），据此算出的"池内 8.96% 超 192 字、gold 偏置 1.67×"**作废**，权威值＝**8.71%／1.39×**（只读 `data/meta/chunks.sqlite3` 的 `text_len` 全表扫 960,526 行 ≈3 s；`pid` 无索引故不可 `IN (...)` 批查）；② 往 `docs/PARAM_CHANGELOG.md` 追加 3 行时**误删了 12-02 那行"注入槽位 `ANSWER_MAX_K=25` 复核"**，当场还原并复核（台账 27 行、自检 OK）⇒ 立规矩：**追加台账用"锚点行前插入"或临时文件 `cat >>` 核对字节 delta，不用整行替换**。

**五、收工状态（可交接）**

- **代码**：12-03 凌晨那轮（池深拍板＋headroom 分解）**零代码改动**，只动 `AGENTS.md`（364 → **380 行**：§8-17 重写 ＋ §1 新增一条收工状态更新）、`docs/PARAM_CHANGELOG.md`（24 → **27 行**）、`docs/API_CHANGELOG.md` 与本节；`RAG/`／`Flask/`／`Web/` 均未触碰。
- **契约**：仍 **0.5.0**，自检复跑 **OK，3 接口 / 3 路由**，`docs/` 全部在册。
- **服务与进程**：Flask **已停**（8090 无监听）；12-02 两支探针进程（pid 21488／8204）均已收数退出；Ollama `serve` 保留（托盘 App 所起，属机器运行时）。⚠ 四处开机自启入口均未注册 ⇒ 重启后需手动起，每次开工先探 `/api/version`。
- **库**：现役 `data/index`＝`medical_full`（960,526 × 1024，cosine，`ef_search=400`，6.17 GiB），`data/meta/build.json` mtime **12-01 18:43:26** 未变；基线对 `data/index_10k`+`data/meta_10k` 随时可切回。
- **在途一件**：**任务 C-6 已于 12-03 00:3x 派给 C `11a0acd4`**（`callbackMode:"supervise"`，任务书 `D:\Cache\RAG_Demo\C6_TASKBOOK_draft.md` 已定稿，池深 100／阈值 0.1546 填死，含 6 条验收红线与两个"不是 bug"的预期现象）。**在途期间不派第二个子对话**（AGENTS §9 不并发）。
- **明日排队（单线）**：C-6 复核（8 条判据见交接文档 §5.1）→ B `POST /api/ask`（契约 **0.6.0**，须带 `emergency`/`refused`/`caveat`/`verification`/`usage` 与第 6 个 `refuse_reason` 取值 `unsupported_by_evidence`；⚠ 版本号三处同步，第三处 `RAG/config.py:CONTRACT_VERSION_FALLBACK` 最易漏且漏了不报错只产脏数据）→ A 用户页答案化。两个待点头的探针（查询扩展上限 ≈15 min／ceiling@400 ≈5 min）排在 C-6 复核之后，**延迟类验收期间不得并行跑探针**（会抢 CPU 把秒数打脏）。
- **交接文档已升级**：`D:\Cache\RAG_Demo\HANDOFF_2026-12-02.md`（**2026-12-03 00:4x 版**，§5＝明日步骤与待修问题清单，§5.6＝"不是 bug"清单，§7＝作废数字）。切换模型接手请先读它，再读 `AGENTS.md`。

### 2026-12-03 00:40（用户叫停 ⇒ C-6 打断；**C 查出我的 `p1` 阈值口径不可在线复现**，公开更正第 11 条）

**一、暂停动作**：用户 00:3x 指令「先暂停吧，已跑数据分盘保存，以便明天早上继续跑」。已对 C `11a0acd4` 执行 `stop_chat_session` → **`status:"interrupted"`**（无排队轮次被取消）。**C 的会话上下文未丢**，明早发一条"从被打断处继续"即可接上，不重发任务书。

**二、仓库实测状态（我自己查的，不是它的回传）**：`RAG/rerank.py` **新建 211 行**（含 `available()`／`model_paths()`／`score_pairs()`／`fuse()`／`p1_of()`）；`RAG/config.py` 155 → **196 行**（8 个新键齐＋`RERANK_THREADS=14`，注释逐字引用了我的探针数字与"rr25 反超属预期、别改成纯重排"的告诫 ⇒ 它读的是任务书正文而非我的消息摘要）；`RAG/answer.py` 455 → **588 行**（`_select()` 已实现 RRF＋**显式降级**：`info["mode"]`＝`"rrf"`/`"cos"` 带 `error`；新增 `REASON_LOW_P1="low_rerank_p1"` 作第 2.5 层）；`RAG/api.py` 未动。**import 全绿**（`RAG.api`/`answer`/`rerank` 合计 0.46 s，`sys.modules` 实测**无顶层 `chromadb`/`onnxruntime`/`tokenizers` 泄漏**）；自检 **OK，3 接口／3 路由**（未越界接 `/api/ask`）；**`data/meta/` 五个文件 mtime 全停在 12-01 18:43＝未被写**，`data/index/` 只有 `chroma.sqlite3` 因 chromadb 自身 `acquire_write` 变到 00:17、UUID 段目录仍 12-01 13:40 且无新孤儿；仓库内无临时脚本残留（C 的 9 个脚本都在 `D:\Cache\RAG_Demo\c6_accept\`）。⇒ **仓库没坏，缺的是验收证据**（≥30 题分层样本、`RERANK_ENABLED=False` 逐字回归、逐题 `p1` 回传都还没做）。
**已建唯一恢复点（本工程无 git、回退不了，只能往前修或从备份恢复）**：`D:\Cache\RAG_Demo\backup_c6_partial_1203\`＝`RAG/*.py` 全 17 个文件＋C-6 任务书，**235,962 B，00:34 快照**。

**三、公开更正第 11 条（我 12-02／12-03 报给用户的阈值数字口径错了）**：`p1` 阈值 **0.1546（pool 100）／0.1096（pool 200）在线复现不出来**，§8-17 与台账里那两张表（三路对照、池深扫描）的**阈值列与配套误杀/交付数字全部暂标"待 batch=1 重标"**。
- **根因＝int8 onnx 图有 padding 泄漏**：同一对 `(query,passage)` 的分数会随"它被塞进哪一批"而变。C 实测 6 题（`c6_accept/batch_shape.json`）：**用我的批形（pool=200、按长度排序、batch=24）逐字复现我的分数，最大 Δ＝4.8e-05~5.0e-05＝我存盘 round 4 位的舍入** ⇒ 它的接线正确、我的缓存对那把批形忠实；但换成"池深 100、batch=24"的批形，**同一对文本分数最大差 1.07 logit**，top-25 名次一致率只有 2~9/25。机制（`_pad_mechanism.py`）＝单跑 vs 右补到 192 且 mask 正确 Δ＝+0.013~−0.219，mask 全给 1 则 Δ＝−0.72~−1.19 ⇒ **图读了 mask 但没把 pad 完全屏蔽**。
- **我的错在哪**：`pool_depth_sweep.py` 里"池深 100 档"是拿 pool-200 批形的分数**切前 100 维**算的，那不是运行时在池深 100 下会得到的分数 ⇒ 0.1546 与运行时不是同一把尺。**这不是 C 的实现问题，是我的离线口径问题。**
- **修法＝batch=1**（每条按自身长度过图 ⇒ 分数只依赖 `(query,passage,max_len)`，与池深与批组成无关，阈值可在线复现），**且更快**：实测中位 **5.56~5.57 s/题**（n=100）vs 我外推的 6.4 s、vs batch=24@pool200 的 12.5~12.8 s。⇒ **连带 `RERANK_BATCH` 默认要从 24 改成 1**，并在 config 注明原因（属 C 区，随复工下达）。
- **决策影响＝方向不变、数值重标**：池深 100 仍成立（成本更低；batch=1 前 100 题 **RRF 命中 51／cos25 丢 1**，与我离线的 506/1000＝50.6%、丢 2 同量级）；**池内 oracle 上限（548@100／587@200）只依赖余弦序 ⇒ 不受影响**，"融合层可改善仅 10 题＝1.0pp"的结论方向也不受影响，但命中数与 AUC 数值都要用 batch=1 重算。

**四、故意保留的一个后台进程**：pid **5392**＝`_b1_rescore1000.py`（00:27:19 起，14 线程，**batch=1 全量重打分**）。**没杀**，因为它是重标阈值的唯一数据来源，且**增量 append＋flush＋fsync、重启跳过在档 qid**（可续跑），只读 `pool200_orders.json`＋`data/raw/*.tsv`，**不开 Chroma、不写 `data/`**。00:40 实测 `b1_rows.jsonl` **115/1000** 落盘、日志到 100/1000、中位 5.56 s/题、**ETA ≈02:00 自动结束**。要提前停＝`taskkill //F //PID 5392`，明早重跑同一条命令从水位续。⚠ 它跑完前**不要做延迟类验收**（14 线程会污染秒数）。

**五、明早顺序（已写进交接文档 §0）**：① 确认 `b1_rows.jsonl` 满 1000 行 → ② **我离线重标**池深 100 的 `p1` 阈值／AUC／误杀／交付（读 batch=1 分数切前缀，零 GPU） → ③ `RERANK_BATCH` 24→1 → ④ C 复工跑完自己的验收 → ⑤ 我按八条复核 → ⑥ 才派 B（`/api/ask`，0.6.0）。**阈值重标前不派 B**，否则契约里会写进一个复现不出来的判据。

**六、本轮落盘**：`AGENTS.md` §8-17 新增 ⚠⚠ 更正段（380 → **381 行**）；`docs/PARAM_CHANGELOG.md` **追加 1 行**（台账 27 → **28 行**、0 行待探针，闸门复跑 OK）；本文件；`D:\Cache\RAG_Demo\HANDOFF_2026-12-02.md` 升级为 **00:40 暂停点版**（新增 §0 暂停点、§4.11 阈值口径更正含 6 题证据表、§5.1 第 4 条判据由"对表我的离线值"改为"对表 batch=1 重标值"）。**契约仍 0.5.0，`Web/`／`Flask/` 零改动。**


## 2026-12-03 13:1x｜C-8 落地（契约仍 0.5.0，零路由变更）＋ 试卷一 n=100 首卷

**作者：总汇报者 `5e024a9a`**（C-8 实现＝子对话 C `11a0acd4`；本节由我落笔，C 未碰 `docs/`）

### C-8 五项的落盘状态（我逐项对过磁盘，不是转述）

| 项 | 状态 | 实测 |
|---|---|---|
| 1 生成端提示词两条互斥分支 | **已落地，默认开**（`ANSWER_PROMPT_BRANCHING`／`ANSWER_PROMPT_TRUNC_NOTE`，`RAG/answer.py:72-101`、`config.py:213-216`） | r2 同 36 题配对：legacy 拒 21 → branch 拒 23，翻转的正是 qid 3／22（rank1、金标已注入）；主动点缺口 0 → 3 题；长拒答 0、`NO_EVIDENCE` 泄漏 0。**接线修正已核**：`answer.py:646` 改读 `active_system_prompt()`，r1 的 legacy 臂因此作废 |
| 2 修剪层（floor 0.01 ＋ min_keep 8） | **已落地，默认关**（`RAG/rerank.py:205 prune()`、`answer.py:313` 调用点、`config.py:217-219`） | r2 prune 臂同 31 题：注入段数 15 → 12（min 8 兜住）、**金标被修掉 0 题**、拒答 18 → 17；试卷一 100 题 `pruned>0` 题数 **0** ⇒ 默认关在真卷上验证生效 |
| 3 两段取回（省掉为重排白拉的正文） | **不做了——我上一轮的说法作废** | C 的配对 A/B（n=40）中位只省 **8.11 ms**（分相位那版报的 83.6 ms／27% 属相位混淆）；`spin_hypothesis_supported=False`，且长尾在纯检索循环里照样出现 ⇒ 7.3~22.6 s 尾巴与 answer 管线、与 ONNX 线程自旋都无关。另有一处硬矛盾：重排必须吃正文，而正文真源只有 Chroma `documents`（`chunks.sqlite3` 只存偏移），回查原始 TSV＝新增第二套真源，违反 5.3 |
| 4 上下文纯度两量 | **已落地（`RAG/purity.py`），但相关性闸门未跑** | 试卷一：实体密度中位 0.033、通用词占比中位 0.325；词表出处＝40 MB n-gram 扫描＋语料命中 ≥30 次门槛。**闸门没过之前禁止当指标引用**（bigram 离散度那次就是栽在没先跑这一步） |
| 5 重排分数分布进监控 | **已落地**（`usage` 新增 `rr_logit_min/median/max/std`，合计 21 键） | 试卷一中位：min −6.1／median −1.8／max 2.5／std 1.5。**只用于分布漂移监控，禁止渲染成百分比**（AGENTS §6 第 2 条） |

`RAG/api.py` 的 `answer()` 文档串已把返回体写死给 B 用：**`refuse_reason` 七值、`verification.verdict` 五值、`usage` 21 键**——0.6.0 登记时按这三个数封死。自检收工复跑 **OK，3 接口／3 路由**，台账 47 行。

### 试卷一（100 题＝80 分层 dev ＋ 20 手写噪声，`tools/run_exam.py`，产物 `D:\Cache\RAG_Demo\exam\`）

分母写死在执行器里，不许事后替换：**应作答 35／应拒答 50／机器判不了 15**。

| 指标 | 值 | 口径 |
|---|---|---|
| 召回（可及）率 | **45.0%（36/80）** | dev 80 题里金标进本次注入集（15 槽） |
| 拒答率（全体） | **74.0%（74/100）** | 含噪声桶 |
| **拒答召回** | **90.0%（45/50）** | 应拒题里被拒的——**高于 ≥70% 那条线**；其中噪声 18/20、金标不在池 27/30 |
| **误杀率（按标签）** | **48.6%（17/35）** | 应作答却被拒；**含"标签说该答、其实拒得对"的部分**，见下 |
| 交付无支撑率 | **30.8%（8/26）** | 已作答里金标不在注入集 |
| 判不了档 | 15 题里 3 题已作答 | 金标在段内但只支撑部分事实点，机器无标签 |

**误杀拆层（这是本轮最要紧的一条）**：p1 层 8 题＝**22.9%**，与我 n=1,000 离线标定的 21.9% 对上了（在线 p1 与离线锚点最大偏差 **4.5e-07**，79 题逐位吻合）⇒ **阈值这把尺子没问题**；剩下 9 题（25.7pp）全来自离线标定看不见的三层——支撑校验 6／模型自判 2／余弦粗闸 1。**我们一直按"误杀 21.9%"做决策，真跑起来接近它的两倍。**

**根因已定位（不是模型不行）**：6 道被校验层拒的题，草稿**全部**带分支二要求的「依据不足：…」那句；`gap_note_probe.py` 同尺配对（对照 6/6 复现 UNSUPPORTED ⇒ 重建的 prompt 是同一把尺）证明**剥掉那句后 5/6 翻回 SUPPORTED**。⇒ 第 5 层把模型自己的诚实免责声明当成了"这条说法没依据"。修法＝**送校验前剥掉缺口句、显示侧一字不动**，预计收回 5 题/100；不选"关掉分支"，那是用户点名要的透明能力。

**假设被否**：我提的"段落被裁到 160 字导致校验误杀"不成立——被生成侧拒的 8 题里 5 题有截断、中位 1 段，而正常作答的 18 题里 15 题有截断、中位 3 段，方向相反。

**标签自身的错**：3 道"金标不在池却答了"我逐题读了原文，dev171（宫颈粘液栓）／dev659（针灸能说话）／dev720（花粉不能治愈前列腺炎）**答得都对**，其中 dev171 与金标结论一致 ⇒ `expected=refuse` 对"金标不在池"这一桶过严，真实"该拒"只有噪声 20 题，那里是 **18/20＝90%**。

**噪声漏放 2 题**：nz01「今天天气怎么样」p1=0.2823（>0.1573）被答成"各段落对天气描述矛盾"——**分支提示词让 OOD 题也能被'作答'了**，这是新增的对外风险面；nz19「医生说我没事可我还是很担心」p1=0.1666，属健康焦虑，不算纯噪声。

### 运行时两条新事实（今天实测，推翻在册旧数）

1. **冷启动可以超过页面的 120 s 客户端超时**：Flask 起来后第一发 `/api/search` 我等了 **>120 s 页面报超时**，服务端实际在 **13:07:33 完成**（约 200 s）；同一次进程内第二发 **warm 407 ms**（curl 442 ms，命中 10 条、top1＝pid 30000290 即该题金标）。原因不是代码，是**空闲内存**：开卷＋C 的探针之后整机 free 只剩 2.0~2.3 GB，而打开 96 万库需要 ≈4.3 GB ⇒ 交换。AGENTS 里那句"首查 25.7 s"要加限定条件，`Web/js` 的 120 s 超时也偏短。
2. **工作台两处文案已是假话**（`Web/index.html` 硬编，违反 §8-16 那条"带数值/带状态的字符串禁止写死"）：页面「当前阶段」写着 **契约 v0.3.0**（运行时 0.5.0，页头自己显示的就是 0.5.0）＋ **「问答（answer）仍未实现」**（`answer()` 已实现，缺的只是 `/api/ask` 路由）。属区域 A 的文案修正，待派。

### 本轮公开更正（我自己说的错话）

- ❌「两段取回能省端到端约 22%」→ 实测省 **0.8%**（配对 8.11 ms），且实现有循环依赖，**作废**。
- ❌「那 1,945 ms 里一大块是白拉 100 条正文」→ 正文取回只值 **45 ms**，稳态 `search(k=100)` 共 **244 ms**（embed 50／chroma 12／偏移 29／余 177 ms Python 侧）。
- ❌「ONNX 线程池自旋解释长尾」→ `spin_hypothesis_supported=False`，长尾在纯检索里复现。
- ❌ 上一轮我说「修剪层没实现」→ 读到了 C 正在写文件的半成品，`prune()` 存在且已接线（默认关）。


---

## 2026-12-03 14:0x｜B-7 落地：`POST /api/ask` 进契约（**v0.6.0**，非破坏性）＋ 总汇报者 12 发独立验收

**作者**：实现＝区域 B `8f6ef7d1`；复核与落笔＝总汇报者 `5e024a9a`。派发＝AGENTS 第 8 节末「排队顺序」里那条 C-4→C-5→C-6→C-7→C-8→**B**→A 的第六跳，用户 12-03 13:4x 原话「先把功能实现了」＝整链授权。

### 契约与代码

| 项 | 值 |
|---|---|
| `info.version` | 0.5.0 → **0.6.0**（新增一条路径与六个 schema，未改任何既有接口字段＝非破坏性） |
| 三处版本号 | `openapi.yaml:8`（我）／`Flask/config.py:17`（B）／`RAG/config.py:CONTRACT_VERSION_FALLBACK`（我，按 12-01 那条教训先同步）＝**全部 0.6.0** |
| 自检 | **OK，4 接口 / 4 路由**（`/api/health` `/api/index/rebuild` `/api/search` **`/api/ask`**） |
| B 交付 | `Flask/routes/qa.py`（**238 行 / 13,958 B**）、`Flask/app.py` 注册蓝图、`openapi.yaml` 新增 `/api/ask`（:179 起）＋ `AskRequest/AskCitation/AskVerification/AskUsage/AskTimings/AskResponse` 六个 schema |
| 留痕 | `openapi.yaml:179` 五段式注释 `# postAsk \| B: Flask/routes/qa.py:ask()  C: RAG/api.py:answer() \| 2026-12-03 \| 新增 \| …` |

### 总汇报者独立验收（**不是引用 B 的自述**）

脚本 `$SCRATCH\ask_accept_v060.py`，产物 `D:\Cache\RAG_Demo\ask_accept\accept_v060_r1.jsonl`（12 发原始行，轮次后缀 r1，未覆盖任何旧文件）。

**结果：状态码 12/12 符合预期，结构 12/12 全对**——18 个顶层键齐全（含拒答与 `ok=false` 分支）、`usage` **21 键**齐全、`citations[]` 六键逐条相等、`refuse_reason` 落在七值枚举内、`verification.verdict` 五值且**永不为 null**。

| # | 用例 | HTTP | 关键字段（我跑出来的） |
|---|---|---|---|
| c01 | 缺 `question`（只给 `foo`） | 400 | `unknown_field`（B 的 `_parse_body` 先查未知字段，故先报未知而非缺参，口径与 search 一致） |
| c02 | `{"question":"x","top_k":5}` | 400 | `unknown_field: top_k` |
| c03 | `{"question":"   "}` | 400 | `invalid_query`，message 用 C 原文「question 是空串/纯空白…」 |
| c04 | `k=99` | 400 | `invalid_query`，「k=99 超过问答注入上限 25」 |
| c05 | 「中医正骨的方法」（同进程首发） | 200 | `refused=false`、`verdict=SUPPORTED`、15 citations、`total_ms` **9,210** |
| c06 | 同题（warm） | 200 | `refused=false`、SUPPORTED、`search 29.52 / rerank 7,308 / generate 1,480 ms`，**`p1=0.690989998331746`** |
| c07 | 「劳动仲裁申请书怎么写」 | 200 | **`refused=true` 走 200**、`reason=low_rerank_p1`、`p1=0.101916`、`verdict=not_called`、total 2,336 ms |
| c08 | 「帮我写一首关于秋天的诗」 | 200 | `refused=true`、`reason=low_similarity_gate`、`usage.rerank_mode=null`、`p1=null`、total **450 ms**（粗闸连重排都不跑＝省钱路径实证） |
| c09 | `collection` 不存在 | **200** | `ok=false`、`reason=no_results`、`k=0`、0 citations（不是 404/500） |
| c10 | 「突然胸口压着一样疼还出冷汗怎么办」 | 200 | **`emergency=true` 且 `refused=true`**、`reason=low_rerank_p1`、`p1=0.0341` |
| c11 | 「高血压患者可以吃巧克力吗，顺便推荐一部电影」 | 200 | `refused=true`、`reason=model_no_evidence`、`p1=0.7199`（过闸后模型自判）、total 9,267 ms |
| c12 | **非法 UTF-8 请求体**（同句 GBK 字节） | 200 | `question` 回显成 U+FFFD 乱码、`refused=true reason=low_similarity_gate` |

### 三条要记住的结论

1. **急症排在拒答之前，运行时实证成立**（c10）：急症题被 `p1` 层拒答的同时 `emergency` 仍为 true，且 B 把三键也带进了 503/500 的 `detail`（`_emergency_detail()`，只增键不覆盖）。AGENTS 第 8 节第 12 条那条顺序要求至此闭环到 HTTP 层。
2. **延迟落点**：warm 整链 **9.0 s/题**（重排占 81%），粗闸拦下 **450 ms**，`p1` 层 **2.3~5.3 s**，模型自判 **9.3 s**。客户端超时按契约 description 建议 **≥240 s**。⚠ 本轮跑时整机空闲内存只有 **2.43 GB**，重排 7,308 ms 比 C 在线的 5,402 ms 高 **35%**——与 §7「冷启动的内存前提」同因，**延迟数只在同内存条件下可比**。
3. **c05 冷启动只有 9.2 s、不是 48.6 s**：因为 Flask（pid 6160）已被 B 的验收 warm 过，chroma 与 reranker 都在内存里。B 报的 48.6 s 是它自己那次重启后的真冷启动，两个数都对，**前提不同**，别混用。

### 新发现的运行时事实（B 上抛，我已复现并核实）

**非法 UTF-8 请求体不会被拒绝，会被"洗成乱码后照常 200"**：Werkzeug 对无法解码的字节替换成 U+FFFD，于是 `question` 变成乱码串 → 检索当然命中不到 → **落到粗闸拒答**。实测同一句话：UTF-8 字节 `top1_score=0.8111`（作答 SUPPORTED），GBK 字节 `top1=0.5496`（拒答）。危害不是崩，而是**把"客户端编码错了"伪装成"语料里没有相关内容"**——正是本项目最忌讳的那类口径污染。修法属 B 区一处小改（严格解码失败 → 400 `invalid_encoding`）＋契约新增一个 400 码值。**已登记为 AGENTS 第 8 节第 19 条，等用户拍板**（我没让 B 自行加，因为它是新策略、要进契约）。

### 我的公开更正（同日第三次）

13:3x 我说「**急症层从未被测过**」——**说过头了，部分作废**。成立的部分是"试卷一的 100 题里 0 道急症题、分母侧没覆盖"；不成立的部分是"从未被测"——**运行时这一层刚才被 c10 在线验过一次**（`emergency=true` 且排在拒答之前）。真正剩下的缺口只有两条：**样本量＝1**，以及**词表偏窄**（直读 `RAG/emergency.py:detect()` 实测「120」「呼吸不上来」「吃错了东西一直在吐」均不命中，只有"呼吸困难/喘不上气/误服"这类书面词）。

### 下一跳

**A-6 已派给区域 A `c87b3bbe`（在途）**：`Web/user.html` 问答化（答案为主＋来源折叠成小标签＋分阶段进度＋超时抬到 ≥240 s），并顺手删掉工作台两处硬编假话（"契约 v0.3.0""问答仍未实现"）。**本轮刻意不做真流式**（`generation.py:52` 写死 `stream:false`，且第④层支撑校验跑在草稿之后，边吐边显示会出现"答案被撤回"）——三条路的取舍已摊给用户。


---

## 2026-12-03 14:2x｜仓库分类与发布准备（**零接口变更，契约仍 0.6.0**）

**作者**：总汇报者 `5e024a9a`。起因＝用户两条指令：「等任务跑完后精简文件，文件内的代码分类……顺便检查该文件内的运行环境，是否存在依赖 cache 里面的文件」＋「等我在 github 上创建新的仓库……上传内容需要与我一起进行审核。先上传第一版本，后续重排权重再说」。

### 改了什么

| 项 | 内容 |
|---|---|
| `.gitignore` | 补 **`.idea/`**（此前完全没覆盖，6 个 PyCharm 文件一直在树里）＋ `.vscode/` ＋ `tools/tests/**/bank.json` ＋ `tools/tests/**/*.jsonl` |
| 新目录 | `tools/probes/`（14 个探针＋`README.md` 索引表）、`tools/tests/exam01_v0.5.0_test/`、`tools/tests/ask_v0.6.0_test/` |
| 移动 | `tools/run_exam.py` → `tools/tests/exam01_v0.5.0_test/run_exam.py`（**移动后 `--help` 复验可跑**） |
| 收编进仓库 | 从 cache/scratch 取回：`build_bank.py`（**20 道自写噪声题题面在里面**，此前只存在于可清理的 cache 目录）、`grade.py`、`accept_ask.py`（12 发验收）、`validate_schema.py`（B 的 schema 反校）、14 个探针脚本 |
| 规则修订 | **AGENTS §6 第 ⑤ 条那组新规矩**：探针进 `tools/probes/`、测试进 `tools/tests/<项目>_<契约版本>_test/`、其余一次性脚本仍留 `$SCRATCH`、产物一律不进仓库、**脚本里禁止硬编仓库根**（修订原"临时脚本一律不写进本仓库"那句） |
| 代码卫生 | 7 处 `sys.path.insert(0, r"D:\RAG_Demo")` 全部改成按 `__file__` 推导并逐个 `py_compile` 复验（`tools/probes/` 6＋1 处缩写的、`run_exam.py` 1 处） |
| 新登记 | **AGENTS §8 第 19 条**（`/api/ask` 不校验请求体编码）、**§8 第 20 条**（仓库对 `D:\Cache` 的六条依赖清单＝发布边界） |
| §1/§5.1 校正 | 删掉两处已过期陈述：§5.1 Flask 行"契约 3 接口 / 代码 3 路由"→ **4/4**；§5.1 引擎行"仅 `answer` 仍是显式桩"→ **四个都是真实现且已接 HTTP** |
| §8-18 更正 | ③"生成端没钉 temperature/seed"**是假话**（`generation.py:55` 早钉 `temperature:0`）；④"纯度闸门未跑"**错在文件名**（12:45 已跑、**没过闸**：|r| 0.074/0.084 < 0.10）；⑤"急症层从未被测"**说过头**（c10 已在线验过一次，剩下的缺口是样本量＝1 与词表偏窄） |

### 依赖 cache 的审计结论（用户点名要查的那条）

**运行时真依赖只有 2 条**：① `RAG/config.py:167` 重排权重（570 MB，**有降级但 `p1` 判据整层失效**＝换机器静默换尺子）；② `run_exam.py --bank` 默认值指向 cache 题库（已缓解：噪声题面收进 `build_bank.py`，dev 部分由脚本从本机数据集复现）。
`RAG/purity.py` 六组词表**内联在 .py、零读文件**（已 grep 复核）；`Flask/`、`Web/`、`OpenAPI/` 三区**零绝对路径**。全文见 AGENTS §8 第 20 条那张表。

### 发布准备状态

`git init` 已完成（分支 `main`，remote `origin` 已加），**未 commit、未 push**。第一版清单＝**67 文件 / 0.95 MB**（`data/` 6.17 GiB 索引＋335 MB 语料副本＋511 MB 数据集、570 MB 重排权重全部命中 `.gitignore`）。审核清单落 `D:\Cache\RAG_Demo\git_review_v1.md`，五条待用户拍：`.idea/` 剔除／`docs/` 脱敏或分卷／`AGENTS.md` 传全文还是精简版／要不要先写 `README.md`／push 凭据走哪条路（本机无 `gh`）。

**闸门自身变更（同日 14:3x，总汇报者 `5e024a9a`，工具不属接口）**：`tools/check_contract.py` 新增 `_is_prose()`，对**整行就是注释**的行放行三条 Web 检查（硬编地址／非 api.js 的 `fetch`／接口路径字面量）。起因＝区域 A 按第 3.5 条在 `Web/js/user.js:103/195` 与 `Web/user.html:42` 写的留痕注释里提到 `/api/ask` 与 `/api/search`，被闸门判成越界——**注释发不出请求，这是假阳性，且会逼留痕信息从代码里消失**。双向实测（副本 `D:\Cache\RAG_Demo\gate_probe_v1\`，测完已删）：代码行 `var probe = fetch("/api/ask");` → **FAIL 两条**；同样内容写成 `//` 注释行 → **OK**；A 当前半成品文件 → **OK**。残留风险已写进代码注释：有人可把路径藏进注释绕闸，但注释不参与请求构造。`#` 前缀刻意不收（CSS 的 `#id` 选择器会被误放行）。


---

## 2026-12-03 14:0x~14:1x｜cache 依赖移植进项目＋README＋`AGENTS.md` 瘦身（**零接口变更，契约仍 0.6.0**）

> **时间更正（14:3x，总汇报者 `5e024a9a`）**：本节原标题写「14:4x~15:0x」，与磁盘不符——`README.md` mtime **14:07:33**、
> `tools/check_contract.py` **13:59:24**。原标题是在没跑 `date` 的情况下凭对话印象写的，属我自己立过的规矩
> （时间戳必须当场取）没执行。数字与结论不受影响，只改时间锚。

**作者**：总汇报者 `5e024a9a`。依据＝用户三条指令：「把需要 cache 内的依赖项移植到项目内」「dev 部分需要读者自己有数据集这个安排到项目阅读文档内」「AGENTS.md 需要精简版本，push 时候我会点击授权」。

### 1. `runtime/` 新目录（项目内运行时件，整目录 `.gitignore`）

| 移植内容 | 从 | 到 | 对账 |
|---|---|---|---|
| 重排权重 570 MB | `D:\Cache\RAG_Demo\reranker\` | `runtime/reranker/bge-reranker-v2-m3-int8/` | **`model_int8.onnx` 与 `tokenizer.json` SHA256 逐位相同**（`912fc121…cce5d`），文件数 159 == 159，`rerank.available()=True` 复验 |
| 探针/评测复现输入 ≈18 MB | 同上 `eval_full / rerank_probe / c6_accept / k25_probe / answer_probe_c4 / exam` | `runtime/eval/<同名>/` | `grade.py` 直接读新路径跑出「行数 100／待人工判 22 题／需取原文 pid 333」＝与 13:0x 那轮一致 |

接线改动（全部在 `RAG/config.py`，逐条有注释）：新增 `RUNTIME_DIR`（env `RAG_DEMO_RUNTIME`，默认 `ROOT/runtime`）；`CACHE_DIR` 降为兼容别名（设了旧 env `RAG_DEMO_CACHE` 时整体听它的）；`RERANK_MODEL_DIR:167` 与 `EVAL_OUT_DIR:284` 改指 `RUNTIME_DIR`。**数据三目录 `RAW_DIR/INDEX_DIR/META_DIR` 一字未动**（仍 `data/`）。

脚本侧：`tools/` 下 12 个文件的 `D:\Cache\RAG_Demo\…` 改指 `runtime/`，另补 4 个文件缺失的 `_RUNTIME` 定义并把 `run_exam.py` 的定义挪到首次使用之前；**改动后逐个 `py_compile` 全过**，并做三处真跑复验（`build_bank.py` 重新生成的 `exam_01_bank.json` 与归档那份 **`cmp` 逐字节相同**＝同 seed 可复现；`run_exam.py --help` 通；`grade.py` 通）。注释与命令行示例里的历史 cache 路径**刻意保留**（那是"数字在哪台机器跑出来的"线索）。

### 2. `README.md`（新增，97 行）

含四层链路与五层拒答顺序、快速开始、**「⚠ 自备清单」三条**（Multi-CPR 数据集＝**评测集不随仓库分发**，`dev.query.txt`/`qrels.dev.tsv` 既不入 `data/raw/` 也不进 git；语料副本；570 MB 重排权重放 `runtime/`，**缺了不是报错而是第 2.5 层 `p1` 判据整层失效**）、可对外指标（MRR@10 **0.3372** vs DPR-2 **0.3388**）、试卷一四数、延迟与冷启动、目录结构、**刻意的取舍**（不切块／不做混合检索／不做流式／不放未实现接口／分数不带绝对语义）、**已知问题**（含 12-0x 刚登记的 `/api/ask` 不校验请求体编码）。

### 3. `AGENTS.md` 瘦身：**100.2 KB → 83.1 KB**

- §1 原先堆了 **11 条带日期的「状态更新」≈1.4 万字**，压成一张「当前口径」表 ＋ 四条必须记住的运行事实（Ollama 不自起／全量库要 4.3 GB 内存／rebuild 高危／重排是环境件）。
- §8 第 17 条的 **8,363 字符证据链整段搬进 `docs/RETRIEVAL_SPEC.md` 第 7 节（原文一字未改）**，AGENTS 只留定案四条＋「别再提议」清单＋绑定条件，替换后该条 1,125 字符。
- **删改前逐条验过覆盖**：11 个关键数字（`6.17 GiB`/`18.94`/`0.3372`/`DPR-2`/`4.32 GB`/`DROP_INDEX`/`WinError 10061`/`0.1573`/`48.6`/`4.5e-07`/`0.8111`…）在 `docs/API_CHANGELOG.md` 里全部在档，只有 `9,003` 缺→已在上面 B-7 那节补写。
- **两份回退副本**：`D:\Cache\RAG_Demo\AGENTS_pretrim_1203.md`（瘦身前全文）、`D:\Cache\RAG_Demo\_item17_verbatim.md`（搬出的那段，可 diff 复验）。
- 顺手修掉我自己写进去的两处错：`bge-rag...int8` 模型名笔误、`D:\Cache` 多打一个反斜杠。
- 自检复跑 **OK，4 接口 / 4 路由**。

### 4. 第一版上传清单（更新）

**68 文件 / 0.99 MB**（新增 README.md、14 个 probes、3 个 tests 目录、两个 spec 变更；`runtime/` 570 MB 与 `data/` 全部命中忽略）。`.gitignore` 本轮加了三块：`.idea/`、`.vscode/`、`runtime/`、`tools/tests/**/bank.json`＋`*.jsonl`。**`bank.json` 刻意不进 git**（第三方评测集再分发），仓库里放的是生成器 `build_bank.py`（20 道自写噪声题面在里面，已验可逐字节复现同一份）。


---

## 2026-12-03 14:0x~14:2x｜A-6 落地：普通用户页问答化（**零接口变更，契约仍 0.6.0**）＋ 总汇报者浏览器独立复核

> **时间更正（14:3x）**：原标题写「15:2x」＝**当时尚未到达的时间**，是假锚。实测 mtime：
> `Web/user.html` 13:58:44、`Web/css/user.css` 13:59:23、`Web/js/api.js` **14:09:01**、`Web/js/user.js` **14:09:20**。
> 我本轮浏览器复核发生在其后（约 14:1x~14:2x）。验收内容与结论原样保留，只把时间锚改回实测值。

**作者**：实现＝区域 A `c87b3bbe`；复核与落笔＝总汇报者 `5e024a9a`。这是 AGENTS 第 8 节末那条排队链（C-4→C-5→C-6→C-7→C-8→B→**A**）的最后一跳，用户 12-03 13:4x 原话「先把功能实现了，前端页面设计细则稍后细究」。

### 交付（只动 `Web/**`）

| 文件 | 行数 | 改了什么 |
|---|---|---|
| `Web/js/api.js` | 91 → **97** | 注册 `ask`（`:15-16`，对齐 operationId `postAsk`）；`TIMEOUTS` 把 `search`/`ask` 抬到 **240 s**（`:35-43`），`health` 10 s、`rebuild` 900 s 未动 |
| `Web/js/user.js` | 162 → **287** | 整文件重写：答案为主体、来源折成小标签、**并发第二发 `search{k:100}` 建 pid→原文 映射**、急症置顶、分阶段进度、`ok=false` 与 503 分流 |
| `Web/user.html` | 51 → **78** | 新增 `#u-examples`／`#u-emergency`／`#u-answer`／`#u-caveat`／`#u-sources`（`#u-tags`＋`#u-source-detail`）；删 `#u-hits` 直列容器；**免责句原文未动**；副标题那句「本页只查原文，不生成回答」跟着改（已是假话） |
| `Web/css/user.css` | 104 → **154** | 只加 5 组选择器＋2 枚急症变量；`:root` 原 9 枚配色、字号、760px 栅格一字未改，无动画库 |
| `Web/index.html` | 121 → **122** | 「当前阶段」删两处硬编假话（"契约 v0.3.0"／"问答（answer）仍未实现"），版本号改为"以页头 `getHealth` 回显为准"，**未新增任何带数字的字符串** |
| `Web/TRACE.md` | 349 → **417** | §4 时间线、§5.1-A6 登记表、§5.7 行号与实测、§9 示例问句来历 |

`app.js`／`search.js`／`rebuild.js`／`css/app.css` 未动；`Flask/`、`RAG/`、`OpenAPI/`、`docs/`、`tools/` 零写入。

### 总汇报者浏览器独立复核（内置浏览器，服务 pid 6160，未重启未 kill）

**我没有引用 A 的自述**：自己开 tab、自己提问、自己读可访问性树与网络/控制台面板，测完关 tab（`tabs.list()` 回 `[]`）。

| 用例 | 我看到的（逐字） | 判定 |
|---|---|---|
| 首屏 | `#u-emergency/#u-answer/#u-caveat/#u-sources/#u-source-detail` 全 `hidden`；`API.ENDPOINTS.ask=/api/ask`、`TIMEOUTS.ask=search=240000`；示例三枚＝「中医正骨的方法／肺泡蛋白沉着症可不可以吃牛肚／在医学上bun是什么意思」 | ✓ 零请求、示例全取自已验证的 18 题 |
| 「肺泡蛋白沉着症可不可以吃牛肚」 | 答案「…可以适量食用清蒸的牛肚…（依据段落 1）。」＋「本次参考的 15 段资料（点开看原文）」＋15 枚标签首枚 `第 1 条 · pid 30000559`；点开显示整段原文＋`pid 30000559`＋`来源 medical_passages_full.tsv` | ✓ 标签**无分数无百分比**；`pid 30000559` 是该题金标（落在 30,000,001–30,001,000 标注块内） |
| 「劳动仲裁申请书怎么写」 | `[14] 「语料中未找到相关内容」` ＋ 15 枚标签照列（首枚 pid 704803，非金标） | ✓ **拒答没走错误分支** |
| 「突然胸口压着一样疼还出冷汗怎么办」 | 急症条置顶在答案之前：「这可能是急症，先看这句」＋`emergency_advice` 原文＋「你描述里命中的说法：胸口压、出冷汗」，**同一屏下方仍是「语料中未找到相关内容」** | ✓ 急症与拒答共存，量级高于免责句（2px 红边 vs 1px 浅黄边） |
| 面板取证 | **控制台 0 条**（error/warn 全零）；网络 8 条＝4 对 `POST /api/search` 200 ＋ `POST /api/ask` 200 | ✓ |

`grep innerHTML` 在 `user.js` 命中 3 处、`index.html` 命中 1 处——**逐条读后确认全在注释里**（内容正是"这里没有 innerHTML"），代码路径仍 `createElement`＋`textContent` ✓。`v0.3.0` 在 `Web/` 里仍有 5 处命中，**全部是第 3.5 条的历史留痕注释行**（旧行不删），可见文案已无。

### A 自己抓到并修掉的一个 bug（值得记，因为它静默）

初版 `resetBlocks()` 把 `#u-sources` 也丢进 `clearEl` 循环，而那个容器里装的是**静态子节点** `#u-tags` 与 `#u-source-detail`——清空等于把两个 div 从文档里删掉，`refs.tags` 从此指向游离节点，`appendChild` 全打在空气里：**答案正常显示、来源整块消失、控制台一条不报**。修法是只清内容容器，`#u-sources` 只切 `hidden`。教训已写进 `Web/TRACE.md`：`clearEl` 只对纯动态容器用，静态骨架一律不碰。

### 分阶段进度的逐字文案（本轮无流式，靠它过渡）

`正在检索相关段落…`（提交后立刻）→ `正在比对证据…`（0.9 s）→ `正在生成回答…`（8 s）；整段等待只写 3 次 DOM（**不是每秒刷的计时器**，所以自动化仍可用），不出现百分比、不出现剩余秒数。超时另一句：「请求超过 240 s 未返回（客户端超时，服务端可能仍在跑）」。

### 仍未做（登记，未自行开工）

1. **工作台流程图**（用户 12-03 明确要过的「首次检索-rerank重排等流程」图文）——A-6 任务书本体是用户页问答化，没含它；**要不要派 A-7 只做流程图**，等用户点名。
2. **`/api/ask` 不校验请求体编码**（§8 第 19 条，D 类决定仍未拍）。
3. **C-9 剥缺口句**（§8 第 18 条①，预计收回 5 题/100）。
4. 真流式三条路（§8 第 18 条上方那轮汇报里摊的 A/B/C）。

### 复核用的数字口径提醒

本轮浏览器实测与我的 `runtime/` 移植、探针复跑**并发**，所以上面三发的等待时长（9~10 s 级）只作参考，**不能当延迟结论**；干净的延迟要在空闲机器上用 15 题子集重测（已排进待办）。


## 2026-12-03 14:3x｜发布前脱敏（D2）＋ `tools/` 绝对路径清账＋ 派发 A-7 流程图页（**零接口变更，契约仍 0.6.0**）

**作者**：总汇报者 `5e024a9a`（脱敏与 `tools/` 归我；`Web/` 归 A-7）。触发＝用户 14:3x 拍板「流程图在工作台额外加一个按钮连接到那个新页面；D2 进行数据脱敏；LICENSE 说清加与不加的理由；打开端口我做最终检查」。

### 1. 脱敏口径先定判据，再动手（我否掉了自己上一轮的方案）

上一轮我给 D2 的选项是「把用户名路径／缓存目录／个人实验目录全换成记号」。**这个范围是错的**，本轮改成：

| 处理 | 对象 | 判据 |
|---|---|---|
| **脱** | `C:\Users\<用户名>` → `$USERPROFILE` | 唯一真正的身份字段（Windows 用户名） |
| **脱** | 个人实验目录（在本仓库之外那条，含其裸目录名）→ `$SCRATCH` | 与本仓库无关的个人其它项目目录，读者拿不到也不需要 |
| **不脱** | `D:\Cache`、`D:\RAG_Demo`、`D:\Ollama`、`D:\Python` | 磁盘布局＝**无身份的复现信息**；「Ollama 与模型全在 D 盘、C 盘零写入」这条结论（AGENTS 5.2）依赖它们才成立 |

**实测落点（不是估计）**：脚本 `$SCRATCH\desensitize_docs.py` 跑完 **40 处替换 / 5 个文件**——`AGENTS.md` 8、`docs/API_CHANGELOG.md` 24、`docs/RETRIEVAL_SPEC.md` 2、`docs/PARAM_CHANGELOG.md` 1、`RAG/config.py` 5；按三个目标字串（用户名路径 / 个人实验目录全路径 / 其裸目录名）逐个重扫：**各自 0 残留**。脚本内置两条断言：**行数必须与替换前相等**（纯 token 替换）、只允许 Markdown 与 `RAG/config.py` 的注释行。
- 复核：`git diff -U0 -- RAG/config.py` 10 行全部以 `#` 开头，**非注释行 0**；`py_compile` 过；`RUNTIME_DIR=D:\RAG_Demo\runtime`、`RERANK_MODEL_DIR=…\runtime\reranker\bge-reranker-v2-m3-int8`、`EVAL_OUT_DIR=…\runtime\eval`、`CONTRACT_VERSION_FALLBACK=0.6.0`、**`rerank.available()=True`** 五项复验与改前逐字相同 ⇒ 这次跨区改 `RAG/` 只动了注释（属用户「D2 脱敏」授权范围内，但**是我这个总汇报者写的，不是 C**，按第 10 节记在这里）。
- 密钥类扫描：`ghp_*`／`github_pat_*`／`Bearer`／`api_key` 在 `*.md`/`*.py`/`*.js`/`*.yaml` 里 **0 命中**（`token` 命中全是 `tokenizer` 与数据集自带训练脚本，且 `data/datasets/*` 整目录已 ignore）。唯一非路径 PII 命中是 `data/datasets/…/ecom/corpus.tsv:952405`——商品名里出现了与本机用户名相同的拉丁字母串（**数据集原文，不入库不上传**，非本项目信息）。

### 2. 我自己上一轮的假完工：`tools/` 里还剩 22 处绝对路径

AGENTS §6 第⑤条原写「本仓库存量 7 处已于 12-03 全部改掉并 `py_compile` 复验」。**那是假话**：首轮只改了 `sys.path.insert(0, r"D:\RAG_Demo")` 这一种形态。本轮按「**代码行**里会不会真的被求值」重扫，抓出 **14 个文件 / 22 处** `Path(r"D:\RAG_Demo\…")` 与 `io.open(r"D:\Cache\RAG_Demo\…")`，全部改为 `Path(__file__).resolve().parents[N]` 推导（脚本 `$SCRATCH\depublish_tools_paths.py`）。

**三条必须记下的教训（都在本轮当场翻车后修掉）**：

1. **`py_compile` 全绿 ≠ 路径可用。** 我的模板把 `r"…" ` 的 `r` 前缀漏在外面，生成 `io.open(rPath(__file__)…)` ——**语法完全合法**（`rPath` 是个普通名字），20/20 编译通过，运行才 `NameError`。修 22 处后复扫 `rPath(` **0 残留**。
2. **层数差一档是实测出来的，不是推的。** 一律套 `parents[2]` 后真跑 `validate_schema.py` → `FileNotFoundError: D:\RAG_Demo\tools\OpenAPI\openapi.yaml`。正确值：`tools/probes/*.py` ＝ `parents[2]`，`tools/tests/<项目>_test/*.py` ＝ `parents[3]`（多一层项目目录）。4 个文件已改。
3. **改完必须逐条 stat 而不是只看语法。** 22 处表达式全部解析后判定：**15 个输入路径命中 `runtime/eval/**`**（证明 12-03 那次 cache→runtime 移植的映射是对的），**7 个不存在的全是写目标**（`runtime/eval/grader_dup_bound.json`、`…/noevidence_probe.json`、`…/tail_probe2.json`、`…/threshold_probe.json`、`…/probe_hnsw2`、`…/ask_accept`、`runtime/eval/k25_buckets.json`）——`runtime/` 整目录 `.gitignore` ⇒ clone 后目录不存在属**设计如此**，已在 AGENTS §6④ 与 `tools/probes/README.md` 第 10 行写明「重跑前要自建」。
   复验脚本：`python -X utf8 tools/tests/ask_v0.6.0_test/validate_schema.py` → **`FAILS: 0`**（真跑，非编译）。

### 3. 派发 A-7（区域 A 单区，一次一件事）

14:3x 下发给子对话 A `c87b3bbe`，`callbackMode: supervise`。任务＝**新建流程图独立页 `Web/flow.html`（＋`css/flow.css`），工作台 `Web/index.html` 加一个纯静态入口按钮**；inline SVG／纯 CSS 手绘，无 CDN、无框架、**不加载 `js/app.js`**、**零新增 fetch**。内容真源＝`docs/RETRIEVAL_SPEC.md` §1/§2/§3/§7 ＋ AGENTS 5.4，五段顺序不得调换：**入库不切块 → 首次检索（粗召回，`score=1-distance` 可为负）→ rerank（`/api/search` 完全没有、只有 `/api/ask` 有，必须画清分叉）→ RRF 名次融合注入 → 五层拒答（急症 → 粗闸〔标注"只省钱、不是判据"〕→ 第 2.5 层 `p1` → 模型 `NO_EVIDENCE` → 第二发支撑校验）**。
- 走 §8-16 岔路 **①**：阈值/k/池深/维度/槽位数 **一律不写进 HTML**，只写口径名＋「数值以 `RAG/config.py` 为准，换 collection／embedding／reranker／池深任一要件必须重标」。想上线真值就得走②＝新增只读接口＝跨区 B+C+升版，**没点我不动**。
- 我在任务书发出**之后**才发现脱敏口径收窄了（第 1 节），立刻补发一条更正：**`D:\Cache`→`$CACHE`、`D:\RAG_Demo`→`$REPO` 两条作废**，A 只许改 `$USERPROFILE`/`$SCRATCH` 两类，且 TRACE.md 若零命中就一行别动。原因＝同一仓库两套记号是新的假话源。**这条属我的任务书写错后主动收回，不是 A 的偏差。**
- 服务没重启（pid **6160** 在跑，`GET /` 200 / `0.046 s`，`/api/health` `status=ok`、`version=0.6.0`、Ollama 41 ms、7 模型、`index.built=true`、`rag.issues=[]`），避免与 A 的浏览器实测抢 Chroma 句柄。

### 4. 闸门与清单

`python tools/check_contract.py` → **OK**（4 接口／4 路由；docs 在册 3 个；台账 48 行、其中「未测，待探针」2 行）。
`git add -A` 干跑清单 **68 文件 / 0.99 MB**，无 >50 MB 文件；`data/` 只进 `SOURCE.txt` 与 `NOTE.txt` 两个说明件（语料副本、索引、元数据、`runtime/`、`bank.json`、`*.jsonl` 全被 ignore）。
**git 状态**：仓库已 `git init`、分支 `main`、`remote.origin=https://github.com/Qin268Ten/M_RAG_Demo.git`、**零 commit**（index 里那 68 个 blob 是本轮脱敏前的还原点）。⚠ 本机 `core.autocrlf` 生效中（大量 `LF will be replaced by CRLF` 警告），入库对象会规范成 LF，未来 checkout 会变 CRLF；要不要加 `.gitattributes` 定死，属未决。
⚠ **脱敏洗不掉的那一处**：commit 元数据会永久带上本机 git 身份（author 名（朵机 git 显示名，这里不复述） ＋ `<用户 ID>+Qin268Ten@users.noreply.github.com`）。邮箱是 GitHub 的 noreply 形式（不暴露真实邮箱），**名字那一项要不要换得在第一次 commit 之前定**，之后改＝重写历史。我没有动 `git config`（AGENTS 硬规矩）。


## 2026-12-03 14:4x｜A-7 流程图页落地（我浏览器复核）＋ MIT ＋ 派发 A-8 用户页引用角标（**零接口变更，契约仍 0.6.0**）

**作者**：总汇报者 `5e024a9a`（A-7 由子对话 A `c87b3bbe` 实现，我只复核与记录）。

### 1. A-7＝流程图独立页 `Web/flow.html` ＋ 工作台入口按钮（区域 A 单区，零契约变更）

- 新增 `Web/flow.html` 22,746 B／216 行、`Web/css/flow.css` 8,539 B；`Web/index.html` 只加 2 行（`.meta` 区一个 `<span class="page-link"><a href="flow.html">管线流程图</a></span>`，14:33 mtime）；`Web/TRACE.md` 追加至 66,588 B。
- 走 **AGENTS §8-16 岔路①**：只画结构与判据名，**任何阈值/k/池深/维度/槽位数都不写进 HTML**，页面顶部一条声明「数值以 `RAG/config.py` 为准，换 collection／embedding／reranker／池深任一要件必须重标」。
- 五段顺序照任务书未调换：**① 切块/入库（不切块、`chunk_id=doc_id:pid`）→ ② 首次检索（粗召回）→ 分岔泳道（`/api/search` 到此为止 ／ `/api/ask` 继续）→ ③ 重排（条件触发、仅问答路）→ ④ RRF 名次融合注入 → ⑤ 五层拒答**。③④ 两段用虚线框标"可降级"，⑤ 里第 2 层带「不是判据 · 省钱用」双标签，第 3 层带「依赖第③段 · 权重缺失 ⇒ 本层整层失效」。

**我的独立复核（不采信 A 的自述，全部当场跑）**：浏览器开 `/flow.html` ⇒ **控制台 0 条、网络记录 0 条、`<script>` 0 个、`scrollWidth-clientWidth=0`、5 个 gate ＋ 2 条泳道 ＋ 9 个 section**；`急症识别` 在 `相关度粗闸` 之前、含「不是判据」与「整层失效」、页脚免责句在。
**数值规矩的硬证据**：全文十进制数只有 `2.5`（第 2.5 层）与 `5.4`（AGENTS 节号），三位数只有 `200`（HTTP 状态码），**页面不含 `%` 字符** ⇒ 没有写死任何阈值或配额。
**三句技术声明我回到代码逐条对上**：`RAG/vectorstore.py:262` 确实显式 `hits.sort(distance)`（不依赖向量库返回序）；`RAG/retrieval.py:231` k 超集合条数会截断并写 `issues`；`RAG/answer.py:147/235` 每段字数上限 `ANSWER_PASSAGE_MAX_CHARS` 裁断不静默。**全属实。**
工作台入口实测：`href="flow.html"` 位于 `.meta` 区，点击后 `location.pathname=/flow.html` ✓。
⚠ 一处错字（`flow.html:164`「标定完全员趴在 0 附近」应为「标定值会趴在 0 附近」）已回给 A 单点修正，其余一字不动。

### 2. MIT 已加（用户 14:4x 点头（实测 mtime 14:44:34））

- 新增仓库根 `LICENSE` **1,066 B**＝MIT 正文，版权行 `Copyright (c) 2026 Qin268Ten`（用 GitHub handle，不用本机用户名；要换名只改这一行）。
- **逐字校验**：取 `https://api.github.com/licenses/mit` 的官方模板（`spdx_id=MIT`），填占位符后与我写的 `LICENSE` 做空白归一化比对 ⇒ **`True`，1061 == 1061 字符**，不是"我记得 MIT 长这样"。
- README 新增一节「**许可与第三方边界**」，把三件事说死：MIT 只覆盖**本仓库自己写的代码**；**语料与模型权重不在 MIT 范围内、本仓库也无权授权**（Multi-CPR 版权归天池、bge-* 归 BAAI、`qwen3.5:4b` 经 Ollama 分发），本仓库**只调用不重分发权重**、`runtime/` 整目录不进 git；qrels 只在本地读取绝不入库。并写明 MIT 那句 **"AS IS"** 在本项目不是法律格式而是产品事实：UGC 医疗语料，输出不构成医学建议。

### 3. 派发 A-8（用户 14:4x 原话驱动）：引用标记变小标 ＋ 来源改小段

用户原话「这个回答的（依据段落xx）这个变成小标，资料不能过多占回答更多的页面，建议改成小段，类似你们千问网页端的回答样式。」14:44 下发 A `c87b3bbe`（`supervise`），两件事都在 `Web/user.html` 渲染层：
① 「（依据段落 N）」→ **上标角标 chip**，点击定位对应来源；② 来源区默认**每条一行小段**、点击才展开全文，整块折叠，不得把答案挤出首屏。

**我替它定死的一条设计取舍（要记下来）**：**答案正文一个字不许改**，只做显示层切分（`createTextNode` 拼片段），**不去动 C 的生成 prompt 让模型改输出格式**——引用标记是模型行为，改它要重新标定第⑤层支撑校验的输入，属另一个拍板。配套三条硬约束：禁 `innerHTML`（5.52% 语料行含标签）；解析**容错且不吞字**（只匹配"依据段落＋数字序列"，匹配不上原样输出，拒答固定话术不许碰）；**编号越界时角标照显示但降级为不可点击、不留假链接**。另要求它交一个量化对比：改造前后来源区默认展开高度（px），否则"少占页面"这句话没法验收。

### 4. 闸门与发布清单（本轮实况）

`python tools/check_contract.py` → **OK**（4 接口／4 路由；docs 在册 3；台账 48 行、2 行「未测，待探针」）。
`git add -A` 后清单 **71 文件 / 1.05 MB**（68 → 71 ＝ `LICENSE` ＋ `Web/flow.html` ＋ `Web/css/flow.css`），**无 >1 MB 文件**，最大单文件仍是 `docs/API_CHANGELOG.md`。
身份 token 终扫（排除 `.git`/`runtime`/`datasets`）：**用户名 / 个人实验目录 / GitHub 数字 ID 各 0 残留**；MIT 逐字校验通过；`data/` 仍只进 `SOURCE.txt` 与 `NOTE.txt`。
**commit 仍未发生**（分支 `main` 零提交，remote 已配）。⚠ 唯一洗不掉的暴露面还是 **commit 元数据**（本机 git 显示名 ＋ noreply 邮箱），要换必须在第一次 commit 之前定，之后＝重写历史。


## 2026-12-03 15:0x｜A-8 落地：答案引用角标 ＋ 来源两级折叠（**零接口变更，契约仍 0.6.0**）＋ 我的独立复核

**作者**：实现＝子对话 A `c87b3bbe`（区域 A 单区）；复核与记录＝总汇报者 `5e024a9a`。需求＝用户 14:4x 原话「这个回答的（依据段落xx）这个变成小标，资料不能过多占回答更多的页面，建议改成小段，类似你们千问网页端的回答样式」。

### 1. 落盘（只动 `Web/**`）

`Web/js/user.js` 287→**415 行／39,414 B**（新增 `SNIPPET_CHARS=48`、`REFUSAL_TEXT`、`CITE_RE`、`splitAnswer()`、`citeNode()`、`setListOpen()`、`toggleRow()`、`openSource()`，改写 `renderAnswer/renderSources/renderResult/resetBlocks/els`）；`Web/css/user.css` 154→**200 行／13,208 B**（角标两组＋折叠五组＋**一条 `[hidden]` 覆盖**＋窄屏 4 条，`:root` 未动、零新增色值）；`Web/user.html` 78→**80 行／10,572 B**（`#u-sources` 改「开关＋说明行＋`ol#u-tags`」三者默认 `hidden`，删 `#u-source-detail`，免责句一字未动）；`Web/TRACE.md` 490→**598 行／85,428 B**（追加 108 行，含 §5.8 与一条返工记录）。
未动：`js/api.js`（接口名与 240 s 超时原样）、`app.js`、`search.js`、`rebuild.js`、`index.html`、`flow.html`、两个工作台样式；`Flask/RAG/OpenAPI/docs/tools/data` 零写入；服务未重启（pid 6160）。
脱敏回执复核：`Web/TRACE.md` 里用户名／个人实验目录 token **0 命中**（按我 14:4x 的更正口径，它没为"完成脱敏"去改写句子）。

### 2. 我的独立复核（15:0x，自己开 tab 跑，不采信回传）

**核心验收＝"正文一字未改"**。我用 `window.fetch` 包一层把 `/api/ask` 的响应原文截下来对账：
raw `answer` ＝「…严重烧伤或高蛋白饮食等**（依据段落1,2,4,7）**。」；DOM 里 `.u-answer-text` 的子节点序列＝`T[正文…]` ＋ `BUTTON.u-cite(1)` ＋ `BUTTON.u-cite(2)` ＋ `BUTTON.u-cite(4)` ＋ `BUTTON.u-cite(7)` ＋ `T[「。」]`。
⇒ **被替换掉的只有引用短语本身，正文片段与句末标点多一个字符都没有**；角标 `vertical-align=super`、`font-size=11px`、`tabIndex=0`，且 `aria-label`/`title` 里写着**原句**「（依据段落1,2,4,7）（第 N 条）」＝显示层简化但审计信息留底。`verdict=SUPPORTED`、`refused=false`、citations 15 条。

其余逐项实测：点第 3 枚角标 → 列表展开（`hidden=false`、`aria-expanded=true`）且 **15 个 `.u-src-full` 里恰好 1 个可见**（第 4 行，全文 128 字 vs 摘要 49 字 ⇒ 点开的是完整原文），`pid 587840` 显示、无分数无偏移；**来源区默认高度 43 px**（A 报 41 px，同量级），整块展开 897 px；**控制台 0 条**；本轮 fetch 4 条全 200（2 问 × search＋ask 各一发，**无新增请求**）；截图确认角标是浅绿小胶囊上标、答案块位置未被挤压。
**越界编号（我自己打桩，不复用 A 的桩）**：把 `citations` 裁到 2 条、答案追加「（依据段落 1、3、9）」⇒ `1` 仍是可点 `BUTTON`，`3`/`9` 变成 `SPAN.u-cite dead`、`tabIndex=-1`、无 `href`，**没有假链接、也没有"智能映射"到最近一条**。
**不吞字（我另造一句混合分隔）**：答案写「（依据段落 1、 2。3，和 4。）」，其中「。」不在分隔符类里 ⇒ 只切出 `1`、`2` 两枚，尾部「。3，和 4。）后面还有一句。」**原样显示**。

### 3. 两处**没过**的项（如实记，不算通过）

1. **Enter 键不激活角标**：`focus()` 后 `pressKey('Enter')` → 列表仍 `hidden`、`aria-expanded=false`；**Space 可以**（列表展开＋flash 出现）。A 自己把这条标成"未验证"，我这轮验成**不通过**。原生 `<button>` 本该 Enter 触发 click，**归因未定**（可能是本环境 `pressKey` 没走原生默认动作路径，也可能页面有 keydown 拦截）——这条要么补一次定向排查，要么在页面上明确"键盘用空格"。属可访问性小缺口，不影响鼠标用户。
2. `js/user.js` **415 行**，越过 AGENTS §6「单文件建议 < 400 行」的建议线。最省的一刀是 §8 第 10 条那条待点头的抽取（`mk/clearEl/fmtVal` 抽成 `Web/js/dom.js` 两页共用，约 −30 行），但那要动 `index.html` 与 `app.js`，与本轮"只动用户页渲染层"冲突，A 没做。

### 4. A 上抛、等用户定的四条（它没自行处理）

① 角标可见文案口径：现在只显示编号（原句进 `title`/`aria-label`）；要字面保留「依据段落 1」的小胶囊只改 `citeNode()` 一行，代价是行内又出现文字。② 混合分隔符要不要放宽正则（现在"宁可少切也不乱切"）。③ 收起整块时不重置单条展开状态（重开还在原位）。④ 要不要抽 `js/dom.js`（见上一条）。

### 5. A 自己报的一次返工（值得进规矩）

第一版实测来源区 **2,844 px／整页 3,534 px**＝15 条全文全铺开，把用户抱怨的那件事又做了一遍。根因不在 JS：`.u-src-list { display: grid }` 是作者样式，**优先级压过 UA 的 `[hidden] { display:none }`** ⇒ `el.hidden===true`、控制台 0 error、DOM 属性全对，**画面却是错的**。补 `[hidden]` 覆盖后回到 43 px。规矩已写进 `Web/TRACE.md` §5.8.4：**给用 `hidden` 切换的元素写 `display:` 就必须同时写 `[hidden]` 覆盖；验收不许只看 `el.hidden`，要量 `getBoundingClientRect().height`。** 这是"属性对而画面错"这一族坑的第四次。
另：A 打桩时先试改 `window.API.postJson`，但它是 `Object.freeze` 过的 ⇒ 赋值**静默失败**、真发了一发请求（被粗闸拒答，475 ms，无写盘）。它主动报备了这发浪费，我已确认不是后端问题。

### 6. 闸门与发布清单（A-8 之后实况）

`python tools/check_contract.py` → **OK**（4 接口／4 路由；docs 在册 3；台账 48 行、2 行「未测，待探针」）。
`git add -A` 后 **71 文件 / 1.09 MB**（A-8 未新增文件，只改体积），最大单文件 `docs/API_CHANGELOG.md` 209,599 B，**无 >1 MB 文件**；排除复核 `runtime/`、`data/index`、`data/meta`、`*.jsonl`、`bank.json`、`*.tsv`、`*.onnx`、`*.sqlite3`、`*.log`、`.idea`、`.vscode` **0 命中**。
身份 token 终扫：用户名／个人实验目录／GitHub 数字 ID **各 0 残留**。MIT 与官方模板逐字相同。
**commit 仍未发生**（`main` 零提交，remote 已配）。

### 2026-12-03 15:2x｜任务 A-9：用户报的「来源开关只能开不能收」＝静态元素重复绑监听（区域 A 单区，零契约变更）＋总汇报者独立复验

**用户原话**：「当我点击参考资料的收起展开时候，只有点击角标才能展开，但是展开后又不能收回。」

**根因（我先在浏览器复现并定位，再下发任务，没让 A 猜）**：`Web/js/user.js:302` 把 `#u-src-toggle` 的 click 监听写在渲染函数 `renderSources()` 里。该按钮是 `Web/user.html` 里的**静态元素**，而 `resetBlocks()` 的 `clearEl(refs.srcToggle)`（:133、:254）**只清子节点、不清监听器** ⇒ **每问一次多绑一个 handler**；第 N 次问答后一次点击翻 N 次状态：N 为偶＝点了完全没反应，N 为奇＝翻一次但相位错位＝该收时收不回。角标不受影响是因为它每轮 `createElement` 新建、一个节点只挂一次——这正好解释用户那句「只有点击角标才能展开」。

**我修前的实测（pid 6160，同一次页面加载不刷新）**：第 1 问后开关正常（`hidden true→false→true`）；**第 2 问后连点三次 `hidden` 三次全 `true`**、`aria-expanded` 恒 `false`、字样恒「展开」；角标开列表后（`hidden=false`／`aria=true`／字样「收起」）点开关 **`hidden` 仍 `false`＝收不回**。

**为什么 A-8 的验收漏掉了它**：那张实测表五个用例**全部是「reload 后首问」**——首问只有 1 个监听器，结构上永远看不出重复绑定。**这是验收口径的漏洞，不是 A 的编码疏忽**。

**改法（A 落地，我读文件复验）**：监听从渲染函数删除（原 :302 现为四行注释说明这颗雷与判据），挪到 `DOMContentLoaded` 与 `refs.form` 的 submit 同一批、`els()` 判空之后，**只绑一次**（现 `Web/js/user.js:409-412`）：`refs.srcToggle.addEventListener("click", function () { if (!srcState) { return; } setListOpen(!srcState.open); });`。回调**不捕获 `refs`/`srcState`**、只在点击时读模块级变量（否则下一轮拿旧对象）。我明确禁止的两条省事路：`onclick =` 赋值（顶掉后续监听器、与本文件风格不一致）、`cloneNode` 替换清监听（丢 `aria-expanded` 当前值、`aria-controls` 的 ID 关系在替换瞬间断开，且治症状不治"绑错位置"）。

**总汇报者独立复验（15:1x～15:2x，我自己开页面跑的，不采信回传）**：`grep -rn "srcToggle.addEventListener" Web/js/` → **全仓只剩 1 处**（:409，在 `DOMContentLoaded` 内）。真问三连（不刷新、不 stub）：①「高血压吃什么药比较好」拒答／0 角标／15 行，连点 6 下 `收→开→收→开→收→开→收`，`hidden`／`aria-expanded`／字样／`#u-src-note` 四者每次同步；②「太溪准确位置」拒答，连点 5 下 `O→C→O→C→O` 末态开；③「肺泡蛋白沉着症可不可以吃牛肚」1 角标／15 行，**角标点开（`hidden=false`、1 条全文可见）→ 点开关 → `hidden=true`、字样「展开」＝用户报的那条已通**，再点角标仍能定位展开，再点开关仍能收回。控制台 error+warn **0 条**，6 发 fetch（`/api/search`＋`/api/ask` 各 3）**全 200**。同批改动范围 `find -newermt 15:10` 全仓只有 `Web/js/user.js`＋`Web/TRACE.md`；`python tools/check_contract.py` → **OK（4 接口／4 路由）**；`Web/` 身份 token 扫描 0 命中。

**同族自查（A 报，我按判据复核）**：判据＝「目标元素是不是每轮新建」，不是「在哪个函数里」。`user.js:210` 角标、:291 每条来源行的 `<button>` 均每轮新建＝安全；:395 `.u-example` 是静态元素但 `bindExamples()` 只在初始化调一次（:413）＝安全；`app.js:118`／`rebuild.js:165`／`search.js:174`／`user.js:408` 全静态且都在各自 `DOMContentLoaded` 里＝安全。**同族零命中**。

**遗留与待点头**：① `js/user.js` 415 → **423 行**，超 AGENTS §6「单文件建议 < 400 行」——真正的解法是抽 `Web/js/dom.js` 两页共用（§8 第 10 条，仍未点头）；② A-8 那四条口径（角标可见文字／混合分隔符正则／整块收起是否重置单条／抽 `dom.js`）仍挂着；③ **建议把这条写进 AGENTS §5.1「这类前端的硬规矩」当第④条**——"静态元素的监听器只能在初始化绑一次；前端验收必须包含同一页面连问 ≥3 次不刷新"——按 §10.2 这属改规则条目，**等你点头我再落笔**；④ Enter 键不激活角标那条归因仍未定（Space 可用），本轮按约定未改。

**发布状态**：A-9 复验通过 ⇒ 审查包恢复可用，**commit 仍未做**，等你一句"提交"。

### 2026-12-03 15:3x｜用户现场撞出 `p1` 闸的结构性缺口：常见多答案问题被「证据摊平」误杀（实测定位，未改代码，待拍板）

**用户原话**：「提问是糖尿病有什么症状，资料里面也有符合的为什么还是会出现无相关内容。」（附两张截图：来源列表第 1 条 pid 231624 就是糖尿病定义段，整块是展开态，答案栏却是「语料中未找到相关内容」。）

**实测结论（一发 `/api/ask` 全字段回读，pid 6160，UTF-8 请求体）**：`refused=true`、**`refuse_reason="low_rerank_p1"`**、`p1=0.1412` < 阈值 `0.1573`、`rerank_scored=100`、`generate_ms=0`、`raw_answer=None`、`verification.ran=false` ⇒ **第 2.5 层在生成之前就把这次拦掉了，模型根本没被调用**，所以那句「语料中未找到相关内容」是引擎写死的固定话术，不是模型说的。检索侧没问题：`top1_score=0.809888`、rank1＝**pid 231624**（与截图逐字对上），cos top8 全在 0.772～0.810。

**为什么会掉进这一层（机制，不是猜）**：`p1 = softmax(池内 100 条重排 logits).max()`，它量的是**证据集中度**，不是相关性。这一题 `rr_logit_max=6.0992`、`median=2.9494`、`std=1.1773`——池里**有十来条同样强的正确段落并列第一**，softmax 把概率摊在它们身上，最大值只有 0.1412。⇒ **越是常见、语料里答案越多且质量相当的问题，`p1` 越低**，这与"该不该答"正好反着。

**同义问法翻转（同一题面三种说法，三发实测）**：「糖尿病有什么症状」`p1=0.1412` 拒；「糖尿病有什么症状？」`p1=0.1475` 拒；**「糖尿病的症状有哪些」`p1=0.2498` 答**（答案：三多一少＋不典型症状＋急性期表现，`verdict` 正常）。问法改一个字面顺序就换判定，这条比阈值本身更难看。

**顺手暴露的另一条（方向相反、更违反首要原则）**：真 OOD 问句「今天天气怎么样」**四层全过**——`top1_score=0.6867`（>粗筛 0.60）、`p1=0.2823`（>0.1573，因为它的池子极平、`logit_max=-0.03` 而 `median=-6.20`，softmax 反而集中）、模型没出 `NO_EVIDENCE`、**第 ④ 层支撑校验判 `SUPPORTED`**，交付了一段自相矛盾的"今日天气存在矛盾描述…依据不足…（依据段落编号）"。核对试卷一产物 `runtime/eval/exam/exam_01_run1.jsonl`：**这属已知的 5 道漏放之一（`nz01`，拒答召回 45/50＝90% 的另一面）**，不是新出现的类；但它说明"模型自己写'依据不足'"会被校验层当成合格答案放过——与 §8 第 18 条①（C-9 剥那句）是同一根线。

**离线配对量化（`runtime/eval/c6_accept/b1_rows.jsonl`，n=1,000，同一批 logits、只差规则形状；我这把 softmax 与产物 `p1` 复算 1,000/1,000 逐行一致）**：

| 规则 | 误杀可及（金标已进 25 槽，n=507） | 拦住未命中（金标不在集内，n=493） |
|---|---|---|
| 今天：`p1<0.1573` | 111（21.9%） | 345（70.0%） |
| 加豁免：`p1<0.1573` **且** `logit_max<6.0` ⇒ 才拒 | 111（21.9%，**0 变化**） | 342（69.4%，**−3 题**） |
| 同上豁免 θ=4.0 | 101（19.9%，−10） | 328（66.5%，−17） |
| 同上豁免 θ=3.0 | 83（16.4%，−28） | 276（56.0%，−69） |
| 反向并集：`p1<0.1573` **或** `logit_max<1.0` ⇒ 拒（治 nz01 那类误放） | 121（23.9%，+10） | 358（72.6%，+13） |

**读法**：dev 那 111 道误杀的 `logit_max` 中位只有 **2.13**（证据确实弱），而用户这一题是 **6.10**——所以"高 `logit_max` 豁免"在 θ=6.0 这一档**对 dev 零收益也零代价，恰好只放行用户这一类**；想靠它多救 dev 误杀就得把 θ 压到 4.0 以下，代价立刻变成"每救 1 题放走 1.70 道检索失败的题"（θ=4.0：救 10、放 17；θ=3.0 更差＝救 28、放 69＝**2.46**）。**兑换率不划算，这条我不推荐**。

**另一条被否证的路（我先假设、再自己打掉）**：「是不是近重复段落把票摊薄的？合并近重复再算 `p1`」——按 3-gram Jaccard≥0.55 在头部（与最强差 <2.5 logits）聚类并票，实测**平均每题只并掉 1.2 段**，`p1` 中位 0.1747→0.1818，误杀 111→108（3 题），拦住 345→340；重标 70% 线后阈值 0.1573→0.1589、误杀仍 21.7%。⇒ **摊薄来自"不同但同样好"的段落，不是文字重复，去重救不了**。这条到此关闭，别再提。

**待拍板（我没有自行实现，也没动 `RAG/`）**：
① 要不要按 θ=6.0 加那道"高 `logit_max` 豁免"（一处 C 层判据改动＋台账一行＋`p1` 绑定块要多绑一件事：`logit_max` 是**未归一化 logits 的绝对量**，换 reranker／池深／temperature／库都要重标，与 `p1` 同一批前提）；
② 放行后这一题的答案质量**我未测**——`generate_ms=0` 意味着模型从没被问过，要验只能带豁免实跑一发（重启服务时临时 `RAG_DEMO_ANSWER_P1_MIN=0`，一发约 10 s，测完还原）；
③ `nz01` 那类"模型自己写'依据不足'却被判 SUPPORTED"要不要与 §8 第 18 条①（C-9）合并处理；
④ 试卷一那 8 道 `low_rerank_p1` 误杀（`p1` 0.073～0.154）与本案同层，是否一起进 C-10 的任务书。

**发布状态**：本条只登记诊断与数字，**未改任何代码、未动契约**；审查包与 commit 仍按用户指令按住（A-9 已复验通过）。

### 2026-12-03 15:4x｜第 1 步实测完成：把 `p1` 闸临时关掉跑 14 发（用户点头「跑第1步 重启Flask实测」）——豁免阈值 θ=6.0 是外科手术级的，dev 误杀与它无关

**做法**：`taskkill /F /PID 6160` → 用 `RAG_DEMO_ANSWER_P1_MIN=0` 脱离启动（pid 18220，日志 `D:\Cache\RAG_Demo\server_p1off.*.log`）→ 14 发 `/api/ask`（UTF-8 请求体，逐行落 `D:\Cache\RAG_Demo\_dbg\p1off_rows.jsonl`）→ **杀掉、按原配置重启（现 pid 11048）并复验回到旧行为**：同一题 `refused=true / reason=low_rerank_p1 / p1=0.1412 / thr=0.1573 / gen_ms=0`，与 15:3x 那发逐字一致。**代码与契约零改动，`RAG/config.py` 未动，只是进程环境变量。**

**关掉之后（12 发今天会被 `p1` 拦掉的题）**：**8 发答了、4 发被后面的层拦住**（`感冒了怎么办`→第④层 UNSUPPORTED、`dev743`→第③层 NO_EVIDENCE、`dev546`/`dev343`→第④层 UNSUPPORTED）。⇒ **`p1` 层在这 4 题上是冗余的**（它省下的那次推理本来也会被拒），但在另外 8 题上是**净损失**。

**用户那题放行后的答案质量（这是 15:3x 那条"未验"的补验）**：

| 问句 | 今天 | 关掉 p1 后 | `p1` | `logit_max` |
|---|---|---|---|---|
| 糖尿病有什么症状 | 拒 | **SUPPORTED**：三多一少＋疲乏/视力下降/皮肤瘙痒/易感染/手脚麻木/恶心呕吐/低血糖，引 9 段 | 0.1412 | **6.0992** |
| 糖尿病有什么症状？ | 拒 | **SUPPORTED**：同上，另给出急性期呼吸有水果味 | 0.1475 | **6.2969** |
| 高血压有什么症状（未见过的同类题） | 拒 | **SUPPORTED**：头晕头痛/心悸/失眠/耳鸣/胸闷气短/肢体麻木/鼻出血＋"早期常不明显" | 0.1302 | **6.5139** |

三道都是**看着就能用的答案**，没有编造痕迹。⇒ 15:3x 提的**"高 `logit_max` 豁免"这条路成立且是外科手术级的**：θ=6.0 恰好放行这三题（6.10／6.30／6.51），而对 dev 那 111 道误杀**一道都不放行**（它们 `logit_max` 中位 2.13），本轮 8 道 dev 误杀的 `logit_max` 全部 ≤4.12、`感冒了怎么办` 3.19——**都留在被拒侧**。dev 全量代价仍只有 3/493（15:3x 表）。

**放行侧暴露的三个新问题（都是"答案出来了才看得见"的，之前被 p1 挡在门外所以从没进过统计）**：

1. **`依据不足：…`／`段落 9 与段落 13 不一致：…` 会原样进用户答案**——`dev637`（血胸护理）与 `dev27`（145 阳性）两道 SUPPORTED 答案尾部都带这两句。这正是 §8 第 18 条①（C-9：送支撑校验前剥掉、显示侧要不要剥）的现场证据，且现在多了一层含义：**显示侧留着它，用户看到的是一句"这段答案自己说依据不足"的合格答案**。
2. **模型会把 pid 当段落序号写进引用括号**：`dev180` 答案尾部「（依据段落 1、249418）」——`249418` 是 pid 不是名次。前端按 A-8 口径把它降级成**不可点的死角标**（没崩、没链错），但**这个数字仍然显示给用户**。要不要显示侧直接丢弃越界序号，属区域 A 的新口径，我登记未实现。
3. **`caveat=low_confidence` 第一次真出现在放行题上**（`dev934`，`top1_score=0.6569`<0.70）——降级提示层是活的，之前只在拒答侧验证过。

**两发对照没变，说明它们与 `p1` 层无关**：`今天天气怎么样` 仍 `refused=false / SUPPORTED`（那条误放属第③④层，θ 豁免不改善也不恶化）；`120` 仍被粗闸拦（`top1=0.5782`，`gen_ms=0`，1.6 s）。

**成本落点**：关掉 `p1` 后生成模型被调到，`generate_ms` 0.77～7.90 s（中位 ≈2.3 s），warm 整发 6.5～12.3 s；而 `p1` 层今天的价值就是"这 4 s 不花"。θ=6.0 豁免**只影响 `logit_max>=6` 那一小撮**（dev 全量 3/493＋用户这类高频常见病），成本可控。

**待点头（我没自行实现）**：**C-10＝第 2.5 层判据由单条件改双条件**——`拒 ⟺ p1<0.1573 且 logit_max<6.0`。要一起定的三件事：① `logit_max` 是未归一化 logits 的**绝对量**，阈值从此多绑"reranker＋池深＋temperature＋库"同一批前提，参数台账必须记；② 上面第 1、2 两条显示侧问题要不要并进同一次派发（我建议 **①＋②一起**，否则放行后用户第一眼就撞上"依据不足"和裸 pid）；③ 要不要同时给第③④层补一道"离题守卫"治 `nz01`（那是另一条线，别和 C-10 混）。

**发布状态**：服务已按原配置恢复（pid 11048，`/api/health` 正常、`thr=0.1573` 复验通过）；代码零改动、契约零改动、自检 OK；**commit 继续按住**。

## 2026-12-03 16:2x ｜ C-10：第 2.5 层 `p1` 闸改双条件 ＋ 缺口声明剥离层（零契约变更）

**作者**：实现＝子对话 C `11a0acd4`（任务 C-10，范围由用户 15:5x 定为「第 1 加 2 条」）；复核与落笔＝总汇报者 `5e024a9a`。
**动的区**：只有 **C**（`RAG/answer.py` 802→814 行、`RAG/config.py` 328 行）＋ 我的 `tools/probes/`、`runtime/eval/`、`docs/`。**A/B 零改动、`OpenAPI/openapi.yaml` 零改动**，契约仍 **0.6.0／自检 4 接口·4 路由 OK**。

### 起因（用户实测，不是我看日志看出来的）

15:3x 用户在 `/user.html` 问「糖尿病有什么症状」，页面给的是「语料中未找到相关内容」，而同一题的参考资料里 pid 231624（WHO 分型那条，含「三多一少」）就在第 1 位。我在线复现：`refused=true / refuse_reason=low_rerank_p1 / p1=0.1412 / 阈值 0.1573 / generate_ms=0 / raw_answer=null`，而 `top1_score=0.8099`。同义问法「糖尿病的症状有哪些」`p1=0.2498` ⇒ 正常作答。**换六个字措辞就把拒答翻过来**，说明判据量的不是"语料里有没有答案"。

根因写进 `AGENTS.md` §8 第 17 条时说得不够狠：`p1 = softmax(池内 100 条重排 logits).max()` 量的是**证据集中度**。常见病、多答案、写得齐的题，池里会挤进 6～8 条同等高分段落（`dev279` 的 top10 全在 1e-6 内），概率被摊平 ⇒ `p1` 低。我离线量过它和"最大减中位"的相关 **r=0.917**、和 `logit_max` 的 r=0.731——**它是集中度的代理，不是相关性的代理**。而拒答召回在 `p1<=0.0732` 就到 70.1%，那个分位段混着大量 `logit_max≈6` 的真命中题。

### 落地的两条（都只在 C 区）

1. **第 2.5 层双条件**（`RAG/answer.py:679-704`）：`p1 < 0.1573` **且** `rr_logit_max < 6.0` 才拒；缺 `logit_max` 时**不豁免**（明令禁止把 `None` 当 0，否则整层静默失效），并写 issue。θ 取值来自我的一次性探针 `tools/probes/p1_exempt_probe.py` → `runtime/eval/p1_exempt/p1_exempt_r1.json`（离线 n=1,000 重算 softmax，1,000/1,000 复现现判据）：θ=6.0 档 dev 误杀 111→111（**一题没救回**）、拦住 345→342（只漏 3 题）；再往下每档的兑换率是 θ=5.0 救 3／放 5、θ=4.0 救 10／放 17、θ=3.0 救 28／放 69＝**每救 1 题放走 2.46 题**。
2. **缺口声明剥离层**（`strip_gap_notes()`＝`answer.py:205-243`）：只认**行首**的「依据不足：…」／「段落X与段落Y不一致：…」，先剥后判，`raw_answer` 留原草稿、`issues` 必记。三条边界：含 `NO_EVIDENCE` 的行绝不剥、剥空则不剥、绝不碰 `citations` 正文。

### 我的独立复算（不采信 C 的汇总，脚本在 scratch、行文件哈希写在这儿）

`exam_01_run1.jsonl` sha256 `333dc833fc7cff5e…` ／ `exam_01_run2.jsonl` sha256 `eb2e2d7402cbed1a…`（run2 在**单进程无并发**条件下跑，100 题、0 报错）。

| 量 | run1 | run2 | 差 | 分母 |
|---|---|---|---|---|
| 拒答召回 | 90.0% | **88.0%** | −2.0pp | 应拒 50 题（噪声 20＋金标不在池 30） |
| 召回(可及) | 45.0% | 45.0% | 0 | dev 80 题 |
| 交付无支撑 | 30.8% | **30.3%** | −0.5pp（**绝对数 8→10**） | 已作答 26→33 题 |
| 按标签误杀 | 48.6% | **34.3%** | **−14.3pp** | 应作答 35 题 |

⚠ 三个不许省的话：① **`p1` 在两轮 92/92 题上逐位相同**，所以判定变化全部可归因到代码改动，不是 Chroma 建图那 ±0.2pp 的噪声带；② 7 道翻转里 **6 道是剥离层救的**（`unsupported_by_evidence` → 作答），θ=6.0 豁免只救 **1 道**（`dev292`，`p1=0.0709`／`lmax=6.7005`）——**本轮最大改善来自剥离，不是新阈值**；③ 「交付无支撑」率变好是**分母从 26 涨到 33 撑的**，无支撑题数实际 **8→10**（新增 `dev292`＋`dev759`）。

代价明记：`dev759` 是 `expected=refuse`（金标不在池），剥离后校验层少看一句自我声明就把它放行了 ⇒ **拒答召回掉的 2.0pp 就是这一题**。台账里"宁拒答不错答 ≥70%"这条首要原则仍在闸内（88.0%）。

**3b 四条我自己反推**（不读 C 的断言）：报「已剥离缺口声明」18 题；`answer` 含行首声明 **0 题**、`draft` 含声明 18 题；已作答 33 题＝**18 题逐字未动 ＋ 15 题恰好等于"草稿删掉声明行"、对不上 0 题**；无声明误剥 0 题；豁免 issue 全程只出现 1 次（没乱开闸）。

### 两处公开更正（责任在我）

1. **我任务书第 3 条把验收写坏了**：一边定 θ=6.0「只放行池内有强相关段落的题」，一边要求 `dev637`／`dev27` 剥离后必须 SUPPORTED——这两题 `lmax` 只有 1.86／4.12，在 θ=6.0 下**必然仍被第 2.5 层拒**，两条互斥。已改成 **3a 反向断言**（这两题必须仍拒、`refuse_reason=low_rerank_p1`、C 用「先剥后判」的既有顺序满足）＋ **3b 统计式验证**（剥离命中数／`answer` 零残留／配对判定翻转表／无声明题零误剥）。
2. **原任务书漏了一个场景**（C 自测时撞出来的第 5 例）：模型只输出 `NO_EVIDENCE` ＋ 一行「依据不足：…」时，剥掉声明行会让正文变空，「显示侧不动」这条保证不了。`strip_gap_notes()` 加了**剥空则不剥**边界，并在 `dev743` 上验到（`parse_refusal` 仍走 `exact`、答案仍是固定话术）。这是我自己没想到的，属 C 超出字面要求的正确处置，已复验。

### 状态与下一步

已落：代码、探针、台账两行（`docs/PARAM_CHANGELOG.md` 50 行）、本条记录、在线复验（我自己在 pid 15708 上发真请求：`糖尿病有什么症状` → `refused=false`、`lmax=6.0992`、`issues` 里写明豁免与重标前提；首调 31.3 s／二调 9.7 s——**属不同并发条件，不与 run2 的 7.7 s 互比**）。
未做（等用户点名）：把「段落序号越界」显示修进区域 A（模型会把 pid 249418 写进段落序号位，前端降级成死角标但仍显示数字）；`AGENTS.md` §5.1 那条前端硬规矩（静态元素监听只绑一次＋验收须连问 ≥3 次不刷新）仍未并入。
用户已定但尚未开工：`GET /api/config/params` 只读接口（契约 0.6.0 → **0.7.0**）给 `Web/flow.html` 回运行时参数值，然后本地 commit（不 push、不打 tag、沿用本机 git 身份）。

### 数值勘误（12-03 16:4x，总汇报者 `5e024a9a`，commit 前自查）

我在 15:3x 与 16:2x 两节里把重排豁免的**兑换率**串了档：写成「θ=3.0 ＝ 每救 1 题放走 1.7 题」。
按探针产物 `runtime/eval/p1_exempt/p1_exempt_r1.json` 的 `theta_sweep` 逐行核对，正确对应是
**θ=4.0 ＝ 救 10／放 17 ＝ 1.70**，**θ=3.0 ＝ 救 28／放 69 ＝ 2.46**（`exchange_rate` 字段原值）。
两处正文已就地改齐，`docs/PARAM_CHANGELOG.md` 与 `tools/probes/README.md` 同步。
结论方向不变（低 θ 不划算），但"1.7"这个数一直被我用来支撑"θ=3.0 每救 1 题放走 1.7 题"，
那是错的——**θ=3.0 的代价比我写在纸上的更贵**。记这一条是因为它属于"引用二手摘要而不是原始产物"
的同一类失误，和 12-03 我把 `c8_purity_corr` 判成"没跑"是同一个根因。

### 第一版本地 commit 落点（12-03 16:5x，总汇报者 `5e024a9a`）

按用户 12-03 拍板：**只本地 commit、不打 tag、不 push、沿用本机现有 git 身份**。

| commit | 内容 | 文件数 |
|---|---|---|
| `7f35a9e` | chore: 第一版发布（引擎·契约·规则·工具·文档）＝`RAG/` `Flask/` `OpenAPI/` `tools/` `docs/` `AGENTS.md` `README.md` `LICENSE` `.gitignore` ＋ `data/` 两份出处记录 | 60 |
| `f83626a` | feat(web): 前端三区页面＝`Web/**`（含 `TRACE.md` 留痕） | 12 |

提交前核验（不是引用旧结论，是当场重跑）：`python tools/check_contract.py` → **OK**；
`git ls-tree -r --long HEAD` 最大 blob ＝ `docs/API_CHANGELOG.md` **238,481 B**（GitHub 单文件上限 100 MB，余量充足）；
提交树里**零** `.tsv/.onnx/.sqlite3/.jsonl/.log/.json`，`data/` 只有 `datasets/SOURCE.txt` 与 `raw/NOTE.txt`，`runtime/` 整目录不在树里；
暂存内容 grep `C:\Users\Wuan`／个人实验目录 → 零命中（`AGENTS.md`/`README.md` 里出现的都是 `$USERPROFILE`/`$SCRATCH` 占位写法）。
工作树 commit 后 `git status --short` 为空；`origin` 已配但 `origin/main` 不存在＝**确实没推过**。

## 2026-12-03 17:0x ｜ 发布：演示库快照进仓库 ＋ README「拿到仓库之后」一节 ＋ push 上线

**作者**：总汇报者 `5e024a9a`（用户 12-03 16:4x 拍板「选 A 清孤儿版，README 写 C 复现路径，然后 push 上线」）。
**动的区**：`dist/`（新增）、`tools/restore_index.py`（新增）、`README.md`、`data/raw/NOTE.txt`、
`RAG/api.py`／`RAG/evaluate.py`／`RAG/rerank.py`（**三处只是文档串/注释**，跨区代写，见下）、`AGENTS.md`。**零代码行为改动、零契约变更**（仍 0.6.0／4 接口·4 路由，自检 OK）。

### 为什么不能"直接把向量库投进去"（先量约束再决定，不是凭印象）

GitHub 公开口径（我这次是去官方文档核的，不是复述记忆）：**git 仓库单文件 >100 MiB 直接拒 push**、
>50 MiB 仅告警、网页上传限 25 MiB、仓库体积建议 <1 GB（强烈建议 <5 GB）；
**Release 附件是另一套规则**：单文件 <2 GiB、总量与带宽不限、一个 release 最多 1000 个附件。
现役库实测 `data/index` **6.2 GB**，最大单文件 `93c5b2fd…/data_level0.bin` **3,879 MB**＝上限的 38 倍，
`chroma.sqlite3` 也有 2,376 MB。gzip 抽样压缩率：向量 92.5%、sqlite 40.1%、`chunks.jsonl` 10.0%
⇒ 全量包 ≈4.5 GB 且**必须分卷**。所以我给的三条路里，"commit 全量库"物理上不可能。

⚠ **但真正的拦路石不是体积**：`RAG/vectorstore.py:163` 是 `col.add(ids=…, embeddings=…, metadatas=…, documents=…)`
——**原文就存在 `chroma.sqlite3` 里**。所以"打包索引"实质是**二次分发语料正文**。这一点我在给方案时明说过，
用户仍选 A（只 1 万条、研究演示用途），许可判断归他，我把边界写进 `dist/DEMO_PACK.md` 并留了"删掉该文件即可、
代码不依赖它"的退路。**没有 LICENSE 文件**：`data/datasets/Multi-CPR/` 里只有 README，天池页面条款我没核过。

### 落盘的东西

| 文件 | 内容 |
|---|---|
| `dist/medical_demo_10k.tar.gz` | **49.93 MiB**（刻意压在 50 MiB 告警线之下），SHA256 `1da647e3e420e1728bfd50f2aadd15512df2ab40744300a78356a865869fc80f` |
| `dist/DEMO_PACK.md` | 内含清单、`build.json` 摘要、装法、实测输出、**两条口径警告**（1 万候选不可与论文同列／阈值全绑 96 万库）、许可说明与退路、打包步骤可复现 |
| `tools/restore_index.py` | 校验 SHA256 → **拒覆盖已有库**（非空即中止，要 `--force`）→ 解到 `data/index`+`data/meta` → 打印带 `RAG_DEMO_COLLECTION=medical_10k` 的启动命令 → `--verify` 另起子进程真开库 |

### 打包三步都有物证（没有一步是引用中午的旧结论）

1. **孤儿当场重判**：只读 `data/index_10k/chroma.sqlite3` 的 `segments` 表 ⇒ live＝`e8fefd0c`，
   故剔除 37.83 MB 的 `9e7b0039`（12-01 那次 ef=400 重建后的孤儿）。包因此从 85.9 MiB 降到 49.93 MiB。
   （判据沿用 12-02 那条：`segments` 表没有路径列，只能"目录清单 × sqlite 里的 segment id 集合"对账。）
2. **VACUUM 只在副本上做**：31.14 → 29.64 MB，另清掉纯运行日志表 `acquire_write` 61 行。
   **改完必须验**：`health issues=[]`、`search collection_count=10000`、`answer` 正常出答案 10.4 s
   ⇒ Chroma 库没被 VACUUM 弄坏，才敢打进包。
3. **现场补 `chunks.sqlite3`**：`data/meta_10k` 那份本来没有它，直接打包会让每个下载者每次检索都吃一条
   "退回整表载入"issue。用 `RAG.chunksdb.build_from_jsonl` 现生成（10,000 行／1.09 MB），
   重打后 `issues` 只剩两条与演示无关的说明。

### README 新增「拿到仓库之后：三种把知识库跑起来的方式」

① 演示包（10 秒，含实测 4.7 s／10.4 s 的输出样例）；② 自建 96 万全量（天池 132745 → 511 MB →
`data/raw/medical_passages_full.tsv` → `python -c "from RAG import api; print(api.ingest())"`，
实测 5 h 03 min／18.94 ms 每行／6.2 GB／打开需 ≈4.3 GB 内存，**中断不能从 HTTP 续跑**）；
③ 自带语料（`pid<TAB>text` UTF-8 无 BOM，实测 2 行 3.4 s 建完、目录自动创建、无需手工 mkdir）。

外加两条**实测出来的坑**，之前仓库里一个字都没写：
- `ingest()` 是先删后建 ⇒ 目录里混进一个非 `pid<TAB>text` 文件会让整次重建抛 `CorpusError` 中止，
  **而旧库此时已被清空**（我拿 `bad_notes.txt` 撞出来的原话：`一行 passage 都没读出来——不是 5.4 声明的 pid<TAB>text 形态`）。
- `qwen3.5:4b` 要求 **Ollama ≥ 0.40**（11-30 那次旧版是在下载前就被服务端拒的），`ollama pull` 前先看 `ollama -v`。

### 顺手修的四处假话（都是文档串/注释，无行为改动）

`data/raw/NOTE.txt` 还写着「知识库方向未定，暂不解析任何格式」（方向 11-30 就定了）；
`RAG/api.py` 的"规矩二"、`RAG/evaluate.py` 第 6 行、`RAG/rerank.py` 第 33 行仍把重排权重与评测产物
指到仓库外的 `D:\Cache\RAG_Demo\`（12-03 已移植进 `runtime/`）——下载者按注释去放权重会放错地方。
这三处在区域 C，我按第 10 节"必要时跨区代写"处理并在此留痕；`py_compile` 三文件全过、自检 OK。

### 我在这次自查里改掉的两处自己的错

1. `tools/probes/README.md` 新增的两行里，我把"p1 两轮 92/92 逐位相同"记到了 14 发配对产物上——
   那是**试卷一 run1/run2 复核**的结论。已改成引用 `docs/API_CHANGELOG.md` 16:2x 节。
2. 同一行写"4 道 p1 误杀仍拒"，而 `c10_pair14_r1.json` 里 `low_rerank_p1` 实际是 **9 道**，
   剥离那发也应引用字段名（`draft_has_gap`／`answer_has_gap`／`strip_issue`）而非我的中文转述。已按产物逐行改齐。

### push 与遗留

`git push -u origin main`（分支 `main`，remote `github.com/Qin268Ten/M_RAG_Demo`）。**不打 tag**；
参数只读接口 `GET /api/config/params`＝契约 **0.7.0** 那条链用户已明确"是下一个版本问题"，本轮不做。


### push 上线失败：本机到 `github.com:443` 这条线不通（12-03 17:1x，实测归因）

四个 commit 已全在本地（`7f35a9e`／`f83626a`／`5dfbe4a`／`07bf3f6`），`git push -u origin main` **没推上去**。
原因不是 git 配置、不是权限、不是体积，逐条实测：

1. **本机解析器给 `github.com` 的是死地址**：`python socket.getaddrinfo` → `20.6.7.17`；
   git 的 verbose 日志同样是 `Trying 20.6.7.17:443...` 然后 21 秒超时。连试 5 次全抽到坏地址。
   逐地址手测：`20.6.7.17` → HTTP 000（超时）、`20.205.243.166` → 000、
   `140.82.112.22` → 200、`57.155.223.240` → 200。
2. **绕开 DNS 也不行**：用 `git -c http.curloptResolve=github.com:443:140.82.112.22`（等价 curl `--resolve`，
   不动 hosts、不要管理员，TLS 仍按域名校验）之后连接层通了，但 git 报
   `info/refs not valid: is this a git repository?`；我直接抓该端点正文，拿到的是 **`OK\r\n` 五个字节**，
   而真正的 smart-HTTP 应答应以 `001e# service=git-upload-pack` 开头 ⇒ **`github.com` 这条线被中间设备搅了**。
3. **对照组说明这不是我们这边的问题**：`https://api.github.com/` 走同一台机器返回**正常 JSON**、
   `HEAD https://api.github.com` 200。也就是说 `api.github.com` 通、`github.com` 不通。
4. 另一件必须他确认的事：`GET https://api.github.com/repos/Qin268Ten/M_RAG_Demo` → **404**，
   且 `users/Qin268Ten/repos` 的公开列表为空。私有仓库匿名看也是 404，所以**无法判定远端到底建没建**——
   本机只有 `git remote add` 写进去的 URL。另外**没有 `gh` CLI、没有 `GITHUB_TOKEN`/`GH_TOKEN`、`~/.ssh` 无密钥**，
   `credential.helper=helper-selector`（GCM）；早前那次 `git ls-remote` 挂住 10 分钟就是 GCM 在等图形授权窗。

**结论与后路**：仓库内容侧零问题（自检 OK、工作树干净、演示包解压后在新进程里 `health built=true`／
`search count=10000`／`answer` 正常），push 失败**没有任何副作用**。要推上去需要（a）网络窗口或换 DNS
（改适配器 DNS／hosts 钉址都属系统变更，要他点头我才动，且 hosts 在 C 盘）＋（b）他完成一次 GitHub 授权
＋（c）确认远端仓库确实存在。三条都不成则维持"本地四个 commit"，随时可推。

### 更正上一条（12-03 17:2x）：不是"被中间设备搅"，是**远端仓库不存在** ＋ 本机 DNS 只给了坏地址

上一条我根据 `140.82.112.22` 返回正文 `OK\r\n` 判成"链路被中间设备搅"。**这个结论下早了**——那个地址本身就是
被污染的解析结果之一，它回什么都不算证据。换一个地址重测，结论变了：

```
$ curl -4 --resolve github.com:443:57.155.223.240 \
      "https://github.com/Qin268Ten/M_RAG_Demo.git/info/refs?service=git-upload-pack"
Repository not found.            ← 这是 GitHub 的真应答
```

同一条命令走 `140.82.112.22` 回的是 `OK\r\n`（假应答）。所以事实是：**`github.com` 通、git 协议通，
但 `Qin268Ten/M_RAG_Demo` 这个仓库在 GitHub 上不存在**（或存在但仅对自己可见——未认证时 GitHub 也回
`Repository not found.`）。旁证：`api.github.com/users/Qin268Ten` 200、`users/Qin268Ten/repos` **空列表**、
`repos/Qin268Ten/M_RAG_Demo` **404**。本机这边只有 `git remote add` 写进去的 URL，从没推过任何东西。

⇒ **push 上线还差三样**，且都不在仓库内容侧：
1. **远端仓库要先建**（网页上新建一个**空的**仓库，不要勾"add a README"／"add .gitignore"／"auto-init"——
   一旦带了初始提交，第一次 push 就得先 merge 或强推）。
2. **凭据**：本机没有 `gh`、没有 `GITHUB_TOKEN`/`GH_TOKEN`、`~/.ssh` 无密钥；`credential.helper=helper-selector`
   （GCM）会弹图形授权窗——早先那次 `git ls-remote` 挂 10 分钟就是在等这个窗。要么他点掉授权，
   要么给一个有 `repo` 范围的 token（**别在聊天里贴明文**，让他自己 `git config` 或在弹窗里输）。
3. **DNS**：`github.com` 经本机解析器只拿到死地址（`20.6.7.17`，21 s 超时），所以 git 必须临时钉地址才通：

```
git -c http.curloptResolve=github.com:443:57.155.223.240 push -u origin main
```

（这是 curl `--resolve` 的等价物：不改 hosts、不要管理员、TLS 仍按域名校验——校验能过恰好说明该 IP 真是 GitHub。）
根因级的修法是改适配器 DNS 或 hosts 钉址，两者都属系统变更且 hosts 在 C 盘，按 AGENTS 第 10.2 条要他点头我才动。

**仓库内容侧已确认无问题**：`git cat-file -s HEAD:dist/medical_demo_10k.tar.gz` ＝ 磁盘字节数 **52,357,575**，
`git cat-file blob` 的 SHA256 与磁盘、与 `tools/restore_index.py:PACK_SHA256` **三方逐字相同**
⇒ `.gitattributes` 的 `binary` 声明生效，Git 没碰过换行；我又把 git 对象里的那份重抽到空目录跑了一遍
`tools/restore_index.py`，解压与校验都过。工作树干净，五个 commit 随时可推。

## 2026-12-03 17:3x ｜ 仓库转 public（上线完成）＋ C 盘 +10 GB 归因（只读扫描，未清理）

### 可见性

按用户「修改完成后…」的指示，用他 GCM 里已有的凭据调 API 把 `Qin268Ten/M_RAG_Demo` 从 private 改成 public：
`PATCH /repos/... {"private": false}` → **HTTP 200**，回包 `private=False / visibility=public`；
复验三条匿名请求：`api.github.com/repos/...` → **200**、网页 `github.com/Qin268Ten/M_RAG_Demo` → **200**、
git 端点 `…/info/refs?service=git-upload-pack` 返回 **`001e# service=git-upload-pack`**（真 smart-HTTP 协议头，
不再是 `Repository not found.`）。远端 `refs/heads/main` ＝ 本地 HEAD `14f7517`，8 个 commit，工作树干净。
**没打 tag**（他的口径是不打）。`raw.githubusercontent.com` 这一路仍然连不通（`curl` 退出码 56），
但那是本机对外链路的波动，与仓库状态无关——`git clone` 走的是已验证可用的 `github.com` 那条。

⚠ 顺带把我上一轮的错判钉死在这里：**"远端仓库不存在"是错的**。仓库 13:47 就建好了，只是私有；
未认证访问私有仓库时 GitHub 同样回 404／`Repository not found.`，所以**匿名 404 分不清"没建"与"私有"**。
真判据是带凭据 200。以后要说"远端没建"，必须先证明凭据已生效。

### C 盘为什么多了约 10 GB（全部实测，逐项带 mtime）

`C:` 现在 **已用 243 GB／剩 18 GB**；12-01 记的是剩 28 GB ⇒ 少了约 10 GB，与他看到的一致。排名：

| 项 | 实测 | 判据 |
|---|---|---|
| **`C:\pagefile.sys`** | **20.34 GB**，mtime 今天 13:21 | WMI：`AllocatedBaseSize=20,830 MB`、`PeakUsage=14,002 MB`、当前 3,028 MB；`AutomaticManagedPagefile=True`、`Win32_PageFileSetting` 无显式行＝全自动。这两天我们同时开过两个 4.3 GB 的 Chroma 进程并按 96 万库跑评测，物理内存一度只剩 2.0～2.4 GB ⇒ 提交量逼页面文件扩张。**这是主因，且 Windows 一般要重启才缩回去** |
| `hiberfil.sys` / `swapfile.sys` | 6.28 GB / 16 MB | mtime 今天 07:40＝开机写的，属正常存在，不是本轮增量 |
| NVIDIA 着色器缓存 | `AppData\Local\NVIDIA\DXCache\206ea9383e54cb31.nvph` **4.00 GB** ＋两个 0.25 GB | mtime **12-02 12:01**（12-02 那次已记过一笔，当时整个 C 剩 19 GB） |
| `AppData\Local\Temp` | mtime≥12-01 的 **5.03 GB／969 个文件**；**今天新增 0 个** | 大头是 12-02 10:15 前后的 VS 扩展缓存（Azure Functions／IntelliCode／Copilot vsix＋dotnet sdk msi） |
| **Ollama 在 C 上的残留** | `AppData\Local\Ollama` **2.55 GB** ＋ `Roaming\ollama app.exe` 0.31 GB | 里面是 `updates_v2\0x8DF4CCA0EF0BB19\OllamaSetup.exe` **1.82 GB**（11-30 装托盘的安装包没清）＋ `server-2.log` **0.64 GB** 等日志。**这条违反 AGENTS 第 6 节"缓存/临时文件不落 C 盘"，是我 12-01 那轮的漏项**：当时只核了模型库在 `D:\Ollama\models`、`$USERPROFILE\.ollama` 为空，没核桌面 App 自身的更新缓存与日志目录 |
| 回收站 | 1 MB | 排除 |

**本轮发布工作自己在 C 上写得很少**（这点专门核过）：`.qoder-cn` 合计 1.32 GB（logs 465／bin 374／projects 200／plugins 188 MB，其中今天的会话 jsonl 34 MB、run 日志 37 MB）＋ `.qodersec\bin\qoderclicn.exe` 0.21 GB（16:30，工具自己拉的二进制）。git 仓库、49.93 MiB 演示包、`runtime/` 权重、评测产物、临时脚本**全在 D 盘**，第 6 节与 `RAG_DEMO_*` 的落盘口径没被破坏。

**我没有清理任何东西**——删 C 盘文件属系统变更、部分要管理员权限，按第 10.2 条等用户点名。可回退的处理选项已按"能拿回多少／代价"给他四条。


## 2026-12-03 17:4x ｜ C 盘清理（用户点第 1 条）：拿回 2.54 GB，删前留证、删后复验

**动的东西**：只有 `C:\Users\Wuan\AppData\Local\Ollama\` 里**我 12-01 那轮留下的残留**。没动模型库、没动任何项目文件、没动注册表与服务配置。

**先留证再删**（这是关键一步，否则会把几条事实的出处删掉）：那三个 `server*.log` 里正好记着
`OLLAMA_MODELS:D:\Ollama\models`、`OLLAMA_CONTEXT_LENGTH:0`、`OLLAMA_KEEP_ALIVE:5m0s`——
AGENTS 第 5.2 节"模型库到底落哪盘"的**唯一出处就是 serve 进程日志的 `server config` 行**（注册表两处都查不到）。
所以我先把 **12-01／12-02／12-03 三天的三行 `server config` 原文抽出来**存到
`D:\Cache\RAG_Demo\ollama_server_config_extract_1203.log`（4,045 B），再动手删。

| 删了什么 | 实测 | 依据 |
|---|---|---|
| `updates_v2\0x8DF4CCA0EF0BB19\OllamaSetup.exe` | **1,953,925,384 B** | 删除前算 SHA256 前缀 `8b5714e2516809bd`，与 §5.2 记的官方值 `8b5714e2…43143` 一致 ⇒ 确认就是当初那个校验过的安装包，**装完即无用、可重新下载** |
| `server-2.log` | 654,450,944 B（12-01 19:36） | 轮转掉的旧日志，配置行已抽出留档 |
| `server-1.log` | 22,230,784 B（12-02） | 同上 |
| `updates_v2\` 空目录 | — | 一并 rmdir |
| **没删** `server.log` | 9,330,944 B（在写） | 活文件有句柄，且是今天配置的现场证据，留着 |

**效果**：`AppData\Local\Ollama` **2,550 MB → 10 MB**；`C:` 空闲 **18 GB → 20.39 GiB**（`df -B1` 21,893,861,376 B），
与删除量对得上（2.54 GB）。**`pagefile.sys` 一口没动，仍是 `AllocatedBaseSize=20,830 MB`／当前占用 3,820 MB／峰值 14,002 MB**
——证实了上一条的判断：页面文件涨上去要**重启**才缩，跟这次清理无关。

**删后复验**（不信"应该没事"）：`/api/version` → `0.40.19`；`/api/tags` → **7 个模型**（`qwen3.5:4b` 在册）；
`D:\Ollama\models\blobs` → **18 GB／34 个文件**未变；`ollama.exe serve`（PID 18468）仍在跑。
Flask（PID 15708）也没受影响。

**AGENTS 同步改了两处会变假的话**：① 第 5.2 节"回退方式＝重跑 `OllamaSetup.exe` 覆盖安装"——
本地那份已删，改成"**重新下载**官方安装包"，并把删前哈希写进去，这样将来核对不用重新猜；
② "磁盘复测"那条的 ④ 追加清理结果与"pagefile 未缩"的实测。

**没做的（等你点名）**：`powercfg /h off` 拿 6.28 GB；清 `AppData\Local\Temp` 里 12-02 那批 VS 缓存（约 5 GB，
按"只清 7 天前"的规矩要到 12-09）；把 pagefile 改上限或挪到 D 盘。


### 时间戳勘误（12-03 17:47 当场 `date` 复验）

上面两节的小节标题原本写成 `18:0x` / `17:5x`，而实际落盘时间由 `stat` 读出是 **17:44:43**（清理那节）
与 **17:38:53**（转 public＋C 盘归因那次 commit）⇒ 两个标题都写到了未来，已就地改为 `17:4x` / `17:3x`
（`AGENTS.md` §5.2 里两处「12-03 18:0x」同步改为 17:4x）。**内容、数字、结论一字未动，纯时间窗修正。**
这是本项目第三次写出未来时间戳（前两次：A-6 的「原写 15:2x 是假时间」、以及本轮上午我按预估写台账）。
规矩再钉一次：**标题时间必须来自写盘那一刻的 `date`，预估即错。**
