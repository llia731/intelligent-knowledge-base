"""运行遥测（M10 工作包3）：最小 JSONL 事件出口——在线运营数据，**不作质量声称**。

定位与边界（与离线质量评测的分界线）：
- 离线 golden 评测（run_sweep + 固定语料快照）是"检索/回答质量"的唯一依据；
  在线遥测回答的是"运营用了多少/多快/拒答率/证据命中"，**没有 ground truth**，
  不得从遥测数据推导质量结论（写进 README 与阶段记录）。
- 数据最小化：**不落 query 原文**（只落 sha16 哈希）、不落 scope 原文（只落哈希）、
  不落用户标识；hit doc ids 属内部审计需要，取前若干条。
- 事件命名按 OTel 语义约定（resource/event/attribute 风格的扁平键），将来如需接入
  追溯平台，导出格式已兼容，不被任何厂商锁定。
- 落点：JSONL 按日滚动（telemetry-YYYYMMDD.jsonl）；写入 best-effort——遥测是观测面
  而非能力面，写失败不得影响检索/QA 主流程（sink 状态如实进 health notes）。
- 开关：IKB_EVAL_TELEMETRY=<目录> 显式 opt-in；未配置 = disabled（与 rerank /
  ingestion commit 同一"开关式 API 行为"惯例）。
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Optional

TELEMETRY_ENV = "IKB_EVAL_TELEMETRY"


def sha16(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]


class TelemetrySink:
    """按日滚动的 JSONL 追加写入器（best-effort，失败只改自身状态，不上抛）。"""

    def __init__(self, base_dir: Optional[str]) -> None:
        self.base = Path(base_dir) if base_dir else None
        self.status = "disabled" if not base_dir else "ready"
        self.reason: Optional[str] = None
        self.lines = 0

    def emit(self, event: str, attrs: dict) -> bool:
        if self.base is None:
            return False
        try:
            self.base.mkdir(parents=True, exist_ok=True)
            day = time.strftime("%Y%m%d", time.gmtime())
            path = self.base / f"telemetry-{day}.jsonl"
            record = {"ts_ms": int(time.time() * 1000), "event": event, **attrs}
            with path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
            self.lines += 1
            return True
        except Exception as exc:  # noqa: BLE001 — 观测面故障不影响能力面（如实降状态）
            self.status = "error"
            self.reason = f"telemetry write failed: {exc}"
            return False

    def describe(self) -> dict:
        return {"status": self.status, "base_dir": str(self.base) if self.base else None,
                "reason": self.reason, "lines_written": self.lines}
