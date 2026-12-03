# 区域 A 函数留痕（Web/）

> 前端没有 HTTP 契约可登记，所以按 `OpenAPI/openapi.yaml` 第 3.5 条的**就地留痕**方式做等价记录：
> 打开文件就能看到该函数为什么存在、由哪个文件实现。本文件是区域 A 自己的索引与时间线。
> 归属说明：AGENTS.md 第 2 节把 `AGENTS.md` 与 `docs/` 的写入划给总对话，本对话只写 `Web/**`，
> 因此约定先落在这里生效，并入约束源的提案见文末第 5 节。

## 1. 格式（五段，与第 3.5 条同构）

```js
// renderHealth | A: Web/js/app.js:renderHealth() | 2026-11-30 | 新增 | 渲染四层状态+模型清单，字段缺失回退 "—"
```

依次为：**函数标识名** | **`A: 文件:函数()`**（只写区域 A 自己的文件）| **日期 `YYYY-MM-DD`** |
**变更类型（新增/修改/删除）** | **改动点一句话**。

追加规则与契约一致：

1. 函数代码与留痕注释必须**同一次改动内**一起写完，缺注释视为该函数未记录。
2. 同一函数每改一次，就在它的注释块下**按时间正序追加一行**（最新在最下），**旧行不得删改**。
3. 无函数载体的改动用同款五段，落在文件顶部注释块，标识名位置写锚点：
   `Web/index.html` 用结构块（如 `index.html#layer-rows`），`Web/css/app.css` 用选择器组（如 `app.css:--tokens`）。
4. 引用后端一律写契约里的 `operationId`（如 `getHealth`）或注册名（`api.js:ENDPOINTS.health`），
   **不在 `api.js` 之外的文件写 `/api/...` 字面量**——自检脚本只对带引号的写法判越界，但约定统一用 `operationId`，免得手滑加引号直接 FAIL。
5. 全局时间线记在本文件第 4 节（页面级改动），不动 `docs/API_CHANGELOG.md`（那是接口级时间线，归总对话写）。

## 2. 当前登记（已实现且自测通过才进这张表）

| 标识名 | 位置 | 日期 | 类型 | 作用 |
|---|---|---|---|---|
| `ENDPOINTS.health` | `Web/js/api.js` | 2026-11-30 | 新增 | 注册名 → 契约 `getHealth`；路径唯一登记处，前端按名字调用 |
| `call()` | `Web/js/api.js` | 2026-11-30 | 新增 | 全站唯一 `fetch` 出口：取注册路径、补 `Accept`、非 2xx 抛 Error 并挂 `status`/`payload` |
| `window.API` | `Web/js/api.js` | 2026-11-30 | 新增 | 冻结导出 `call` + `ENDPOINTS`，供其他区域 A 脚本使用 |
| `$()` | `Web/js/app.js` | 2026-11-30 | 新增 | `querySelector` 简写，全站唯一取元素入口 |
| `badge()` | `Web/js/app.js` | 2026-11-30 | 新增 | 生成 OK/PENDING 徽标 HTML，纯样式映射 |
| `renderHealth()` | `Web/js/app.js` | 2026-11-30 | 新增 | 渲染四层状态行 + 模型与语料四格 + 本机模型清单 + `rag.issues` |
| `renderError()` | `Web/js/app.js` | 2026-11-30 | 新增 | 失败时状态灯转橙、状态表替换为单行 ERROR，不重试不弹框 |
| `probe()` | `Web/js/app.js` | 2026-11-30 | 新增 | 拉一次 `health`，期间禁用「重新检测」按钮防重复点击 |
| `onReady`（DOMContentLoaded 回调） | `Web/js/app.js` | 2026-11-30 | 新增 | 绑定按钮点击 + 自动首检，全脚本唯一副作用入口 |
| `index.html#page` | `Web/index.html` | 2026-11-30 | 新增 | 单页骨架：topbar + 三张 card + footer |
| `index.html#layer-rows` | `Web/index.html` | 2026-11-30 | 新增 | 四层状态表体，由 `renderHealth()` 整块替换 |
| `index.html#model-list` | `Web/index.html` | 2026-11-30 | 新增 | 摘要四格与模型胶囊容器 |
| `index.html#issues` | `Web/index.html` | 2026-11-30 | 新增 | `rag.issues` 文案容器（空则显示「无」） |
| `app.css:--tokens` / `shell` / `cards` / `table` / `chips` / `aside` | `Web/css/app.css` | 2026-11-30 | 新增 | 顶部注释块列出六组选择器及职责，全站只此一处取色 |

### 2026-12-01 追加（契约 v0.3.0：`searchCorpus` + `rebuildIndex` 两件 UI）

| 标识名 | 位置 | 日期 | 类型 | 作用 |
|---|---|---|---|---|
| `ENDPOINTS.search` | `Web/js/api.js` | 2026-12-01 | 新增 | 注册名 → 契约 `searchCorpus`；**只能 POST**（同路径 GET 被静态挂载抢占返 404，已知不修） |
| `ENDPOINTS.rebuild` | `Web/js/api.js` | 2026-12-01 | 新增 | 注册名 → 契约 `rebuildIndex`；破坏性、同步阻塞 |
| `TIMEOUTS` | `Web/js/api.js` | 2026-12-01 | 新增 | 按接口分档：health 10 s / search 20 s（首调 2.2 s）/ rebuild 900 s（契约要求 ≥10 分钟） |
| `call()` | `Web/js/api.js` | 2026-12-01 | 修改 | 支持 `options.json`（自动 stringify + `Content-Type`）与 `options.timeoutMs`（`AbortController`，超时抛 `err.timeout`）；不传则行为不变 |
| `postJson()` | `Web/js/api.js` | 2026-12-01 | 新增 | 面板侧唯一写请求入口，超时缺省取 `TIMEOUTS[注册名]` |
| `window.API` | `Web/js/api.js` | 2026-12-01 | 修改 | 追加导出 `postJson` / `TIMEOUTS` |
| `mk()` / `clearEl()` / `badgeEl()` / `fmtVal()` | `Web/js/app.js` | 2026-12-01 | 新增 | 共享 DOM 工厂：`createElement`+`textContent`、`textContent=""` 清空、可空字段统一「—」；语料与后端文案的唯一落页面路径 |
| `renderHealth()` | `Web/js/app.js` | 2026-12-01 | 修改 | 第二行文案「检索算法未实现」→「检索已上线 · 问答未实现」 |
| `renderError()` | `Web/js/app.js` | 2026-12-01 | 修改 | 状态表改由 `mk()/badgeEl()` 组装，不再把 `err.message` 拼进 `innerHTML` |
| `window.App` | `Web/js/app.js` | 2026-12-01 | 新增 | 区域 A 内部共享出口（`$ mk clearEl badgeEl fmtVal probe`），面板脚本经它取用，避免全局 `const` 重名 |
| `panel setPending fmtScore fmtMs renderSummary renderNotice renderIssues renderHits renderResult renderError runSearch onSubmit onReady` | `Web/js/search.js`（新文件） | 2026-12-01 | 新增 | 检索面板全流程；整体 IIFE 包裹，不泄漏全局 |
| `panel CONFIRM_TEXT fmtElapsed setRunning renderResult renderError run onClick onReady` | `Web/js/rebuild.js`（新文件） | 2026-12-01 | 新增 | 重建面板全流程；同样 IIFE 包裹 |
| `index.html#search-panel` / `#search-disclaimer` | `Web/index.html` | 2026-12-01 | 新增 | 检索卡片与常驻免责句 |
| `index.html#rebuild-panel` | `Web/index.html` | 2026-12-01 | 新增 | 重建卡片：按钮 + spinner/计时 + 摘要 + issues |
| `index.html#page` | `Web/index.html` | 2026-12-01 | 修改 | 五张 card + 四个脚本，加载顺序固定 api→app→search→rebuild |
| `index.html#issues` | `Web/index.html` | 2026-12-01 | 修改 | 「当前阶段」正文改写为已上线/未上线的如实口径 |
| `app.css:search-form` / `notices` / `hits` / `progress` / `danger` | `Web/css/app.css` | 2026-12-01 | 新增 | 五组新选择器，样式全部集中在 css，HTML 无内联样式 |

### 2026-12-02 追加登记（任务 A-5：契约 0.5.0 rebuild 确认闸门的前端接线）

| 标识名 | 位置 | 日期 | 类型 | 作用 |
|---|---|---|---|---|
| `REBUILD_CONFIRM` | `Web/js/api.js:21-22` | 2026-12-02 | 新增 | 删库口令的**全站唯一定义处**（`const REBUILD_CONFIRM = "DROP_INDEX"`）；比对与请求体都引用它，其它文件不再出现该字面量 |
| `window.API` | `Web/js/api.js:94-95` | 2026-12-02 | 修改 | 冻结导出追加 `REBUILD_CONFIRM` |
| `ENDPOINTS.rebuild` | `Web/js/api.js:17` | 2026-12-02 | 修改 | 追加留痕行：请求体必填 `confirm`，缺失/不符 400 `confirmation_required`（在 `ingest()` 之前 return） |
| `postJson()` | `Web/js/api.js:83-84` | 2026-12-02 | 修改 | 作废旧行「rebuild 允许整体缺省」；刻意不在本函数里替调用方注入 `confirm`（否则"忘记带口令"这条失败模式被藏起来） |
| `PROMPT_TEXT` | `Web/js/rebuild.js:28-37` | 2026-12-02 | 修改 | 常量由 `CONFIRM_TEXT` 改名，载体 `window.confirm` → `window.prompt`，**默认值传空串**（预填口令＝把闸门降格成回车键）；文案含"为什么"（medical_full 960,526 条 / 先 drop 再跑约 5 h03m / built=false / 续跑参数传不到 HTTP） |
| `onClick()` | `Web/js/rebuild.js:152-158` | 2026-12-02 | 修改 | 严格相等比对 `answer !== API.REBUILD_CONFIRM` → return：**不 trim、不小写化、不忽略 null、不回显用户输入、不发请求、不改任何状态** |
| `run()` | `Web/js/rebuild.js:109-115` | 2026-12-02 | 修改 | 请求体 `{}` → `{ confirm: API.REBUILD_CONFIRM }`；limit/collection/batch_size 仍不传＝服务端默认 |
| `ERROR_HINTS` / `fmtDetail()` / `renderError()` | `Web/js/rebuild.js:90-127` | 2026-12-02 | 新增/修改 | 失败不再只报"重建失败"：摊成 `HTTP / code / 后端 message 原文 / detail 摊平`，再按 code 追一句性质判语（闸门拦下 ≠ 服务挂了 ≠ 库被删） |
## 3. 刻意不登记（等接口进契约才能做）

`OpenAPI/ENDPOINT_QUEUE.md` 里的 8 条（documents / index / search / ask / models）都**未登记进契约**，
所以页面目前没有上传入口、检索框、问答区、重建索引按钮——写出来就是调不存在的接口，违反 AGENTS.md 第 3.1 条。
要做这些面板，先走 AGENTS.md 第 4 节把接口落契约，再回这里新增函数条目。

> **2026-12-01 更新（旧段落按历史保留，不改写）**：上面这段的现状已部分失效——`POST /api/search`（`searchCorpus`）
> 与 `POST /api/index/rebuild`（`rebuildIndex`）已随契约 v0.3.0 登记并通过服务端实测，所以检索面板与重建按钮本轮做了。
> 仍不做的：**问答/答案面板**（`answer` 仍是桩、`/api/ask` 不在契约里，写了自检就红）、上传入口、语料列表、模型列表。
> 队列里剩余 6 条一旦进契约，同样先改契约再回这里加条目。

## 4. 页面级时间线（追加式，最新在最下）

- **2026-11-30（区域 A 对话）** 建立本文件；为 `api.js` 3 个登记项、`app.js` 6 个函数、`index.html` 4 个结构块、
  `app.css` 6 组选择器补齐五段留痕注释（**纯注释新增，未改任何渲染逻辑与样式值**）。
  顺带把 `#layer-rows` 空态文案由 `等待 /api/health 响应…` 改为 `等待健康检测响应…`，
  让「`/api/` 字面量只出现在 api.js」从首轮起就成立。
  验证：`python tools/check_contract.py` → `OK`；`node --check` 两个 js 文件语法通过。
- **2026-12-01（区域 A 对话，任务 c）** 加检索面板与重建按钮：新增 `js/search.js`、`js/rebuild.js` 两个文件，
  `api.js` 注册 `search`/`rebuild` 两个名字与分档超时，`app.js` 补共享 DOM 工厂并导出 `window.App`，
  `index.html` 加两张 card + 常驻免责句 + 两个 script 标签，`app.css` 加五组选择器。
  **一次例外的删行**：应用户点名，`index.html#issues` 的 2026-11-30 注释行里「接口登记前不出现任何检索/问答控件」
  这句已失效的约束被删掉（旧行其余部分与 2026-11-30 时间线条目都保留），删改理由与新口径各追加一行——
  这是「旧行不删」的第一次豁免，仅限用户明确点名删旧口径，不构成惯例。
  同轮把 `renderHealth()` 第二行与「当前阶段」正文两处过期文案改成如实表述。

