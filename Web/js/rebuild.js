// 区域 A · 索引重建面板：POST 契约 operationId rebuildIndex（同步阻塞，默认目标 medical_full＝96 万条，分段建库实测约 5 小时 03 分）。
// 契约 0.5.0 起请求体**必须**带逐字相等的删库口令：`{confirm: API.REBUILD_CONFIRM}`，口令字面量只在 js/api.js 定义一处，本文件不复制；缺失或值不符＝400 `confirmation_required`（在 `ingest()` 之前 return，不动库）。
// 边界：只写 Web/**；请求走 window.API.postJson("rebuild", …)，超时取 js/api.js 的 TIMEOUTS.rebuild（900 s，满足契约要求的 ≥10 分钟，但**盖不住五小时**：超时只代表客户端停止等待，服务端仍在重建）；
// 本文件不出现接口路径字面量、不 fetch、不写 host/port。包在 IIFE 里，不与 js/app.js 的全局 const 重名。
// 留痕格式：标识名 | A: Web/js/rebuild.js:函数 | 日期 | 类型 | 改动点（追加不删旧行，见 Web/TRACE.md）
"use strict";

(function () {
  const App = window.App;
  const API = window.API;

  // panel | A: Web/js/rebuild.js:panel() | 2026-12-01 | 新增 | 取本面板 5 个 DOM 引用（btn/progress/elapsed/summary/issues），缺任一返回 null 让 onReady 跳过绑定
  function panel() {
    const refs = {
      btn: App.$("#rebuild-btn"),
      progress: App.$("#rebuild-progress"),
      elapsed: App.$("#rebuild-elapsed"),
      summary: App.$("#rebuild-summary"),
      issues: App.$("#rebuild-issues"),
    };
    for (const key in refs) {
      if (!refs[key]) { return null; }
    }
    return refs;
  }

  // CONFIRM_TEXT | A: Web/js/rebuild.js:CONFIRM_TEXT | 2026-12-01 | 新增 | 二次确认文案：必须写清「先删集合再重建」「重建期间 index.built=false」「data/meta 三件套整体覆写」「实测约 3 分钟」四件事——这是破坏性操作，不能让用户以为是刷新按钮
  // CONFIRM_TEXT | A: Web/js/rebuild.js:CONFIRM_TEXT | 2026-12-01 | 修改 | 切库后第三件事的数已作废，这是**最后一道闸**、不能写假数：默认目标已是 medical_full＝960,526 条现役全量库，耗时从 172.5 s 变成分段实测 5 小时 03 分；且要写明「客户端 900 s 后中断等待、服务端仍在继续跑」与「B 层 ALLOWED_FIELDS 只有 limit/collection/batch_size，offset/append/finalize 传不到 HTTP，中断不能续跑只能从头再来」，最后加一句「除非明确要重建，请不要点」。旧行的「实测约 3 分钟」按追加规矩保留作历史，不再代表现状
  // PROMPT_TEXT | A: Web/js/rebuild.js:PROMPT_TEXT | 2026-12-02 | 修改 | 常量改名 CONFIRM_TEXT → **PROMPT_TEXT**，载体从 window.confirm（是/否）换成 window.prompt（必须逐字输入口令），因为契约 0.5.0 把确认做成服务端必填字段、点一下"确定"不再等于确认。文案四段照旧保留（默认目标 960,526 条 medical_full／先 drop 再跑约 5 小时 03 分／期间 built=false 且 ok=false／续跑参数传不到 HTTP），末尾明写「要继续请逐字输入 DROP_INDEX，大小写敏感、不要加空格；留空或取消＝什么都不发生」。**prompt 的默认值刻意传空串**：预填口令等于把闸门降格成回车键。口令字面量不在本文件写第二遍——文案里那句来自 API.REBUILD_CONFIRM，比对也用同一个常量
  const PROMPT_TEXT = [
    "重建索引是破坏性操作：",
    "· 默认目标是 medical_full＝960,526 条现役全量库；先删除该 collection 再重建（rebuild_mode=drop_and_recreate），并整体覆写 data/meta；",
    "· 重建期间索引状态 index.built 为 false，此时检索会返回 ok=false；",
    "· 同步阻塞，分段建库实测约 5 小时 03 分。客户端 15 分钟后就会停止等待并报超时，但服务端仍在继续重建——别把超时当成「没跑」再去重试；B 层的 ALLOWED_FIELDS 只有 limit/collection/batch_size，分段续跑的 offset/append/finalize 传不到 HTTP，中断只能从头再来。",
    "",
    "服务端已把确认做成必填字段（契约 0.5.0）：请求体必须带逐字相等的口令。",
    "要继续请在下面输入口令 " + API.REBUILD_CONFIRM + "（区分大小写、不要加空格；留空或取消＝什么都不发生）。",
  ].join("\n");

  // fmtElapsed | A: Web/js/rebuild.js:fmtElapsed() | 2026-12-01 | 新增 | 已耗时秒数转 mm:ss（要跑 3 分钟，只显示秒数不好读）
  function fmtElapsed(ms) {
    const total = Math.floor(ms / 1000);
    const m = Math.floor(total / 60);
    const s = total % 60;
    return (m < 10 ? "0" + m : String(m)) + ":" + (s < 10 ? "0" + s : String(s));
  }

  // setRunning | A: Web/js/rebuild.js:setRunning() | 2026-12-01 | 新增 | 运行态：按钮立刻禁用且全程保持禁用（连点会触发多次"先删后建"），同时显示 spinner + 已耗时计时；ms 为 undefined 时只切换显隐不重写计时
  function setRunning(refs, on, ms) {
    refs.btn.disabled = on;
    refs.progress.hidden = !on;
    if (ms !== undefined) { refs.elapsed.textContent = "已耗时 " + fmtElapsed(ms); }
  }

  // renderResult | A: Web/js/rebuild.js:renderResult() | 2026-12-01 | 新增 | 重建结果摘要：n_docs/n_chunks/collection/ok + **partial 与 clean 必须如实展示**（AGENTS.md 5.3：不得让部分索引伪装成全量）——partial=true 写「部分索引 n_chunks / corpus_total」，clean=false 写「清洗：关（原文照存）」；另给分段计时、三个交叉计数、rebuild_mode/dropped_existing 与 skipped_files
  function renderResult(refs, data, clientMs) {
    App.clearEl(refs.summary);
    App.clearEl(refs.issues);
    const cells = [];
    const add = function (text, cls) { cells.push(App.mk("span", "stat " + (cls || ""), text)); };

    add("入库 " + App.fmtVal(data.n_chunks) + " 条 / 源文件 " + App.fmtVal(data.n_docs) + " 个");
    if (data.partial === true) {
      add("部分索引 " + App.fmtVal(data.n_chunks) + " / " + App.fmtVal(data.corpus_total), "warn");
    } else if (data.partial === false) {
      add("全量索引（n_chunks＝corpus_total）", "ok");
    } else {
      add("partial 未知（本次响应未给出）", "warn");
    }
    add("清洗：" + (data.clean === true ? "开" : (data.clean === false ? "关（原文照存）" : "未知")));
    add("集合 " + App.fmtVal(data.collection));
    add("向量库 " + App.fmtVal(data.vectorstore) + " · " + App.fmtVal(data.embedding_model) + " · dim " + App.fmtVal(data.dim));
    const timings = data.timings || {};
    add("服务端耗时 " + App.fmtVal(timings.total_ms, " ms") + " · 本页等待 " + fmtElapsed(clientMs));
    const counts = data.counts || {};
    add("交叉核对 chroma " + App.fmtVal(counts.chroma_count) + " / chunks.jsonl " + App.fmtVal(counts.chunks_jsonl) + " / documents.jsonl " + App.fmtVal(counts.documents_jsonl));
    add(App.fmtVal(data.rebuild_mode) + " · 此前已存在并被删除：" + (data.dropped_existing === true ? "是" : (data.dropped_existing === false ? "否" : "未知")));
    if (data.skipped_files && data.skipped_files.length) {
      add("跳过文件 " + data.skipped_files.length + " 个：" + data.skipped_files.join(", "));
    }
    if (data.ok === false) {
      add("本次 ok=false：跑通了但没有产出可用水的索引，原因看下方 issues", "warn");
    }
    cells.forEach(function (c) { refs.summary.appendChild(c); });

    (data.issues || []).forEach(function (i) {
      refs.issues.appendChild(App.mk("div", "issue", App.fmtVal(i)));
    });
  }

  // ERROR_HINTS | A: Web/js/rebuild.js:ERROR_HINTS | 2026-12-02 | 新增 | 失败码 → 一句性质判语，让运维不必读后端原文就能看出「是被确认闸门拦下、不是服务挂了、更不是库被删了」：契约 0.5.0 的 400 全部发生在 `ingest()` 之前。只**追加**判语，后端 `message` 原文照原样显示、不改写不翻译（工作台口径）；未列出的码不加判语，避免猜语义
  const ERROR_HINTS = {
    confirmation_required: "这是删库闸门拦下的，请求没进 ingest()：现役索引没被删、也没有在跑重建。",
    invalid_field_type: "字段类型不符契约（如 confirm 传了非字符串），请求没进 ingest()：索引未受影响。",
    invalid_field_value: "字段取值不合法（如 confirm 为空串＝没确认），请求没进 ingest()：索引未受影响。",
    unknown_field: "请求体里有契约外字段，请求没进 ingest()：索引未受影响。",
    invalid_json: "请求体不是合法 JSON，请求没进 ingest()：索引未受影响。",
    invalid_payload: "请求体根不是对象，请求没进 ingest()：索引未受影响。",
  };

  // fmtDetail | A: Web/js/rebuild.js:fmtDetail() | 2026-12-02 | 新增 | 把 Error.detail 摊成 key=value 串（键序按后端给的顺序），并对 confirm 闸门的 present 补一句人话：false＝请求体里根本没带 confirm，true＝带了但值不是逐字 DROP_INDEX。**`expected` 只在后端真给了才显示**——契约 0.5.0 的 detail 只有 present，我不替它编一个不存在的字段；将来 B 层加了 expected 这里会自动带上
  function fmtDetail(detail) {
    if (detail === null || detail === undefined) { return "无"; }
    if (typeof detail !== "object") { return App.fmtVal(detail); }
    const keys = Object.keys(detail);
    if (!keys.length) { return "空对象"; }
    return keys.map(function (k) {
      let gloss = "";
      if (k === "present") {
        gloss = detail[k] === true ? "（带了 confirm 但值不逐字相等）" : (detail[k] === false ? "（请求体里没有 confirm）" : "");
      }
      return k + "=" + JSON.stringify(detail[k]) + gloss;
    }).join(" · ");
  }

  // renderError | A: Web/js/rebuild.js:renderError() | 2026-12-01 | 新增 | 失败分支：400（契约外字段/limit·batch_size 非正整数/collection 空串）、500、501 一律原样展示后端 {code,message,detail}；客户端超时单独说明"服务端可能仍在跑，别急着重试"（重试＝再来一次先删后建）
  // renderError | A: Web/js/rebuild.js:renderError() | 2026-12-02 | 修改 | 原来只按 `!res.ok` 报「重建失败 · HTTP xxx · code · message」，把 detail 整块 JSON 化混在末尾，看不出「是没确认还是服务挂了」。现在拆成四段：**status / code / 后端 message 原文 / detail 摊平（fmtDetail）**，再按 code 追一句 ERROR_HINTS 的性质判语；HTTP 200 但 ok=false 仍走 renderResult 不受影响。后端文案依旧逐字展示、不改写
  function renderError(refs, err, clientMs) {
    App.clearEl(refs.summary);
    App.clearEl(refs.issues);
    let text;
    if (err && err.timeout) {
      text = "客户端等待超过 " + Math.round(err.timeoutMs / 1000) + " s 后放弃（本页已等 " + fmtElapsed(clientMs) + "）。" +
        "这是同步接口，服务端很可能仍在重建——不要连续重试，先点顶部「重新检测」看 index.built。";
    } else {
      const payload = (err && err.payload) || null;
      const code = (payload && payload.code) || (err && err.code) || "unknown";
      const message = (payload && payload.message) || (err && err.message) || "未知错误";
      const detail = payload && payload.detail ? fmtDetail(payload.detail) : "无";
      text = "重建失败 · HTTP " + App.fmtVal(err && err.status) + " · code=" + code + " · " + message +
        " · detail: " + detail + (ERROR_HINTS[code] ? " —— " + ERROR_HINTS[code] : "");
    }
    refs.summary.appendChild(App.mk("div", "notice err", text));
  }

  // run | A: Web/js/rebuild.js:run() | 2026-12-01 | 新增 | 一次重建的完整生命周期：置运行态 → postJson("rebuild", {})（空体＝全用服务端默认 collection/batch_size/limit，多传字段反而 400）→ 每秒刷新已耗时 → 成功走 renderResult、失败走 renderError → 无论成败都 App.probe() 刷新顶部状态灯（重建会把 built 翻 False 再翻回 True）
  // run | A: Web/js/rebuild.js:run() | 2026-12-02 | 修改 | 请求体由 `{}` 改成 `{ confirm: API.REBUILD_CONFIRM }`——契约 0.5.0 起 `confirm` 必填，空体现在只会 400。其余三字段（limit/collection/batch_size）**继续不传**＝用服务端默认（medical_full／batch 64／全量），多传契约外字段仍是 400 `unknown_field`。口令取自 api.js 的常量、本文件不写字面量；生命周期与 App.probe() 收尾未动
  function run(refs) {
    const startedAt = Date.now();
    setRunning(refs, true, 0);
    const ticker = setInterval(function () { setRunning(refs, true, Date.now() - startedAt); }, 1000);
    API.postJson("rebuild", { confirm: API.REBUILD_CONFIRM })
      .then(function (data) { renderResult(refs, data, Date.now() - startedAt); })
      .catch(function (err) { renderError(refs, err, Date.now() - startedAt); })
      .then(function () {
        clearInterval(ticker);
        setRunning(refs, false);
        App.probe();
      });
  }

  // onClick | A: Web/js/rebuild.js:onClick() | 2026-12-01 | 新增 | 点击入口：先 window.confirm(CONFIRM_TEXT) 二次确认，取消就什么都不做（不发请求、不改状态），确认才 run()；运行中按钮已禁用，天然防连点
  // onClick | A: Web/js/rebuild.js:onClick() | 2026-12-02 | 修改 | 二次确认升级为**逐字输入口令**：`window.prompt(PROMPT_TEXT, "")` 的返回值与 `API.REBUILD_CONFIRM` 用严格相等比对，**不 trim、不小写化、不忽略 null**（服务端也不做任何归一化，前端替用户"修一下"就等于把闸门改成近似确认）。取消（null）、空串、大小写不符、前后带空格、多打一个字一律直接 return——**不发请求、不写页面、不改任何状态**（连"口令不符"的提示都不写，避免把用户输入回显到页面上；这条语义沿用旧 confirm 取消分支）。默认值传空串而不是口令，否则回车即通过。刻意不加倒计时/下拉/记住上次输入：本区有过交互连做三轮被整批回退的教训
  function onClick(refs) {
    if (refs.btn.disabled) { return; }
    const answer = window.prompt(PROMPT_TEXT, "");
    if (answer !== API.REBUILD_CONFIRM) { return; }
    run(refs);
  }

  // onReady | A: Web/js/rebuild.js:DOMContentLoaded 回调 | 2026-12-01 | 新增 | 面板唯一初始化入口：控件齐了就绑 click；不自动触发（这是破坏性操作，绝不做成页面加载即重建）
  document.addEventListener("DOMContentLoaded", function () {
    const refs = panel();
    if (!refs) { return; }
    refs.btn.addEventListener("click", function () { onClick(refs); });
  });
})();
