// 区域 A · 检索面板：POST 契约 operationId searchCorpus，渲染命中列表。
// 边界：只写 Web/**；请求一律走 window.API.postJson("search", …)（路径与超时在 js/api.js 注册）；
// 本文件不出现接口路径字面量、不 fetch、不写 host/port。整体包在 IIFE 里，避免与 js/app.js 的全局 const 重名。
// 留痕格式：标识名 | A: Web/js/search.js:函数 | 日期 | 类型 | 改动点（追加不删旧行，见 Web/TRACE.md）
"use strict";

(function () {
  const App = window.App;
  const API = window.API;

  // panel | A: Web/js/search.js:panel() | 2026-12-01 | 新增 | 取本面板的 7 个 DOM 引用（form/query/k/dedup/go/summary/notice/results/issues），缺任一即返回 null 并由 onReady 放弃绑定，不抛全局错误
  function panel() {
    const refs = {
      form: App.$("#search-form"),
      query: App.$("#search-query"),
      k: App.$("#search-k"),
      dedup: App.$("#search-dedup"),
      go: App.$("#search-go"),
      summary: App.$("#search-summary"),
      notice: App.$("#search-notice"),
      issues: App.$("#search-issues"),
      results: App.$("#search-results"),
    };
    for (const key in refs) {
      if (!refs[key]) { return null; }
    }
    return refs;
  }

  // setPending | A: Web/js/search.js:setPending() | 2026-12-01 | 新增 | pending 态：检索中禁用按钮与输入、摘要写"检索中…"；进程首调要付 2.2 s 冷启动，没有这层用户会以为按钮坏了
  // setPending | A: Web/js/search.js:setPending() | 2026-12-01 | 修改 | 清摘要的动作收进 on=true 分支——原先收尾时也会清空，会把刚渲染好的 counts/timings 汇总一起擦掉；关闭时只恢复控件可用态
  // setPending | A: Web/js/search.js:setPending() | 2026-12-01 | 修改 | 切库后首调冷启动由 2.2 s 变 **25.7 s**（chroma 懒加载 + 96 万条 HNSW 图载入），代码未动，但已耗时计时器从"几乎看不见"变成真会跑二十多秒的那一层反馈——工作台的每秒计时按任务书保留，用户页仍不放计时器
  function setPending(refs, on, waitedMs) {
    refs.go.disabled = on;
    refs.query.disabled = on;
    refs.k.disabled = on;
    refs.dedup.disabled = on;
    if (!on) { return; }
    App.clearEl(refs.summary);
    const spin = App.mk("span", "spinner");
    refs.summary.appendChild(spin);
    refs.summary.appendChild(App.mk("span", "pending-text", "检索中… " + Math.round((waitedMs || 0) / 1000) + " s"));
  }

  // fmtScore | A: Web/js/search.js:fmtScore() | 2026-12-01 | 新增 | 相关度显示：score.toFixed(4) 原样小数，**不乘 100、不写百分比**（score=1.0-distance 且刻意不做裁剪，自匹配可略超 1）；null 走 "—"
  function fmtScore(v) {
    if (v === null || v === undefined) { return "—"; }
    return Number(v).toFixed(4);
  }

  // fmtMs | A: Web/js/search.js:fmtMs() | 2026-12-01 | 新增 | 毫秒显示，保留后端原值的两位小数口径，null 走 "—"
  function fmtMs(v) {
    if (v === null || v === undefined) { return "—"; }
    return Number(v).toFixed(2) + " ms";
  }

  // renderSummary | A: Web/js/search.js:renderSummary() | 2026-12-01 | 新增 | 顶部汇总：counts.n_results/deduped/collection_count + timings.total_ms/embed_ms + 生效 k 与 requested_k + collection/dedup/embedding_model/dim；全部 textContent，字段缺失显示 "—"
  function renderSummary(refs, data) {
    App.clearEl(refs.summary);
    const counts = data.counts || {};
    const timings = data.timings || {};
    const cells = [
      App.mk("span", "stat", "命中 " + App.fmtVal(counts.n_results) + " 条"),
      App.mk("span", "stat", "去重去掉 " + App.fmtVal(counts.deduped) + " 条"),
      App.mk("span", "stat", "集合内 " + App.fmtVal(counts.collection_count) + " 条"),
      App.mk("span", "stat", "端到端 " + fmtMs(timings.total_ms)),
      App.mk("span", "stat", "向量化 " + fmtMs(timings.embed_ms)),
      App.mk("span", "stat", "k=" + App.fmtVal(data.k) + "（请求 " + App.fmtVal(data.requested_k) + "）"),
      App.mk("span", "stat", data.collection + " · " + data.embedding_model + " · dim " + App.fmtVal(data.dim)),
    ];
    cells.forEach(function (c) { refs.summary.appendChild(c); });
  }

  // renderNotice | A: Web/js/search.js:renderNotice() | 2026-12-01 | 新增 | 结果区提示条：中性（灰）/成功（绿）/错误（橙）三态文案容器，容器本身由调用方填 textContent；ok=false 走中性，绝不标红
  function renderNotice(refs, kind, text) {
    App.clearEl(refs.notice);
    if (!text) {
      refs.notice.className = "notice";
      return;
    }
    refs.notice.className = "notice " + kind;
    refs.notice.appendChild(App.mk("span", null, text));
  }

  // renderIssues | A: Web/js/search.js:renderIssues() | 2026-12-01 | 新增 | 把 data.issues 逐条列出来（后端原文，不改写不合并）；空数组就清空容器不占位
  function renderIssues(refs, issues) {
    App.clearEl(refs.issues);
    (issues || []).forEach(function (i) {
      refs.issues.appendChild(App.mk("div", "issue", App.fmtVal(i)));
    });
  }

  // renderHits | A: Web/js/search.js:renderHits() | 2026-12-01 | 新增 | 命中列表：每行 排名/pid/相关度/text_len/来源文件名 + 正文。**正文与所有元数据只经 createElement+textContent 落页面，本函数内没有任何 innerHTML**（语料实测 5.52% 行含 HTML 标签/实体，走 innerHTML 等于把 UGC 当标记解析）；正文原样输出，不截断、不清洗、不加省略号
  function renderHits(refs, results) {
    App.clearEl(refs.results);
    (results || []).forEach(function (r) {
      const li = App.mk("li", "hit");
      const meta = App.mk("div", "hit-meta");
      meta.appendChild(App.mk("span", "rank", "#" + App.fmtVal(r.rank)));
      meta.appendChild(App.mk("span", "field", "pid " + App.fmtVal(r.pid)));
      meta.appendChild(App.mk("span", "field", "相关度 " + fmtScore(r.score) + "（非百分比）"));
      meta.appendChild(App.mk("span", "field", App.fmtVal(r.text_len, " 字")));
      meta.appendChild(App.mk("span", "field src", App.fmtVal(r.source)));
      // 溯源元数据只进 title 悬浮层：distance 可为负（实测 -9.5e-07），char_start/char_end 是 passage 在**源文件整串**里的偏移、
      // 不是本次返回 text 里的偏移，所以拿它做片段高亮是错的，这里仅作元数据展示。
      li.title = "chunk_id " + App.fmtVal(r.chunk_id) + " · doc_id " + App.fmtVal(r.doc_id) +
        " · distance " + App.fmtVal(r.distance) +
        " · char_start/end " + App.fmtVal(r.char_start) + "/" + App.fmtVal(r.char_end);
      li.appendChild(meta);
      li.appendChild(App.mk("div", "hit-text", App.fmtVal(r.text)));
      refs.results.appendChild(li);
    });
  }

  // renderResult | A: Web/js/search.js:renderResult() | 2026-12-01 | 新增 | 200 响应的分流：ok=true 且有命中→绿色汇总+列表；ok=false→中性提示（"检索通路没跑通"而不是"没找到"）+列表照渲染（通常为空）；两种都列出 issues。**判据只用 data.ok，不看 distance 正负、不做阈值过滤**
  function renderResult(refs, data) {
    renderSummary(refs, data);
    renderIssues(refs, data.issues);
    const results = data.results || [];
    renderHits(refs, results);
    if (data.ok) {
      renderNotice(refs, "ok", "检索完成：命中 " + results.length + " 条（集合 " + App.fmtVal((data.counts || {}).collection_count) + " 条）");
    } else {
      const idx = data.index || {};
      const why = idx.collection_found === false ? "目标集合不存在" : (idx.built === false ? "索引未构建" : "集合为空或不可用");
      renderNotice(refs, "warn", "检索通路未跑通（" + why + "），这不是「没有查到」——具体原因见下方 issues");
    }
  }

  // renderError | A: Web/js/search.js:renderError() | 2026-12-01 | 新增 | 非 2xx / 网络异常 / 客户端超时三条失败路径：直接展示后端 {code, message} 原文（400 七种 code、503 embedding_unavailable、501、500），前端一个字都不重写；detail 只给 exc_type/exc_message，原样附在 message 后
  function renderError(refs, err) {
    App.clearEl(refs.summary);
    App.clearEl(refs.results);
    App.clearEl(refs.issues);
    if (err && err.timeout) {
      renderNotice(refs, "err", "客户端等待超过 " + Math.round(err.timeoutMs / 1000) + " s 后放弃。服务端可能仍在处理，可稍后重新检测状态。");
      return;
    }
    const payload = (err && err.payload) || null;
    const code = payload && payload.code ? payload.code : (err && err.code) || "unknown";
    const message = payload && payload.message ? payload.message : ((err && err.message) || "未知错误");
    const detail = payload && payload.detail ? JSON.stringify(payload.detail) : "";
    renderNotice(refs, "err", "HTTP " + App.fmtVal(err && err.status) + " · " + code + " · " + message + (detail ? " · detail " + detail : ""));
  }

  // runSearch | A: Web/js/search.js:runSearch() | 2026-12-01 | 新增 | 发一次检索：请求体只带契约声明的 query/k/dedup（多带字段服务端返 400 unknown_field），collection 不传＝用服务端默认集合；超时交给 api.js 的 TIMEOUTS.search（20 s，warm 实测 114～125 ms、进程首调 2.2 s）；等待期间每秒刷新已耗时
  // runSearch | A: Web/js/search.js:runSearch() | 2026-12-01 | 修改 | 代码未动，超时口径更新：TIMEOUTS.search 已改 **120 s**（旧 20 s 在切库后会让首查 25.7 s 必然超时），warm 实测 261～284 ms。另外服务端默认 collection 已是 medical_full、默认 k 已是 20，但本面板**始终显式提交下拉里的 k**，所以工作台看到的条数仍由下拉决定、不受默认值变更影响；下拉未加 50/100 档（属功能增项，等拍板）
  function runSearch(refs, query, k, dedup) {
    setPending(refs, true, 0);
    const startedAt = Date.now();
    const ticker = setInterval(function () { setPending(refs, true, Date.now() - startedAt); }, 500);
    API.postJson("search", { query: query, k: k, dedup: dedup })
      .then(function (data) { renderResult(refs, data); })
      .catch(function (err) { renderError(refs, err); })
      .then(function () {
        clearInterval(ticker);
        setPending(refs, false);
      });
  }

  // onSubmit | A: Web/js/search.js:onSubmit() | 2026-12-01 | 新增 | 表单提交（按钮点击与回车同走 submit 事件）：preventDefault 后取三个控件值发请求。空串由 input[required] 的浏览器原生校验挡下，纯空白串照发——让服务端的 invalid_query 文案成为唯一口径，前端不重复实现校验也不自造提示
  // onSubmit | A: Web/js/search.js:onSubmit() | 2026-12-01 | 修改 | 逻辑未变，但依赖的 `required` 已从 index.html 摘掉（浏览器把纯空白也算「值缺失」，会拦 submit 并弹 locale 原生气泡）；现在空串与纯空白都发出去，统一由后端 400 invalid_query 给文案，前端依旧不做任何本地校验与改写
  function onSubmit(refs, event) {
    event.preventDefault();
    if (refs.go.disabled) { return; }
    const k = refs.k && refs.k.value ? Number(refs.k.value) : undefined;
    runSearch(refs, refs.query.value, k, !!refs.dedup.checked);
  }

  // onReady | A: Web/js/search.js:DOMContentLoaded 回调 | 2026-12-01 | 新增 | 面板唯一的初始化入口：DOM 齐了就绑定 submit，缺控件就整块跳过（页面其余部分不受影响）；不自动发请求，避免每次开页面都吃一次向量化
  document.addEventListener("DOMContentLoaded", function () {
    const refs = panel();
    if (!refs) { return; }
    refs.form.addEventListener("submit", function (e) { onSubmit(refs, e); });
  });
})();
