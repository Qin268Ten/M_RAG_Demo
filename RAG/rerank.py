"""重排（区域 C）：int8 cross-encoder 给 (query, passage) 打一个 logits 分，供 `answer()` 做
**RRF 注入选择**与 **`p1` 题内归一化判据**。

三件必须先知道的事（都是实测，不是设计偏好）：

1. **重排买的是注入召回，不是判别力。** 同 n=1,000 dev 上：注入可及命中 cos25＝**482** →
   RRF(余弦,重排)k=30＝**506**（池深 100）／517（池深 200）；但拒答判别的 AUC 只有
   `p1` 0.835 vs 免费余弦 `best−中位` **0.832**——几乎追平。⇒ **别拿"免费余弦也够用"当理由删掉
   这一层，也别拿重排分当"相关度百分比"渲染**（它是未归一化 logits，AGENTS §6 第 2 条）。

2. **本模型（bge-reranker-v2-m3 int8 ONNX）的单题分数依赖批形（padding 泄漏），但这不等于阈值跟着漂**
   ——「依赖到什么程度」必须分清比较对象，否则后人会误以为批形能毁掉注入质量。四组实测：
     * **机制**：同一对文本单跑 vs 右补到 192（attention_mask 正确）Δ＝+0.013~−0.219；把 mask 全给 1
       再变 −0.72~−1.19（`c6_accept/_pad_mechanism.py`）⇒ 图**读了** mask 但没把 pad 完全屏蔽掉。
     * **batch=24@池深200（总汇报者台账口径） vs batch=24@池深100**：6 题里 logits 最大差
       **0.42~1.07**、`p1` 最大差 **0.111**、top-25 名次一致率只有 **2~9/25**
       （`c6_accept/batch_shape.json` 的 `d_theirs_vs_100batch`）＝**单题层面确实会变**。
     * **但同样本配对下，批形对「拒 70% 阈值」只值 ±0.005、符号还随样本翻＝落在噪声里**：n=100 时
       batch=1 的 th＝0.1372 vs 旧尺 0.1426；n=200 时 0.1421 vs 0.1395（总汇报者 2026-12-03 复核）。
       且 batch=1 与旧口径的 **RRF 命中数逐题相同**（我 n=299：138 vs 138；她 n≈190：`fuse` 集合
       191/192 一致、`p1_of` 最大偏差 1.46e-05）。
     * ⚠ **我算到的三档阈值齐低 11~13%（100 档 0.1345 vs 0.1546）来自样本口径**——那是 qid 前缀
       n=299/303（前缀里可及率 46~51%、随前缀变长而下降、**非随机抽样**），与 n=1,000 全量不同尺；
       **不是**「批形导致阈值不可复现」。
     * ⇒（2026-12-03 任务 C-7 终标：batch=1、n=1,000、池深 100、25 槽 ⇒ `ANSWER_REFUSE_P1_BELOW=0.1573`，
       旧的 0.1546／0.1096 都出自 batch=24 那把尺，别再引用。）
     * ⇒ 默认 `RERANK_BATCH=1` 的理由是**挑一把固定尺**：① 分数只依赖 `(query, passage, max_len)`，
       与池深与批组成无关，**一次打分取前缀就能同时服务池深 50/75/100 各档**；② 实测更快（中位
       5,878 ms vs 外推 6,400 ms，−8.2%；比 batch=24@池深100 快约 20%）。**不是「batch=24 就算错」**。
   结论：`p1` 绑**池深、temperature=1、int8 分数量纲、当前 collection＋embedding** 四件事，改任一要重标；
   批形与 `max_len` 属「稳定性」层面——改它们实测只差 ±0.005（噪声内），为求稳仍建议顺手重标一次。

3. **权重是环境件**：默认 `D:\Cache\RAG_Demo\reranker\bge-reranker-v2-m3-int8\`（570 MB
   `model_int8.onnx` + `tokenizer.json`），可用 `RAG_DEMO_RERANK_DIR` 覆盖，**绝不进仓库**。
   缺失或载入失败 ⇒ `available()`/`score_pairs()` 让调用方**显式降级**回纯余弦路，
   不抛异常打死 `answer()`（代价：拿不到那 24 题的注入召回增益，页面上以 issue 报出）。

与 `chromadb` 同规矩：**`onnxruntime`/`tokenizers`/`numpy` 只在函数体内 import**（模块顶层 import 会把
0.5 s＋一次 570 MB 载入压在 `import RAG.api` 上），Session/Tokenizer 做会话级缓存。
"""
from __future__ import annotations

