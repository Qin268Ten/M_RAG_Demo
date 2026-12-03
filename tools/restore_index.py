#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""演示库恢复器（总汇报者 `5e024a9a` 区，tools/）：把随仓库分发的 1 万条演示索引放回 `data/`。

为什么需要它（12-03 实测的下载者路径）：新 clone 的仓库里 **没有** `data/index` 与 `data/meta`
（AGENTS 5.3：那是可再生产物，且 6.2 GB 的现役库根本进不了 git——GitHub 单文件 >100 MiB 直接拒收，
而 `data/index/93c5b2fd…/data_level0.bin` 实测 3,879 MB）。所以要么自己从天池语料建 5 小时库，
要么用这个脚本解出我们预先打好的**演示库**（1 万条，49.93 MiB，见 `dist/DEMO_PACK.md`）。

它刻意做三件保守的事：

1. **先校验 sha256 再解压**（哈希在 `PACK_SHA256` 常量里，与 `dist/DEMO_PACK.md` 逐字一致）。
   校验不过就中止——压缩包在传输/换行转换里坏掉是常见事故，而坏 Chroma 库是**静默**的。
2. **绝不覆盖已有库**：`data/index` 或 `data/meta` 非空即中止并说明后果。判据看的是"有没有产物"，
   不是"产物对不对"——因为在这台开发机上那是 96 万条现役库，误删一次要重跑 5 h 03 min。
   真要覆盖必须显式 `--force`。
3. **不解来路不明的路径**：成员名含绝对路径或 `..` 直接中止（tar 解压逃逸是标准坑）。

`--verify` 会另起一个进程（不污染本进程 env），用 `RAG_DEMO_INDEX_DIR` / `RAG_DEMO_META_DIR` /
`RAG_DEMO_COLLECTION` 指向刚解出来的目录，跑一次 `health()` 与 `search()` 打印条数——
这是"下载者第一条命令能不能成"的直接证据，不是文档推测。

⚠ 演示库的两个已知限制（写在这里是因为脚本输出里也要提醒）：
  · collection 名是 `medical_10k`，不是默认的 `medical_full` ⇒ 起服务必须带 `RAG_DEMO_COLLECTION=medical_10k`；
  · `build.json` 的 `partial=true`（1 万条 < 960,526 条）⇒ 页面上"部分索引"是**真话**，不是 bug。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "dist" / "medical_demo_10k.tar.gz"
PACK_SHA256 = "1da647e3e420e1728bfd50f2aadd15512df2ab40744300a78356a865869fc80f"
COLLECTION = "medical_10k"


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def non_empty(p: Path) -> bool:
    return p.exists() and any(p.iterdir())