- **2026-12-01（区域 A 对话，任务 c）浏览器实测回填的两处修正**：
  ① `setPending()` 收尾时把刚渲染好的汇总擦掉（`clearEl` 无条件执行）——已收进 `on=true` 分支，实测修好后
  结果区保留 `命中 10 条 / 端到端 155.83 ms` 等胶囊；
  ② `#search-query` 的 `required` 会把**纯空白**判成「值缺失」：既拦住 submit、又弹浏览器 locale 原生气泡（文案不归我们控制，
  还会把自动化卡住）。已摘掉 `required`，空串与纯空白一律发给后端，`invalid_query` 的 message 成为唯一口径
  （curl 实测原文「query 是空串/纯空白：向量无意义，不返回空列表假装查过了」）。代价：空查询多一次约 5 ms 往返。
  两条都各自在对应函数/锚点的注释块下追加了一行，旧行未删。
- **2026-12-01（区域 A 对话，任务 d）** 新增普通用户页：`user.html`(50 行) + `js/user.js`(158 行) + `css/user.css`(103 行) 三个新文件，
  对 `index.html` 只加页脚一行入口链接、对 `app.css` 只加一条 `.page-link` 样式，其余工作台内容与样式未动；**零契约变更**。
  同轮把本文件的节号重排为「5 用户页 / 6 提案 / 7 工作台硬要求落点」（原 5 提案、6 硬要求、7 用户页的物理顺序读不顺），
  并同步把 `user.html`、`js/user.js` 注释里的「TRACE 第 7 节」引用改成「第 5 节」——这是同日交付物内部的指针修正，不涉及历史留痕内容。

- **2026-12-01（区域 A 对话，任务 A-4）切库后的前端口径修正**（契约 v0.4.0，BREAKING：默认 collection `medical_10k`→`medical_full`、默认 k `10`→`20`；`data/index` 现为 960,526 条全量库）。
  改了 **1 个数值 + 5 处可见文案**，其余全是就地追加的留痕行：`js/api.js:30` `TIMEOUTS.search` 20000→**120000**（旧值在新事实下**首查必然超时**，实测冷启动 25.7 s）；
  `js/user.js:80` 与 `user.html:30` 两句轻提示去掉「部分／不是完整医学资料库」（切库后成了假话，且前端无可靠字段支撑该判断）；
  `index.html:46` 冷启动数字、`index.html:73-77` 重建提示重写、`js/rebuild.js:29-33` 二次确认文案重写（**最后一道闸不能写假数**）。
  `TIMEOUTS.rebuild` **刻意仍为 900 s**：放大到 6 小时等于把「不该点的按钮」伪装成「只是慢一点的按钮」，代价（页面报超时但服务端仍在跑）改为在面板与确认文案里明说。
  `css/user.css` **一行样式未改**，只补一条留痕说明 20 段下的表现（见第 5.6 节）。免责句两处（`index.html:65`、`user.html:39`）原文未动。
  验证：`python tools/check_contract.py` → `契约接口 3 个 / 代码路由 3 个` + `OK`；HTTP 拉取 `/user.html` 200 / 4405 字节 / `charset=utf-8`、`/index.html` 200 / 10686 字节，
  剥注释后的可见文本已无 `172.5`／「当前索引是部分索引」／「不是完整医学资料库」，接口实测 `requested_k=20 n_results=20 collection_count=960526 issues=[]`。
  ⚠ **浏览器目视这一项本轮未完成**（不是通过）：内置浏览器面板不可见，`tab.activate()` 返回 `Browser tab did not become visible`，`documentElement.clientWidth=0`，
  截图与真实视口几何拿不到；权限审批通路在总汇报者侧（六次 `expired`），子对话不再重试。已拿到的浏览器侧证据只有 **DOM 层断言 + 强制容器宽度下的计算布局**，逐条标注在第 5.6 节。

- **2026-12-02（区域 A 对话，任务 A-5）** 把契约 0.5.0 的删库确认闸门接到前端：`api.js` 定义口令常量（唯一字面量处）并导出，
  `rebuild.js` 的二次确认由 `window.confirm` 升级为 `window.prompt` 逐字输入（默认值留空），请求体由 `{}` 改成 `{confirm: API.REBUILD_CONFIRM}`，
  `renderError` 拆出 `code` 与摊平的 `detail`（含后端真实返回的 `expected`/`present`/`received`）并按码追判语。
  **红线遵守**：全程没有向服务端提交过一次带正确口令的重建——页面侧用 `window.fetch` 打桩只截 `/api/index/rebuild` 一条（其余透传），
  断言完把覆盖清掉；真起服务的窗口只发负例（空体 / 错口令 / 空串 / null / 整数 / 尾随空格 / 契约外字段），全部 400 且之后 `built=true`、检索仍回 960526 条。
  详细实测与"前端明文写死口令"的价值判断见第 8 节。
- **2026-12-03（区域 A 对话，任务 A-6）** 普通用户页从「直列资料块」改为「**答案为主 + 来源折叠成小标签**」，接上契约 0.6.0 的 `POST /api/ask`（operationId `postAsk`）：
  `api.js` 注册 `ask` 并把 search/ask 超时抬到 **240 s**；`js/user.js` 整文件重写（162 → **287 行**），新增 `SOURCE_POOL_K`/`STAGES`/`stageTimers`/`resetBlocks`/`renderEmergency`/`renderAnswer`/`renderSources`/`bindExamples` 八个对象，
  `user.html` 加 `#u-emergency`/`#u-answer`/`#u-caveat`/`#u-sources`（含 `#u-tags`+`#u-source-detail`）/`#u-examples` 五块、删 `#u-hits`（50 → **78 行**）；
  `css/user.css` 只加五组选择器与两枚急症变量（104 → **154 行**），配色/字号/栅格未动；顺手修掉 `index.html`「当前阶段」的两处硬编假话（删「契约 v0.3.0」、「问答仍未实现」改成如实描述，**不新增任何数字**）。
  来源正文靠**并发一发 `search{k:100}`** 建 `pid→原文` 映射（`/api/ask` 的 citations 六键里没有 text），查不到显示「正文不可用（pid=…）」不丢标签。
  浏览器实测五发全过（详见第 5.7 节），**其中两个是我自己写出来、被实测抓到的静默 bug**：① `resetBlocks` 把装静态子节点的 `#u-sources` 一起 `clearEl`，导致 `#u-tags`/`#u-source-detail` 被从文档里删掉、标签整块渲染不出来且控制台零报错；② `setPending(false)` 无条件清状态行，把刚写好的「知识库现在不可用」擦掉——**与 12-01 任务 c 那条「收尾 clearEl 把汇总擦掉」是同一个坑重犯**，已记进第 5.7 节。
- **2026-12-03（区域 A 对话，任务 A-7）** 新增**独立说明页** `flow.html`(216 行) + `css/flow.css`(151 行)，**零 JS、零请求**（页面里没有任何 `<script>`，`document.scripts.length=0`）；
  工作台 `Web/index.html`(122 → **124 行**) 顶栏 `.meta` 内加一条**纯静态链接**「管线流程图」→ `flow.html`，复用页脚那条 `.page-link` 既有样式，因此 `css/app.css` **一行未改**。
  内容照抄 `docs/RETRIEVAL_SPEC.md` §1/§2/§3/§7 与 `AGENTS.md` 5.4，**不另写一套口径**；页面**不出现任何参数数值**（详见第 10 节）。同批做了本文件的机器路径脱敏，**最终口径按总汇报者当天更正后的版本执行：只换 2 处 scratch 根 → `$SCRATCH`，cache 根与仓库根属环境事实保留**，过程与判据见第 10.5 节。

- **2026-12-03（区域 A 对话，任务 A-8）** 普通用户页渲染层两件事：**答案里的「（依据段落 1、3）」变成上标小角标**（点角标→展开并定位那条来源；越界编号降级成不可点的灰角标，不留假链接）＋**来源区改成两级折叠**（整块默认只留一行开关，每条默认只占一行「序号 + pid + 摘取」，点该行才就地展开**完整原文**）。
  改动三个文件：`js/user.js` 287 → **415 行**、`css/user.css` 154 → **200 行**、`user.html` 78 → **80 行**；**零契约变更、零新增接口**（`js/api.js` 一行未动），`docs/` 未碰。同批修掉一个只有量布局才会暴露的 CSS 坑（作者样式的 `display:grid` 压过 `[hidden]` ⇒ 折叠完全没生效），详见第 5.8 节。

- **2026-12-03（区域 A 对话，任务 A-9）** 修用户报的折叠开关 bug（**同一次页面加载里每问一次就给静态按钮多绑一个监听器** ⇒ 第 2 问之后开关"点不动"、角标打开后收不回）。
  改动**只一处搬移**：监听器从 `renderSources()` 里删掉，改到 `DOMContentLoaded` 与表单 submit 同一批绑（一次性）。`js/user.js` 415 → **423 行**；
  同族自查另 4 个绑定点全部干净（两条是每轮新建的动态元素、两条本来就在初始化里）。验收按**不刷新连问 3 次**跑，逐次列 `hidden`/`aria-expanded`/字样，见第 5.9 节。

## 5. 普通用户页（`Web/user.html`，2026-12-01 任务 d）

定性：`index.html` ＝后部人员/运维工作台（保留不动，只多一个页脚入口）；`user.html` ＝给普通用户看的单栏原文检索页。
本轮**零契约变更**——新增的是静态文件，静态托管不是接口，不进 `openapi.yaml`；用的还是已登记的 `searchCorpus`。

### 5.1 登记表（追加，旧行不动）

| 标识名 | 位置 | 日期 | 类型 | 作用 |
|---|---|---|---|---|
| `user.html#page` / `#u-form` / `#u-scope` / `#u-notice` / `#u-hits` / `#u-disclaimer` / `#u-foot-link` | `Web/user.html`（新文件 50 行） | 2026-12-01 | 新增 | 单栏页：标题+说明、输入框与查找按钮、轻提示、状态行、结果列表、醒目免责句、页脚互链；只加载 `js/api.js` + `js/user.js` |
| `mk / clearEl / fmtVal / fmtCount / els / setPending / say / renderScope / renderHits / renderResult / FRIENDLY / renderError / run / onSubmit / onReady` | `Web/js/user.js`（新文件 158 行，IIFE） | 2026-12-01 | 新增 | 本页全流程，无第二处请求入口 |
| `user.css:--utokens / base / form / hint / hits / disclaimer / foot` | `Web/css/user.css`（新文件 103 行） | 2026-12-01 | 新增 | 浅色主题七组选择器，与 `app.css` 零混写 |
| `index.html#page-link` | `Web/index.html:105-106` | 2026-12-01 | 新增 | 工作台页脚指向 `user.html` 的相对链接（本轮对 `index.html` 的唯一改动） |
| `app.css:page-link` | `Web/css/app.css:97-98` | 2026-12-01 | 修改 | 上面那条链接的样式，一条 |

### 5.1-A4 追加登记（任务 A-4：切库后口径修正，只改文案与一个超时数值）

| 标识名 | 位置 | 日期 | 类型 | 作用 |
|---|---|---|---|---|
| `TIMEOUTS` | `Web/js/api.js:21-33` | 2026-12-01 | 修改 | `search` 20000 → **120000**（冷启动首查实测 25.7 s，旧值必超时）；`rebuild` 维持 900000 并写明「超时只代表客户端停止等待」；对象由单行改多行以便逐键注释，`health` 未动 |
| `ENDPOINTS.search` | `Web/js/api.js:12` | 2026-12-01 | 修改 | 追加留痕行：契约 v0.4.0 服务端默认 collection/k 变了，本文件不复制这两个默认值 |
| `ENDPOINTS.rebuild` | `Web/js/api.js:16` | 2026-12-01 | 修改 | 追加留痕行：默认目标已是 medical_full，点它＝drop 现役全量库 + 约 5 小时，续跑参数传不到 HTTP |
| `renderScope()` | `Web/js/user.js:75,80` | 2026-12-01 | 修改 | 轻提示去掉「部分／不是完整」，改中性陈述；数字仍只来自 `counts.collection_count`，无 960526 常量 |
| `user.html#u-scope` | `Web/user.html:29-30` | 2026-12-01 | 修改 | 首屏句去掉全量判断，仍不含数字；`#u-disclaimer`（`:39`）原文未动 |
| `index.html#rebuild-panel` | `Web/index.html:70,73-77` | 2026-12-01 | 修改 | 重建提示重写（96 万条 / 5 h03m / 先 drop 现役库 / 续跑不可达 / 900 s 盖不住 / 不要点） |
| `index.html#search-panel` | `Web/index.html:42,46` | 2026-12-01 | 修改 | 冷启动口径 2.2 s→25.7 s、warm 114～125→261～284 ms，并注明超时已调 120 s（任务书第 4 条只点名 `:71`，此处属同类过期事实、同批修正） |
| `CONFIRM_TEXT` | `Web/js/rebuild.js:27,29-33` | 2026-12-01 | 修改 | 二次确认重写；这是破坏性操作前最后一道闸，旧句「实测 10,000 条约 172.5 s」已作废 |
| `setPending()` / `runSearch()` | `Web/js/search.js:32,147` | 2026-12-01 | 修改 | **纯追加留痕，代码未动**：记录新冷启动时长与 120 s 超时来源，并说明工作台始终显式传 k |
| `setPending()` / `renderHits()` / `run()` | `Web/js/user.js:55,84,140` | 2026-12-01 | 修改 | **纯追加留痕，代码未动**：25.7 s 首查的用户体感、20 段下的 DOM 结构、服务端默认值变更不影响「只带 query」策略 |
| `user.css:hits` | `Web/css/user.css:9` | 2026-12-01 | 修改 | **纯追加留痕，样式一行未改**：记录 20 段下 `.u-hits` 自然流不折叠的取舍 |

