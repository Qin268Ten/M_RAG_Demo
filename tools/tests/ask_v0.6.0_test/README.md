# `POST /api/ask` 验收（契约 **v0.6.0**，2026-12-03 14:0x）

**为什么单独一档**：`/api/ask` 把"拒答"变成了对外行为，验收点不再是"能不能答对"，而是
**状态码语义 + 响应结构恒定 + 层序正确** 三件事。子对话自述不算数——下面每个数都是总汇报者自己跑的。

| 文件 | 谁写的 | 干什么 |
|---|---|---|
| `accept_ask.py` | 总汇报者 `5e024a9a` | 12 发真跑（含急症题与非法编码题），逐发核状态码与结构 |
| `validate_schema.py` | 区域 B `8f6ef7d1` | 拿契约 schema 反校响应：`refuse_reason` 七值枚举／`verdict` 五值非 null／`usage` 21 键／`citations` 六键 |

## 结果：状态码 12/12 对，结构 12/12 对

| # | 用例 | HTTP | 关键字段（实测） |
|---|---|---|---|
| c01 | 缺 `question`（只给 `foo`） | 400 | `unknown_field` |
| c02 | `{"question":"x","top_k":5}` | 400 | `unknown_field: top_k` |
| c03 | `{"question":"   "}` | 400 | `invalid_query`（message 用 C 原文） |
| c04 | `k=99` | 400 | `invalid_query`：「k=99 超过问答注入上限 25」 |
| c05 | 「中医正骨的方法」同进程首发 | 200 | `refused=false`、`verdict=SUPPORTED`、15 citations、`total_ms` 9,210 |
| c06 | 同题 warm | 200 | `p1=0.690989998331746`，search 29.5／rerank 7,308／generate 1,480 ms |
| c07 | 「劳动仲裁申请书怎么写」 | 200 | **`refused=true` 走 200**、`reason=low_rerank_p1`、`p1=0.101916`、`verdict=not_called` |
| c08 | 「帮我写一首关于秋天的诗」 | 200 | `reason=low_similarity_gate`、`usage.rerank_mode=null`、`p1=null`、**450 ms**（粗闸连重排都不跑） |
| c09 | `collection` 不存在 | **200** | `ok=false`、`reason=no_results`、`k=0`、0 citations（不是 404/500） |
| c10 | 「突然胸口压着一样疼还出冷汗怎么办」 | 200 | **`emergency=true` 且 `refused=true`**（急症排在拒答之前） |
| c11 | 「高血压可以吃巧克力吗，顺便推荐一部电影」 | 200 | `reason=model_no_evidence`、`p1=0.7199`（过闸后模型自判） |
| c12 | **非法 UTF-8 请求体**（同句 GBK 字节） | 200 | `question` 回显成乱码、`reason=low_similarity_gate` ⇒ **编码错误被伪装成语料缺失**，已登记 AGENTS §8 第 19 条 |

## 三条验收红线（改动这个接口时必须守住）

1. **拒答走 200**：`ok=true 且 refused=true` 是正常业务态。`ok=false`（索引未建／集合缺失）同样 200。
   状态码**只由异常决定**——把拒答翻译成 4xx/5xx，前端就没法区分"没查到"与"服务坏了"。
2. **结构恒定**：18 个顶层键在**任何分支**都要给全（含拒答与 `ok=false`），`usage` 固定 21 键、
   `citations[]` 固定六键、`verdict` 永不为 null。加键属契约变更，删键属破坏性变更。
3. **急症三键不能随异常丢掉**：503/500 的 `detail` 也带 `emergency/emergency_terms/emergency_advice`
   （`Flask/routes/qa.py:_emergency_detail`）——Ollama 挂了的时候，急症问句仍要能显示「请立即就医」。

## 延迟落点（同内存条件才可比）

warm 整链 **9.0 s/题**，其中**重排占 81%**；粗闸拦下 450 ms；`p1` 层 2.3~5.3 s；模型自判 9.3 s。
真·冷启动首调（进程刚起、chroma 未载入）实测 **48.6 s**，低空闲内存（≈2.4 GB）下 >120 s——
打开 96 万向量库需要 ≈4.3 GB。**⇒ 客户端超时建议 ≥240 s**（契约 description 已写）。
**没有流式**：`RAG/generation.py:52` 写死 `stream:false`，且第④层支撑校验跑在草稿之后，
边吐边显示会出现"答案已经上屏又要撤回"。真 token 流是跨区任务，等用户拍板。

## 跑法

```
D:\Python\python.exe -X utf8 tools/tests/ask_v0.6.0_test/accept_ask.py
```
前提：Flask 已在 `127.0.0.1:8090`（起法见 AGENTS §7 的脱管方式）、Ollama `/api/version` 有响应、
`data/index` 有 96 万库。产物落 `D:\Cache\RAG_Demo\ask_accept\accept_v060_r1.jsonl`（**带轮次后缀，禁止原地覆写**）。
