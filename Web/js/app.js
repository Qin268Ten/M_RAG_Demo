// 区域 A：只渲染已登记接口的返回结果，不做业务判断。留痕规则见 Web/TRACE.md（只追加不删旧行）。
"use strict";

// $ | A: Web/js/app.js:$() | 2026-11-30 | 新增 | querySelector 简写，全站唯一 DOM 取元素入口
const $ = function (sel) { return document.querySelector(sel); };

// badge | A: Web/js/app.js:badge() | 2026-11-30 | 新增 | 生成 OK/PENDING 徽标 HTML，纯样式映射不含判断
function badge(ok, text) {
  return '<span class="badge ' + (ok ? "ok" : "bad") + '">' + text + "</span>";
}

// badgeEl | A: Web/js/app.js:badgeEl() | 2026-12-01 | 新增 | badge() 的元素版（mk("span") 而非字符串拼接），给不走 innerHTML 的面板用，样式类名与 badge() 保持一致
function badgeEl(ok, text) {
  return mk("span", "badge " + (ok ? "ok" : "bad"), text);
}

// mk | A: Web/js/app.js:mk() | 2026-12-01 | 新增 | 区域 A 展示「不可控文本」的唯一 DOM 工厂：createElement + textContent，绝不走 innerHTML；语料正文、后端 message/detail、issues 一律经它落页面（见 TRACE.md 硬要求第 1 条）
function mk(tag, className, text) {
  const node = document.createElement(tag);
  if (className) { node.className = className; }
  if (text !== undefined && text !== null) { node.textContent = String(text); }
  return node;
}

// clearEl | A: Web/js/app.js:clearEl() | 2026-12-01 | 新增 | 用 textContent="" 清空容器（等价于 innerHTML="" 但不引入 HTML 解析路径），面板重渲染前调用
function clearEl(node) {
  if (node) { node.textContent = ""; }
  return node;
}

// fmtVal | A: Web/js/app.js:fmtVal() | 2026-12-01 | 新增 | 可空字段统一格式化：null/undefined/空串一律显示 "—"，其余原样 String()；契约里 pid/doc_id/text/text_len/char_start 都可能为 null，页面不得出现 "null" 字样，也不得把 null 当 0 算
function fmtVal(v, suffix) {
  if (v === null || v === undefined || v === "") { return "—"; }
  return String(v) + (suffix || "");
}

// renderHealth | A: Web/js/app.js:renderHealth() | 2026-11-30 | 新增 | 渲染四层状态行（Web→Flask / Flask→RAG.api / RAG→Ollama / data）+ 模型与语料四格 + issues 列表，字段缺失一律回退 "—" 或 PENDING，不自行推断健康度
// renderHealth | A: Web/js/app.js:renderHealth() | 2026-12-01 | 修改 | 第二行文案由「检索算法未实现」改为「检索已上线 · 问答未实现」——search/ingest 已随契约 v0.3.0 落地，只有 answer 仍是桩；本函数仍只用 innerHTML 拼自家可控字段（无用户输入、无语料正文），语料侧渲染在 js/search.js 走 mk()/textContent
function renderHealth(data) {
  const c = data.components || {};
  const flask = c.flask || {};
  const rag = c.rag || {};
  const ollama = c.ollama || {};
  const index = c.index || {};

  $("#contract-version").textContent = data.version || "?";
  $("#status-dot").className = "dot " + (data.status === "ok" ? "ok" : "bad");

  const rows = [
    { name: "Web → Flask", ok: !!flask.ok, info: "flask " + (flask.version || "?") + " · 同源托管，无 CORS" },
    { name: "Flask → RAG.api", ok: !!rag.ok, info: (rag.module || "RAG.api") + " · 检索已上线 · 问答未实现" },
    {
      name: "RAG → Ollama",
      ok: !!ollama.ok,
      info: ollama.ok
        ? (ollama.endpoint || "") + " · " + (ollama.latency_ms >= 0 ? ollama.latency_ms + " ms" : "") + " · " + ((ollama.models || []).length) + " 个模型"
        : "不可达：" + (ollama.error || "未知原因"),
    },
    {
      name: "data/ 语料与索引",
      ok: !!index.built,
      info: "raw " + (index.raw_documents !== undefined ? index.raw_documents : "?") + " 篇 · 索引 " + (index.built ? "已构建" : "未构建"),
    },
  ];

  $("#layer-rows").innerHTML = rows
    .map(function (r) {
      return "<tr><td>" + r.name + "</td><td>" + badge(r.ok, r.ok ? "OK" : "PENDING") + '</td><td class="mono">' + r.info + "</td></tr>";
    })
    .join("");

  $("#embed-model").textContent = rag.embedding_model || "—";
  $("#llm-model").textContent = rag.llm_model || "—";
  $("#model-count").textContent = (ollama.models || []).length || "—";
  $("#corpus").textContent = (index.raw_documents !== undefined ? index.raw_documents : "—") + " / " + (index.built ? "built" : "empty");

  const models = ollama.models || [];
  $("#model-list").innerHTML = models
    .map(function (m) {
      const wanted = m === rag.embedding_model ? "embed" : m === rag.llm_model ? "llm" : "";
      return "<li class='" + (wanted ? "on" : "") + "'>" + m + (wanted ? " <span class='tag'>" + wanted + "</span>" : "") + "</li>";
    })
    .join("");

  const issues = rag.issues || [];
  $("#issues").innerHTML = issues.length
    ? issues.map(function (i) { return "<div class='issue'>" + i + "</div>"; }).join("")
    : "<div class='issue ok'>无</div>";

  $("#probe-time").textContent = "检测时间 " + new Date().toLocaleTimeString();
}