### 5.1-A6 追加登记（任务 A-6：用户页问答化，契约 0.6.0 `postAsk`）

| 标识名 | 位置 | 日期 | 类型 | 作用 |
|---|---|---|---|---|
| `ENDPOINTS.ask` | `Web/js/api.js:15-16` | 2026-12-03 | 新增 | 注册名 → 契约 `postAsk`；**字段名是 `question` 不是 `query`**（写成 query 实测 400 `unknown_field`） |
| `TIMEOUTS.ask` / `search` | `Web/js/api.js:35-43`（search `:38`、ask `:40`） | 2026-12-03 | 修改 | 两档都抬到 **240 s**（ask warm 整链 9.0 s、冷启动首调 48.6 s、低内存 >120 s；B 在契约 description 里也建议 ≥240 s） |
| `SOURCE_POOL_K` | `Web/js/user.js:11-12` | 2026-12-03 | 新增 | 并发 search 的条数＝100（证据池 RERANK_POOL=100 ⇒ 注入的 15 段可能不在余弦前 15，取小了标签展不出正文）；只作请求参数，页面不出现该数字 |
| `STAGES` / `stageTimers` / `setPending()` | `Web/js/user.js:17-22, 74, 80-92` | 2026-12-03 | 新增/修改 | 分阶段中性进度：「正在检索相关段落…」→（0.9 s）「正在比对证据…」→（8 s）「正在生成回答…」；整段等待只写 3 次 DOM，不承诺百分比/剩余秒数；**不做假流式打字机** |
| `resetBlocks()` | `Web/js/user.js:112-122` | 2026-12-03 | 新增 | 每次提交清空上一次的急症条/答案/来源——防"上一次急症提示挂在这次答案上" |
| `renderEmergency()` | `Web/js/user.js:124-136` | 2026-12-03 | 新增 | 急症置顶条，文案取响应 `emergency_advice`＋`emergency_terms`；**拒答分支与 503/500 的 `detail` 都要渲染** |
| `renderAnswer()` | `Web/js/user.js:138-149` | 2026-12-03 | 新增 | 答案主体＝响应 `answer` 原样（拒答时即固定话术），前端不拼文案；`caveat="low_confidence"` 挂降级提示 |
| `renderSources()` | `Web/js/user.js:151-185` | 2026-12-03 | 新增 | 来源小标签（只给注入序名次 + pid）与点开区（原文 + pid + 文件名）；无正文写「正文不可用（pid=…）」；`score`/`char_start` 等一律不渲染 |
| `renderResult()` | `Web/js/user.js:187-198` | 2026-12-03 | 修改 | 分流顺序 **先 ok → 再 emergency → 再 refused**；`ok=false` 不渲染答案区块 |
| `FRIENDLY` / `renderError()` | `Web/js/user.js:200-213, 215-229` | 2026-12-03 | 修改 | 补 5 个 400 码与 2 个 503 码的用户文案（服务类明确写"这不是没有查到"）；失败也先渲染急症条；仍不显示 code/message/detail 原文 |
| `run()` | `Web/js/user.js:231-260` | 2026-12-03 | 修改 | 并发两发：`ask{question}` ＋ `search{query, k:100}`；映射那发失败不阻断问答 |
| `bindExamples()` | `Web/js/user.js:262-270` | 2026-12-03 | 新增 | 三道示例问句**只填不提交**；来历见第 9 节 |
| `user.html#u-emergency` / `#u-answer` / `#u-caveat` / `#u-sources` / `#u-examples` | `Web/user.html:50,53,56,59-61,33-38` | 2026-12-03 | 新增 | 五个新区块，默认 `hidden`、首屏零请求 |
| `user.html#u-hits` | 原 `Web/user.html` | 2026-12-03 | 删除 | 直列资料块容器删除；其三条硬约束原样搬进 `renderSources` 的点开区（留痕在 `js/user.js` 末尾的"已删除对象留痕"块） |
| `user.css:qa` | `Web/css/user.css:97-136`（窄屏补 `:150-153`） | 2026-12-03 | 新增 | 五组新选择器 + 两枚急症变量；**免责句样式与既有配色变量一字未改** |
| `index.html#当前阶段` | `Web/index.html:102-105` | 2026-12-03 | 修改 | 删掉硬编「契约 v0.3.0」（版本只走 `getHealth` 回显）与「问答（answer）仍未实现」，改为不漂移的策略描述 |
### 5.2 五条硬要求在用户页的落点

1. **正文禁 `innerHTML`**：`js/user.js:11-17` 的 `mk()` 是唯一落文本的路径，`renderHits()` 在 `js/user.js:82-93`
   （正文 `:86`、pid `:88`、来源 `:89`）。`grep -n innerHTML js/user.js` 只命中 10/18/81 三行**注释**，没有任何一处属性写入。
2. **不用 `distance` 做阈值、不把 `score` 当百分比**：用户页干脆两个都不显示；分流判据只有 `data.ok`（`js/user.js:100-114`）。
   代码里对这两个词的唯一引用是注释（`:81`、`:95`），运行路径不读 `r.distance`/`r.score`，页面上也不出现（浏览器实测 `body.innerText` 不含 `distance`/`score`）。
3. **`ok=false` 也是 200**：`js/user.js:100-114` 把它翻成「知识库当前不可用，请稍后再试。这不是没有匹配，而是检索通路没跑通。」，
   与「没有查到相关段落」（`:108`）是两句不同的话，不静默；`data.issues` 的后端原文（collection 名、`data/meta` 路径）**不渲染也不 console.log**，
   失败码走 `FRIENDLY` 映射表（`js/user.js:116-121`）＋ `FALLBACK`（`:122`），未列出的码不猜语义。
4. **不清洗/不截断/不高亮**：`renderHits()` 原样 `textContent`；CSS 用 `white-space: pre-wrap` + `overflow-wrap: anywhere`（`css/user.css:74-77`），
   无 `line-clamp`/`text-overflow`；`char_start/char_end` 根本不进请求处理路径。
5. **不伪造全量**：首屏轻提示 `user.html:29` 是不带数字的诚实句；数字只在首次检索后由 `renderScope()`（`js/user.js:74-80`）
   从 `counts.collection_count` 取并加千分位（`fmtCount()` `:31-36`），字段缺席就退回首屏那句、绝不猜数。
   全文没有任何索引条数常量。

### 5.3 三个决策（为什么这么做、为什么不选别的、代价）

- **决策一：不加载 `js/app.js`，`mk/clearEl/fmtVal` 在本文件重写一份。**
  任务书说「可复用 `window.App`，但 app.js 也得在 user.html 里加载」——实测那条路的代价是 `app.js` 的 DOMContentLoaded 回调会无条件 `probe()`，
  也就是用户页首屏就去调 `health`，直接违反 §2「首屏不要调 health」；而且 `renderHealth()` 会去取用户页不存在的 ID 而抛 TypeError。
  另一条更干净的路是把工厂抽成 `js/dom.js` 两页共用，但那要改 `app.js` 与 `index.html` 的脚本块，与「`index.html` 保留不动」冲突。
  所以选了重复 6 行工具函数：两个受众的页面彻底解耦，改工作台弄不坏用户页。代价＝三处小重复，将来若要合并必须先做 `dom.js` 抽取。
- **决策二：首屏不做任何就绪检查**（连 `components.index.built` 都不读）。
  理由：`built` 对用户没有可执行含义，读它就要在页面上解释内部状态；少一次往返、少一处泄露。
  代价：服务没起来时用户看到的是 `FALLBACK` 那句「查询没有成功，请稍后再试」，而不是「知识库还没建好」——真要区分就得让 `Health` 多返字段，属跨区改动，已上抛未自行做。
- **决策三：pending 只写一次文案，不挂 `setInterval`。**
  理由：工作台那种每秒改 DOM 的计时器会让浏览器自动化在请求期间一直等不到稳定 DOM（上轮实测一次调用被拖到 20～130 s），用户也没必要看秒表。
  代价：首调 2.2 s 冷启动期间没有进度反馈，只有一个静态「正在查找…」。工作台的计时器按任务书保留不动。
  **本轮实测修正（2026-12-01，别把延迟全记在计时器头上）**：用户页零计时器，`waitForStableDom:false` 下提交与读取分别 3.4 s / 1.6 s（确实不再被拖），
  但同一次「建 tab + goto + 读首屏」仍花了 53.9 s——说明本环境自动化本身有几十秒抖动，`setInterval` 只是**放大**等待、不是唯一来源。
  结论不变（用户页不放计时器），但「没计时器就快」这个因果要打折，验收时别拿它当判据。

### 5.4 刻意不做

`k` 下拉、同文去重、集合名输入、契约版本号、模型清单、Ollama 延迟、`timings`/`counts` 汇总（除 `collection_count` 那一句）、
`chunk_id`/`doc_id`/`char_start`/`char_end`、相关度小数、重建按钮、任何「生成回答/引用章节」——
`answer()` 仍是桩、`/api/ask` 不在契约，写了自检就红。请求体只带 `query`（`js/user.js:137-144`），
`k`/`dedup`/`collection` 全部走服务端默认，避免前端多一处漂移点。

### 5.5 两个页面互链

- `Web/index.html:105-106` 页脚「普通用户页：user.html」→ `user.html`（相对路径，本轮对工作台文件的唯一改动）。
- `Web/user.html:44` 页脚「内部工作台」→ `index.html`（相对路径，样式 12px 次级灰、hover 才变主色，刻意不起眼）。
- 两条都是纯静态链接，不涉及路由与契约；`Flask/app.py` 的 `static_url_path=""` 已让 `/user.html` 直接命中，本轮未动 Flask。

### 5.6 任务 A-4 之后：行号漂移、20 段实测、以及**没做完的那半项**

### 5.6.1 第 5.2 / 第 7 节引用的行号已漂移（旧行按规矩不改，此处给新值）

| 旧引用 | 现位置 |
|---|---|
| `user.html:29` 首屏轻提示 | `Web/user.html:30`（上方多了一行留痕注释） |
| `user.html:38` 免责句 | `Web/user.html:39` |
| `user.html:44` 页脚互链 | `Web/user.html:45` |
| `js/user.js:11-17 / 74-80 / 82-93 / 100-114 / 116-121 / 137-144` | 各 +1～+4：`mk 12-18`、`renderScope 76-82`、`renderHits 86-97`、`renderResult 104-118`、`FRIENDLY 120-125`、`run 142-149` |
| `index.html:64` 工作台免责句 | `Web/index.html:65` |
| `index.html:70-71` 重建提示 | `Web/index.html:73-77`（由 2 行扩到 5 行） |
| 文件行数 | `index.html` 115→**121**、`user.html` 50→**51**、`api.js` 71→**85**、`user.js` 158→**162**、`rebuild.js` 132→**133**、`search.js` 174→**176**、`css/user.css` 103→**104**、`app.js` 123 与 `css/app.css` 158 **未动** |

### 5.6.2 20 段下的实测（默认 k 由 10 变 20 的直接后果）

同一问句「太溪的准确位置在哪里」，请求体只带 `query`，服务端返回 `requested_k=20 / k=20 / n_results=20 / collection=medical_full / counts.collection_count=960526 / issues=[]`；
20 段正文合计 **1109 字**（max 243、min 10、首段 155），响应体 11,935 字节。含 HTML 标签/实体的段本问句 **0/20**（语料整体 5.52%，不清洗的规矩不变）。

