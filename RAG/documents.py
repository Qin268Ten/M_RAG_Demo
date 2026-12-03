"""语料解析（区域 C 内部模块）：把 `data/raw/` 里的 TSV passage 读成一行一个 chunk。

口径出处＝AGENTS.md 第 5.4 节：**不切块**（passage 本身就是上游切好的段落），
`chunk_id` 用 `doc_id:pid` 而不是 `doc_id:seq`（pid 是与 qrels 对齐做检索评测的唯一钥匙）。
格式依据＝2026-12-01 逐行实测：UTF-8 无 BOM、每行恰好 2 列 `pid<TAB>text`、**无嵌入换行**
→ 行式读取安全，不必引入 csv 解析库，也不需要任何新增依赖。

本模块**只读**：绝不对 `data/raw/` 做写入、删除或改名（5.3 规定该目录属用户资产）。
"""
from __future__ import annotations

import hashlib
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from . import config

TAB = "\t"


class CorpusError(ValueError):
    """文件完全不符合 5.4 声明的 passage-TSV 形态（一列都没读出来）。"""


def iso_utc(epoch: Optional[float] = None) -> str:
    """统一时间戳格式：UTC、秒级、带 Z。JSONL 要能逐行 diff，就不能带本地时区与毫秒。"""
    if epoch is None:
        epoch = time.time()
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_of(path: Path, block: int = 1 << 20) -> str:
    """流式算文件 sha256，不把 3.5 MB（将来可能是几百 MB）整个读进内存。"""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(block), b""):
            h.update(chunk)
    return h.hexdigest()


def doc_id_of(sha256_hex: str) -> str:
    return sha256_hex[: config.DOC_ID_LEN]


def mime_of(path: Path) -> str:
    return config.MIME_BY_SUFFIX.get(path.suffix.lower(), "text/plain")


def describe(path: Path, root: Optional[Path] = None) -> Dict[str, Any]:
    """documents.jsonl 需要的前半段字段（n_chunks / embedded_at 等由 api.ingest() 补）。"""
    root = root or config.ROOT
    st = path.stat()
    sha = sha256_of(path)
    try:
        rel = path.relative_to(root).as_posix()
    except ValueError:  # 不在仓库内（临时目录冒烟测试会走到这里）
        rel = str(path).replace("\\", "/")
    info = {
        "doc_id": doc_id_of(sha),
        "path": rel,
        "name": path.name,
        "bytes": st.st_size,
        "sha256": sha,
        "mtime": iso_utc(st.st_mtime),
        "mime": mime_of(path),
    }  # type: Dict[str, Any]
    return info


class Passage(object):
    """一行 passage。text 是**原文照存**的字符串（不清洗、不二次截断、不补省略号）。"""

    __slots__ = ("pid", "text", "seq", "char_start", "char_end")

    def __init__(self, pid, text, seq, char_start, char_end):
        # type: (str, str, int, int, int) -> None
        self.pid = pid
        self.text = text
        self.seq = seq
        self.char_start = char_start
        self.char_end = char_end

    def __repr__(self) -> str:
        return "Passage(pid={0!r}, text_len={1}, seq={2})".format(self.pid, len(self.text), self.seq)


def user_files(folder: Path) -> List[Path]:
    """目录里的真实用户文件：忽略隐藏文件与占位的 NOTE.TXT（与 `api._user_files` 同判据）。

    放在这里是因为"什么算语料"属本模块口径：`api.health()` 数文件、`ingest` 挑入库对象,
    两边必须用同一把尺，否则 `/api/health` 的 `raw_documents` 和实际入库数会打架。
    """
    p = Path(folder)
    if not p.exists():
        return []
    return [f for f in p.iterdir()
            if f.is_file() and not f.name.startswith(".") and f.name.upper() != "NOTE.TXT"]


def iter_batches(gen, size: int):
    """把迭代器切成 ≤size 的批（生成器，**全链路唯一的内存驻留点**）。

    旧实现是 `list(iter_passages(...))` 一次物化整个文件，96 万行就是几百 MB；
    流式改造后只有"当前批"活着，所以峰值与总行数无关。
    """
    if size <= 0:
        raise ValueError("batch size must be > 0")
    buf = []
    for item in gen:
        buf.append(item)
        if len(buf) >= size:
            yield buf
            buf = []
    if buf:
        yield buf


def new_stats() -> Dict[str, int]:
    return {
        "lines": 0,
        "kept": 0,
        "bad_columns": 0,
        "empty_text": 0,
        "dup_pid": 0,
        "blank_line": 0,
        "over_limit": 0,
        "offset_skipped": 0,   # 2026-12-01 C-3：被 skip 窗口跳过的"本可入库"行数（分段续跑用）
        "stopped_early": 0,    # 1＝窗口取满就停了读文件，于是 lines/over_limit 只是窗口内的计数
    }


