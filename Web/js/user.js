// 区域 A · 普通用户页脚本：问一个问题 → 显示 LLM 的回答（答案为主）+ 可点开折叠的来源资料块（来源只引到 pid + 原文 + 文件名）。
// 边界：只写 Web/**；请求走 window.API.postJson 的两个注册名——`ask`（契约 operationId postAsk，字段名 **question**）与 `search`（operationId searchCorpus，字段名 **query**，只用来取来源正文的 pid→原文 映射）；
// 超时一律取 js/api.js 的 TIMEOUTS（ask/search 均 240 s，实测 warm 整链 9.0 s、冷启动首调 48.6 s、低内存下 >120 s）；
// 本文件不出现接口路径字面量、不 fetch、不写 host/port。**刻意不加载 js/app.js**：那会连带它的 health 自动探测（TRACE 第 5 节决策一）。
// 留痕格式：标识名 | A: Web/js/user.js:函数 | 日期 | 类型 | 改动点（追加不删旧行，见 Web/TRACE.md 第 5 节）
"use strict";

(function () {
  const API = window.API;

  // SOURCE_POOL_K | A: Web/js/user.js:SOURCE_POOL_K | 2026-12-03 | 新增 | 并发那发 search 的条数＝**100**，理由不是"多取点保险"：后端的证据池是 RERANK_POOL=100，RRF 从 100 段里选出注入的 15 段，**这 15 段可能不在余弦前 15 里**——取 cos 前 15 会出现"标签点开没有正文"。100 同时是服务端 SEARCH_MAX_K 的上限（实测 search(k=100) warm 153 ms、payload 71～112 KB）。它是请求参数、不是展示值，页面任何地方都不出现"100"
  const SOURCE_POOL_K = 100;

  // SNIPPET_CHARS | A: Web/js/user.js:SNIPPET_CHARS | 2026-12-03 | 新增 | 来源列表折叠成一行时每行摘取的正文字数（任务 A-8「每条只占一行」）。**这是纯显示量，不是判据**：与 `RAG/config.py` 的 `ANSWER_PASSAGE_MAX_CHARS`（引擎把段落塞给模型**之前**的裁断）没有任何关系，两者数值相同也是巧合——**不得当判据引用、不得写进参数台账**。点开显示的仍是**完整原文**（用户点开的目的就是看原文），不做两套正文，只用一行小字说明模型那份可能更短
  const SNIPPET_CHARS = 48;

  // REFUSAL_TEXT | A: Web/js/user.js:REFUSAL_TEXT | 2026-12-03 | 新增 | 引擎侧的拒答固定话术。引用标记解析器对它**整体跳过**（任务书点名：拒答话术不得被解析器碰）——其实它不含「依据段落」，不跳也不会被切，这里是把"不许动它"写成代码里的显式守卫，防止以后话术改版时解析器顺手吃掉
  const REFUSAL_TEXT = "语料中未找到相关内容";

  // CITE_RE | A: Web/js/user.js:CITE_RE | 2026-12-03 | 新增 | 引用标记识别式，刻意**窄**：必须是「依据段落」（可带"编号"二字与冒号）之后紧跟数字序列，分隔符只认顿号/半角逗号/全角逗号/与/和/及/空格，整串可被中英文括号包住。**匹配不上就原样输出**——已知的脏输出（如「依据段落编号：NO_EVIDENCE」）里没有数字，因此不会被切成角标，会照原文显示

  const CITE_RE = /[（(]?\s*依据段落(?:编号)?[：:]?\s*(\d+(?:\s*[、,，与和及]\s*\d+)*)\s*[）)]?/g;

  // STAGES | A: Web/js/user.js:STAGES | 2026-12-03 | 新增 | 等待期的分阶段中性文案：后端本轮**没有流式**（RAG/generation.py:52 写死 stream:false、answer() 无 stream 形参），所以不能做假打字机（那会把 9 秒等待变成"字在动但答案还没定"的错觉）。
  // 时间点按实测时间轴推：search 29.5 ms～1 s ⇒ 前 0.9 s 停在「正在检索相关段落…」；重排 7.3 s＝整链的 81%，所以 0.9 s～8 s 停在「正在比对证据…」；之后才是「正在生成回答…」（生成实测 1.5～1.8 s）。
  // 三条纪律：**只描述在做什么、不承诺百分比或剩余秒数**；整段等待只写 **3 次** DOM（不是每秒刷一次的计时器，见 TRACE 第 5.3 节决策三的修订）；响应一回来就把未触发的计时全清掉，绝不让旧阶段文案盖住新状态
  const STAGES = [
    { at: 0, text: "正在检索相关段落…" },
    { at: 900, text: "正在比对证据…" },
    { at: 8000, text: "正在生成回答…" },
  ];

  // mk | A: Web/js/user.js:mk() | 2026-12-01 | 新增 | 本页唯一的元素工厂：createElement + textContent，**全程没有 innerHTML**；与 js/app.js 的同名函数各写一份而不共享，是为了让两个受众的页面互不牵连（TRACE 第 5 节决策一），代价是这 6 行重复
  function mk(tag, className, text) {
    const node = document.createElement(tag);
    if (className) { node.className = className; }
    if (text !== undefined && text !== null) { node.textContent = String(text); }
    return node;
  }

  // clearEl | A: Web/js/user.js:clearEl() | 2026-12-01 | 新增 | 用 textContent="" 清空容器（不走 innerHTML="" 的 HTML 解析路径）
  function clearEl(node) {
    if (node) { node.textContent = ""; }
    return node;
  }

  // fmtVal | A: Web/js/user.js:fmtVal() | 2026-12-01 | 新增 | 可空字段兜底：null/undefined/空串 → "—"；契约里 pid/source 都可能为 null，页面不得出现 "null"
  function fmtVal(v) {
    if (v === null || v === undefined || v === "") { return "—"; }
    return String(v);
  }

  // fmtCount | A: Web/js/user.js:fmtCount() | 2026-12-01 | 新增 | 给 collection_count 加千分位（10000 → 10,000），只做分组、不改数值；数字必须来自接口响应，本文件没有任何索引条数常量
  function fmtCount(v) {
    const n = Number(v);
    if (!isFinite(n)) { return "—"; }
    return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  }

  // els | A: Web/js/user.js:els() | 2026-12-01 | 新增 | 取本页 6 个 DOM 引用（form/query/go/scope/notice/hits），缺任一返回 null 让 onReady 跳过绑定，不给用户留半个坏页面
  // els | A: Web/js/user.js:els() | 2026-12-03 | 修改 | 结构改为「答案为主 + 来源折叠」后需要的引用变成 10 个：form/query/go/scope/notice/emergency/answer/caveat/sources/tags/sourceDetail（旧的 u-hits 不再存在，来源改由 tags + sourceDetail 承载）。仍**缺任一返回 null**、整块不绑定，避免半个坏页面
  // els | A: Web/js/user.js:els() | 2026-12-03 | 修改 | 任务 A-8 两级折叠后的引用集合：`sourceDetail` 随 `#u-source-detail` 一起删掉（全文改到各条 `<li>` 内就地展开），新增 `srcToggle`（整块开关）与 `srcNote`（一行说明）。仍**缺任一返回 null**、整块不绑定

  function els() {
    const byId = function (id) { return document.getElementById(id); };
    const refs = {
      form: byId("u-form"),
      query: byId("u-query"),
      go: byId("u-go"),
      scope: byId("u-scope"),
      notice: byId("u-notice"),
      emergency: byId("u-emergency"),
      answer: byId("u-answer"),
      caveat: byId("u-caveat"),
      sources: byId("u-sources"),
      srcToggle: byId("u-src-toggle"),
      srcNote: byId("u-src-note"),
      tags: byId("u-tags"),
    };
    for (const key in refs) {
      if (!refs[key]) { return null; }
    }
    return refs;
  }

  // stageTimers | A: Web/js/user.js:stageTimers | 2026-12-03 | 新增 | 未触发的阶段计时句柄数组，setPending(false) 时全部 clearTimeout——留一条"响应先到、计时后到"的竞态口子就等于让旧文案盖住新答案
  let stageTimers = [];

  // setPending | A: Web/js/user.js:setPending() | 2026-12-01 | 新增 | pending 态：禁用输入与按钮 + 状态行写一次「正在查找…」。**刻意不挂 setInterval 每秒改 DOM**（工作台那种计时器会让浏览器自动化在请求期间一直等不到稳定 DOM，实测一次调用被拖到 20～130 s）；用户体感上 114 ms 与 2.2 s 都只看到一次文案变化
  // setPending | A: Web/js/user.js:setPending() | 2026-12-01 | 修改 | 行为未动，只记录新体感：切库后服务起来的第一发是 **25.7 s**（不是旧注释里的 2.2 s），也就是用户会盯着静态的「正在查找…」约半分钟。§4 仍要求用户页不放每秒刷 DOM 的计时器，所以**没有**加已耗时计数；要在文案里预先说明"首次检索可能需要十几秒"属交互增项，已上抛等拍板，本轮不自行加
  // setPending | A: Web/js/user.js:setPending() | 2026-12-03 | 修改 | 问答整链要 9～50 s，光一句静态文案会让人以为按钮坏了（任务 A-6 第 2 节点名要做**分阶段进度**）。现在 on=true 时按 STAGES 排 setTimeout（整段等待只写 3 次 DOM，仍不是每秒刷的计时器），off 时 clearTimeout 全部句柄并清空状态行；按钮文案由「查找」变「提问中…」。决策三那条"零计时器"因此收敛为"**零每秒刷新的计时器**"，理由与代价记在 TRACE 第 5.3 节
  // setPending | A: Web/js/user.js:setPending() | 2026-12-03 | 修改（第二处）| **修一个自己写出来、被内置浏览器实测抓到的静默 bug**：初版在 `on=false` 分支里 `say(refs,"","")` 清状态行，而调用顺序是 `renderResult` → `setPending(false)`——于是 ok=false 那句「知识库现在不可用」刚写上去就被擦掉，页面看起来什么都没发生（实测 notice 为空、`saysUnavailable=false`）。现在 off 只恢复控件可用态与清计时句柄，**状态行一律交给 renderResult/renderError 写**（成功路径自己也 `say(refs,"","")`，所以行为不变）。这是 12-01 任务 c 那条「收尾无条件 clearEl 把刚渲染好的汇总擦掉」的同一个坑换了个文件重犯，已在 TRACE 第 5.3 节记为反复出现的模式
  function setPending(refs, on) {
    refs.go.disabled = on;
    refs.query.disabled = on;
    refs.go.textContent = on ? "提问中…" : "查找";
    stageTimers.forEach(clearTimeout);
    stageTimers = [];
    if (on) {
      STAGES.forEach(function (s) {
        stageTimers.push(setTimeout(function () { say(refs, "pending", s.text); }, s.at));
      });
    }
  }

  // say | A: Web/js/user.js:say() | 2026-12-01 | 新增 | 状态行的唯一写入口：kind ∈ {"","ok","warn"}；warn 用中性灰而不是红色——普通用户页没有"错误"概念，只有"这次没结果"和"稍后再试"
  function say(refs, kind, text) {
    clearEl(refs.notice);
    refs.notice.className = "u-notice" + (kind ? " " + kind : "");
    if (text) { refs.notice.appendChild(mk("span", null, text)); }
  }

  // renderScope | A: Web/js/user.js:renderScope() | 2026-12-01 | 新增 | 首次检索后把轻提示补成带数字的一句：数字取自响应 counts.collection_count（实测当前 10000），**不是前端常量**；字段缺席就退回首屏那句不带数字的话，绝不猜一个数填进去
  // renderScope | A: Web/js/user.js:renderScope() | 2026-12-01 | 修改 | 切库后删掉括号里那句「（部分语料，不是完整医学资料库）」——默认 collection 已是 medical_full＝960,526 条全量，那句话现在是**假话**，比原来更糟（原来是保守、现在是否定事实）。改成中性陈述「本次检索范围：{n} 条中文医疗问答段落。」，既不说"部分"也不说"完整"：前端没有可靠字段判断全量与否（`counts` 只有 collection_count/deduped/n_results，`index` 只有 built/collection_found/distance），所以不再让 UI 替后端下这个结论。数字仍只来自 counts.collection_count，**不写死 960526**（本区规矩：前端零索引条数常量）；千分位靠 fmtCount()，长数字照样不撑破布局
  // renderScope | A: Web/js/user.js:renderScope() | 2026-12-03 | 修改 | 数据源换了一个接口：`/api/ask` 的响应**没有 counts 键**（18 个顶层键里只有 k/collection，没有条数），所以数字现在从并发那发 search 的 `counts.collection_count` 取——仍是"来自接口、不写死"，只是不再是 ask 那份。search 失败或字段缺席就保持首屏那句，不猜数
  function renderScope(refs, searchData) {
    const counts = (searchData && searchData.counts) || {};
    if (counts.collection_count === null || counts.collection_count === undefined) { return; }
    clearEl(refs.scope);
    refs.scope.appendChild(mk("span", null, "本次检索范围：" + fmtCount(counts.collection_count) + " 条中文医疗问答段落。"));
  }

  // resetBlocks | A: Web/js/user.js:resetBlocks() | 2026-12-03 | 新增 | 每次提交前把三个可复用区块（急症条／答案／来源区）清空并隐藏——**不留上一次的残留**：否则上一次问题的急症提示会挂在这次的答案上面，那是对外医疗承诺层面的错
  // resetBlocks | A: Web/js/user.js:resetBlocks() | 2026-12-03 | 修改 | **修一个自己写出来并被浏览器实测抓到的 bug**：初版把 `refs.sources` 也丢进 clearEl 循环，而 `#u-sources` 里装的是**静态子节点** `#u-tags` 与 `#u-source-detail`——清空它等于把这两个 div 从文档里删掉，`refs.tags` 从此指向游离节点，`appendChild` 全打在空气里：答案正常显示、来源标签整块消失，控制台却不报任何错（实测 `[id]` 列表里 u-tags/u-source-detail 都不见了、`#u-sources` 变空 section）。现在只清"内容容器"（emergency/answer/caveat/tags/sourceDetail），`#u-sources` 只切 `hidden`。教训：`clearEl` 只对纯动态容器用，静态骨架一律不碰
  // resetBlocks | A: Web/js/user.js:resetBlocks() | 2026-12-03 | 修改 | 任务 A-8 加了两级折叠后要多清两样：`#u-src-toggle` 与 `#u-src-note` 是内容容器（文字由 JS 写）所以照旧 clearEl，`#u-tags` 从"标签容器"变成"列表容器"、收起态要显式回 `hidden=true`＋开关 `aria-expanded=false`；**并把 `srcState` 置 null**——上一轮问题留下的名次索引如果不清，这一轮的角标就可能点到上一轮的行上去（与急症残留同一类错）。`#u-source-detail` 已随 HTML 一起删掉，这里不再引用

  function resetBlocks(refs) {
    [refs.emergency, refs.answer, refs.caveat].forEach(function (node) {
      clearEl(node);
      node.hidden = true;
    });
    clearEl(refs.tags);
    clearEl(refs.srcToggle);
    clearEl(refs.srcNote);
    refs.srcToggle.setAttribute("aria-expanded", "false");
    refs.tags.hidden = true;
    refs.srcNote.hidden = true;
    refs.sources.hidden = true;
    srcState = null;
  }

  // renderEmergency | A: Web/js/user.js:renderEmergency() | 2026-12-03 | 新增 | 急症置顶条：判据**只看响应的 data.emergency**（急症识别在区域 C，前端不做任何业务判断，AGENTS §2），文案用响应给的 `emergency_advice` 原文＋`emergency_terms`，不自编医学措辞。位置在答案之上、量级高于免责句（硬要求第 6 条）。**两条不能省的分支**：① 拒答时也要渲染——实测急症题 `emergency=true` 与 `refused=true` 同时成立；② 503/500 时也要渲染——B 把三键塞进了错误的 `detail`，Ollama 挂了急症问句仍要显示"请立即就医"
  function renderEmergency(refs, info) {
    clearEl(refs.emergency);
    const em = info || {};
    if (!em.emergency) { refs.emergency.hidden = true; return; }
    refs.emergency.hidden = false;
    refs.emergency.appendChild(mk("p", "u-em-title", "这可能是急症，先看这句"));
    refs.emergency.appendChild(mk("p", "u-em-body", em.emergency_advice || "若症状是突发的或正在发生，请立即拨打 120 或前往急诊。"));
    const terms = em.emergency_terms || [];
    if (terms.length) {
      refs.emergency.appendChild(mk("p", "u-em-terms", "你描述里命中的说法：" + terms.map(function (t) { return String(t); }).join("、")));
    }
  }

  // splitAnswer | A: Web/js/user.js:splitAnswer() | 2026-12-03 | 新增 | 把答案字符串切成**节点数组**（txt / cite），**不改写一个字**：txt 片段是原文的连续子串、cite 片段带原始匹配串 `raw`。三条纪律：① 末尾做一次「拼回去必须逐字等于原文」的自检（`joined !== text` 就整体退回原样输出）——宁可不切角标也不吞字；② 拒答固定话术整体跳过；③ 只认 CITE_RE 那一种形态，脏输出（无数字）不切。返回的 cite 片段里 `nums` 是**答案原文里的编号**，与 citations 的对应关系交给 renderAnswer 去查，本函数不做任何"智能对齐"
  function splitAnswer(text) {
    if (!text || text === REFUSAL_TEXT) { return [{ t: "txt", v: text || "" }]; }
    const parts = [];
    let last = 0;
    CITE_RE.lastIndex = 0;
    let m;
    while ((m = CITE_RE.exec(text)) !== null) {
      if (m.index > last) { parts.push({ t: "txt", v: text.slice(last, m.index) }); }
      const nums = String(m[1]).split(/[、,，与和及\s]+/).filter(Boolean).map(Number).filter(function (n) { return isFinite(n) && n > 0; });
      parts.push({ t: "cite", raw: m[0], nums: nums });
      last = m.index + m[0].length;
    }
    if (last < text.length) { parts.push({ t: "txt", v: text.slice(last) }); }
    const joined = parts.map(function (p) { return p.t === "txt" ? p.v : p.raw; }).join("");
    if (!parts.length || joined !== text) { return [{ t: "txt", v: text }]; }
    return parts;
  }

  // renderAnswer | A: Web/js/user.js:renderAnswer() | 2026-12-03 | 修改 | 任务 A-8 第①件：答案正文里的「（依据段落 1）」这类标记**渲染成上标小角标**。正文仍是原样一个字符不改（切自 splitAnswer，txt 片段直接 createTextNode），角标是**新增的 `<button class="u-cite">`**，写在 `title`/`aria-label` 里的是**该标记在原文里的那一段**（如「依据段落 1、3」），不是新造的话。三条硬规矩：① **越界编号不做智能映射**——答案写了「段落 9」而只注了 8 段时，角标照原样显示但降级成 `<span class="u-cite dead">`，**不给 `tabindex`、不给点击、不留假链接**；② 拒答话术走同一函数但不含标记，等于原样输出；③ `refused` 修饰类与 caveat 分支的行为未动
  function renderAnswer(refs, data) {
    clearEl(refs.answer);
    const body = data.answer === null || data.answer === undefined ? "" : String(data.answer);
    refs.answer.hidden = false;
    const p = mk("p", "u-answer-text" + (data.refused ? " refused" : ""));
    if (!body) {
      p.appendChild(document.createTextNode("（本次响应没有给出回答正文）"));
    } else {
      splitAnswer(body).forEach(function (part) {
        if (part.t === "txt") { p.appendChild(document.createTextNode(part.v)); return; }
        part.nums.forEach(function (n) { p.appendChild(citeNode(n, part.raw)); });
      });
    }
    refs.answer.appendChild(p);
    if (data.caveat === "low_confidence") {
      clearEl(refs.caveat);
      refs.caveat.hidden = false;
      refs.caveat.appendChild(mk("span", null, "参考段落与这个问题的相关度较低，这段回答请谨慎看待，别当成结论。"));
    }
  }

  // citeNode | A: Web/js/user.js:citeNode() | 2026-12-03 | 新增 | 单个上标角标。**能对上 citations 的注入名次**才做成 `<button class="u-cite">`（有 `title`/`aria-label`，内容是答案原文里的那个编号，不加任何新字）；**对不上就是 `<span class="u-cite dead">`**——照原样显示数字，但没有 `tabindex`、没有点击、没有 href，**不留假链接、也不"智能"映射到最近一条**。判据只用 `srcState.rows` 里真实存在的名次，与 citations 顺序（＝注入序，从 1 起）天然一致
  function citeNode(n, raw) {
    const label = raw + "（第 " + n + " 条）";
    const row = srcState && srcState.rows[n];
    if (!row) {
      const dead = mk("span", "u-cite dead", String(n));
      dead.title = label + "（本次没有这一段）";
      return dead;
    }
    const btn = mk("button", "u-cite", String(n));
    btn.type = "button";
    btn.title = label;
    btn.setAttribute("aria-label", label);
    btn.addEventListener("click", function () { openSource(n); });
    return btn;
  }

  // srcState | A: Web/js/user.js:srcState | 2026-12-03 | 新增 | 本次渲染的来源索引（refs / 名次→行 / 列表是否展开）。**刻意做成模块级单值而不是闭包参数**：角标在答案区、来源行在来源区，两个 DOM 区要互相寻址；resetBlocks 每次提交都置 null，所以上一个问题的角标不可能点到这一轮的行上（急症条那种"残留"教训）
  let srcState = null;

  // setListOpen | A: Web/js/user.js:setListOpen() | 2026-12-03 | 新增 | 整块折叠的唯一写入口：同时改 `#u-tags` 与 `#u-src-note` 的 `hidden`、开关按钮的 `aria-expanded` 与那两个字（展开／收起）。**状态只从这里切**，别处只调函数，免得出现"列表展开了但按钮还写着展开"
  function setListOpen(on) {
    if (!srcState) { return; }
    const refs = srcState.refs;
    srcState.open = on;
    refs.tags.hidden = !on;
    refs.srcNote.hidden = !on;
    refs.srcToggle.setAttribute("aria-expanded", on ? "true" : "false");
    clearEl(srcState.caret);
    srcState.caret.appendChild(document.createTextNode(on ? "收起" : "展开"));
  }

  // toggleRow | A: Web/js/user.js:toggleRow() | 2026-12-03 | 新增 | 单条展开/收起：**全文节点在渲染时就建好、只切 `hidden`**，收起再打开文本不会丢（任务书那条可访问性要求）。同时维护该行的 `aria-expanded` 与选中态类名
  function toggleRow(row) {
    const open = row.full.hidden;
    row.full.hidden = !open;
    row.btn.setAttribute("aria-expanded", open ? "true" : "false");
    row.btn.className = "u-src-row" + (open ? " on" : "");
  }

  // openSource | A: Web/js/user.js:openSource() | 2026-12-03 | 新增 | 点角标后的行为：先把整块展开（折叠状态下点角标不能没反应），再展开目标那条、把它滚进视野，并给一次 1.2 s 的高亮让视线找得到它。全程不改任何文本
  function openSource(n) {
    if (!srcState) { return; }
    const row = srcState.rows[n];
    if (!row) { return; }
    if (!srcState.open) { setListOpen(true); }
    if (row.full.hidden) { toggleRow(row); }
    if (row.li.scrollIntoView) { row.li.scrollIntoView({ block: "nearest" }); }
    row.li.className = "u-src-item u-src-flash";
    setTimeout(function () { row.li.className = "u-src-item"; }, 1200);
  }

  // renderSources | A: Web/js/user.js:renderSources() | 2026-12-03 | 新增 | 来源折叠成小标签：每条只给**名次（注入序）+ pid**，点开才出原文。四条纪律：① `citations` 六键里**没有 text**，正文靠 pid 去并发 search 建好的映射里查；② 查不到就写「正文不可用（pid=…）」，**绝不静默丢标签**（丢一条用户就以为只有 14 条来源）；③ 不渲染 score/distance/char_start/char_end/doc_id/chunk_id（分数是相对量、字符偏移是全文件偏移，高亮必错）；④ `rank` 是**注入序**，开了重排后不等于余弦名次，所以标签上只写"第 N 条"、不写"相关度第 N"
  // renderSources | A: Web/js/user.js:renderSources() | 2026-12-03 | 修改 | 任务 A-8 第②件：改成**两级折叠**。第一级＝整块默认收起，只留一行开关「本次参考的 N 段资料」＋「展开」；第二级＝每条**只占一行**（序号 + pid + `SNIPPET_CHARS` 字摘取），点该行才在**它自己下面**展开**完整原文**。A-6 那四条纪律原样带过来：① 正文仍靠并发 search 建的 pid→原文 映射（`citations` 六键里没有 text）；② 查不到仍写「正文不可用（pid=…）」、**绝不静默丢条目**；③ 仍不渲染 score/distance/char_start/char_end/doc_id/chunk_id；④ 行首那个数字是**注入序**（`rank` 缺失才退回位置序），与答案角标用的是同一套编号，所以角标点得中。新增一行小字说明「模型看到的版本可能在段尾被裁短」——**只做说明，不做两套正文**
  // renderSources | A: Web/js/user.js:renderSources() | 2026-12-03 | 修改（第二处）| **修 A-9 的重复绑定 bug**：删掉本函数里给静态按钮 `#u-src-toggle` 绑 click 那一行（原写法是把监听器写在渲染函数里），改由 DOMContentLoaded 绑一次。根因与判据写在删除处上方的注释里，实测「同一页面连问 3 次、每次连点 5 下」已回到正常开合。函数其余逻辑一字未动
  function renderSources(refs, citations, textMap) {
    clearEl(refs.tags);
    clearEl(refs.srcToggle);
    clearEl(refs.srcNote);
    const list = citations || [];
    srcState = null;
    if (!list.length) { refs.sources.hidden = true; return; }
    refs.sources.hidden = false;

    const rows = {};
    refs.srcNote.appendChild(document.createTextNode("点开任一条看完整原文。这里列的是本次回答实际参考过的段落；模型读到的版本可能在段尾被裁短，展开看到的是原文。"));

    list.forEach(function (c, i) {
      const rk = Number(c.rank);
      const n = isFinite(rk) && rk > 0 ? rk : i + 1;
      const li = mk("li", "u-src-item");
      const btn = mk("button", "u-src-row");
      btn.type = "button";
      btn.setAttribute("aria-expanded", "false");
      const hit = textMap[String(c.pid)];
      const text0 = hit && hit.text !== null && hit.text !== undefined ? String(hit.text) : "";
      const missing = text0 === "";
      const shown = missing ? "正文不可用（pid=" + fmtVal(c.pid) + "）" : text0;
      btn.appendChild(mk("span", "u-src-no", String(n)));
      btn.appendChild(mk("span", "u-src-pid", "pid " + fmtVal(c.pid)));
      btn.appendChild(mk("span", "u-src-snip", !missing && text0.length > SNIPPET_CHARS ? text0.slice(0, SNIPPET_CHARS) + "…" : shown));

      // 全文节点在渲染时就建好（不在点击时拼），收起只切 hidden —— 展开状态来回切换不会丢文本
      const full = mk("div", "u-src-full");
      full.hidden = true;
      const fp = mk("p", "u-hit-text");
      fp.appendChild(document.createTextNode(shown));
      const meta = mk("p", "u-hit-meta");
      meta.appendChild(mk("span", "u-pid", "pid " + fmtVal(c.pid)));
      meta.appendChild(mk("span", "u-src", "来源 " + (hit ? fmtVal(hit.source) : "未知")));
      full.appendChild(fp);
      full.appendChild(meta);

      const row = { li: li, btn: btn, full: full };
      btn.addEventListener("click", function () { toggleRow(row); });
      li.appendChild(btn);
      li.appendChild(full);
      refs.tags.appendChild(li);
      rows[n] = row;
    });

    const label = mk("span", "u-src-toggle-text", "本次参考的 " + list.length + " 段资料");
    const caret = mk("span", "u-src-caret", "展开");
    refs.srcToggle.appendChild(label);
    refs.srcToggle.appendChild(caret);
    refs.srcToggle.setAttribute("aria-expanded", "false");
    // ⚠ 任务 A-9 修的 bug：这里**不再绑 click**。`#u-src-toggle` 是 HTML 里的静态按钮，而 `clearEl` 只清子节点、**不清监听器**，
    //   所以在渲染函数里绑＝每问一次多绑一个：第 N 次问答后一次点击会翻 N 次状态——N 为偶＝点了完全没反应，N 为奇＝翻一次但相位错位（该收的时候收不回，正是用户报的那句）。
    //   绑定挪到 DOMContentLoaded 一次性完成（见本文件末尾的 onReady）；回调只在触发时读模块级 `srcState`，**不把 refs/srcState 进闭包**，否则下一轮又拿旧对象。

    srcState = { refs: refs, rows: rows, open: false, caret: caret };
    refs.tags.hidden = true;
    refs.srcNote.hidden = true;
  }


  // renderResult | A: Web/js/user.js:renderResult() | 2026-12-01 | 新增 | 200 响应的三向分流，**判据只用 data.ok，不看 distance 正负、不做任何阈值过滤**（实测自匹配 distance 可为 -2.4e-07 量级）：ok=true 且有命中 → 渲染列表 + 补数字轻提示 + 一句「以下段落按与问题的匹配程度排列」；ok=true 但空列表 → 友好「没有查到相关段落」；ok=false → 这是「通路没跑通」不是「没查到」，文案必须与上一条区分开，**不能静默当成没找到**。
  // renderResult | A: Web/js/user.js:renderResult() | 2026-12-02 | 修改 | 用户页不显示后端 issues 的口径未变
  // renderResult | A: Web/js/user.js:renderResult() | 2026-12-03 | 修改 | 整块改写为问答分流，判据顺序＝**先 ok、再 emergency、再 refused**：① `ok=false`（索引未建／集合不存在）→ 只说"知识库当前不可用"，**不渲染 answer 区块**（实测 collection=nope 时 ok=false 且 answer 仍是那句固定话术、citations 为空、k=0）；② `ok=true` → 急症条（若有）置顶 → 答案主体＝`answer` 原样（拒答时它就是"语料中未找到相关内容"，**走正常分支不走错误分支**）→ 来源小标签（实测拒答时 citations 仍有 15 条，照列）；③ `caveat="low_confidence"` 挂降级提示。**usage/timings/raw_answer/verification/issues 一律不渲染**（运维中间量与复核账，属工作台）
  // renderResult | A: Web/js/user.js:renderResult() | 2026-12-03 | 修改（第二处）| 任务 A-8：两个子渲染的**调用顺序换成先 renderSources、再 renderAnswer**——角标要查「这个注入名次有没有对应的来源行」才能决定做成按钮还是做成不可点的死角标，所以索引必须先建好。DOM 里的视觉顺序没变（`#u-answer` 在 HTML 里仍排在 `#u-sources` 之前，急症条仍在最上），改的只是 JS 调用次序。ok=false 那条分支不动（**通路没跑通时既不出答案也不出来源**）
  function renderResult(refs, data, textMap) {
    renderEmergency(refs, data);
    if (data.ok === false) {
      say(refs, "warn", "知识库现在不可用，这次不是「没有查到」，而是问答的通路没跑通（例如索引未就绪或所选知识库不存在）。请稍后再试。");
      return;
    }
    say(refs, "", "");
    renderSources(refs, data.citations, textMap || {});
    renderAnswer(refs, data);
  }

  // FRIENDLY | A: Web/js/user.js:FRIENDLY | 2026-12-01 | 新增 | 失败码 → 用户文案的映射表：按后端 code 分流，只翻成人话、不显示 code 本身与 detail（那是工作台的内容）。未列出的 code 一律落 FALLBACK，不猜语义
  // FRIENDLY | A: Web/js/user.js:FRIENDLY | 2026-12-03 | 修改 | 补契约 0.6.0 `/api/ask` 的五个 400 码与 503 两码。分两类措辞：**参数类**（missing_question/unknown_field/invalid_field_type/invalid_field_value/invalid_query）＝"这个问题我没法问出去"，**服务类**（generation_unavailable/embedding_unavailable）＝"模型服务暂时不可用"，后者**明确不是"没查到"**（实测 503 是 Ollama 不可达，与语料无关）。码表只列实测过的，未列出的落 FALLBACK 不猜
  const FRIENDLY = {
    invalid_query: "请输入一个具体的问题。",
    missing_query: "请输入一个具体的问题。",
    missing_question: "请输入一个具体的问题。",
    unknown_field: "这次提问的方式不对（带了服务端不认的字段），请重新输入问题再试。",
    invalid_field_type: "这次提问的格式不对，请重新输入问题再试。",
    invalid_field_value: "这次提问的格式不对，请重新输入问题再试。",
    generation_unavailable: "回答服务暂时不可用（模型没起来），这不是「没有查到」。请稍后再试。",
    embedding_unavailable: "检索服务暂时不可用（模型没起来），这不是「没有查到」。请稍后再试。",
    rag_not_implemented: "这个能力还没上线，请回内部工作台查看接口状态。",
  };
  const FALLBACK = "查询没有成功，请稍后再试。";

  // renderError | A: Web/js/user.js:renderError() | 2026-12-01 | 新增 | 非 2xx / 网络异常 / 客户端超时三条失败路径：清空列表后只给一句友好文案（FRIENDLY 按 err.payload.code 映射，超时单独说明「可能仍在处理」）。**不展示 code、message、detail、collection 名或文件路径**；也不 console.log 它们，避免内部信息在控制台里被顺手看到
  // renderError | A: Web/js/user.js:renderError() | 2026-12-03 | 修改 | 两点：① 失败也**先渲染急症条**——B 把 `emergency/emergency_terms/emergency_advice` 三键并进了 503/500 的 `detail`（读 `Flask/routes/qa.py:59 _emergency_detail()` 确认三键恒存在），所以 Ollama 挂掉时急症问句照样显示"请立即就医"，这是本项目唯一一条对外医疗承诺；② 客户端超时单独一句「本页已停止等待，但服务端可能仍在算」，不说成失败——超时是等待上限，不是结论
  function renderError(refs, err) {
    const payload = (err && err.payload) || null;
    const detail = (payload && payload.detail) || null;
    renderEmergency(refs, detail && detail.emergency ? detail : null);
    if (err && err.timeout) {
      say(refs, "warn", "这一页等了很久先不等了。服务端可能还在算，请稍后再查一次——这不是「没有查到」。");
      return;
    }
    const code = (payload && payload.code) || (err && err.code) || null;
    say(refs, "warn", FRIENDLY[code] || FALLBACK);
  }

  // run | A: Web/js/user.js:run() | 2026-12-01 | 新增 | 发一次检索：请求体**只带 query**——k 不传（用服务端 SEARCH_K_DEFAULT=10，前端写死就多一处漂移点）、dedup 不传（默认 false）、collection 不传（默认 medical_10k，且不让用户改）；超时用 api.js 的 TIMEOUTS.search=20 s
  // run | A: Web/js/user.js:run() | 2026-12-01 | 修改 | 代码一行没改，改的是它对服务端默认的转述：契约 v0.4.0 后 SEARCH_K_DEFAULT=**20**、默认 collection=**medical_full**，所以本页现在返回 20 段。**"只带 query"这个策略恰恰因此更重要**——默认值挪了而前端没复制它，所以不需要跟着改数字；超时按 api.js 新分档走 120 s（冷启动首查实测 25.7 s，20 s 会必然超时）
  // run | A: Web/js/user.js:run() | 2026-12-03 | 新增 | 一问一答的完整流程：清空区块 → 置 pending（排阶段文案）→ **并发两发**：`ask{question}`（答案，k/collection/dedup 全用服务端默认，实测默认 k=15）与 `search{query, k:100}`（只为建 pid→原文 映射，理由见 SOURCE_POOL_K）→ ask 回来后再等映射就绪一次，然后渲染。映射那发**失败不影响问答**：标签照样出，点开显示"正文不可用"。两发都不返回 issues/usage 的内容到页面
  // run | A: Web/js/user.js:run() | 2026-12-03 | 修改 | 本页第一次显式给 search 传 `k`（＝SOURCE_POOL_K）——只为拿够来源正文，**页面仍不显示任何参数**；ask 那发依旧只传 question。TRACE 第 5.4 节"用户页不传 k"那条随之改成"不给 ask 传 k"
  function run(refs, question) {
    resetBlocks(refs);
    setPending(refs, true);
    const textMap = Object.create(null);
    const pool = API.postJson("search", { query: question, k: SOURCE_POOL_K })
      .then(function (d) {
        renderScope(refs, d);
        (d.results || []).forEach(function (r) {
          if (r && r.pid !== null && r.pid !== undefined) { textMap[String(r.pid)] = r; }
        });
        return d;
      })
      .catch(function () { return null; });
    API.postJson("ask", { question: question })
      .then(function (data) {
        return Promise.resolve(pool).then(function () { renderResult(refs, data, textMap); });
      })
      .catch(function (err) {
        return Promise.resolve(pool).then(function () { renderError(refs, err); });
      })
      .then(function () { setPending(refs, false); });
  }

  // onSubmit | A: Web/js/user.js:onSubmit() | 2026-12-01 | 新增 | 按钮点击与回车同走 form 的 submit 事件：preventDefault 后原样把输入发出去。**不加 required**——浏览器会把纯空白判成「值缺失」并弹 locale 原生气泡，那等于用浏览器文案代替后端文案；空串/纯空白都由后端 invalid_query 拦，本页再翻成「请输入一个具体的问题」
  function onSubmit(refs, event) {
    event.preventDefault();
    if (refs.go.disabled) { return; }
    run(refs, refs.query.value);
  }

  // bindExamples | A: Web/js/user.js:bindExamples() | 2026-12-03 | 新增 | 空态引导：把页面上写死的 3 道示例问句绑成"点一下填进输入框"，**只填不提交**（提交要用户自己按，避免一点就吃掉 9 秒）。题面只取试卷一里已验证 verdict=SUPPORTED 的三道，来历与"为什么不能拷 JSON 进来"记在 Web/TRACE.md 第 9 节——把评测集烘进前端是错的
  function bindExamples(refs) {
    const nodes = document.querySelectorAll(".u-example");
    Array.prototype.forEach.call(nodes, function (btn) {
      btn.addEventListener("click", function () {
        refs.query.value = btn.textContent;
        refs.query.focus();
      });
    });
  }

  // onReady | A: Web/js/user.js:DOMContentLoaded 回调 | 2026-12-01 | 新增 | 本页唯一初始化入口：绑定 submit 后**什么都不请求**——首屏刻意不调 health（既省一次往返，也不把契约版本/模型清单/Ollama 延迟这类内部状态暴露给普通用户），轻提示先用不带数字的诚实句
  // onReady | A: Web/js/user.js:DOMContentLoaded 回调 | 2026-12-03 | 修改 | 多绑一组示例问句的点击（只填不提交）；**首屏仍然零请求**——三个区块默认 `hidden`，不发 ask 也不发 search
  // onReady | A: Web/js/user.js:DOMContentLoaded 回调 | 2026-12-03 | 修改（第二处）| 任务 A-9：`#u-src-toggle` 的 click 挪到这里绑**一次**（它和 `#u-form`、`.u-example` 一样是 HTML 静态元素，凡静态元素的监听器都只能在初始化里绑）。回调**不捕获 refs/srcState**，只在点击时读模块级 `srcState`，且 `if (!srcState) return;` 保住"这一轮还没出来源"时的空点；仍沿用「`els()` 缺任一返回 null 就整块不绑定」的既有口径
  document.addEventListener("DOMContentLoaded", function () {
    const refs = els();
    if (!refs) { return; }
    refs.form.addEventListener("submit", function (e) { onSubmit(refs, e); });
    refs.srcToggle.addEventListener("click", function () {
      if (!srcState) { return; }
      setListOpen(!srcState.open);
    });
    bindExamples(refs);
  });
})();