渲染侧断言：`#u-hits` 子元素 **20 个**、每个 `li` 仍只有 **2 个孩子**（正文 + meta）、`title` 属性 **0 个**、`script/style/iframe/img/a` **0 个**、
`innerHTML !== textContent` 的元素 **0 个**（即语料没被当 HTML 解析）、卡片之间 `overlap=0`、最小间距 11 px、
`#u-notice`＝「以下段落按与问题的匹配程度排列，共 20 段。」、`#u-scope`＝「本次检索范围：960,526 条中文医疗问答段落。」（数字来自响应）、按钮恢复「查找」且可用。
工作台侧同样跑通：`k` 下拉选 20 → 20 条，摘要胶囊显示 `集合 960526 条 / 端到端 252.71 ms / k=20（请求 20）/ medical_full · bge-m3:latest · dim 1024`，`issues` 空。

**结论：20 段不撑坏布局**——`.u-hits` 是 `display:grid; gap:12px` 的自然流列表，条数只影响页面高度，不影响宽度或叠压。
按 20 段计：桌面宽度下列表高约 **2456 px**、整页约 **2938 px**（单卡 93～232 px）；窄屏 375 px 下列表约 **3455 px**、整页约 **3984 px**（最高一卡 426 px，是 243 字段落换行的正常结果）。
这些是**强制容器宽度后的计算布局**，不是真实视口（原因见 5.6.3）。CSS 里 `max-height` / `line-clamp` / `text-overflow` / `overflow:hidden` 全为 False，也没有加折叠。

### 5.6.3 浏览器目视＝**未完成**（不得记作通过）

内置浏览器面板在本子对话侧不可见：`tab.activate()` 返回 `The selected Browser tab did not become visible`，`document.documentElement.clientWidth` 与 `window.innerWidth` 都是 **0**，
因此**没有截图、没有真实视口下的观感判断**，5.6.2 里的像素数来自我给 `html/body` 临时写 `style.width`（1280/760/375）后读 `getBoundingClientRect()`，测完已还原。
可以采信的部分是 DOM 结构断言与计算布局数值（这两个不依赖面板可见）；不可采信的是「看起来没塌」这种视觉结论——**这条留给总汇报者或用户目视**。
另外：本轮自测用的浏览器 tab（id=4）因收尾时权限通路中断**没关掉**，页面里留着一次已完成的检索结果，需要的话手动关闭；全程**没有点过重建按钮**（网络日志里只有 1 次 `POST /api/search` 与 1 次 `GET /api/health`）。

### 5.7 任务 A-6 之后：新行号、实测数字、两个被浏览器抓到的自造 bug

**结构（用户页现在的渲染顺序）**：问题框 → 三道示例（只填不提交）→ 轻提示 `#u-scope` → 状态行 `#u-notice` → **急症置顶条 `#u-emergency`** → 答案 `#u-answer` → 降级提示 `#u-caveat` → 来源区 `#u-sources`（`#u-tags` 小标签 + `#u-source-detail` 点开区）→ 免责句 `#u-disclaimer`。

**行数与新行号**：`js/user.js` 162 → **287**、`user.html` 51 → **78**、`css/user.css` 104 → **154**、`js/api.js` 91 → **97**、`index.html` 121 → **122**。

**行号与行数复核（2026-12-03 追加）**：本表初稿写于 api.js 去重与两处 bug 修复**之前**，锚点已按最终落盘文件用 `grep -n` 逐个函数重取并就地改正 —— `js/api.js` 97 行（`ENDPOINTS.ask` 实际 `:15-16`、`TIMEOUTS` 实际 `:35-43`），`js/user.js` 287 行、`css/user.css` 154 行、`user.html` 78 行、`index.html` 122 行。判据是命令输出、不是记忆里的旧值（`wc -l`/`grep -n` 结果留在 `$SCRATCH\rag_web_taskA6_20261203\`）。第 5.2 节里 `js/user.js:11-17 / 74-80 / 82-93 / 100-114 / 116-121 / 137-144` 是 2026-12-01 的旧行号，只作当期留痕，位置一律以本节与第 5.1-A6 表为准。

第 5.2 节那些 `js/user.js:11-17 / 74-80 / 82-93 / 100-114 / 116-121 / 137-144` 的旧行号全部失效，新值以本段与第 5.1-A6 表为准。

**实测（内置浏览器，服务 pid 6160，未重启未 kill）**：

| 用例 | 结果 |
|---|---|
| 首屏 | 网络面板 **0 条请求**；五个区块 `hidden`；`TIMEOUTS={health:10000, search:240000, ask:240000, rebuild:900000}`；页面可见文本不含 chunk_id/doc_id/char_start/distance/score/collection/模型名/usage/timings |
| 「中医正骨的方法」 | 答案 **91 字**原样上屏、15 个小标签（`第 1 条 · pid 30000276` … 无分数无百分比）、点开显示 **162 字原文** + `来源 medical_passages_full.tsv`、`#u-scope`＝「本次检索范围：960,526 条中文医疗问答段落。」、按钮「提问中…」→「查找」恢复 |
| 阶段文案 | 提交瞬间状态行仍空（stage0 的 `setTimeout(0)` 下一拍才写），约 1 s 时读到「正在检索相关段落…」，3 s 时读到「正在比对证据…」，>8 s 才会出现「正在生成回答…」 |
| 「劳动仲裁申请书怎么写」（拒答） | `#u-answer` 显示「语料中未找到相关内容」＋修饰类 `refused`（灰字），**状态行为空＝没走错误分支**，15 个小标签照列 |
| 「突然胸口压着一样疼还出冷汗怎么办」 | 急症条与拒答话术**同时存在**，急症条在 DOM 里排在答案之前；`emergency_advice` 原文照显、命中词显示「胸口压、出冷汗」；急症框 2px 红边 vs 免责句 1px 浅黄边（量级更高） |
| 20→15 段的排版 | 15 个小标签 flex-wrap：1280px 下标签块 158 px、来源区 345 px、整页 1007 px；375px 下标签块 356 px、来源区 654 px、整页 1541 px；**溢出/被裁元素 0 个** |
| `ok=false`（打桩注入真报文） | 状态行＝「知识库现在不可用，这次不是「没有查到」，而是问答的通路没跑通…」，答案区块保持隐藏，页面不出现 collection 名与 `data/index` 字样 |
| 503 `generation_unavailable` 且 `detail.emergency=true`（打桩） | 状态行＝「回答服务暂时不可用（模型没起来），这不是「没有查到」。」＋**急症条照样置顶显示**，页面不出现 code/exc_type 原文 |
| **最终回归**（`api.js` 去重到 97 行、两处 bug 修完之后重跑，硬刷新 `ignoreCache`） | 重载后首屏 `document.readyState=complete`、13 个 `[id]`、`API.ENDPOINTS.ask=/api/ask`、`TIMEOUTS.ask=search=240000`；真实问一发「肺泡蛋白沉着症可不可以吃牛肚」→ 2.5 s 读到「正在比对证据…」，收尾答案 71 字原样上屏（类名 `u-answer-text`，非拒答态）、15 个小标签（首枚 `第 1 条 · pid 30000559`）、`#u-scope`＝960,526 那句、急症条与降级提示保持 `hidden`、按钮「查找」且解除禁用；点第 1 个标签 → `#u-source-detail` 显示 **114 字原文** + `pid 30000559` + `来源 medical_passages_full.tsv`、标签类名变 `u-tag on`；再点一次 → 收起且类名复原；点开区文本里 grep `chunk_id/doc_id/char_start/score/%/ms` **全部 0 命中**；控制台 0 条、网络面板只有 `POST /api/search` 200 ＋ `POST /api/ask` 200 这一对（＝首屏确实零请求） |
| 控制台 | 全程 **0 条** error/warn/log；测完覆盖已清（`window.__*` 只剩浏览器自带的两个）、自测 tab 已关闭 |

**两个自造 bug（都靠浏览器实测才发现，静态检查看不见）**：

1. `resetBlocks()` 初版把 `refs.sources` 也丢进 `clearEl` 循环，而 `#u-sources` 里装的是**静态骨架** `#u-tags`/`#u-source-detail`——等于把这两个 div 从文档里删掉，`refs.tags` 从此指向游离节点，`appendChild` 全打在空气里：**答案正常、标签整块消失、控制台零报错**（实测 `[id]` 少了两个、`#u-sources` 成空 section）。修法＝只清内容容器，`#u-sources` 只切 `hidden`。
2. `setPending(refs,false)` 里无条件 `say(refs,"","")`，而调用顺序是 `renderResult` → `setPending(false)`，于是 `ok=false` 那句「知识库现在不可用」刚写上去就被擦掉，页面看起来什么都没发生。修法＝off 只管控件与计时句柄，**状态行一律交给 renderResult/renderError**。
   ⚠ 这两条与 12-01 任务 c 的「`setPending(false)` 无条件 `clearEl(summary)` 把刚渲染好的汇总擦掉」是**同一个模式重犯了第三次**：收尾函数里的无条件清空会盖掉刚刚渲染好的结果。**今后的规矩：任何 `setX(false)` 型收尾一律不写"清空内容"，只切可用态**（已写进本节，供后续对话对照）。

**一条刻意没做的**：真人手打一次原生 prompt / 人工目视截图不在本轮（本轮浏览器断言全部走 `evaluate_script` + 计算布局）。窄屏 375 px 的观感同上只给了像素数与溢出计数。

### 5.8 任务 A-8：引用角标与两级折叠（2026-12-03）

**用户原话（需求本体）**：「这个回答的（依据段落xx）这个变成小标，资料不能过多占回答更多的页面，建议改成小段，类似你们千问网页端的回答样式。」

#### 5.8.1 登记表（追加，旧行不动）

| 标识名 | 位置 | 日期 | 类型 | 作用 |
|---|---|---|---|---|
| `SNIPPET_CHARS` | `Web/js/user.js:14-15` | 2026-12-03 | 新增 | 来源行折叠时每行摘取的字数（48）。注释里钉死：**纯显示量**，与 `RAG/config.py:ANSWER_PASSAGE_MAX_CHARS`（引擎塞给模型前的裁断）无关，**不得当判据引用、不得进参数台账**；点开显示的是完整原文 |
| `REFUSAL_TEXT` | `Web/js/user.js:17-18` | 2026-12-03 | 新增 | 拒答固定话术的显式守卫：解析器对它整体跳过（它本来也不含「依据段落」，加守卫是为了话术改版时不被动到） |
| `CITE_RE` | `Web/js/user.js:20-22` | 2026-12-03 | 新增 | 引用标记识别式，刻意**窄**：「依据段落」（可带"编号"与冒号）后**必须紧跟数字序列**（分隔符只认 、 , ， 与 和 及 空格），可被中英括号包住。匹配不上就原样输出 ⇒ 脏输出「依据段落编号：NO_EVIDENCE」不会被切成角标 |
| `splitAnswer()` | `Web/js/user.js:156-173` | 2026-12-03 | 新增 | 把答案切成节点数组（txt / cite），**末尾自带「拼回去必须逐字等于原文」自检**，不等就整体退回原样输出——宁可不切角标也不吞字。10 种形态离线单测全 lossless（见 5.8.3） |
| `renderAnswer()` | `Web/js/user.js:175-195` | 2026-12-03 | 修改 | 正文改用 txt 片段 `createTextNode` ＋ 角标元素拼装；`refused` 修饰类、`caveat="low_confidence"` 分支、`ok=false` 不调用本函数——三条 A-6 行为一字未动 |
| `citeNode()` | `Web/js/user.js:197-212` | 2026-12-03 | 新增 | 单个上标角标。**对得上注入名次**→`<button class="u-cite">`（`tabindex` 天然 0、有 `title`/`aria-label`）；**对不上**→`<span class="u-cite dead">`，无 `tabindex`、无点击、无 href，**不做"最近一条"的智能映射** |
| `srcState` | `Web/js/user.js:214-215` | 2026-12-03 | 新增 | 名次→来源行 的索引与折叠状态（模块级单值）。`resetBlocks` 每次提交置 null ⇒ 上一轮的角标不可能点到这一轮的行 |
| `setListOpen()` | `Web/js/user.js:217-227` | 2026-12-03 | 新增 | 整块折叠的唯一写入口（同时改 `#u-tags`/`#u-src-note` 的 hidden、开关的 `aria-expanded` 与「展开／收起」字样），避免状态与文案分叉 |
| `toggleRow()` | `Web/js/user.js:229-235` | 2026-12-03 | 新增 | 单条展开：**全文节点在渲染时就建好、只切 hidden**，来回切换文本不丢；同时维护本行 `aria-expanded` 与选中态 |
| `openSource()` | `Web/js/user.js:237-247` | 2026-12-03 | 新增 | 点角标＝先展开整块 → 展开目标条 → `scrollIntoView` → 1.2 s 高亮。全程不改文本 |
| `renderSources()` | `Web/js/user.js:249-307` | 2026-12-03 | 修改 | 小标签容器换成 `ol.u-src-list` 的两级折叠列表；A-6 四条纪律原样带过来（正文来自 pid→原文 映射、缺文写「正文不可用（pid=…）」、不渲染 score/偏移/内部 id、数字是**注入序**）；新增一行说明「模型读到的版本可能在段尾被裁短，展开看到的是原文」 |
| `renderResult()` | `Web/js/user.js:310-323` | 2026-12-03 | 修改（第二处） | 调用次序换成**先 renderSources、再 renderAnswer**（角标要先查到名次索引才能决定做成按钮还是死角标）。**DOM 视觉顺序没变**（急症条 → 答案 → 来源），改的只是 JS 调用序 |
| `resetBlocks()` | `Web/js/user.js:127-140` | 2026-12-03 | 修改 | 多清 `#u-src-toggle`/`#u-src-note`、列表回 `hidden=true`、开关回 `aria-expanded=false`、`srcState=null`。仍**只清内容容器、不碰静态骨架**（A-6 那条教训） |
| `els()` | `Web/js/user.js:64-84` | 2026-12-03 | 修改 | 引用集合：删 `sourceDetail`，加 `srcToggle`/`srcNote`；仍缺任一返回 null 整块不绑定 |
| `user.html#u-sources` | `Web/user.html:58-64` | 2026-12-03 | 修改 | 结构改为「开关 `#u-src-toggle`（`aria-expanded`/`aria-controls`）＋说明 `#u-src-note`＋`ol#u-tags.u-src-list`」，三者默认 `hidden`；**`#u-source-detail` 删除**（全文改到各条 `<li>` 内就地展开，点开第 3 条不会把正文甩到列表末尾） |
| `user.css:cite-src` | `Web/css/user.css:138-177` | 2026-12-03 | 新增 | 角标两组（`.u-cite` 可点／`.u-cite.dead` 不可点）＋折叠三组（`.u-src-toggle`/`.u-src-list`/`.u-src-row`/`.u-src-full`）。**零新增颜色值**（全用 :root 已有变量），量级关系保持：急症条 2px 红 > 免责句 1px 黄 > 角标小胶囊 |
| `user.css:[hidden] 覆盖` | `Web/css/user.css:153-156` | 2026-12-03 | 新增 | `.u-src-list[hidden], .u-src-full[hidden], .u-src-note[hidden] { display:none }`——**这条是本次折叠能成立的前提**，起因见 5.8.4 的 bug 记录 |
| `js/user.js 末尾删除留痕` | `Web/js/user.js:409-415` | 2026-12-03 | 新增 | 记 `#u-source-detail`/`refs.sourceDetail`/`opened` 单例三样删除的去向，以及 `.u-tag`/`.u-hits`/`.u-source-detail` 变死码但样式一行未删（与 A-6 同理由） |

