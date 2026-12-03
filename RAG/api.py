"""区域 C 的**唯一**对外接口面。

约束（见 AGENTS.md 第 2 节）：
- 区域 B 只允许 `from RAG import api`，不得 import `RAG` 的任何其他子模块。
- RAG/ 内部怎么拆（documents/embedding/vectorstore/metadata/chunksdb/ingest/retrieval/answer/
  generation/emergency）由区域 C 自己决定，外部不可见。
- 新增能力必须先在这里加函数，再由总汇报者/B 层去 OpenAPI/openapi.yaml 登记对外接口。

当前状态（2026-12-03 任务 C-8 之后）：`health()` / `ingest()` / `search()` / `answer()` **四个都是真
实现**；`answer()` 自 C-4 起不再是桩，C-5 加"第二发支撑校验"并把注入**上限**提到 25（默认 C-5=10、C-7=15），
**C-6 把注入选择换成 RRF(余弦名次, 重排名次) 并加第 2.5 层 `p1` 判据**（实现 `RAG/rerank.py`＋
`RAG/answer.py:select_passages()`；重排是**环境件**，权重不在就自动退回纯余弦，见下面 `answer()` 文档串）。
**C-8 之后对 B 有四处影响（都还没进契约，登记 0.6.0 时一并写）**：① `usage` 由 12 键变 **21 键**
（新增 logits 四数摘要／修剪三键／上下文纯度两键，全部是**运维观测**、禁止渲染成百分比）；
② 生成端 System Prompt 换成**两条互斥分支**（`ANSWER_PROMPT_BRANCHING`，关掉即回退到 12-02 那版，
`answer.SYSTEM_PROMPT_LEGACY`），分支二允许作答并写「依据不足：…」，**判据四层一字未改**；
③ `RERANK_PRUNE_*` 修剪层**默认关闭**（开了会缩短上下文⇒校验层拒答率变化，见 config 注释与本轮实测）；
④ `search()` 多了内部参数 `offsets_for`（只给 C 内部用；`/api/search` 的返回体与默认路径逐字不变）。
**C-10 之后再加两条（同样零契约变更）**：⑤ 第 2.5 层 `low_rerank_p1` 改**双条件**
（`p1 < ANSWER_REFUSE_P1_BELOW` **且** `usage.rr_logit_max < ANSWER_REFUSE_LOGIT_MAX_EXEMPT(6.0)`）——
理由：`p1` 量的是**证据集中度**，池里并列第一的强段落越多越被摊薄，「糖尿病有什么症状」这种
"语料里答案又多又齐"的常见问题会被误杀（`p1=0.1412` 但 `lmax=6.0992`、模型从没被问过）。
**枚举值与键都没变**，豁免放行时只多一条 `issues`；取不到 `rr_logit_max`＝不豁免（不把 None 当 0）。
⑥ 答案尾部的**缺口声明改为先剥后判**：`answer` 是剥离后文本、`raw_answer` 是未剥原稿，
剥离句数进 `issues`（开关 `ANSWER_STRIP_GAP_NOTES`，默认开）。
另：C-8 收尾时追加了 `SEARCH_COUNT_TTL_S=300`（查询期 `count()` 缓存，`ingest()` 后显式失效）——
`counts.collection_count` 因此可能来自 ≤300 s 的缓存，值本身不变；`/api/search` 无键变化。
`RagNotImplemented` 类**仍然保留并导出**，因为
`Flask/app.py:20`、`Flask/routes/index.py:21`、`Flask/routes/search.py:21` 三处已
`from RAG.api import RagNotImplemented` 并挂了 501 handler；删类会把 B 层直接砸出 ImportError。
C 侧现在不会再用它抛异常。

**重排只在 `answer()` 内按需走，绝不进 `search()`／`/api/search` 默认路**（实测重排中位 5.7 s/题 vs
warm 检索 0.28 s，进默认路等于把面板打成秒级）——这条是 2026-12-03 任务书 C-6 §3 第 1 条，属定案。

`answer()` 的对外 HTTP 层（`POST /api/ask`）属区域 B 的下一跳，本文件只承诺进程内返回体。

本文件刻意保持**薄**：实现都在同包模块里（入库在 `RAG/ingest.py`、检索在 `RAG/retrieval.py`、
问答在 `RAG/answer.py`、生成在 `RAG/generation.py`、急症词表在 `RAG/emergency.py`、
重排与 RRF 融合在 `RAG/rerank.py`），
这里只做参数校验口径、文档串与返回体的对外承诺。

⚠ 本文件不得在顶层 `import chromadb`（实测 5.2 s，会连累 Flask 启动与 /api/health）；
vectorstore / ingest 模块本身是安全的——它们把 chromadb 留在函数体内懒加载。
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

from . import config  # 包内相对导入：不受目录大小写改名影响
from . import answer as _answer
from . import ingest as _ingest
from . import metadata, retrieval
from .generation import GenerationError  # noqa: F401  再导出一份，见下面 answer() 的文档串

__all__ = ["health", "ingest", "search", "answer", "RagNotImplemented", "GenerationError"]


class RagNotImplemented(NotImplementedError):
    """RAG 能力尚未实现。占位用，实现后逐个删除。"""


def _probe_ollama(timeout: float = 2.0) -> Dict[str, Any]:
    url = config.OLLAMA_BASE_URL + "/api/tags"
    started = time.perf_counter()
    try:
        resp = requests.get(url, timeout=timeout)
        resp.raise_for_status()
        models = sorted(
            m.get("name", "") for m in resp.json().get("models", []) if m.get("name")
        )
        return {
            "ok": True,
            "endpoint": config.OLLAMA_BASE_URL,
            "latency_ms": int((time.perf_counter() - started) * 1000),
            "models": models,
        }
    except Exception as exc:  # noqa: BLE001 - 探测层，任何异常都要变成结构化结果
        return {
            "ok": False,
            "endpoint": config.OLLAMA_BASE_URL,
            "latency_ms": -1,
            "models": [],
            "error": "{0}: {1}".format(type(exc).__name__, exc),
        }


def _user_files(folder: Path) -> list:
    """目录里的真实用户文件：忽略说明文件与隐藏文件，避免占位文件被当成语料/索引产物。"""
    if not folder.exists():
        return []
    return [
        p for p in folder.iterdir()
        if p.is_file() and not p.name.startswith(".") and p.name.upper() != "NOTE.TXT"
    ]


def _log(msg: str) -> None:
    """进度输出。Windows 控制台/重定向默认可能是 GBK，中文进度行会抛 UnicodeEncodeError
    把一次好好的入库打断，所以失败就退回 ASCII 转写，绝不因为日志把活干砸。"""
    try:
        print(msg, flush=True)
    except UnicodeEncodeError:
        print(msg.encode("ascii", "backslashreplace").decode("ascii"), flush=True)


def health() -> Dict[str, Any]:
    """三层自检的数据源：Ollama 可达性 + 配置模型是否存在 + 语料/索引现状。

    `index.built` 按 AGENTS.md 5.3 对齐规则 3＝`data/index/` 有产物 **且** `data/meta/build.json`
    存在；只有一半视为未构建。**分段建库期间它恒为 False**（`ingest` 一进来就先删旧 build.json，
    只有 `finalize=True` 那段才写回来）——这正是"不把半成品说成成品"。
    判定只读文件系统、不 import chromadb，health() 保持毫秒级。
    落盘目录可被 `RAG_DEMO_INDEX_DIR` / `RAG_DEMO_META_DIR` 指到别处（暂存建库用），
    不设 env 时就是 `data/index` / `data/meta`，行为与之前逐字相同。
    """
    ollama = _probe_ollama()
    issues = []  # type: List[str]

    if ollama["ok"]:
        if config.EMBEDDING_MODEL not in ollama["models"]:
            issues.append("embedding 模型缺失: " + config.EMBEDDING_MODEL)
        if config.LLM_MODEL not in ollama["models"]:
            issues.append("生成模型缺失: " + config.LLM_MODEL)

    raw_files = _user_files(config.RAW_DIR)
    built = metadata.index_ready()

    rag_ready = ollama["ok"] and not issues
    return {
        "ok": rag_ready,
        "module": "RAG.api",
        "embedding_model": config.EMBEDDING_MODEL,
        "llm_model": config.LLM_MODEL,
        "ollama": ollama,
        "index": {"built": built, "raw_documents": len(raw_files)},
        "issues": issues,
    }


def ingest(
    limit: Optional[int] = None,
    collection: Optional[str] = None,
    batch_size: Optional[int] = None,
    progress: bool = True,
    offset: Optional[int] = None,
    append: bool = False,
    finalize: bool = True,
) -> Dict[str, Any]:
    """入库：`data/raw/` 的 passage-TSV → bge-m3 向量 → `INDEX_DIR`(Chroma) + `META_DIR`(元数据)。

    实现见 `RAG/ingest.py`（写侧独立成模块）。2026-12-01 任务 C-3 起改成**按批流式**：
    任何时刻内存里只有当前批的行，**总行数不再受限**（旧版 `list()` 全表驻留 +
    超过 `IN_MEMORY_ROWS_LIMIT=200000` 直接 RuntimeError，96 万行必被拒）。
    该常量现在只当**单批**驻留上限的护栏，只拦"batch_size 写成几十万"这种调用错误。

    口径（AGENTS.md 5.4）：**不切块**，一行 passage ＝ 一个 chunk；`doc_id` ＝ 源文件 sha256 前
    12 位，`chunk_id` ＝ `doc_id:pid` 且逐字等于 Chroma 的 `ids`；原文**不清洗**（清洗未拍板，
    状态记进 build.json 的 clean）。只读 `data/raw/` 一层、不递归，仅认 .tsv/.txt，
    其他文件计入 `skipped_files` 回报而不是猜格式。

    入参：
      limit      —— 本次最多入库多少行（窗口长度），None＝到文件末尾；不影响 n_chunks 的真实性。
      collection —— Chroma collection 名，默认 config.COLLECTION（`medical_full`）。
      batch_size —— 每次 `/api/embed` 请求的条数，默认 config.EMBED_BATCH（64）。
      progress   —— 往 stdout 打进度（后台跑日志用），False 时静默。
      offset     —— 新增：跳过前 N 条**实际保留**的行（分段用）。`pid/seq/char_start/char_end`
                    与不分段跑逐字一致——跳过的行照常前进游标与 seq，所以切片拼起来等于一次性跑完。
      append     —— 新增，默认 False＝先删后建（旧行为）。True＝不 drop collection，用
                    `col.upsert()` 往现有集合续写；**同 offset 重跑幂等**（同批 chunk_id 覆盖，
                    `count()` 不虚高、不产生重复 id），本次 upsert 条数在返回的 `counts.upserted`。
      finalize   —— 新增，默认 True（旧行为）。False＝不写 documents.jsonl / build.json，
                    用于中途段；`build.json.n_chunks` 一律取 `col.count()`。

    分段续跑（96 万条的跑法，`data/index_full` + `data/meta_full` 暂存，现役库不掉线）：
      第 1 段 append=False（先删后建）→ 之后每段 append=True、offset=上一段末尾 → 最后一段
      finalize=True。段必须**连续、不重叠、升序**：`offset` 不等于水位、也不等于上一段起点时
      直接 ValueError 拒跑（跳段会让向量比元数据多且找不回来）。中途失败＝**重跑同一段**，
      代码按 `META_DIR/ingest_progress.json`（提交点）自动把 chunks.jsonl 截回字节水位、
      把 chunks.sqlite3 删到 seq 水位，向量侧靠 upsert 同 id 覆盖收敛。细节见 RAG/ingest.py。

    失败语义：任一批次向量化重试（1/2/4 s）用尽仍失败 → 原样上抛、提交点不前进；
    不跳过坏批继续，那样会让 n_chunks 与实际向量数不符（把部分索引伪装成完整，违反 5.4）。

    返回体（相对旧版**只增不改**，B 层现有读法全部有效）：原有 ok/collection/vectorstore/
    embedding_model/dim/n_docs/n_chunks/rebuild_mode/dropped_existing/chunker/clean/partial/
    corpus_total/contract_version/built_at/counts/timings/paths/documents/parse_stats/
    skipped_files/index_collections/issues 一字未动；新增顶层 `mode`/`offset`/`limit`/`finalize`，
    `counts` 里加 `chunks_sqlite`/`rows_this_run`/`upserted`，`paths` 里加 `chunks_sqlite`/
    `progress_json`，`parse_stats[文件]` 里加 `scan_mode`/`dup_pid_scope`/`segment`。
    ⚠ `rebuild_mode` 在追加模式下取值 `"append"`，而契约把它声明成 `enum: [drop_and_recreate]`
      ——今天经 HTTP 拿不到这个值（B 的请求 schema `additionalProperties:false`，只允许
      limit/collection/batch_size，路由永远传不到 append），所以不构成现存违约；若将来要把
      分段续跑暴露成接口，enum 与请求体都属契约变更，需先登记。
    """
    return _ingest.ingest(limit=limit, collection=collection, batch_size=batch_size,
                          progress=progress, offset=offset, append=append, finalize=finalize)


def search(
    query: str,
    k: Optional[int] = None,
    collection: Optional[str] = None,
    dedup: bool = False,
) -> Dict[str, Any]:
    """向量检索：query → bge-m3 现算向量 → `INDEX_DIR` cosine top-k → 回查 `META_DIR` 字偏移。

    入参：
      query      —— 必填非空字符串。空串/纯空白抛 ValueError，非 str 抛 TypeError（B 层→400）。
      k          —— 返回条数，默认 config.SEARCH_K_DEFAULT(20)，上限 config.SEARCH_MAX_K(100)；
                    超过 collection 实际条数时截断到实际条数并写进 issues（不静默）。
      collection —— Chroma collection 名，默认 config.COLLECTION（`medical_full`）。
      dedup      —— 结果侧同文去重（AGENTS.md 5.4 表第 6 条：去重**不放索引侧**）。
                    默认 False＝原始指标口径；True 时同 text 只留距离最小的一条并回报 `deduped`。

    返回（字段一律 snake_case，**与契约 v0.3.0 一字未改**）：
      ok / collection / query / k / requested_k / dedup / embedding_model / dim
      results[] —— 每条命中：rank, chunk_id, pid, doc_id, seq, distance, score, text,
                   char_start, char_end, text_len, source。`score = 1.0 - distance`；
                   按 `distance` **升序**；`text` 是原文照存（不截不补省略号）。
      counts     —— {n_results, deduped, collection_count}
      timings    —— {embed_ms, query_ms, meta_ms, total_ms}（embed 与查库分开计）
      index      —— {built, collection_found, distance:"cosine"}
      issues     —— 非致命提示也会进这里（见下）

    ⚠ `ok` 口径与 `health()`/`ingest()` **不同**，接路由时别照搬：`ok=True` 表示检索通路跑通
    并产出命中，此时 `issues` 里仍可能有非致命提示（k 被截断、个别 chunk_id 回查不到偏移）；
    `ok=False` 只用于"根本没法检索"（索引未构建 / collection 不存在 / collection 为空 /
    全部命中都回查不到字偏移）。所以 HTTP 状态码应由异常决定，不能拿 ok 当错误码。
    向量化失败（Ollama 不可达/超时重试用尽）不在这里兜——`embedding.EmbeddingError` 原样上抛，
    把"模型挂了"说成"没查到"是最坏的结果。

    ⚠ 本函数**不写 `data/index/`**：只 `get_collection`（实测缺失集合 chroma 抛 NotFoundError，
    这里收敛成 None），不会像 `get_or_create_collection` 那样顺手建出空集合。首调会付
    chromadb 懒加载（实测本进程首次 1.9 s，之后 client 复用 ≈0）。

    字偏移的回查路径（2026-12-01 C-3 改动，**返回体不变**）：优先 `META_DIR/chunks.sqlite3`
    按本次命中的 ≤k 个 chunk_id 走主键查（只读 URI 连接，不写文件）；库不存在或打不开时
    **退回** `chunks.jsonl` 整表载入并往 `issues` 里写一条说明——这样旧元数据（现役 10k 库里
    就还没有 sqlite）照样能查，不是破坏性变更。96 万行时整表载入要秒级 + 几百 MB，
    所以正式全量库必须让 ingest 顺手产出 sqlite（两者由同一次 ingest 的同一批行写出）。
    `meta_ms` 这个既有键继续表示"回查字偏移"的耗时，值应显著下降。
    """
    return retrieval.search(query, k=k, collection=collection, dedup=dedup)


def answer(
    question: str,
    k: Optional[int] = None,
    collection: Optional[str] = None,
    dedup: bool = False,
) -> Dict[str, Any]:
    """检索增强问答：一次 `search()` + 草稿生成 + 第二发支撑校验 ⇒ 总结输出（普通用户页展示这个）。

    实现见 `RAG/answer.py`；生成 HTTP 细节在 `RAG/generation.py`；急症词表在 `RAG/emergency.py`。

    入参：
      question  —— 必填非空字符串。空串/纯空白抛 ValueError，非 str 抛 TypeError（B 层→400）。
      k         —— **注入给模型的段数**，默认 `config.ANSWER_K_DEFAULT=15`（C-7 终定：用户在"误杀"
                    与"交付"之间取折中），上限 `ANSWER_MAX_K=25`；开了重排时 `slots=min(k, 25)`。
                    25 仍是天花板（实测 hit@10 438 / hit@20 470 / **hit@25 481–482** / hit@30 492，
                    用户否掉 30）。⚠ **默认 15 ≠ 判据标定档 25**：`p1` 阈值 0.1573 照样可用
                    （槽位 10/15/20/25 四档 th@70 只差 ≤0.0016＝噪声内，**不必因改默认而重标**），
                    但**读操作点要换成 15 槽那一列**（n=1,000：RRF 命中/可及 **492**／误杀 **21.54%**／
                    交付 **38.6%**；25 槽是 508／22.05%／39.6%——出处 `c6_accept/slot_sweep.json`）。
                    要复刻标定那套数字就显式传 `k=25`。超上限抛 ValueError（k=25 档 max 注入 4,445 字
                    ≈2,876 token＝4,096 ctx 的 70%；k=15 档 C-7 实测草稿 prompt max 2,262 tok＝55.2%）。
                    ⚠ **`k` 与重排池深是两回事**：`RERANK_ENABLED=true` 时无论 k 多少，一级池都按
                    `RERANK_POOL=100` 取满并重排（`p1` 绑池深，缩池就等于换尺子），**默认档也要付
                    一次满池重排**（实测中位 5.7 s/题）。
      collection—— 默认 `config.COLLECTION`（现役 `medical_full`，96 万条）。
      dedup     —— 透传给 `search()`（结果侧同文去重，AGENTS.md 5.4 表第 6 条）。默认 False。

    返回体（扁平、snake_case、**所有键在任何分支都存在**，B 层不必为拒答写特判）：
      ok / question / k / collection / model / answer / raw_answer / refused / refuse_reason /
      caveat / emergency / emergency_terms / emergency_advice /
      citations[{pid, doc_id, rank, score, char_start, char_end}] /
      verification{ran, verdict, wall_ms, prompt_tokens} /
      usage{draft_prompt_tokens, draft_eval_tokens, verify_prompt_tokens, ctx_limit,
            rerank_mode, rerank_ms, rerank_pool, rerank_scored, p1, p1_threshold, rrf_k,
            rrf_overlap_cos25,
            rr_logit_min, rr_logit_median, rr_logit_max, rr_logit_std,
            pruned, kept_n, min_keep_fired, ctx_entity_density, ctx_generic_ratio} /
      timings{search_ms, generate_ms, total_ms} / issues

      k            —— **实际注入的段数**（预算超限时会小于请求值并写进 issues；段内被 160 字裁断也记一条）
      answer       —— 展示正文。作答时＝模型原话；拒答时＝固定话术「语料中未找到相关内容」。
                      ⚠ **C-10 起这里是"剥离后"文本**：行首的「依据不足：…」／「段落X与段落Y不一致：…」
                      两句自我声明已被 `answer.strip_gap_notes()` 剥掉（前端不必也不该再自己正则删）。
      raw_answer   —— **草稿**原话，供复核。**未调用模型时为 None**（粗筛拦下／检索就没跑通）；
                      校验判 UNSUPPORTED 时草稿仍然留着（这样才审得动"被拦掉的答案长什么样"）；
                      ⚠ **C-10 起它是"未剥"的审计真源**——那两句声明在这里还在，两边差多少题数进 `issues`。
      refused      —— 是否拒答。`ok=True 且 refused=True` 是正常状态
      refuse_reason—— low_similarity_gate / **low_rerank_p1**（C-6 新增，第 2.5 层；**C-10 起该层是双条件
                      `p1<0.1573 且 rr_logit_max<6.0`，枚举值不变**，被豁免放行时只多一条 issues）/
                      model_no_evidence / unsupported_by_evidence（C-5 新增）/ no_results / search_not_ok /
                      empty_generation（未拒答时 None；**共七个取值**，登记 enum 时按这七个封死）
      verification —— 第二发支撑校验的账：`verdict` ∈ SUPPORTED / UNSUPPORTED / unparsed / skipped /
                      not_called（**五值之一，永不为 null**，登记 enum 时可以直接封死）。`skipped`＝
                      `ANSWER_VERIFY_ENABLED=false`；`not_called`＝走到校验前就已拒答（自拒／粗筛／
                      无结果，省一发）。**unparsed 按作答放行**并记 issue——解析失败绝不能变成拒答
      usage        —— token 账（120 题实测草稿 prompt med 1,583／max 2,663，校验只多约 51 token；
                      `ctx_limit`=4,096 是实测 num_ctx）＋**C-6 的重排账**：`rerank_mode`
                      （`rrf`＝重排生效／`cos`＝降级或开关关闭／`None`＝没走到那一步，如粗闸）、
                      `rerank_ms`、`rerank_pool`、`rerank_scored`、`p1`（池内 softmax 最高概率）、
                      `p1_threshold`、`rrf_k`、`rrf_overlap_cos25`（注入集与"余弦前 slots"的重叠数，
                      **每题都＝slots 就说明名次写成了池内下标**；⚠ 默认 15 槽时它是"与余弦前 15 的重叠"，
                      键名里的 25 是历史名、不改）。
                      ＋**C-8 新增 9 个键，合计 21 键**（B 登记 0.6.0 按 21 个写死）：
                      `rr_logit_min/median/max/std`＝池内重排 logits 的四数摘要，用途**只有一个＝长期监控
                      分布漂移**（换库／换 embedding／换 reranker 都会让 `p1` 阈值失效，这四个量比 `p1`
                      更早露馅：中位整体上移＝量纲变了，std 塌缩＝区分度没了）；
                      `pruned`／`kept_n`／`min_keep_fired`＝修剪层（`RERANK_PRUNE_ENABLED`，**默认关**）
                      的丢段数／留存段数／安全阀是否触发；
                      `ctx_entity_density`／`ctx_generic_ratio`＝本次注入正文的医疗实体密度与通用词占比
                      （`RAG/purity.py`，零依赖词典版，算在选段之后⇒被 `p1` 拦下的题也有值）。
                      ⚠ 后两个**只是观测量**：12-03 离线 n=1,000 相关性自检**没过闸**（金标在/不在注入集
                      的中位差 −0.0031／−0.0041、|r| 0.074／0.084，闸是 0.02／0.10）⇒ 只能用于
                      **分布漂移观测**，禁止当判据或对外指标；`answer()` 每进程会往 `issues` 写一条说明。
                      判据仍是四层不变。
                      ⚠ 这些是给运维与降级提示用的**中间量**：`p1` 与重排分都是未归一化 logits 的派生量，
                      **禁止渲染成"相关度百分比"或任何概率措辞**（AGENTS §6 第 2 条）；给前端的只有
                      `refuse_reason` 与 `caveat`
      caveat       —— `low_confidence`（肯答但 `top1_score < 0.70`）／None；前端据此挂
                      「参考段落相关度较低」。**这一层不可省**：探针实测 dev miss 的 4 题里
                      3 题在没检索到金标时照样编出看着合理的答案
      emergency / emergency_terms / emergency_advice —— 急症置顶提示（子串匹配问句，词表见
                      `RAG/emergency.py`；判定排在拒答之前，见 AGENTS.md 第 8 节第 12 条）
      citations    —— 本次的来源段落，与 prompt 里的编号同序（`rank` 从 1 起＝**注入序**；开了重排后
                      它不再等于余弦名次，重排的来路只留在 C 内部、不外泄）。作答与"模型自判拒答"
                      分支＝模型**真看过**的段；粗闸分支＝余弦前 slots 段（没重排没生成，`raw_answer=None`）；
                      **`p1` 分支＝RRF 选出的 slots 段**（没生成）；注入预算不够时只列真被注入的那几段
                      （丢了多少写进 issues，不静默）。每条**固定六键**（pid/doc_id/rank/score/char_start/
                      char_end），`score` 仍是余弦相似度
      timings      —— `generate_ms` ＝**草稿那一发**的往返；校验那一发在 `verification.wall_ms`；
                      `total_ms` 含两发。`generate_ms=0` 且 `raw_answer=None` ⇒ 这次没花推理
      issues       —— 非致命提示；`search()` 的 issues **原样并入**（不加前缀、按内容去重）

    **层序**（AGENTS.md 第 8 节第 11 条原为三层 → C-5 扩成四层 → **C-6 在粗闸之后插入第 2.5 层**）：
    ① `top1_score < ANSWER_SIM_GATE(0.60)` 只作省钱粗闸（**连重排都不跑**，所以 `rerank_ms=0`、
    `usage.rerank_mode=None`）；② **`p1` 层（C-6）**＝池内重排分 softmax 的最高概率
    `< ANSWER_REFUSE_P1_BELOW` ⇒ 生成前就拒，`refuse_reason=low_rerank_p1`（实测 n=1000：打到拒答召回
    70% 时误杀 19.4%，绝对分则要 31.3%；跨样本迁移拒答率有 **±6pp** 抖动）；③ 草稿自判 `NO_EVIDENCE`
    ——**C-6 起"标记出现即拒"**（新增 `embedded` 形态，把 qid 343／546／33 那种"60–90 字长拒答结尾带
    字面 NO_EVIDENCE"的泄漏堵掉；`REFUSE_RESIDUE_MAX=20` 没抬，它从此只区分 issue 文案）；
    ④ **支撑校验** UNSUPPORTED ⇒ 同样改口，`refuse_reason=unsupported_by_evidence`；
    ⑤ `top1_score < 0.70` 且肯答时给 `caveat`。注入侧同时从"纯余弦 top-k"换成
    **RRF(余弦名次, 重排名次) k=`ANSWER_RRF_K=30`、`ANSWER_RRF_SLOTS=25` 槽**（n=1000 实测 cos25 命中
    482 → RRF 506，只丢 2 道 cos25 原有命中）。
    ⚠ 规矩一：**拒答措辞只作 issue 记录、绝不作判据**（实测 19/113 道作答草稿含"未提及/无法回答"式
    长拒答，抬残留上限会误杀"先给结论再说明依据不足"的正解）。
    ⚠ 规矩二：**重排是环境件**，`RERANK_MODEL_DIR`（默认 `runtime/reranker/bge-reranker-v2-m3-int8/`，570 MB；
    12-03 从仓库外的缓存目录移植进项目，整目录 `.gitignore`；`RAG_DEMO_RUNTIME` / `RAG_DEMO_RERANK_DIR` 可改址）
    缺失或权重损坏 ⇒ 自动退回"余弦前 slots 段"＝C-5 行为并在 `issues` 里写明，**不抛异常**；
    `RERANK_ENABLED=false` 同义（可用 `RAG_DEMO_RERANK=false` 热切）。
    ⚠ 规矩三：`p1` 阈值绑**池深＋temperature=1＋int8 分数量纲＋当前 collection＋embedding**，
    换任一都要重标（这是任务书 C-6 §2.3 定死的四件事）。`ANSWER_REFUSE_P1_BELOW=0.1573` 是 C-7 收到的
    **终值**（n=1,000 全量、batch=1、池深 100、25 槽标定，同尺操作点＝可及 507／AUC 0.826／误杀可及
    21.9%／交付 39.6%）；槽位数 10~25 四档 th@70 只差 ≤0.0016＝噪声内 ⇒ 改默认槽位不必重标。
    批形只值 ±0.005（噪声内），阈值跨样本的抖动（拒答率 ±6pp、qid 前缀样本低 11~13%）
    **来自样本口径而不是批形**。
    阈值与校验效果也都绑当前 `medical_full`＋`qwen3.5:4b`。

    ⚠ `ok` 口径沿用 `search()`，不表示"有没有答案"：`ok=True`＝通路跑通（可能拒答）；
      `ok=False`＝检索层没跑通（索引未构建／集合缺失／命中全部回查不到字偏移）。
      **拒答走 200，不走 501/503。**

    异常口径（B 层映射建议）：`TypeError`/`ValueError`→400；`embedding.EmbeddingError`→503；
      `generation.GenerationError`→503（**本类已在 `RAG.api` 再导出一份**，B 可以直接
      `except RAG.api.GenerationError`，草稿与支撑校验**两发**失败都是同一个口径——校验没跑成
      绝不能被读成"校验通过"；`EmbeddingError` 的同类
      再导出仍是跨区待办，未在本轮顺手改）。其他异常→500。急症信息不会随异常丢掉：抛出的异常
      对象上会带 `emergency` / `emergency_terms` / `emergency_advice`（`getattr(exc, "emergency",
      False)` 取），因为「Ollama 挂了」不能让急症问句连"请立即就医"都不显示。

    ⚠ 本函数会写 `data/index/chroma.sqlite3` 里由 chromadb **自己**维护的少量 `acquire_write`
      行（`search()` 打开持久库的既有行为，已实测无法避免），除此之外不写 `data/` 任何文件。
    """
    return _answer.answer(question, k=k, collection=collection, dedup=dedup)