import math
import os
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

from . import config

__all__ = ["available", "model_paths", "score_pairs", "p1_of", "softmax_probs", "fuse",
           "prune", "logit_stats", "clear_cache", "status"]

# 会话级缓存：key＝(模型目录, max_len, 线程数, batch)。任何一个变了都必须另开 Session，
# 否则拿到的仍是旧配置算出的分（§docstring 第 2 条那条"绑死口径"就是这么来的）。
_CACHE = {}  # type: Dict[Tuple, Dict[str, Any]]


def model_paths(directory=None) -> Dict[str, Optional[str]]:
    d = str(directory or config.RERANK_MODEL_DIR)
    return {"dir": d,
            "onnx": os.path.join(d, "model_int8.onnx"),
            "tokenizer": os.path.join(d, "tokenizer.json")}


def available(directory=None) -> bool:
    """只看权重在不在（不载入，免得为了判断可用性付出 1.7 s + 数百 MB）。"""
    p = model_paths(directory)
    return bool(p["onnx"] and os.path.isfile(p["onnx"]) and os.path.isfile(p["tokenizer"]))


def _key(max_len, threads, batch) -> Tuple:
    return (str(config.RERANK_MODEL_DIR), int(max_len), int(threads), int(batch))


def _prepare(max_len=None, threads=None, batch=None) -> Dict[str, Any]:
    """载入（或复用）Session＋Tokenizer。**不抛**：失败时返回 {"error": "..."}。"""
    max_len = int(config.RERANK_MAX_LEN if max_len is None else max_len)
    threads = int(config.RERANK_THREADS if threads is None else threads)
    batch = int(config.RERANK_BATCH if batch is None else batch)
    key = _key(max_len, threads, batch)
    hit = _CACHE.get(key)
    if hit is not None:
        return hit
    entry = {}  # type: Dict[str, Any]
    t = time.perf_counter()
    try:
        import numpy as np  # noqa: F401  —— 环境件，随 onnxruntime 一起装
        import onnxruntime as ort
        from tokenizers import Tokenizer
        p = model_paths()
        if not os.path.isfile(p["onnx"]) or not os.path.isfile(p["tokenizer"]):
            raise IOError("权重缺失：{0}".format([k for k, v in p.items() if not v or not os.path.isfile(v)]))
        opt = ort.SessionOptions()
        opt.intra_op_num_threads = max(1, threads)
        opt.inter_op_num_threads = 1
        opt.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        sess = ort.InferenceSession(p["onnx"], sess_options=opt, providers=["CPUExecutionProvider"])
        tok = Tokenizer.from_file(p["tokenizer"])
        tok.enable_padding(pad_id=1, pad_token="<pad>")   # XLM-R 的 <pad>＝1，与她探针逐字一致
        tok.enable_truncation(max_len)
        entry = {"sess": sess, "tok": tok, "load_ms": round((time.perf_counter() - t) * 1000.0, 2),
                 # **批形/长度/线程只在 _prepare 里解析一次**，随 session 一起进缓存并回传给调用方。
                 # 原来 `score_pairs()` 会再解析一次 `config.RERANK_BATCH`：两次解析之间若有人改了
                 # config（测试里就常见），缓存 key 与实际推理批形就会分叉 ⇒ 拿到 A 批形的 session、
                 # 按 B 批形喂数据。现在只有一个取值点。
                 "max_len": max_len, "threads": threads, "batch": batch, "error": None}
    except Exception as exc:  # noqa: BLE001 - 降级必须是显式的，但不能打死问答
        entry = {"sess": None, "tok": None, "load_ms": 0.0, "max_len": max_len,
                 "threads": threads, "batch": batch,
                 "error": "{0}: {1}".format(type(exc).__name__, exc)}
    _CACHE[key] = entry
    return entry


def clear_cache() -> None:
    """测试用：换 env（模型目录/线程）后必须换进程或显式清缓存，否则拿到的是旧口径的 session。"""
    _CACHE.clear()