// ---- 已删除对象留痕（区域 A 规矩：旧行不删改，代码删了记录要留着）----
// 下面三条 renderHits 原文照抄自本文件 2026-12-01 的两个注释块（整文件重写时一度丢失，已恢复），第四条是本次删除记录。
// renderHits | A: Web/js/user.js:renderHits() | 2026-12-01 | 新增 | 结果列表：每段只有正文 + pid + 来源文件名，全部 createElement+textContent（本函数无任何 innerHTML）。**正文原样输出：不清洗 HTML 标签/实体、不截断、不补省略号、不做片段高亮**（实测 5.52% 行含标签实体；char_start/char_end 是 passage 在源文件整串里的偏移，拿来高亮必错位）。不显示 score/distance/rank/chunk_id/doc_id
// renderHits | A: Web/js/user.js:renderHits() | 2026-12-01 | 修改 | 默认 k 变 20 后本函数一次要渲染 20 段，代码未动：DOM 结构与条数无关（每条 li 仍只有正文 + meta 两个孩子）、不排序不过滤不截断、条数上限仍不写死。「共 N 段」那句用 results.length（在 renderResult 里），实测与响应的 n_results=20 一致，所以不出现「说 20 段、只画 10 段」这种漂移
// renderHits | A: Web/js/user.js:renderHits() | 2026-12-03 | 删除 | 用户页改走问答结构（答案为主＋来源折叠小标签），直列资料块的 renderHits 与 user.html 的 #u-hits 容器一并删除；它的三条硬约束（正文只走 textContent、不清洗不截断不高亮、不显示 score/distance/chunk_id/doc_id/字符偏移）**原样搬进 renderSources 的点开区**，样式复用 .u-hit/.u-hit-text/.u-hit-meta，所以"点开看到的原文"与旧列表逐字同构
// renderSources 的"单条 #u-source-detail 详情区" | A: Web/js/user.js:renderSources() | 2026-12-03 | 删除 | 任务 A-8 把每条的全文改到**该条自己的 <li> 里就地展开**（点开第 3 条不会把全文甩到列表末尾），所以 #u-source-detail 容器、refs.sourceDetail、以及"一次只开一条"的 opened 单例三样一起删。小标签 .u-tag 也随之不再使用（css/user.css 里那组规则**保留未删**，与 .u-hits 同批死码，动它等于重排样式段）。四条纪律一条没丢：正文仍来自 pid→原文 映射、缺文仍写「正文不可用（pid=…）」、仍不渲染 score/偏移/内部 id、仍不做正文清洗与高亮
// ----------------------------------------------------------------------