#### 5.8.2 量化对比（同一发「在医学上bun是什么意思」，强制 760 px 宽，同进程同库）

| 指标 | 改造前（A-6） | 改造后（A-8） | 变化 |
|---|---|---|---|
| 来源区默认高度 | **168 px**（提示行 + 15 枚小标签换行铺开） | **41 px**（一行开关） | **−127 px（−76%）** |
| 答案块位置 | top 354 / bottom 445 / h 91 | top 354 / bottom 445 / h 91 | **完全不变**（答案没被挤、没被改写） |
| 整页高度 | 858 px | **731 px** | −127 px |
| 首屏（按 800 px 视口估） | 整页 858 px > 800 ⇒ 页底那块内容落在首屏外 | 整页 731 px，**免责句底边实测 628 px** ⇒ 答案＋来源开关＋免责句全在首屏内 | 达标 |
| 点开整块后 | — | 来源区 775 px、整页 1,464 px（15 行单行摘要） | 想细看才占页面 |
| 答案正文里的引用字样 | 「（依据段落1,2,4,7）」占 11 个字 | 4 枚上标角标（`BUTTON.u-cite`，各 1 字符） | 行内噪音消掉 |
| 摘取 vs 全文 | 点开即全文（无摘取层） | 摘取最长 49 字（48＋省略号），**全文最长 512 字、15 行里有 5 行超过 160 字** ⇒ 证明展开的是原文而不是引擎裁过的版本 | 符合「点开看原文」 |

#### 5.8.3 解析器离线单测（10 种形态，逐字回填校验）

跑法：把 `js/user.js` 里 `SNIPPET_CHARS`/`REFUSAL_TEXT`/`CITE_RE`/`splitAnswer` 四段原样切进 `node:vm` 沙箱（脚本落 `$SCRATCH/rag_web_taskA8_20261203/parse_unit.mjs`），对每个样本断言「txt 片段 + cite 片段的 raw 拼回去 === 原串」。**10/10 lossless**：

| 输入形态 | 切出的编号 | 结论 |
|---|---|---|
| `……（依据段落 1）。` | 1 | 切；「。」留作后置文本节点 |
| `……（依据段落1,2,4,7）。` | 1/2/4/7 | 切 |
| `依据段落 1、3 说明` | 1/3 | 切；后置「说明」留在文本里 |
| `依据段落编号：NO_EVIDENCE` | 不切 | **脏输出不被吞**（没有数字就不匹配） |
| `语料中未找到相关内容` | 不切 | 拒答话术原样 |
| `（依据段落编号：2、5）以及（依据段落 9）。` | 2/5 ＋ 9 | 两处都切 |
| 无标记的正常句 | 不切 | 原样 |
| `依据段落 12 与 14 都提到（依据段落 3）。` | 12/14 ＋ 3 | 顿号/与/括号三种写法同句成立 |
| `只写了依据段落两字没有数字` | 不切 | 原样 |
| `依据段落 1、 2、3，和 4。` | 1/2/3 ＋ 尾随「，和 4。」留作文本 | **混合分隔符下宁可少切也不乱切**（后半截没被并进同一个角标，因为「，和」不在单个分隔符类里连续出现） |

⚠ 最后一行是**已知的不完美**：「1、 2、3，和 4」只切出 1/2/3，剩下的「，和 4。」照原文显示。选这个保守行为的理由：宁可让一个编号显示成原文文字（用户看得见、不误导），也不让解析器去猜"这算不算同一个引用"。**没有丢字**（lossless 校验过）。

#### 5.8.4 一个只有量布局才暴露的 bug（作者样式压过 `[hidden]`）

第一版写完，浏览器实测读到 **来源区 2,844 px、整页 3,534 px、`hidden=true` 但列表全展开**。根因不是 JS：`.u-src-list { display: grid }` 与 `.u-src-full { display: grid }` 是**作者样式**，优先级压过 UA 的 `[hidden] { display: none }` ⇒ `hidden` 属性形同不存在，15 条全文全部铺开。**这正是用户抱怨的那件事，被我自己又做了一遍**，而静态检查、控制台（0 条 error）、DOM 属性（`hidden === true`）三样全都显示"没问题"。

修法＝显式补一条 `.u-src-list[hidden], .u-src-full[hidden], .u-src-note[hidden] { display: none; }`，改完实测回到 41 px／731 px。

**规矩（写在这里给后续对话）**：只要给一个用 `hidden` 切换的元素写了 `display:`，就必须同时写一条 `[hidden]` 覆盖；验收时**不许只看 `el.hidden`**，要看 `getBoundingClientRect().height`。这与 12-01 那条「收尾无条件清空盖掉结果」、12-03 那条「clearEl 打在静态骨架上」是同一族——**属性对了不等于画面对了**。

#### 5.8.5 浏览器实测（服务 pid 6160，未重启未 kill）

| 用例 | 结果 |
|---|---|
| 首屏（硬刷新） | `#u-src-toggle` 在、`#u-source-detail` 已不存在、`#u-tags.hidden=true`、0 行 0 角标；**网络 3 条静态（user.css/api.js/user.js 全 200）**，XHR/fetch 0 条；控制台 0 条 |
| ①多编号「在医学上bun是什么意思」 | 4 枚角标（1/2/4/7，全是 `BUTTON`，`tabIndex=0`，`aria-label="（依据段落1,2,4,7）（第 N 条）"`）、15 行来源、默认收起 41 px；点第 3 枚角标 → 整块展开（`aria-expanded=true`、字样变「收起」）＋ 第 4 行就地展开 87 字全文 ＋ `u-src-flash`；第 1 行仍收起 |
| ②单编号「肺泡蛋白沉着症可不可以吃牛肚」 | 答案子节点＝`text:62` ＋ `BUTTON.u-cite=1` ＋ `text:1`（**后置句号原样保留**），1 枚角标、15 行、41 px、docH 673 |
| ③拒答「劳动仲裁申请书怎么写」 | 答案＝「语料中未找到相关内容」一字未动、类名 `u-answer-text refused`、**角标 0 枚**、来源 15 行照列、状态行为空（没走错误分支） |
| ④急症「突然胸口压着一样疼还出冷汗怎么办」 | 急症条 top 354 < 答案 top 511（**仍置顶**）、边框实测 `2px rgb(200,64,47)` vs 免责句 `1px rgb(226,183,107)`、命中词照显、拒答话术未被解析、来源 15 行照列 |
| ⑤「中医正骨的方法」 | 1 枚角标、15 行、窄屏 375 px 下 `documentElement.scrollWidth=375`（**横向溢出 0**）、"rect 右边界超 body 右边界"的元素 0 个 |
| 打桩越界编号（`window.fetch` 桩，未碰后端） | 答案「……（依据段落 1、3、9）」＋ citations 只给 2 条 ⇒ 角标 3 枚：`1` 是 `BUTTON.u-cite`（有 aria），`3`/`9` 是 **`SPAN.u-cite dead`（`tabindex=null`、无 href、点它列表不展开）**；正文「这是一种带越界编号的答案」与「。结尾句保留。」两段文字都在 |
| 收起/展开文本不丢 | 同一条连点两次：87 字 → hidden → 再展开 **仍是 87 字**（全文节点渲染期就建好） |
| 键盘 | 角标 `tabIndex=0`、`focus()` 后 `document.activeElement` 就是它。**Enter 激活没在这个环境验成**：`pressKey('Enter')` 后焦点仍在角标上但列表未展开——合成按键是否触发 `<button>` 的默认动作，本环境测不出 ⇒ 这条记**未验证**，不记通过 |
| 控制台 | 全程 **0 条**（五个真用例 + 一个打桩用例） |
| 网络（最后一次 reload 后） | 5 条：3 静态 200 ＋ `POST /api/search` 200 ＋ `POST /api/ask` 200 ⇒ **每问一发 search + 一发 ask，两发都成功，无多余请求** |
| 收尾 | 我建的 tab 全关（`tabs.list()` 返回 `[]`）；`window.__realFetch`/`__keep` 已删（页面上剩的 `__ARMS_RUM_INJECTED__`/`__RUM_MEMORY_STORAGE`/`__fetch__` 是浏览器自带的）；**服务未重启、未 kill、未另起进程** |

#### 5.8.6 本次的四个取舍（为什么这么做、为什么不选别的、代价）

- **角标用原文里的编号，不重新编号成"第几条命中"。** 用户看到的数字必须和来源行的数字是同一套，否则点 3 跳到别的段落。代价：模型写了不存在的编号时会出现不可点的灰角标（实测桩数据能复现），这是**如实反映模型输出**，不是 bug——把它"智能对齐"到最近一条才是错。
- **角标里只显示数字，原句「依据段落 …」放进 `title`/`aria-label`。** 任务书说"正文一个字不许改"，而用户要求"变成小标"（行内那串字必须消失）——两条同时成立的做法就是：可见的是原文里那个编号，原话整段仍在 DOM 上（可读、可查），且 `splitAnswer` 有"拼回去必须逐字相等"的自检兜底。**若你要的是字面保留**（角标写成「依据段落 1」的小胶囊），改 `citeNode()` 一行即可，代价是行内又出现文字。
- **两级折叠而不是一级。** 一级（只折叠每条）解决不了"15 条本身占页面"；只折叠整块又回到"点开才知道里面是什么"。代价：多一次点击才能看到来源，所以答案里留了角标做直达路径（点角标＝一次到位）。收起整块时**不重置单条的展开状态**（重开还在原位），我认为这比"重开全收起"更合直觉。
- **摘取用 `slice + …` 加 CSS `nowrap/ellipsis` 双保险。** 只靠 CSS 省略号会让 `textContent` 仍是全文（读屏会念完整一段，与"只占一行"的意图不符）；只靠 JS 截断则窄屏仍可能撑破。代价：DOM 里存了两份该段文字（摘取 + 全文），15 条量级下可忽略（实测整块收起后页高 731 px）。

#### 5.8.7 刻意没做

- **不改答案正文**：不删字、不改写、不把引用挪到答案后面另起一行；也不动模型输出（`raw_answer` 仍不渲染）。
- **不动 C 的 prompt**、不让 `answer()` 改输出格式（引用标记是模型行为，改它要重标第⑤层支撑校验，属另一次拍板）。
- **不做真流式**（`RAG/generation.py:52` 仍 `stream:false`），分阶段文案三条原样未动。
- 不加接口、不动契约、不碰 `js/api.js`（`ask`/`search` 两个注册名与 240 s 超时档一字未改）。
- 不给来源行加分数/百分比/名次变化提示，不加"复制原文""下载"这类新交互（本区有"交互需求一次只做一件"的教训）。
- 不删 `.u-tag`/`.u-hits`/`.u-source-detail` 三组死码样式（动它们等于重排整段样式，A-6 已定这条做法）。
- 参数台账零改动：`SNIPPET_CHARS` 是显示量，按任务书**不进 `docs/PARAM_CHANGELOG.md`**。