// renderError | A: Web/js/app.js:renderError() | 2026-11-30 | 新增 | 请求失败时把状态灯置灰红、状态表替换成单行 ERROR 并显示 err.message，不重试不弹框
// renderError | A: Web/js/app.js:renderError() | 2026-12-01 | 修改 | 状态表改由 mk()/badgeEl()/clearEl() 组装，不再把 err.message 拼进 innerHTML——失败分支的 message 可能是后端原文（含异常字符串），拼 HTML 属可绕过面；展示文案依旧原样透传、前端不重写
function renderError(err) {
  $("#status-dot").className = "dot bad";
  const row = document.createElement("tr");
  row.appendChild(mk("td", "empty", "请求失败"));
  const badgeCell = mk("td");
  badgeCell.appendChild(badgeEl(false, "ERROR"));
  row.appendChild(badgeCell);
  row.appendChild(mk("td", "mono", (err && (err.message || err)) || "未知错误"));
  clearEl($("#layer-rows")).appendChild(row);
  $("#probe-time").textContent = "检测时间 " + new Date().toLocaleTimeString();
}

// probe | A: Web/js/app.js:probe() | 2026-11-30 | 新增 | 走 window.API.call("health")（契约 operationId getHealth）拉一次状态；期间禁用「重新检测」按钮防重复点击，成功/失败分别交 renderHealth / renderError
function probe() {
  $("#refresh").disabled = true;
  window.API.call("health")
    .then(renderHealth)
    .catch(renderError)
    .then(function () { $("#refresh").disabled = false; });
}

// onReady | A: Web/js/app.js:DOMContentLoaded 回调 | 2026-11-30 | 新增 | 页面就绪后绑定「重新检测」点击并自动跑一次 probe()，是全脚本唯一的副作用入口
document.addEventListener("DOMContentLoaded", function () {
  $("#refresh").addEventListener("click", probe);
  probe();
});

// window.App | A: Web/js/app.js:window.App | 2026-12-01 | 新增 | 区域 A 内部共享出口：$ / mk / clearEl / badgeEl / fmtVal / probe 五个给 js/search.js 与 js/rebuild.js 用；面板脚本不得再各自声明同名 const（同 global 词法作用域，重复声明会整份脚本 SyntaxError），也不得自行 fetch
window.App = Object.freeze({ $: $, mk: mk, clearEl: clearEl, badgeEl: badgeEl, fmtVal: fmtVal, probe: probe });
