# 接口候选队列（非契约）

这里放**尚未实现**的接口设想。`OpenAPI/openapi.yaml` 只收已实现并通过自检的接口，所以新想法先落这里，
实现完成后把对应条目删掉、迁进契约、并在 `docs/API_CHANGELOG.md` 记一行。

前端在任何接口出现在 `OpenAPI/openapi.yaml` 之前，不得编写对它的调用。

## 待登记（方向待定，均为占位设想）

| 暂定路径 | 方法 | 用途 | 归属区域（Flask / RAG） | 阻塞点 |
|---|---|---|---|---|
| ~~`/api/index/rebuild`~~ | POST | 解析→切块→向量化→落盘 | B+C | **✅ 已迁进契约 v0.2.0（2026-12-01）**：`POST /api/index/rebuild`（operationId `rebuildIndex`，`Flask/routes/index.py:rebuild()` ← `RAG/api.py:ingest()`），10,000 条实测 172.5 s |
| `/api/index/rebuild/async` | POST | 异步重建：起任务返 202 + `job_id`，再轮询状态 | B+C | **本轮刻意不做**（同步版已上线）。做它需要任务状态存储（`data/` 里多一份 job 记录）＋ `RAG/api.py` 起线程/进程，属新增复杂度；且同步版客户端要忍 ≥10 分钟超时。要拍板：是否值得为 3 分钟建一套任务模型 |
| `/api/index/status` | GET | 索引块数/维度/构建时间 | C | ~~元数据落 `docs/` 还是 `data/` 未拍板~~ **已结**（定案 `data/meta/`）；**2026-12-01 前置已满足**——`build.json` 已随 ingest 真落盘（含 `collection/n_chunks/dim/chunker/clean/partial`），只差登记接口，可派 |
| `/api/documents` | GET | 列出 `data/raw/` 已入库文件 | B+C | 无，可先做 |
| `/api/documents` | POST | 上传语料（multipart） | B+C | 上传形态未定（第 8 节第 5 条） |
| `/api/documents/{id}` | DELETE | 移除某篇语料 | B+C | 需确认是否连带清理派生分块 |
| ~~`/api/search`~~ | POST | ~~纯检索，返回分块与分数~~ | C | **已迁进契约 v0.3.0（2026-12-01 由子对话 B `8f6ef7d1` 落地并实测）**，不再是队列项；见 `openapi.yaml` 的 `paths./api/search` 与 `docs/API_CHANGELOG.md`。负距离那条警告已写进契约 schema 的 description（`distance` 可为负、不得按 `>=0` 设阈值、score 不是百分比） |
| `/api/ask` | POST | 检索增强问答（可流式） | B+C | ~~LLM 仍为暂定值~~ **已定案并落地＝`qwen3.5:4b`**（AGENTS.md 5.1）；依赖 `/api/search` 先实现。⚠ 运行时上下文上限 **4096 token**（不是标称 256K），Prompt 预算按 4K 算 |
| `/api/models` | GET | 列出本机 Ollama 可用模型 | B+C | 无，可先做 |

> 2026-11-30 阻塞点刷新（总负责对话）：条目编号因 AGENTS.md 第 8 节扩充而重排，以上引用按新版编号；`chromadb` 已安装不再是阻塞项，但**装了包 ≠ 接口可实现**——`ingest/search` 仍需先定解析与切块策略，且任何一条迁进契约都要走第 4 节全流程。
>
> 2026-12-01 记一条已上线接口的已知取舍（`POST /api/index/rebuild`，实测非推测）：**同一路径的 GET 返回 404 而不是 405**。原因＝`Flask/app.py` 用 `static_url_path=""` 同源托管 `Web/`，静态规则 `/<path:filename>` 也吃 GET，会抢在 POST 规则之前命中、找不到文件即 404（PUT 仍是 405）。两者都返回 JSON `Error`、未泄 HTML，故**暂不修**——要修得改静态挂载方式（如给静态加 `url_prefix`），属影响所有接口的跨条目决策。另外该接口**同步阻塞**（全量 172.5 s），客户端超时须 ≥10 分钟，且 `ok=false` 也走 HTTP 200（把 `ok` 翻译成状态码＝B 层做业务判断，第 2 节禁止）。

## 数据源现状：Multi-CPR 已落 `data/datasets/`（2026-11-30，用户按"路 B"放置；**方向已定 medical 域**）

实测三域（逐行扫描，出处与完整字段见 `data/datasets/SOURCE.txt`）：medical 960,526 条（passage 中位 103 字）、ecom 1,002,822 条（中位 31 字）、video 1,000,000 条（中位 24 字，含一条 19,725 字异常长行）；全部 UTF-8 无 BOM、`pid<TAB>passage` 两列、无表头。每域另有 1,000 条 dev query 与 qrels，可当**检索评测集**用。

由此对 ingest 设计定下四条（实现任务下达时随任务一并下发给区域 C）：

