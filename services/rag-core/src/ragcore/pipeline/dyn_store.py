"""增量装订台账（M10.1）：已 commit 文档的持久血缘，启动时确定性重放。

动机（诚实性缺口）：M10 闭环中 ES 词法腿写入是**持久**的，而内存 dyn 注册表重启即失；
无台账时重启后增量文档的 ES 命中会因 join 缺 metadata 被**静默丢弃**（检索面静默变小，
违反"不静默降级"纪律）。台账以 JSONL 逐次追加（每次成功 commit 一行，含正文与元数据），
启动重放使用与在线路径**同一个 chunker**（chunk id 由内容摘要确定性派生 → 与在线注册
逐字一致，零猜测对齐）；重放条数即修订推进序号（每次成功 commit 恰好推进一格）。

数据最小化说明：台账只存调用方主动提交的正文与元数据（等价于文档本体在服务端的
持久化副本，与 ES 索引中的 chunk 文本同级），**不含** scope/token/网络侧信息；
路径经 env 显式配置（缺省=不启用，此时保持 M7 内存语义并在健康注记如实说明）。

坏行处理：解析失败的行如实跳过并计入 `skipped`（不中断重放，不伪造成功）。
"""

from __future__ import annotations

import json
from pathlib import Path


class DynLedger:
    """按行追加的增量装订账本（append-only；重放幂等——同一 commit 重复追加会以行数计入修订序）。"""

    FILENAME = "dyn-ledger.jsonl"

    def __init__(self, base_dir: str | None) -> None:
        self.path: Path | None = (Path(base_dir) / self.FILENAME) if base_dir else None
        self.skipped = 0

    def append(self, record: dict) -> bool:
        if self.path is None:
            return False
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
        return True

    def load(self) -> list[dict]:
        if self.path is None or not self.path.exists():
            return []
        out: list[dict] = []
        for raw in self.path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
                if isinstance(rec, dict) and rec.get("document_id") and rec.get("text") is not None:
                    out.append(rec)
                else:
                    self.skipped += 1
            except (json.JSONDecodeError, TypeError):
                self.skipped += 1
        return out