def status() -> Dict[str, Any]:
    """给 health/issues 用的只读摘要（不载入模型）。"""
    p = model_paths()
    return {"enabled": bool(config.RERANK_ENABLED), "available": available(),
            "dir": p["dir"], "onnx_mb": round(os.path.getsize(p["onnx"]) / 1048576.0, 1)
            if os.path.isfile(p["onnx"]) else None,
            "pool": int(config.RERANK_POOL), "max_len": int(config.RERANK_MAX_LEN),
            "batch": int(config.RERANK_BATCH), "threads": int(config.RERANK_THREADS),
            "loaded": [list(k) for k in _CACHE.keys()],
            "error": next((v["error"] for v in _CACHE.values() if v.get("error")), None)}


def score_pairs(query: str, passages: Sequence[str],
                max_len=None, threads=None, batch=None) -> Dict[str, Any]:
    """给 (query, passage) 逐条打分。返回 `{"scores": [...], "wall_ms": ..., "load_ms": ...,
    "error": None|str, "batched": bool}`——**长度与入参一致**，打分失败时全 None 并带 error。

    批形＝**按正文字符长度升序分组**（她探针 `rerank_full1000.py:97` 的口径，逐字照抄），因为这既
    是台账数字的来源、也把跨样本污染压到最小；顺序不影响"每条自己的分"这件事在本模型里**不成立**
    （见模块文档串第 2 条），所以批形是接口的一部分、不是实现细节。
    """
    n = len(passages)
    if n == 0:
        return {"scores": [], "wall_ms": 0.0, "load_ms": 0.0, "error": None, "batched": False}
    st = _prepare(max_len=max_len, threads=threads, batch=batch)
    if st.get("error") or st.get("sess") is None:
        return {"scores": [None] * n, "wall_ms": 0.0, "load_ms": 0.0,
                "error": st.get("error") or "session 不可用", "batched": False}
    import numpy as np
    sess, tok = st["sess"], st["tok"]
    b = max(1, int(st["batch"]))          # 唯一取值点：与 session 缓存 key 同一个数（见 _prepare 注释）
    scores = [None] * n  # type: List[Optional[float]]
    order = sorted(range(n), key=lambda i: len(passages[i] or ""))
    t = time.perf_counter()
    try:
        for start in range(0, n, b):
            part = order[start:start + b]
            enc = tok.encode_batch([(query, passages[i] or "空") for i in part])
            ids = np.array([e.ids for e in enc], dtype=np.int64)
            am = np.array([e.attention_mask for e in enc], dtype=np.int64)
            out = sess.run(None, {"input_ids": ids, "attention_mask": am})[0].reshape(-1)
            for j, idx in enumerate(part):
                scores[idx] = float(out[j])
        err = None
    except Exception as exc:  # noqa: BLE001 - 半途失败就整批改 None，让调用方干净降级
        scores = [None] * n
        err = "{0}: {1}".format(type(exc).__name__, exc)
    return {"scores": scores, "wall_ms": round((time.perf_counter() - t) * 1000.0, 2),
            "load_ms": st.get("load_ms", 0.0), "error": err, "batched": True}


def softmax_probs(scores: Sequence[Optional[float]]) -> List[float]:
    """池内重排 logits 的 softmax（temperature＝1，**不做任何缩放**），只吃非 None 项。

    `p1 = max(本函数)`——两者必须出自同一实现，否则"最大值"与"逐条概率"会因舍入/过滤口径不同而分叉。
    返回序＝入参里非 None 项的出现序（调用方按 `chunk_id` 对齐，不按下标）。
    """
    vals = [float(s) for s in scores if s is not None]
    if not vals:
        return []
    m = max(vals)
    exps = [math.exp(v - m) for v in vals]      # 先减最大值：分数含 900 量级时 math.exp 会溢出
    tot = sum(exps)
    if tot <= 0:
        return []
    return [e / tot for e in exps]