#### 5.8.8 两条遗留（上抛，不自行处理）

1. **`js/user.js` 到 415 行，超了 AGENTS §6「单文件建议 < 400 行」的建议线。** 最自然的减法是把 `mk/clearEl/fmtVal/fmtCount` 抽成 `js/dom.js` 两页共用（AGENTS §8 第 10 条那个待点头的抽取），能一次去掉约 30 行重复；本轮没做，因为那要改 `index.html` 与 `js/app.js`，与「只动用户页渲染层」冲突。
2. **5.8.3 最后一行的混合分隔符只切了前半截**（「1、 2、3，和 4」→ 角标 1/2/3 ＋ 原文「，和 4。」）。要收全得允许分隔符类里连排（`(?:\s*[、,，与和及]\s*)+`），代价是正则变宽、误切风险上升。我选了保守，是否要改成"全切"请你定。

### 5.9 任务 A-9：静态按钮被重复绑监听器（2026-12-03，用户报的 bug）

**用户原话**：「当我点击参考资料的收起展开时候，只有点击角标才能展开，但是展开后又不能收回。」

#### 5.9.1 根因（总汇报者 15:1x 定位，我按码复核成立）

A-8 我把 `#u-src-toggle` 的 click 绑在了 `renderSources()` 里（原 `js/user.js:302`）。而这个按钮是 **HTML 里的静态元素**（`user.html:61`），`resetBlocks()` 对它只做 `clearEl`（**只清子节点、不清监听器**）⇒ **每问一次多绑一个 handler**。第 N 轮之后一次点击翻 N 次状态：N 为偶＝点了完全没反应，N 为奇＝翻一次但相位错位（该收时收不回）。**角标能开是因为角标每轮都是新建的 `<button>`（`citeNode()`），一个元素只挂了一个监听器**——这恰好把病灶限定在"静态元素"上，与用户描述的"只有点角标才动"完全对上。

#### 5.9.2 改动（旧 → 新）

| 位置（新行号） | 旧 | 新 |
|---|---|---|
| `js/user.js:302`（原） | `refs.srcToggle.addEventListener("click", function () { setListOpen(!srcState.open); });` | **删除**，原地留四行注释写清"静态元素＋渲染函数内绑定＝每问多绑一个"这条雷与判据（现 `js/user.js:303-306`），并给 `renderSources()` 追加一条 `修改（第二处）` 留痕行 |
| `js/user.js:409-412`（新） | —（`onReady` 里原来只绑 submit 与示例） | `refs.srcToggle.addEventListener("click", function () { if (!srcState) { return; } setListOpen(!srcState.open); });`，与 `refs.form` 的 submit 同一批、`els()` 判空之后 |

回调**不捕获 `refs`/`srcState`**（只在点击时读模块级 `srcState`），所以第二轮换新对象后仍读得到当前那一轮的行索引；`if (!srcState) return;` 保住"这一轮还没出来源"时的空点。`setListOpen()` 自己也有同一道守卫，双保险。

**没用的两种"聪明修法"及理由**（任务书点名禁止，我复核后同意）：`onclick =` 赋值会绕开本文件既有的 `addEventListener` 风格、并把以后想加的第二个监听器顶掉；克隆节点替换（`cloneNode` 再换回 DOM）会连带丢掉 `aria-expanded` 的当前值与 `aria-controls` 指向（那个 ID 关系在替换瞬间易断），而且它治的是症状不是"绑定位置错"这个根因。

#### 5.9.3 同族自查（`Web/js/*.js` 全部 5 个绑定点）

| 绑定点 | 目标元素 | 判定 |
|---|---|---|
| `js/user.js:210`（`citeNode()`） | 答案里的角标 | **安全**：每轮新建的 `createElement` 节点，旧节点随 `clearEl(#u-answer)` 整批丢弃 ⇒ 一个元素一辈子只挂一次 |
| `js/user.js:291`（`renderSources()` 行内） | 每条来源行的 `<button>` | **安全**：同上，节点是本轮新建的 |
| `js/user.js:395`（`bindExamples()`） | `.u-example` 三道示例（**静态**） | **安全**：静态元素，但 `bindExamples` 只在 `DOMContentLoaded`（`js/user.js:413`）里被调**一次**，不在渲染路径上 |
| `js/app.js:118` | `#refresh`（静态） | 安全：在 `DOMContentLoaded` 里 |
| `js/rebuild.js:165` | `#rebuild-btn`（静态） | 安全：在 `DOMContentLoaded` 里 |
| `js/search.js:174`、`js/user.js:408` | 两个 `<form>`（静态） | 安全：在 `DOMContentLoaded` 里 |

⇒ **同类问题零命中**（只有 5.9.2 修掉的这一处）。要记住的分辨判据不是"在哪个函数里"，而是**目标元素是不是每轮新建的**：新建元素在哪绑都行，静态元素只能在初始化里绑一次。

#### 5.9.4 验收实测（**同一次页面加载、不刷新**，服务 pid 6160）

`hidden=false` 记作「开」、`true` 记作「收」；字样只有「展开／收起」两种。

| 轮次 | 状态 | 逐次点击结果 |
|---|---|---|
| 第 1 问「肺泡蛋白沉着症可不可以吃牛肚」（1 枚角标、15 行） | 起始＝收 | 连点 6 次：**收→开→收→开→收→开→收**（逐次 `aria` 与字样同步跟翻，`#u-src-note` 跟着一起切） ⇒ 一次点击恰好一次翻转 |
| 第 1 问｜用户的原路径 | 收起态 | 点角标 → **开**（`aria=true`、字样「收起」、第 1 行全文展开、`u-src-flash` 高亮）；**再点开关 → 收**（`hidden=true`、`aria=false`、字样「展开」）；再点角标 → 仍能定位并展开。这条在修复后是第一轮就正常（旧代码第一轮也正常，所以必须连问才验得出） |
| 第 2 问「劳动仲裁申请书怎么写」（拒答、0 枚角标、15 行） | 起始＝收 | 连点 4 次：**收→开→收→开→收** ⇒ 第 2 轮仍只有 1 个 handler（旧代码这里会变成"点了没反应"＝用户报的现象） |
| 第 3 问「中医正骨的方法」（1 枚角标、15 行） | 起始＝收 | 连点 3 次：开→收→开；随后再连点 5 次（含收起/展开单条的穿插）：每次仍恰好翻一次；最后走一遍**角标开 → 开关收**＝`hidden=true`/`aria=false`/字样「展开」 ⇒ 第 3 轮不衰减 |
| 单条展开态（A-8 口径**未动**） | — | 手动展开第 3 条（151 字全文）→ 收起整块 → 再展开整块：第 3 条**仍是展开的、文本仍是 151 字**（不重置、不丢字）。本轮刻意没有改这个手感 |
| 控制台 | — | **0 条**（error/warn/log 全空） |
| 网络 | — | 这一轮记录到 **6 条：3×`POST /api/search` 200 ＋ 3×`POST /api/ask` 200**，正好三问各两发，**没有多绑带来的重发**；未重启、未 kill、tab 已关 |

⚠ **一条验收口径要更正（不是我抗命，是判据本身不成立）**：任务书写「连点 5 次后回到初始态」。在**正确**实现下一次点击恰好翻一次，**奇数次必然停在相反态**（5 次＝开），只有偶数次（4 或 6）才回初始。我按 6 / 4 / 3 次分别跑并**逐次列出状态**，真判据请改用这句：**「每次点击恰好翻转一次，且 `#u-tags.hidden`、`aria-expanded`、开关字样三者始终同步」**——旧 bug 的特征是"某次点击后三者不变"，这条判据抓得住，而"点 5 次回初始"既抓不住旧 bug（N 为偶时 5×N＝偶＝也回初始，看着像通过），又会把正确实现判成失败。

#### 5.9.5 顺手查的一件事（不改行为）

上轮 Enter 的缺口，按你要求查了页面自己有没有拦按键：**`Web/js/` 里 `keydown`/`keyup`/`keypress` 零命中**；两处 `preventDefault()` 分别在 `js/user.js:386` 与 `js/search.js:164`，都挂在**表单 submit 事件**上、不是按键。角标也不在 `<form>` 里（在 `#u-answer` 内），所以按 Enter 不会被表单吞掉。⇒ 那个现象不是页面自己的键处理造成的，归因维持"未定"，我这边**没有改任何按键相关行为**。

## 6. 待总对话并入约束源的提案（本对话未自行改 AGENTS.md）

建议在 AGENTS.md 第 3.5 条之后新增 **第 3.6 条「前端函数留痕（区域 A）」**，正文即本文件第 1 节的五条追加规则 + 五段格式；
并在第 4 节流程第 4 步补一句「新增/改动的前端函数按第 3.6 条同批补留痕」、第 9 节禁止事项补一行。

同时需要拍板一件事：**要不要让 `tools/check_contract.py` 机器校验前端留痕**。
现状是第 3.6 条纯靠人工，脚本只查区域 A 的边界（硬编码地址、`fetch` 与 `/api/` 字面量集中在 `api.js`）。
补检查的代价与收益：收益是留痕不会随对话增多而烂掉（第 3.5 条就是靠脚本才守住），
代价是 `tools/` 归总对话所有，且规则一旦生效会把历史缺失的注释判 FAIL——所以要么先回填再开检查，要么明确就停在人工约定。

## 7. 工作台五条硬要求的落点（2026-12-01 任务 c，行号对本文件生效）

1. **语料文本不走 `innerHTML`**：命中列表由 `js/search.js:93-112` 的 `renderHits()` 组装，正文在 `js/search.js:109`
   （`App.mk("div", "hit-text", …)` → `textContent`），元数据行 `js/search.js:96-102`，溯源信息只进 `li.title`（`js/search.js:105-107`）。
   `search.js` / `rebuild.js` / `index.html` 三个文件**零 `innerHTML`**；全仓 `innerHTML` 只剩 `js/app.js:66/78/86`
   三处，都是 `renderHealth()` 拼自家可控字段（状态行文案、模型名、`rag.issues`），按任务口径保留未动。
   共享工厂 `mk()/clearEl()/badgeEl()/fmtVal()` 在 `js/app.js:13-35`，`clearEl()` 用 `textContent=""` 而不是 `innerHTML=""`。
2. **`distance` 可为负、`score` 不是百分比**：`fmtScore()`（`js/search.js:45-48`）只做 `Number(v).toFixed(4)`，
   页面标签写「相关度 0.7188（非百分比）」；分流判据只用 `data.ok`（`js/search.js:115-127`），
   **没有任何 `distance >= 0` 阈值或过滤**；`distance` 与 `char_start/char_end` 只进悬浮 `title`。
3. **不做答案面板**：页面没有问答区、「生成回答/引用章节」一律没写，`api.js` 也没有对应注册名；
   来源只引到 `pid` + 原文片段 + 源文件名。`char_start/char_end` 是 passage 在**源文件整串**里的偏移，
   所以刻意不做片段高亮（会错位），只当溯源元数据。
4. **免责文案上页面**：静态写在 `index.html:64`（`<p class="disclaimer">`），在结果列表之后、不随重渲染消失、不由 JS 拼出。
   前端**不做任何清洗/截断/改写**：`text` 原样 `textContent`，CSS 用 `white-space: pre-wrap` + `word-break: break-word`
   换行（`app.css` 的 `.hit-text`），不用 `line-clamp`/`text-overflow` 遮挡内容；emoji 与可能的方框字形照原样呈现。
5. **`partial` 如实显示**：`js/rebuild.js:51-84` 的 `renderResult()` 把 `n_chunks`、`partial`、`clean`、`corpus_total`、
   分段计时与三个交叉计数全部列出；`partial === true` 显示「部分索引 10000 / 960526」（橙色 `.stat.warn`），
   `partial === false` 才写「全量索引」，字段缺席写「partial 未知」——绝不把部分索引渲染成全量。
   `clean === false` 显示「清洗：关（原文照存）」，与 AGENTS.md 5.4 表第 3 条未拍板的现状一致。

## 8. 删库闸门（前端侧，2026-12-02 任务 A-5）

### 8.1 为什么是「逐字输入」而不是「点一下确定」

契约 0.5.0 把 `confirm` 做成服务端必填字段（`IndexRebuildRequest.required: [confirm]`、`enum: [DROP_INDEX]`），
所以"确认"不再是 UI 里的一个布尔，而是请求体里一个必须逐字相等的值。前端的 `window.confirm` 只产出 yes/no，
跟服务端要的东西不同构：它能被手滑、能被肌肉记忆、事后也说不清"到底是谁确认的"。改成输入口令后，
误触的代价从「删掉 96 万库」变成「打错字、什么都不发生」。默认值刻意留空：预填口令等于把闸门又降回回车键。