1. **只吃 `data/raw/`，不吃 `data/datasets/`**（AGENTS.md 5.3 规矩 1）。要入库的域语料先复制/裁剪进 `data/raw/`，包内 `retrieval/*.py`、`rerank/*.py`、queries、qrels 一律不得进索引。
2. **多半可能不需要切块**：passage 本身就是切好的短段落，建议 `chunker={"name":"none"}` 一条一向量；若选 ecom/video（中位 24～31 字）同理。这直接省掉第 8 节第 1 条里"切块策略"这一整件事。
3. **全量入库不现实，先冒烟**：960,526 条 × bge-m3 单机是小时级任务，第一版取前 5,000～10,000 条即可，`build.json` 里如实记 `n_docs/n_chunks`，别让"部分索引"伪装成全量。
4. **别混域**：Multi-CPR 论文的基线就是分域训练的，通用 embedding 混三域只会互相干扰召回；真要跨域就在 Chroma metadata 加 `domain` 字段并让 `/api/search` 支持过滤（那属新增字段，走第 3.3 条）。

## 已实现并迁出契约

- `GET /api/health` —— 2026-11-30 迁至 `OpenAPI/openapi.yaml` v0.1.0

## 待办的契约变更（不是新接口，但会动契约）

| 变更 | 类型 | 触发时机 | 说明 |
|---|---|---|---|
| `Health.components.index.built` 判定收紧为"`data/index` 与 `data/meta` 均有产物" | **BREAKING（字段语义）** | 随 `ingest` 落地那一版 | 现在语料为空、`built` 从未为 `true`，**不单独空升版**；届时 `info.version` 0.1.0 → 0.2.0 + 同步 `Flask/config.py:CONTRACT_VERSION` + 改 description。判据见 AGENTS.md 5.3 第 3 条，裁定归总汇报者（2026-11-30）。 |
| `/api/index/status` 需要回传 `n_docs` / `n_chunks` / `chunker` | 新增字段 | 同上 | 数据来源就是 `data/meta/build.json`，别再从 Chroma 反查（`collection.count()` 只给块数，不给文档数与切块参数）。 |
>
> 2026-12-01 队列变更（总汇报者 `5e024a9a`）：**`POST /api/search` 已迁进契约（v0.3.0）并从队列划走**，队列里现在只剩 `/api/ask` 依赖它——`search` 上线意味着问答那一步的最后一个前置已满足，剩下的是 `RAG/api.py:answer()` 仍是桩（`RagNotImplemented`→501）与 4096 token 的 Prompt 预算。
>
> 2026-12-01 新增一条已知取舍（`POST /api/search`，B 实测非推测）：**同路径 GET 同样返回 404 而不是 405**，与 `/api/index/rebuild` 同因（`Flask/app.py:22` 的 `static_url_path=""` 让 `/<path:filename>` 抢在只声明 POST 的规则前命中）。两者都回 JSON `{"code":"not_found",...}`、未泄 HTML，**继续不修**，改法属影响所有接口的跨条目决策。
>
> 2026-12-01 记一笔跨区待办（不阻塞，但会腐蚀）：`Flask/routes/search.py:_is_embedding_error()` 用 **MRO 结构识别**（类名 `EmbeddingError` + 模块前缀 `RAG.`）来映射 503，因为第 2 节禁止 B 引用 `RAG` 的非 `api` 子模块。**干净解法＝区域 C 在 `RAG/api.py` 里把 `EmbeddingError` 随 `RagNotImplemented` 一起再导出一份**，那属跨区改动，B 已上抛、我裁定**本轮不做**：一是我要求"一次一件事"（下一个任务是重建参数），二是改完还得回头改 B 的 except，会留下半接线状态。代价要说清：**C 若改名该类，503 会静默退化成 500**，接线时要用真类验过（B 已验）。
>
> 2026-12-03 13:3x 队列变更（总汇报者 `5e024a9a`）：**`POST /api/ask` 已派给区域 B（任务 B-7，在途），`info.version` 已先升到 0.6.0、`RAG/config.py:CONTRACT_VERSION_FALLBACK` 已同步**；此期间 `check_contract.py` 会因 `Flask/config.py:CONTRACT_VERSION` 仍是 0.5.0 报**一条预期 FAIL**，B 收尾即绿。前置已全部满足（`answer()` 自 C-4 起是真实现，C-5/C-6/C-8 把判据扩到四层＋第 2.5 层、注入改 RRF、`usage` 涨到 21 键）。⚠ 本轮**不做流式**：`RAG/generation.py:52` 写死 `stream: False`，真 token 流要先由 C 加流式能力（跨区），且它与第 ④ 层"支撑校验"存在硬冲突——校验发生在草稿之后，边吐边显示意味着可能要把已显示的答案撤回。故队列里"（可流式）"这一格**本轮按"非流式一次性返回"落地**，流式留下一版决定。
