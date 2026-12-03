# 演示库快照（`medical_demo_10k.tar.gz`）

这是随仓库分发的一份**已建好的向量库**，让 `git clone` 之后不必先跑 5 小时建库就能看到真结果。
它不是完整知识库，也不承载本仓库对外引用的任何指标。

| 项 | 值 |
|---|---|
| 文件 | `dist/medical_demo_10k.tar.gz`（**49.93 MiB**） |
| SHA256 | `1da647e3e420e1728bfd50f2aadd15512df2ab40744300a78356a865869fc80f` |
| 内含 | `data/index/`（`chroma.sqlite3` ＋ collection `medical_10k` 的 live 段 `e8fefd0c-…`）与 `data/meta/`（`build.json` / `documents.jsonl` / `chunks.jsonl` / `chunks.sqlite3`）——解压后 67.5 MB ＋ 3.0 MB |
| 条目 | **10,000 条 passage × 1024 维**，`space=cosine`、`ef_search=400`、`ef_construction=100`、`max_neighbors=16` |
| `build.json` | `collection=medical_10k / n_chunks=10000 / n_docs=1 / partial=true / clean=false / contract_version=0.3.0` |
| 语料出处 | 天池数据集 **132745**（Multi-CPR，SIGIR 2022）`medical` 域 `corpus.tsv` 的**前 10,000 行原样**（未清洗、未截断）。详见 `data/datasets/SOURCE.txt` |

## 怎么装

```
python tools/restore_index.py --verify
```

脚本会先校验 SHA256（不过就中止——Chroma 库损坏通常是静默的），再解压到 `data/index` 与 `data/meta`。
**已有库不会被覆盖**：那两个目录非空时脚本直接退出，要覆盖必须显式 `--force`。

装完起服务要带上 collection 名（默认值是 96 万全量库的 `medical_full`）：

```
# PowerShell
$env:RAG_DEMO_COLLECTION="medical_10k"; python Flask/app.py
# bash
RAG_DEMO_COLLECTION=medical_10k python Flask/app.py
```

## 装完之后你会看到什么（12-03 在一台只有这一个库的进程里实测）

```
health  ok=true built=true issues=[]
search  ok=true counts={n_results: 5, deduped: 0, collection_count: 10000}  4.7 s（含 chromadb 懒加载）
answer  「糖尿病有什么症状」→ refused=false，p1=0.2260，答案带依据段落编号        10.4 s
```

## ⚠ 这个库不能用来读本项目的指标

1. **候选规模不同**：本仓库对外的检索指标是 **96 万候选**口径（dev 1,000 题 MRR@10 0.3372）。
   演示库只有 1 万候选，同一份 dev 题在它上面会得到高得多的命中率（历史上是 hit@10 74.70／MRR@10 0.6449）。
   **这两个数不可同列，也不可与论文比较**——这是 AGENTS.md 5.4 表第 11 条定下的口径规矩。
2. **拒答阈值全部绑在 96 万库上标定**：`p1 < 0.1573`、余弦粗闸 `top1 < 0.60`、降级提示 `top1 < 0.70`
   换 collection 即失效（换库＝换尺子，必须重标）。所以在这个库上看到的"拒/答"行为**只演示链路通不通**，
   不构成对拒答质量的任何说明。
3. `partial=true` 是**真话**不是 bug：`build.json` 里如实记着它只是全量的一部分，页面也会这么显示。

## ⚠ 许可：为什么打包索引等于打包语料

Chroma 的集合里**同时存了向量与原文**——`RAG/vectorstore.py:163` 调的是
`col.add(ids=…, embeddings=…, metadatas=…, documents=…)`，那 1 万段中文正文就躺在 `chroma.sqlite3` 里。
所以这个快照的实际再分发内容是「天池 Multi-CPR 的 10,000 条 passage 文本」，而不只是"我们算的向量"。
数据本身版权归原出处（阿里巴巴智能引擎事业部 / Multi-CPR 论文），本仓库对它的分发**只作研究演示用途**，
不主张任何权利。如果你认为这份快照不该随仓库分发，删掉 `dist/medical_demo_10k.tar.gz` 即可——
代码、文档与 `tools/restore_index.py` 都不依赖它存在，README 的「自建全量库」那条路照样走得通。

## 这个包是怎么做出来的（可复现）

```
# 1) 只取被 segments 表引用的 live 段（10k 目录里那个 37.83 MB 的 9e7b0039 是重建前的孤儿，已剔除）
python - <<'PY'
import sqlite3
con = sqlite3.connect("file:data/index_10k/chroma.sqlite3?mode=ro", uri=True)
print([r[0] for r in con.execute("select id from segments")])   # 只认这个清单里的目录
PY
# 2) 副本上做 VACUUM + 清掉纯运行日志表（acquire_write 61 行），实测 31.14 → 29.64 MB
#    ⚠ 只在副本上做；随后用 health/search/answer 三连验过库没坏，才敢打包
# 3) 用 RAG.chunksdb.build_from_jsonl 现场补出 chunks.sqlite3（10,000 行，1.09 MB）
#    ——没有它，每次检索都会多一条"退回整表载入"的 issue
# 4) tar -czf（成员路径统一以 data/ 开头）→ SHA256 写进 tools/restore_index.py 的常量
```