def iter_passages(
    path: Path,
    limit: Optional[int] = None,
    stats: Optional[Dict[str, int]] = None,
    skip: int = 0,
    stop_after_window: bool = False,
) -> Iterator["Passage"]:
    """流式产出一行一个 Passage；`stats` 传字典就顺带把计数写回去（便于如实回报）。

    char_start / char_end ＝ passage 文本在**源文件解码后整串**里的字符偏移（左闭右开），
    所以 回查原文 ＝ `全文件文本[char_start:char_end]`，与 Chroma 里存的 documents 互为校验。
    seq 从 0 开始、只在**实际保留**的行之间递增（被跳过的坏行不占号，避免评测侧误读）。

    分段（2026-12-01 任务 C-3，为 96 万条全量入库服务）：
    - `skip=N` ＝ 跳过前 N 条**实际保留**的行。跳过的行**照常前进** `offset`（字符偏移）与
      `seq`，所以 `seq` 永远是"该行为整份文件里的第几个保留行"，与不分段跑逐字一致——
      分段只改变"这次吐哪些行"，不改变任何一行的 `pid/seq/char_start/char_end`。
      这是分段可续跑、且切片拼起来等于一次性跑完的前提。
    - 吐出的行数是 `limit`（窗口长度），判定式 `skip <= seq < skip+limit`。
    - `stop_after_window=True` 时窗口取满就 `break`，不再把 350 MB 读完（分段跑省的是扫描时间）。
      代价：`lines` / `over_limit` 变成"窗口内计数"，所以本函数会置 `stopped_early=1`，
      调用方必须把它报出去——不报就是把部分扫描说成全文件统计。
      **默认 False**＝保持旧行为（扫完全文件、统计是全文件的），`limit` 单独用的老调用点不变。
    - `seen`（pid 去重集合）是**每次调用一个**，即"本窗口内去重"。跨段重复靠 `chunk_id`
      主键 + `upsert` 挡住，不靠这把 set；口径写进 ingest 的回报（corpus 的 pid 全局唯一，
      见 AGENTS.md 5.4），别把 per-window 的 `dup_pid` 当全库唯一性证明。
    """
    if stats is None:
        stats = new_stats()
    seen = set()  # type: set
    offset = 0
    seq = 0
    emitted = 0
    stop = skip + int(limit) if limit is not None else None
    with path.open("r", encoding="utf-8", newline="") as fh:
        for raw in fh:
            stats["lines"] += 1
            width = len(raw)
            tab = raw.find(TAB)
            if tab < 0 or raw.count(TAB, tab + 1) > 0:
                # 0 列（空行）或 ≥3 列：都不符合 5.4 的"恰好 2 列"，计数后跳过，不猜哪列是正文
                if not raw.strip():
                    stats["blank_line"] += 1
                else:
                    stats["bad_columns"] += 1
                offset += width
                continue
            pid = raw[:tab].strip()
            body = raw[tab + 1:]
            text = body.rstrip("\r\n")
            if not pid:
                stats["bad_columns"] += 1
                offset += width
                continue
            if not text.strip():
                stats["empty_text"] += 1
                offset += width
                continue
            if pid in seen:
                # pid 重复会让 chunk_id 撞车（Chroma 的 add 对同 id 是覆盖），必须跳过而不是静默合并
                stats["dup_pid"] += 1
                offset += width
                continue
            seen.add(pid)
            char_start = offset + tab + 1
            this_seq = seq
            seq += 1                      # seq 在"保留行"空间里无条件前进（跳过的也占号）
            if this_seq < skip:
                stats["offset_skipped"] += 1
                offset += width
                continue
            if stop is not None and this_seq >= stop:
                stats["over_limit"] += 1
                if stop_after_window:
                    stats["stopped_early"] = 1
                    offset += width
                    break
                offset += width
                continue
            stats["kept"] += 1
            emitted += 1
            yield Passage(pid, text, this_seq, char_start, char_start + len(text))
            offset += width
    if emitted == 0 and seq > 0:
        raise CorpusError(
            "{0} 有 {1} 个保留行，但 skip={2}/limit={3} 的窗口里一行都没有——窗口落在文件之外".format(
                path.name, seq, skip, limit))
    if seq == 0:
        raise CorpusError(
            "{0} 一行 passage 都没读出来（lines={1}, bad_columns={2}, empty_text={3}）— "
            "不是 5.4 声明的 pid<TAB>text 形态".format(path.name, stats["lines"], stats["bad_columns"], stats["empty_text"])
        )
