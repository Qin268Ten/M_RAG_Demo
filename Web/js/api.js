// 区域 A 唯一出口：所有后端调用集中在此，路径必须是 OpenAPI/openapi.yaml 已登记的接口。
// 规则：只用相对路径（同源），禁止硬编码 host/port，禁止直连 Ollama。
// 本文件的每个注册名与函数都按区域 A 留痕约定就地注释（函数名 | A: 文件:函数 | 日期 | 类型 | 改动点），只追加不删旧行；约定全文见 Web/TRACE.md。
"use strict";

// ENDPOINTS | A: Web/js/api.js:ENDPOINTS | 2026-12-01 | 修改 | 契约 v0.3.0 落地后新增 search / rebuild 两个注册名；health 条目原文未动
const ENDPOINTS = Object.freeze({
  // health | A: Web/js/api.js:ENDPOINTS.health -> call() | 2026-11-30 | 新增 | 对齐契约 operationId getHealth（v0.1.0），路径唯一登记处就在本文件；返回 Health，业务判断一律留给调用方
  health: "/api/health", // GET -> Health

  // search | A: Web/js/api.js:ENDPOINTS.search -> call() | 2026-12-01 | 新增 | 对齐契约 operationId searchCorpus（v0.3.0）；**只能 POST**，同路径 GET 被静态挂载抢占返 404（已知不修）；响应体平铺、无 data 包装
  // search | A: Web/js/api.js:ENDPOINTS.search -> call() | 2026-12-01 | 修改 | 契约 v0.4.0（BREAKING）把两处**服务端默认值**改了：默认 collection `medical_10k`→`medical_full`、默认 k `10`→`20`。路径与注册名未变，本文件也不写这两个默认值（谁都不该在前端复制它们），但口径要记在这：用户页只传 query，所以同一段代码的返回从 10 段变成 **20 段**、`counts.collection_count` 从 10000 变成 960526
  search: "/api/search", // POST -> SearchResponse

  // ask | A: Web/js/api.js:ENDPOINTS.ask -> call() | 2026-12-03 | 新增 | 对齐契约 operationId **postAsk**（0.6.0，非破坏性；B 侧 `Flask/routes/qa.py:ask()`、C 侧 `RAG/api.py:answer()`）。**字段名是 `question`，不是 `query`**（写成 query 实测 400 `unknown_field`，detail.allowed=["question","k","collection","dedup"]），且只允许这四个字段；响应平铺 18 个顶层键、**任何分支都给全**（含拒答与 ok=false），拒答仍是 HTTP 200
  ask: "/api/ask", // POST -> AskResponse

  // rebuild | A: Web/js/api.js:ENDPOINTS.rebuild -> call() | 2026-12-01 | 新增 | 对齐契约 operationId rebuildIndex（v0.3.0）；同步阻塞，实测 10,000 条 172.5 s，属破坏性操作（先删后建），调用方必须二次确认
  // rebuild | A: Web/js/api.js:ENDPOINTS.rebuild -> call() | 2026-12-01 | 修改 | 契约 v0.4.0 后默认 collection 是 **medical_full＝960,526 条现役全量库**，10,000 条那对目录已退到 `data/index_10k`/`data/meta_10k` 只作基线。所以现在点这个按钮＝**先 drop 现役全量库再同步跑约 5 小时**（五段式分段建库实测 5 小时 03 分），且 B 层 `ALLOWED_FIELDS` 只收 limit/collection/batch_size，分段续跑的 offset/append/finalize **传不到 HTTP**——中断只能从头再来。路径未变，口径必须跟着变（面板文案与二次确认都已改写）
  // rebuild | A: Web/js/api.js:ENDPOINTS.rebuild -> call() | 2026-12-02 | 修改 | 契约 0.5.0（BREAKING）：请求体**必须**带 `confirm: "DROP_INDEX"`，缺失或值不符一律 400 `confirmation_required`（在调 `ingest()` 之前 return），非字符串 400 `invalid_field_type`。路径与注册名未变；口令字面量只在本文件出现一次（见 REBUILD_CONFIRM），调用方引用它、不再各处手写
  rebuild: "/api/index/rebuild", // POST -> IndexRebuildResult
});