### 8.2 四条硬语义（以及为什么不做更多）

1. **不做归一化**：`answer !== API.REBUILD_CONFIRM` 是严格相等。服务端不 strip、不小写化（实测 `"DROP_INDEX "` 也 400），
   前端若替用户"修一下"，闸门就从"逐字确认"变成"近似确认"，正是要防的那件事。
2. **取消/输错＝零副作用**：不发请求、不写页面、不改状态（按钮仍可用、摘要仍空、progress 仍隐藏）。
   连「口令不符」的提示都不写——一是任务书明写"不改任何状态"，二是提示会把用户输入的文本带回页面。
   代价（输错时页面毫无反应，可能像"按钮坏了"）**已上抛**，是否补一句不回显的固定文案等拍板，本轮不自行加。
3. **口令只有一处字面量**：`api.js:22` 定义、`window.API` 导出，`rebuild.js` 全部经 `API.REBUILD_CONFIRM` 引用；
   代码里 `rebuild.js` 出现 `DROP_INDEX` 的次数为 0（只在注释文字里出现）。
4. **不加新交互**：不做下拉选项、不记住上次输入、不加倒计时/二次弹窗——本区有「交互连做三轮被整批回退」的前车之鉴。

### 8.3 后端 400 的真实形态（实测，非推断）

`POST /api/index/rebuild` 在 8090 上实跑负例，全部 HTTP 400 且都在 `ingest()` 之前 return：

| 请求体 | code | detail |
|---|---|---|
| 空体 / 无 body | `confirmation_required` | `expected="DROP_INDEX"` · `present=false` · `why="重建会先删除目标 collection 再同步重建，需显式确认"` |
| `confirm="drop_index"` / `""` / `"DROP_INDEX "` | `confirmation_required` | `expected="DROP_INDEX"` · `present=true` · `received=<原样回显>` |
| `confirm=null` / `123` | `invalid_field_type` | `field="confirm"` · `received="NoneType"` / `"int"` |
| 多带契约外字段 `offset` | `unknown_field` | `allowed=["limit","collection","batch_size","confirm"]` · `unknown=["offset"]` |

⚠ 修正我上一轮说的一句话：**`detail.expected` 真实存在**。我上轮是照 `openapi.yaml` 400 响应那段描述文字说的（那里只提到 `detail.present`），
实现里其实给了 `expected`/`received`/`why` 三个键——**契约的描述文字比实现少**，这条值得回给 B 区补进契约描述。
8.4 的断言输出是逐条实测，不是照文档猜。

### 8.4 打桩实测（零后端写盘）

在真页面里只截 `/api/index/rebuild` 一条路径、其余透传，然后：

- 口令输对 → **只发出 1 次请求**，`method=POST`、`path=/api/index/rebuild`（相对路径，未变）、请求体 `{"confirm":"DROP_INDEX"}`（**只有这一个键**，limit/collection/batch_size 都不传）；
  运行态按钮禁用、spinner 可见；成功分支摘要渲染出「入库 960526 条 / 全量索引（n_chunks＝corpus_total）/ 清洗：关（原文照存）/ 集合 medical_full / drop_and_recreate · 此前已存在并被删除：是」，收尾自动刷新了顶部状态表。
- 口令取消 / 空串 / 小写 / 前导空格 / 尾随空格 / 少一个下划线（共 6 例）→ **发出请求数全部为 0**，摘要与 issues 仍为空、progress 仍隐藏、按钮仍可用且文案不变；`window.confirm` 全程未被调用（`__confirmUsed=false`），`prompt` 第二参数实测为 `""`。
- 失败渲染（页内用真实 400 报文打桩）→ 摘要一行：
  `重建失败 · HTTP 400 · code=confirmation_required · confirm 值不符：必须逐字等于 "DROP_INDEX"（大小写敏感、不做 trim） · detail: expected="DROP_INDEX" · present=true（带了 confirm 但值不逐字相等） · received="drop_index" —— 这是删库闸门拦下的，请求没进 ingest()：现役索引没被删、也没有在跑重建。`
- 测完已把覆盖清掉（reload 后 `window.prompt` 回到 `[native code]`），自测 tab 已关闭。
- ⚠ 未做的一项：**真人手一次原生 prompt 弹窗**。上表里的取消路径是用 `dialogAction:'dismiss'` 走真弹窗验的（reload 后无打桩、只有 `GET /api/health`，确认零 rebuild 请求），
  但「输对口令后真提交」这条路我**刻意不验**——它等于删现役库，属任务书红线。

### 8.5 前端明文写死口令是否降低闸门价值（回答总汇报者的提问）

结论：**不降低这道闸的设计价值，但它确实不是安全边界，只是防误触的摩擦**。三点理由：

1. 闸门的效力来自「必须有人类逐字输入」这个动作，不来自口令保密。常量在前端明文，任何人 `curl` 一下也能构造出合法请求，
   这跟 GitLab 的 force-push 确认、AWS 的 "I understand the consequences" 输入框是同一类设计——**它挡的是手滑和自动化肌肉记忆，不挡铁了心的人**。
   真要挡人，得在服务端加鉴权（本机演示服务没有登录体系，这是 AGENTS.md 5.1 的现状，不是本轮能补的）。
2. 明文写死反而**更容易审计**：口令只出现在 `api.js:22` 一行，改它只动一行，grep 一次就能确认没有第二处副本；
   如果把它挪到"运行时从后端问一次"，就等于新增一个接口、要进契约，而那个接口本身又是一个可被调用来绕过确认的东西。
3. 有真实代价要认：`rebuild.js` 的 prompt 文案里就印着口令（否则用户不知道要输什么），
   所以「读过页面的人」等于免费拿到口令。这就是为什么这道闸只能是**最后一道摩擦**而不是权限控制——
   它旁边的两句话（"默认目标 medical_full＝960,526 条现役全量库"、"先 drop 再跑约 5 小时 03 分"）才是真正让人停下来的东西。

如果要把闸门升级成真正的权限控制，可选路（都跨区，需另立任务）：Flask 侧加本地 token（`RAG/config.py` 或环境变量，前端不出现明文）、
或给 `/api/index/rebuild` 加一个"先申请一次性 nonce"的两步接口。本轮我**没有**动后端，也没在前端藏任何东西。

### 8.6 本轮后的行号对照（第 7 节引用的 `js/rebuild.js:51-84` 等已漂移）

`Web/js/rebuild.js` 132 → **167 行**：`panel 12-24`、`PROMPT_TEXT 29-37`、`fmtElapsed 40-46`、`setRunning 48-53`、
`renderResult 55-90`、`ERROR_HINTS 91-100`、`fmtDetail 101-118`、`renderError 119-141`、`run 142-158`、`onClick 159-167`（约值，以 grep 为准）。
`Web/js/api.js` 85 → **91 行**：新增 `REBUILD_CONFIRM`（`:21-22`）与其注释，`TIMEOUTS` 对象多行化后键位在 `:28/30/32` 附近。
第 7 节 §7.1 说的「`search.js`/`rebuild.js`/`index.html` 三文件零 `innerHTML`」本轮复核**仍成立**；全仓 `innerHTML` 写入仍只剩 `js/app.js` 三处自家可控字段。
另外本轮清理了三条**我自己误操作造成的重复留痕行**（`api.js` postJson 新增行 ×2、`rebuild.js` renderError 新增行 ×1，均为字节级完全相同的副本，删后各保留一条）——
这不是删历史：同内容在文件里仍存在一份，被删的只是脚本插入时重复带入的副本。

## 9. 用户页三道示例问句的来历（2026-12-03 任务 A-6）

`user.html:32-37` 写死了三条示例：「中医正骨的方法」「肺泡蛋白沉着症可不可以吃牛肚」「在医学上bun是什么意思」。

- **出处**：总汇报者 `5e024a9a` 从试卷一抽出的可演题集 `D:\Cache\RAG_Demo\demo\demo_questions_v1.json`（18 题，均为其 12-03 实测 verdict=SUPPORTED 的题面）。任务书只允许最多 3 条、且只准用其中 SUPPORTED 的题面。
- **本轮我自己复测过这三条**（同一服务、同一库，产物 `$SCRATCH\rag_web_taskA6_20261203\probe_a6b_out.txt`）：三条都 **200 且 verdict=SUPPORTED**、`citations` 各 15 条、且**15 条 pid 全部落在同问句 `search(k=100)` 的结果集里**（覆盖 15/15，标签展不出正文的风险实测为零）。往返分别 8.97 s / 7.44 s（第二条带 `caveat="low_confidence"`，仍作答）/ 拒答那条不在此列。
- ⚠ 一条要如实记下的观察：**「在医学上bun是什么意思」虽然作答，但响应 `caveat="low_confidence"`**——即"能答但相关度偏低"。放在示例位是合规的（确实给了答案、页面上也会挂降级提示），但它不是最稳的演示题；真正最稳的是第一条（91 字、无 caveat）。要换更干净的示例，请从那份 JSON 里另挑，**别用未验证的题面**。
- **为什么不把 `demo_questions_v1.json` 拷进 `Web/` 或在前端 fetch 它**：那是评测集（qrels 同源），烘进前端等于把演示脚本变成隐性数据源，也违反 AGENTS §9「不把 queries/qrels 当数据」的精神；所以这里只是三条静态文案，**页面零 JSON 请求**。
- 点击行为＝**只把题面填进输入框、不自动提交**：一次问答要 7～9 s，点一下就吃掉这些等待不合适。

---

## 10. 管线流程图独立页（2026-12-03 任务 A-7，无契约变更）

### 10.1 四个结构决策（为什么这么做、为什么不选别的、代价）

- **决策一：独立页面，而不是往工作台塞一块 DOM。** 任务书点名「这是独立页面」。塞进 `index.html` 会让这张静态说明页和 `app.js` 的无条件 `probe()` 绑在一起（每次进工作台都要打一发 `health` 才看得到图），而且 `main` 的卡片栅格会被撑长。代价＝多一个 HTML 文件、多一条入口链接。
- **决策二：零 JS。** 本页没有任何运行时数据需求（数值一律不写、也不去接口凑），所以最干净的形态是纯 HTML+CSS：不加载 `js/api.js`/`js/app.js`，`document.scripts.length=0`，**首屏连 `health` 都不发**。选 `user.html` 那套"自带极小 JS"反而要为了 0 个交互写空壳。代价＝没有折叠/展开一类的交互，全文常驻（长页：强制 375 px 宽下页高 6,321 px、1280 px 下 3,727 px）。
- **决策三：图形走纯 CSS，不用 inline SVG。** 五段是**线性**的，只有第②段后一次二选一分岔；用 `.arrow`（`::before` 竖线 + `::after` 三角）和 `.lanes`（两列栅格）就表达得下，而 SVG 要写坐标、要自己处理窄屏回流。代价＝箭头是 CSS 画的，导出成图片会丢（本页不做导出）。**没有引任何外部图片、字体、图标库**（`document.images.length=0`）。
- **决策四：样式走 `css/app.css` + `css/flow.css` 双链接，而不是把深色变量复制一份进 `flow.css`。** 理由＝取色入口必须唯一（`app.css::root` 是全站唯一一处十六进制），复制九个值等于埋一次漂移。与 `user.html` 的做法**故意不同**：用户页是另一个受众、要求两套排版互不影响（`css/user.css` 自带 token），而本页受众就是后部人员、和工作台同色才是对的。**代价要说清：工作台改 `app.css` 会连带影响本页**（这是本决策的已知敞口，不是 bug）。

### 10.2 登记表（追加，旧行不动）