def main() -> int:
    ap = argparse.ArgumentParser(description="解出随仓库分发的演示索引（1 万条 medical）")
    ap.add_argument("--pack", default=str(PACK))
    ap.add_argument("--root", default=str(ROOT), help="仓库根（默认由 __file__ 推导）")
    ap.add_argument("--force", action="store_true", help="允许覆盖已存在的 data/index 与 data/meta")
    ap.add_argument("--verify", action="store_true", help="解完后另起进程跑 health + search")
    ap.add_argument("--expect-sha256", default=PACK_SHA256)
    args = ap.parse_args()

    root = Path(args.root).resolve()
    pack = Path(args.pack).resolve()
    idx_dir = root / "data" / "index"
    meta_dir = root / "data" / "meta"

    if not pack.exists():
        print("FAIL 找不到演示包 {0}".format(pack))
        print("     它应该随仓库一起 clone 下来；若你改用 --pack 指别处，请同时核对哈希。")
        return 1

    print("包      : {0}（{1:.2f} MiB）".format(pack.name, pack.stat().st_size / 1048576.0))
    digest = sha256_of(pack)
    print("sha256  : {0}".format(digest))
    if args.expect_sha256 and digest.lower() != args.expect_sha256.lower():
        print("FAIL sha256 与仓库记录不一致（期望 {0}）。".format(args.expect_sha256))
        print("     别解压：Chroma 库损坏通常是静默的，解一半的库比没有库更危险。")
        return 1

    for target, label in ((idx_dir, "data/index"), (meta_dir, "data/meta")):
        if non_empty(target):
            if not args.force:
                print("FAIL {0} 已有产物（{1}）。".format(label, target))
                print("     本脚本会**整目录覆写**它。如果那是你自己建好的库，请先备份或换目录：")
                print("       环境变量 RAG_DEMO_INDEX_DIR / RAG_DEMO_META_DIR 可把库指到别处")
                print("     确认要覆盖再加 --force")
                return 1
            print("note: --force 已给出，覆盖 {0}".format(label))

    with tarfile.open(str(pack), "r:gz") as tf:
        members = tf.getmembers()
        for m in members:
            name = m.name.replace("\\", "/")
            if name.startswith("/") or ".." in name.split("/"):
                print("FAIL 包内出现不安全路径：{0}（绝对路径或含 ..），中止。".format(m.name))
                return 1
        idx_dir.mkdir(parents=True, exist_ok=True)
        meta_dir.mkdir(parents=True, exist_ok=True)
        for m in members:
            name = m.name.replace("\\", "/")
            if name in ("data", "data/index", "data/meta") or not name.startswith("data/"):
                continue
            rel = name.split("/", 1)[1]          # 去掉包内顶层 data/
            dst_base = idx_dir if rel.startswith("index/") else meta_dir if rel.startswith("meta/") else None
            if dst_base is None:
                continue                          # 只认 data/index 与 data/meta 两支
            sub = rel.split("/", 1)[1]
            target = dst_base / sub
            if m.isdir():
                target.mkdir(parents=True, exist_ok=True)
            elif m.issparse() or m.isfile():
                target.parent.mkdir(parents=True, exist_ok=True)
                src = tf.extractfile(m)
                if src is None:
                    continue
                target.write_bytes(src.read())
    print("解完    : {0} 个成员".format(len(members)))

    build = meta_dir / "build.json"
    if build.exists():
        info = json.loads(build.read_text(encoding="utf-8"))
        print("build   : collection={0} n_chunks={1} n_docs={2} partial={3} clean={4} contract={5}".format(
            info.get("collection"), info.get("n_chunks"), info.get("n_docs"),
            info.get("partial"), info.get("clean"), info.get("contract_version")))
        if info.get("partial"):
            print("note    : partial=true 是真话——这是 1 万条演示库，不是 96 万全量。")

    print("\n下一步（演示库的 collection 名不是默认值，必须带 env）：")
    print('  PowerShell : $env:RAG_DEMO_COLLECTION="{0}"; python Flask/app.py'.format(COLLECTION))
    print('  bash       : RAG_DEMO_COLLECTION={0} python Flask/app.py'.format(COLLECTION))
    print("  然后开 http://127.0.0.1:8090/ （Ollama 要先起着：/api/version 有响应）")

    if args.verify:
        env = dict(os.environ)
        env["RAG_DEMO_INDEX_DIR"] = str(idx_dir)
        env["RAG_DEMO_META_DIR"] = str(meta_dir)
        env["RAG_DEMO_COLLECTION"] = COLLECTION
        code = (
            "import sys; sys.path.insert(0, {0!r})\n"
            "from RAG import api\n"
            "h = api.health(); print('health ok=%s built=%s issues=%s' % (h['ok'], h['index']['built'], h['issues']))\n"
            "s = api.search('高血压怎么办', k=5)\n"
            "print('search ok=%s counts=%s top1_pid=%s' % (s.get('ok'), s.get('counts'), (s.get('results') or [{{}}])[0].get('pid')))\n"
        ).format(str(ROOT))
        r = subprocess.run([sys.executable, "-X", "utf8", "-c", code], env=env,
                           capture_output=True, text=True, encoding="utf-8")
        print("\n--- verify（子进程，真实打开库）---")
        print((r.stdout or "").strip())
        if r.returncode != 0:
            print("STDERR:", (r.stderr or "")[-600:])
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