// REBUILD_CONFIRM | A: Web/js/api.js:REBUILD_CONFIRM | 2026-12-02 | 新增 | 删库口令的**全站唯一定义处**（契约 0.5.0 `IndexRebuildRequest.confirm`，enum 只认逐字 DROP_INDEX）：js/rebuild.js 的输入比对与请求体都引用本常量，不在两个文件各写一遍字面量。**刻意不做任何归一化**——服务端大小写敏感、不 strip，前端若替用户 trim/转大写，就等于把闸门改成"近似确认"，那正是要防的事；同理不把它做成下拉、不记住上次输入
const REBUILD_CONFIRM = "DROP_INDEX";

// TIMEOUTS | A: Web/js/api.js:TIMEOUTS | 2026-12-01 | 新增 | 按接口实测延迟分档，不共用一个数：health 10 s；search 20 s（warm 114～125 ms，但进程首调 2.2 s 要付 chromadb 懒加载 + bge-m3 冷加载）；rebuild 900 s（契约要求 ≥10 分钟，全量 10,000 条实测 172.5 s，留 5 倍余量）
// TIMEOUTS | A: Web/js/api.js:TIMEOUTS | 2026-12-01 | 修改 | 切库到 medical_full 后分档重定，**只改数值不改机制**：
//   search 20 s → **120 s**。依据是实测冷启动首查 **25.7 s**（服务起来后第一发：chromadb 懒加载 + 把 96 万条 HNSW 图读进内存），之后稳定 **261～284 ms**；
//     20 s 在新口径下不是"余量不足"而是**首查必然超时**——按钮按下去一定看到"查询超时了"，而那发请求其实在服务端跑成功了。120 s ≈ 冷启动的 4.7 倍，够盖住磁盘冷读与并发抖动，又不至于让真死掉的请求挂几分钟。
//   rebuild **维持 900 s、不跟着 5 小时放大**。全量实测 5 小时 03 分 ≫ 900 s，客户端超时**已经不够用**，但这是刻意的止损点：把它调到 6 小时等于把"不该点的按钮"伪装成"只是慢一点的按钮"，而 B 层现在传不到分段续跑参数、中断只能从头再来。
//     代价要写清：超时后页面报失败、**服务端仍在继续重建**，别把中断当"没跑"去重试（面板与二次确认文案都补了这句）。
//   health 10 s 未动。
// TIMEOUTS | A: Web/js/api.js:TIMEOUTS | 2026-12-03 | 修改 | 新增 `ask` 档并把 `search` 与 `ask` 一并抬到 **240 s**（契约 0.6.0 的 description 里 B 也建议 ≥240 s）。依据全是实测：`/api/ask` warm 整链 **9.0 s**（search 29.5 ms ＋ **重排 7,308 ms ＝ 81%** ＋ 生成 1,480 ms），粗闸拦下发 **474 ms**、`p1` 层拦下 **2.4～5.3 s**，同进程首发 9.2 s，而**冷启动首调 48.6 s**、低空闲内存（2.4 GB）下我 12-03 还测过 **>120 s**（服务端最终 200 返回）——120 s 那一档会被冷启动打穿，页面报"超时"而答案其实在路上。两条口径要记住：① **超时只是客户端停止等待**，服务端仍在跑，用户页因此不能把它讲成"失败了"；② 本轮**后端没有流式**（`RAG/generation.py:52 stream:false`、`answer()` 无 stream 形参），所以等待期靠分阶段中性文案过渡，**不做假打字机**。health 10 s 与 rebuild 900 s 未动。
const TIMEOUTS = Object.freeze({
  health: 10000,
  // search：240 s。实测 warm 261～284 ms，但服务起来后第一发要付冷启动（12-01 记的 25.7 s 只是内存充裕时；低空闲内存下 12-03 测过 >120 s）。用户页还要并发一发 k=100 取来源正文（实测 71～112 KB、153 ms warm）
  search: 240000,
  // ask：240 s。warm 整链 9.0 s（重排占 81%）、冷启动首调实测 48.6 s，低内存下 >120 s；超时只代表本页停止等待，服务端仍在跑
  ask: 240000,
  // rebuild：契约要求 ≥10 分钟；全量 medical_full 实测 5 h03m ≫ 900 s，所以这里不是"够用"而是刻意保留中断点（见上方追加行）
  rebuild: 900000,
});