| 标识名 | 位置 | 日期 | 类型 | 作用 |
|---|---|---|---|---|
| `flow.html#page` | `Web/flow.html` | 2026-12-03 | 新增 | 五段流程图独立页（入库 → 首次检索 → 重排 → RRF 注入 → 五层拒答），**顺序即判据**；零 JS／零请求／零接口调用点 |
| `flow.html#styles` | `Web/flow.html:12-14` | 2026-12-03 | 新增 | 双样式表：`css/app.css` 取深色变量与卡片骨架，`css/flow.css` 只写流程样式；刻意不加载 `js/app.js` |
| `flow.html#assert` | `Web/flow.html:29-30` | 2026-12-03 | 新增 | 数值规则声明条（任务书要求逐字）：只画结构与判据，阈值与配额住在 `RAG/config.py`，换 collection／embedding／reranker／池深任一要件必须重标 |
| `flow.html#legend` | `Web/flow.html:32-43` | 2026-12-03 | 新增 | 读法约定：主路／条件触发／判据／**不是判据**／省钱用 五枚文字徽标（不用图标库） |
| `flow.html#stage1` | `Web/flow.html:45-61` | 2026-12-03 | 新增 | ① 切块/入库：不切块、一条 passage 一向量、`chunk_id=doc_id:pid`、bge-m3 + Chroma + cosine、元数据三件套与 `partial`/`clean`、结果侧去重按 text 且默认关闭、两条红线（qrels 不入库／不混域）、HNSW 参数只能建库时设 |
| `flow.html#stage2` | `Web/flow.html:65-85` | 2026-12-03 | 新增 | ② 首次检索（粗召回）：`score = 1 − distance` 且**实测 distance 可为负 ⇒ 不是 0～1、不是概率**、显式按 distance 升序、`top_k` 被集合条数截断并写 issues、cosine 被静默改成 l2 的免费判别法、本段无词法路/无重排/无 β |
| `flow.html#split` | `Web/flow.html:89-112` | 2026-12-03 | 新增 | 路由分岔两条泳道：`POST /api/search` **到此为止**（没有重排/RRF/拒答层，再离谱也返回一批）vs `POST /api/ask` 继续往下——任务书点名要画清的区分 |
| `flow.html#stage3` | `Web/flow.html:116-129` | 2026-12-03 | 新增 | ③ 重排：cross-encoder bge-reranker-v2-m3（int8 ONNX、CPU EP、Ollama 无重排接口）、**按需触发不在默认检索路**、分数是未归一化 logits、批形是量具的一部分（否则 padding 泄漏换批形换分）、**接重排买的是注入召回不是判别力**、**权重缺失＝退回纯余弦并写 issues，第③层 `p1` 闸整层失效** |
| `flow.html#stage4` | `Web/flow.html:133-145` | 2026-12-03 | 新增 | ④ RRF 名次融合 → 注入：`1/(k+cos_rank)+1/(k+rr_rank)`，选它的三条理由（只吃名次／免旋钮／损失面最小），并写明注入槽位受运行时 ctx 预算约束；**k 是 RRF 常数、与接口参数 k 不是一回事**（这条最容易混） |
| `flow.html#stage5` | `Web/flow.html:149-181` | 2026-12-03 | 新增 | ⑤ 五层判定（1 急症识别 → 2 相关度粗闸〔**不是判据**、只省钱〕 → 3 `p1` 闸〔第 2.5 层，题内量，归一化只做在判据不做在展示〕 → 4 模型自判 `NO_EVIDENCE`〔出现标记即拒答，含夹带在话里的脏输出〕 → 5 第二发支撑校验 `verification.verdict`〔抓"金标在场却编内容"〕）＋ 三种输出分流；两条既有事实入图：**先判急症再判拒答**、**校验跑在草稿之后＝本页没有流式输出的机制原因** |
| `flow.html#omit` | `Web/flow.html:183-196` | 2026-12-03 | 新增 | 「本页刻意不出现的数值」清单七项与理由（历史上默认 k 与现役 collection 都改过），指路运行时报文／`RAG/config.py` |
| `flow.html#src` | `Web/flow.html:198-206` | 2026-12-03 | 新增 | 口径出处四条（RETRIEVAL_SPEC §1/§2/§3/§7、AGENTS 5.4、AGENTS §2/§6），并声明本页出现的接口名只是文字、不是调用点 |
| `flow.html#disclaimer` | `Web/flow.html:208` | 2026-12-03 | 新增 | 页脚免责：语料是 UGC 医疗问答、不构成医学建议、急症请立即就医（AGENTS 5.4 表第 8 条的对外声明） |
| `flow.css:*` | `Web/css/flow.css` | 2026-12-03 | 新增 | 流程样式九组：`shell/assert/legend/stage/arrow/split/gates/omit` + 三枚新变量（`--ask`/`--stop` 直接复用 `--ok`/`--bad` 的同一支色值，只有 `--judge` 是新的半透明底）；≤860px 泳道降单列、≤720px 收紧内边距 |
| `index.html#flow-link` | `Web/index.html:23-24` | 2026-12-03 | 修改 | 顶栏 `.meta` 加一条 `<span class="page-link"><a href="flow.html">管线流程图</a></span>`：**纯静态相对链接、点击不发任何请求**，复用既有样式所以 `css/app.css` 未改；刻意用 `<a>` 不用 `<button>`（跳转不是动作） |
| `flow.html#stage5` 措辞修正 | `Web/flow.html:164` | 2026-12-03 | 修改 | 总汇报者 14:5x 复核点名的一个错字：「标定完全员趴在 0 附近」→「**标定值会趴在 0 附近**」。只换这五个字（字节 22,746 → 22,743、行数 216 未变、该行其余一字未动），「归一化只做在判据上、绝不做在展示上」与阈值措辞照原样。**根因记一句**：这句是从 `docs/RETRIEVAL_SPEC.md` §7 「标完全员趴 0~3%」改写来的，我把原文的「标完全员」误读成「标定完全员」抄了下来——照抄口径时**遇到不成词的片段要回到原始度量含义重写**，不是原样搬。

### 10.3 实测（服务 pid 6160，**未重启未 kill**）

| 项 | 结果 |
|---|---|
| 静态托管 | `curl -4` 四条：`/` 200/12,304 B、`/flow.html` **200/22,746 B**、`/css/flow.css` 200/8,539 B（`text/css`）、`/user.html` 200/9,622 B ⇒ AGENTS 5.1 那条「`static_url_path=""` ⇒ 新 HTML 直接可访问，不需要加路由」本轮**由推断变成当期实测**（项目记忆里这条一直挂着"仍未实测"；任务 d 曾报过 `user.html` 200，但本文件没落行号级留痕，所以那句敞口现在一并闭掉） |
| 从工作台点入口 | 顶栏链接计算样式 `color=rgb(139,152,171)`、`font-size=12px`、`text-decoration=none`（与页脚 `.page-link` 同量级，刻意不抢「重新检测」按钮的视觉权重）；`.click()` 后 `location` ＝ `/flow.html`、`document.title` ＝「RAG 管线流程图 · 内部说明」 |
| 直接刷新 | `goto` ＋ `navigate_page{reload, ignoreCache:true}` 后 `readyState=complete`、`.stage` 5 个、`.gate` 5 个；网络面板 **2 条**（`/css/app.css` 200、`/css/flow.css` 200），**XHR/fetch 0 条**；控制台 **0 条** |
| 结构 | 五个 `.stage`（①…⑤）＋ 5 条 `.arrow` 连接线 ＋ 分岔 `.lane.stop`/`.lane.go` ＋ 5 条 `.gate`（编号 1～5，判据/非判据徽标齐全：只有 2 号挂「不是判据」）＋ 输出三态（作答/拒答/通路没跑通） |
| 数值审计 | 页面可见文本 4,971 字，含数字的行 **26 行、数字字符共 45 个**，逐行归类后**没有一个来自参数表**：全部是段序/层序（1～5、①～⑤）、文档引用（§8 第 17 条、§6、第 1/2/3/7 节、5.4、第 2.5 层）、模型名（bge-m3、v2-m3、int8）、公式符号（`score = 1 − distance`、`0～1`、`distance >= 0`、`1/(k+cos_rank)+1/(k+rr_rank)`）、状态码 `HTTP 200`。硬扫禁词 `0.1573`/`ef_search`/`960`/`1024`/`RERANK_POOL`/`ANSWER_K`/`0.60`/`240`/`batch`/`SEARCH_K` **全部 0 命中** |
| 溢出 | 强制 `documentElement/body` 宽 1280 / 900 / 375 px 三档：`scrollWidth > clientWidth + 1` 的元素 **0 个**（375px 下页高 6,321 px，靠纵向变长吸收） |
| 双泳道并排 | ⚠ 本环境 `matchMedia('(max-width: 860px)')` **恒为 true**（`documentElement.clientWidth=0`，媒体查询按真实视口而不是我强制的宽度），所以 1280px 那一档实测拿到的是**单列** `970px`。补测＝临时给 `.lanes` 打 `grid-template-columns: repeat(2, minmax(0,1fr))` 内联覆盖，两列各 **479 px**、溢出元素仍 **0 个**，随后撤掉覆盖。**结论：并排布局是"覆盖验证 CSS 正确"，不是真视口目视**（见 10.6） |
| 工作台未退化 | `rows=4`（Web→Flask / Flask→RAG.api / RAG→Ollama / data）、契约回显 `0.6.0`、`#issues`＝「无」、五张 card、检索面板与 `k` 下拉（3/5/10/20）与「重建索引」按钮都在；网络 `GET /api/health 200` ＋ 4 个 js ＋ 1 个 css，控制台 0 条 |
| 收尾 | 我建的四个 tab（含两个 A-6 遗留的 `file://` 与一个空白）已全部 `close()`，`tabs.list()` 返回 **[]**；**未重启、未 kill、未另起进程** |

### 10.4 刻意不显示的东西（与页面 `#omit` 卡同源，写给下一个会话看）

k 与其硬上限／候选池深与重排打分数／RRF 常数与注入槽位数／各层阈值（粗闸、`p1`）／embedding 维度与 HNSW 波束·建图参数／Prompt 字数与 token 预算、每段截断长度／集合条数与集合名／各阶段耗时与客户端超时。**接口响应字段名照写**（`score`、`distance`、`issues`、`verification.verdict`、`emergency`、`refused`、`ok`）——它们是结构不是数值，不写反而看不懂图。同理**枚举值 `NO_EVIDENCE` 与 HTTP 200/503 的语义**保留，因为「`ok=false` 也是 200」本身就是判据级的对外事实。

### 10.5 本文件的机器路径脱敏（2026-12-03，总汇报者点名；口径当天更正过一次）

**最终口径**（12-03 补正后）：只脱「能认出这台机器 / 这个人」的字段；**磁盘布局属环境事实、读者复现要用，不脱**——同一仓库出现两套记号本身就是新的假话源。

| 处理 | 目标字样 | 本文件命中 | 落点 |
|---|---|---|---|
| **改** | scratch 根（带盘符写法与裸写法）→ `$SCRATCH` | **2 处** | `:282`（A-6 行号复核那句里的探针落点）、`:418`（A-6 示例问句复测产物） |
| **零命中** | 带用户名的 home 路径 → `$USERPROFILE` | **0 处** | 一行都不用改，直接报零命中（不为「完成脱敏」去改写句子） |
| **保留** | cache 根、仓库根写法、`D:\Ollama`、`D:\Python`、PID、哈希、所有数字与结论 | — | 环境事实，照原样留着 |

**过程如实记一句**：本轮我先按旧口径把 **3 处**换成记号（多脱了 1 处 cache 根）；总汇报者 12-03 收窄口径后，我把那一处**逐字还原**（还原点在 `:417`，那条可演题集产物路径），所以最终净变化只有上面 2 处 scratch 根。字节数 66,588（旧口径版）→ **66,590**（还原后，+2 字节＝那个记号换回原前缀的长度差），还原这一步行数 484 未变；本节自身随后改写成 13 行，文件现为 **489 行**（字节数当场 `wc -c` 可取——本节若写死自己的大小，就成了一个每次改写都会漂移的假值，与流程图那条「数值不落 HTML」的规矩同源）。**每步都是 `count()==1` 断言下的整串前缀替换**，快照与逐行 diff 落 `$SCRATCH/rag_web_taskA7_20261203/TRACE_before_a7fix.md`（还原前的版本），改前改后只差这三行（`:143`、`:417`、第 10.5 节本身），其余行一字未动。

⚠ **`Web/**` 其余文件的脱敏状态（按最终口径：无需处理）**：整个前端区逐个正则扫「盘符开头」的路径，命中 **1 处**——`Web/user.html:32` 那条 A-6 留痕注释指向 cache 目录下的可演题集产物。按新口径它属环境事实，**因此不改**；我在 A-7 回传里把它当"残留"上报是基于旧口径，那条上抛作废。其余 `*.js`/`*.html`/`*.css` 无 home 路径、无 scratch 根字样；新写的 `flow.html` 与 `css/flow.css` 零盘符路径。
### 10.6 未完成 / 未验证（不得记作通过）

- **真人视口下双泳道并排的目视**：见 10.3「双泳道并排」行——本环境视口为 0，媒体查询无法被强制宽度驱动，我用内联覆盖证明了 CSS 规则本身正确，但**没有看到过真实宽屏下的并排渲染**。窄屏（≤860px）的单列反而是真跑出来的。
- **页面截图**：仍未做（本轮全部断言走 `evaluate_script` ＋ `getBoundingClientRect`/`getComputedStyle`）。
- **本页与运行时的自动对账**：刻意没做。一旦让 flow 页去 `health` 取字段，就得先有接口回这些值（`/api/health` 里没有池深与阈值），那会变成 §8-16 岔路②的跨区任务。所以本页是**手工同步**的文档页，代价写死在这里：**后端改了判据或换了层序，本页不会报错，只会变成假话**——下次动 `RAG/answer.py` 分层或注入策略时，请把本页一起过一遍（我在工作台入口链接旁没放"最后复核日期"，因为那又是一个会漂移的写死数值）。