def logit_stats(scores: Sequence[Optional[float]]) -> Dict[str, Optional[float]]:
    """池内 logits 的四分位摘要，**只进 `usage` 作分布漂移监控**（AGENTS §6：分数不许带绝对语义，
    一律不许渲染成"相关度百分比"）。换库／换 embedding／换 reranker 都会让 `p1` 阈值失效，
    而这四个量就是"同一把尺还准不准"的早期信号——中位整体上移＝量纲变了，std 塌缩＝区分度没了。
    """
    vals = sorted(float(s) for s in scores if s is not None)
    if not vals:
        return {"rr_logit_min": None, "rr_logit_median": None, "rr_logit_max": None,
                "rr_logit_std": None}
    n = len(vals)
    med = (vals[n // 2] if n % 2 else 0.5 * (vals[n // 2 - 1] + vals[n // 2]))
    mu = sum(vals) / n
    std = math.sqrt(sum((v - mu) ** 2 for v in vals) / n)   # 总体标准差（池就是全集，不做无偏修正）
    return {"rr_logit_min": round(vals[0], 6), "rr_logit_median": round(med, 6),
            "rr_logit_max": round(vals[-1], 6), "rr_logit_std": round(std, 6)}


def prune(selected: List[Dict[str, Any]], floor=None, min_keep=None) -> Dict[str, Any]:
    """按题内 softmax 概率 `p_i` 丢掉低证据段（C-8 第 2 项），**默认关**（`RERANK_PRUNE_ENABLED=False`）。

    两条口径是硬的：
    1. **安全阀**：丢完不足 `min_keep` 段 ⇒ 按 `p_i` 从高到低**强行补回**到 `min_keep`。医疗场景
       "宁可多给噪声、不可漏关键证据"，所以这个键不是装饰——总汇报者离线数：floor=0.01 单独用＝
       平均 9.98 段／可及 483，加 `min_keep=8`＝11.07 段／可及 **484**（兜底在 **23.4%** 的题上触发，
       只兜回 1 题）。
    2. **注入序不许变**：保留段仍按 RRF 名次（`rrf_rank`）排，补回的段插回它原来的名次位置，
       免得修剪顺手改掉 prompt 编号与 `citations[].rank` 的语义。
    返回 `{"kept": [...], "diag": {"floor","min_keep","dropped","backfilled","fired","kept_n"}}`。
    """
    fl = float(config.RERANK_PRUNE_FLOOR if floor is None else floor)
    mk = int(config.RERANK_PRUNE_MIN_KEEP if min_keep is None else min_keep)
    if not selected:
        return {"kept": [], "diag": {"floor": fl, "min_keep": mk, "dropped": 0,
                                     "backfilled": 0, "fired": False, "kept_n": 0}}
    keep = []  # type: List[Dict[str, Any]]
    dropped = []  # type: List[Dict[str, Any]]
    for it in selected:
        pv = it.get("p_i")
        # 拿不到概率的段一律**保留**：修剪是为了去噪，不能变成随机丢证据。
        (keep if isinstance(pv, (int, float)) and pv >= fl else dropped).append(it)
    backfilled = 0
    fired = False
    if mk > 0 and len(keep) < mk:
        fired = True
        extra = sorted(dropped, key=lambda x: -(x.get("p_i") or 0.0))[:mk - len(keep)]
        backfilled = len(extra)
        keep = keep + extra
    keep.sort(key=lambda x: int(x.get("rrf_rank") or 10 ** 6))   # 回到 RRF 名次序（补回的段插回原位）
    for pos, it in enumerate(keep, 1):
        it["rank"] = pos                                        # 注入序＝prompt 编号＝citations[].rank
    return {"kept": keep,
            "diag": {"floor": fl, "min_keep": mk, "dropped": len(selected) - len(keep) + backfilled,
                     "backfilled": backfilled, "fired": fired, "kept_n": len(keep)}}


def p1_of(scores: Sequence[Optional[float]]) -> Optional[float]:
    """`p1 = softmax(池内重排分).max()`（temperature＝1，**不做任何缩放**）。

    与 `pool_depth_sweep.py:p1()`／`three_path_probe.py:p1()` 逐式一致（实现已换成复用
    `softmax_probs()`，保证"最大值"与修剪层用的逐条 `p_i` 出自同一次计算，不会因过滤口径分叉）。
    注意它的两个性质：分母项数＝**参与打分的候选数** ⇒ 绑池深；分数会随批形漂移 ⇒ 绑批形
    （见模块文档串）。空/全 None 返回 None（调用方按"没判成"处理，不许把它读成 0 分）。
    """
    probs = softmax_probs(scores)
    if not probs:
        return None
    return max(probs)


def fuse(cos_rows: Sequence[Dict[str, Any]], scores: Sequence[Optional[float]],
         k=None, slots=None) -> Dict[str, Any]:
    """RRF 融合：`score = 1/(k+cos_rank) + 1/(k+rr_rank)`，取前 `slots` 槽。

    - **名次＝各自排序里的位置（1 起）**，不是池内下标。写成下标会**静默退化成纯余弦**——
      判据＝结果与 cos-前 slots 重叠 slots/slots 且命中逐题全同（总汇报者在探针里踩过这个坑）。
    - 只有**真被打分**的候选进融合；未打分的尾部直接排除，**不给默认名次**（给了就等于替它编排名）。
    - 同分时按余弦序稳定排序（显式二级键，见下面 `fused.sort` 的注释）。
    - 返回 `{"selected": [...], "diag": {...}}`；selected 里每条追加
      `cos_rank / rr_rank / rrf_score / rrf_rank / p_i`。`rank` 字段留给注入序（不动既有语义）；
      `p_i`＝该段在**池内**的 softmax 概率，C-8 修剪层 `prune()` 用它，`citations_of()` 不会带它进返回体。
    """
    kk = int(config.ANSWER_RRF_K if k is None else k)
    total = int(config.ANSWER_RRF_SLOTS if slots is None else slots)
    scored = []  # type: List[Tuple[int, Dict[str, Any], float]]
    for i, row in enumerate(cos_rows):
        s = scores[i] if i < len(scores) else None
        if s is None:
            continue
        scored.append((i, row, float(s)))
    by_rr = sorted(range(len(scored)), key=lambda j: -scored[j][2])
    rr_rank = {}  # type: Dict[int, int]
    for pos, j in enumerate(by_rr, 1):
        rr_rank[scored[j][0]] = pos
    # 逐条 softmax 概率：修剪层要的是每个候选自己的 `p_i`，不是只有最大值 `p1`。
    # 分母＝**全部被打分的候选**（不是 slots），所以它与 `p1_of(scores)` 同一把尺。
    probs = softmax_probs([sc for _, _, sc in scored])
    fused = []  # type: List[Any]
    for j, (i, row, sc) in enumerate(scored):
        cr = i + 1                      # 余弦名次：入参序就是余弦升序，1 起
        rr = rr_rank[i]                 # 重排名次：按分数降序，1 起
        val = 1.0 / (kk + cr) + 1.0 / (kk + rr)
        fused.append((val, cr, rr, row, probs[j] if j < len(probs) else None))
    # 同分**显式**破平（二级键＝余弦名次），不靠"`sorted` 稳定＋入参已按余弦序"这种隐式约定：
    # 结果与总汇报者 `rrf_full.py` 的"按 dict 插入序（＝余弦序）稳定排序"逐题等价，但从今往后
    # 任何改动（换容器、加预筛、换排序库）都不会悄悄改掉第 25 槽归谁。
    # 实测（c6_accept 的 qid 98 复盘）：她与我的 `sel` 差一条**不是破平不确定**，而是我这边的
    # `b1_rows.jsonl` 把分数 round 到 4 位——两条候选舍入后同为 0.0012、真值有高低 ⇒ 名次互换后
    # 第 25/26 槽翻转。把这对同分的名次换回来即可 100% 复现 stored ⇒ `fuse()` 本身是确定的。
    fused.sort(key=lambda x: (-x[0], x[1]))   # (融合分, 余弦名次)
    selected = []  # type: List[Dict[str, Any]]
    for pos, (val, cr, rr, row, p_i) in enumerate(fused[:total], 1):
        item = dict(row)
        item["cos_rank"] = cr
        item["rr_rank"] = rr
        item["rrf_score"] = val           # 不四舍五入：这是内部量，round 会让离线对表差出 1e-9
        item["rrf_rank"] = pos
        item["p_i"] = p_i                 # 题内 softmax 概率（修剪层用；不进 citations）
        item["rank"] = pos              # 注入序＝prompt 编号＝citations[].rank，语义不变
        selected.append(item)
    cos_only = [str(r.get("pid")) for r in list(cos_rows)[:total]]
    sel_pids = [str(r.get("pid")) for r in selected]
    return {"selected": selected,
            "diag": {"k": kk, "slots": total, "pool_in": len(cos_rows), "scored": len(scored),
                     "excluded_unscored": len(cos_rows) - len(scored),
                     "selected_n": len(selected),
                     "cos_overlap": sum(1 for p in sel_pids if p in cos_only),
                     "cos_only_n": len(cos_only)}}