// call | A: Web/js/api.js:call() | 2026-11-30 | 新增 | 区域 A 唯一 fetch 出口：按注册名取路径、补 Accept 头、非 2xx 时把 body.message 抛成 Error 并挂 status/payload
// call | A: Web/js/api.js:call() | 2026-12-01 | 修改 | 新增 options.json（自动 stringify + Content-Type: application/json）与 options.timeoutMs（AbortController 中止，超时抛 err.timeout=true）；不传这两项时行为与旧版一致，health 调用方无需改动
async function call(name, options) {
  const path = ENDPOINTS[name];
  if (!path) {
    throw new Error("未登记的接口: " + name + "（先写进 openapi.yaml 再来调用）");
  }
  const opts = options || {};
  const timeoutMs = opts.timeoutMs || TIMEOUTS[name] || 15000;
  const controller = new AbortController();
  const timer = setTimeout(function () { controller.abort(); }, timeoutMs);
  const headers = Object.assign({ Accept: "application/json" }, opts.headers || {});
  const init = { method: opts.method || "GET", headers: headers, signal: controller.signal };
  if (opts.json !== undefined) {
    headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(opts.json);
  }
  let res;
  try {
    res = await fetch(path, init);
  } catch (e) {
    if (e && e.name === "AbortError") {
      const err = new Error("请求超过 " + Math.round(timeoutMs / 1000) + " s 未返回（客户端超时，服务端可能仍在跑）");
      err.timeout = true;
      err.timeoutMs = timeoutMs;
      err.apiName = name;
      throw err;
    }
    throw e;
  } finally {
    clearTimeout(timer);
  }
  const body = await res.json().catch(function () { return null; });
  if (!res.ok) {
    const err = new Error((body && body.message) || ("HTTP " + res.status));
    err.status = res.status;
    err.code = (body && body.code) || ("http_" + res.status);
    err.payload = body;
    throw err;
  }
  return body;
}

// postJson | A: Web/js/api.js:postJson() | 2026-12-01 | 新增 | 面板侧唯一的写请求入口：API.postJson("search", {query: q})；超时缺省取 TIMEOUTS[注册名]，请求体缺省空对象（rebuild 允许整体缺省＝全用服务端默认值）
// postJson | A: Web/js/api.js:postJson() | 2026-12-02 | 修改 | 函数体未动，只作废旧行那句「rebuild 允许整体缺省」：0.5.0 起 rebuild 必须带 `confirm`，空体直接 400 `confirmation_required`；"缺省"现在只指 limit/collection/batch_size 三个可选字段。刻意**不在本函数里替调用方注入 confirm**——那样"忘记带口令"这条失败模式会被藏起来，口令一律由重建面板显式传 `API.REBUILD_CONFIRM`
function postJson(name, body, timeoutMs) {
  return call(name, { method: "POST", json: body === undefined ? {} : body, timeoutMs: timeoutMs });
}

// window.API | A: Web/js/api.js:window.API | 2026-11-30 | 新增 | 冻结导出 call + ENDPOINTS，供 app.js 等区域 A 脚本使用；新接口在这里加名字，不在调用方拼 URL
// window.API | A: Web/js/api.js:window.API | 2026-12-01 | 修改 | 追加 postJson 与 TIMEOUTS 导出；面板脚本一律走这两个入口，不得自行 fetch
// window.API | A: Web/js/api.js:window.API | 2026-12-02 | 修改 | 追加 REBUILD_CONFIRM 导出：重建面板的口令比对与请求体都从这里取，保证删库口令字面量全仓只出现在本文件一处（改口令只动那一行）
window.API = Object.freeze({ call: call, postJson: postJson, ENDPOINTS: ENDPOINTS, TIMEOUTS: TIMEOUTS, REBUILD_CONFIRM: REBUILD_CONFIRM });
