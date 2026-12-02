"""生成并发预算（C1 运营件，opt-in）。

背景（2026-12-01 实测）：内网网关是问答链唯一共享瓶颈（GLM ≈12.5s、qwen ≈2.3s
端到端），且生成调用此前为事件循环内联阻塞——单实例一次生成期间，该实例全部
请求（含 health/检索）排队硬等。本件两动作：①QA 生成调用移出事件循环（行为
保持）；②生成并发预算（本模块）。

语义（与重排腿/ingest commit 同一 opt-in 开关惯例）：
- IKB_GEN_MAX_CONCURRENCY 未配置 → 预算 disabled，行为与历史版本逐位一致；
- 配置为正整数 N → 进程内信号量闸住**生成 chat 调用**（不含 embed/rerank——
  这两类是检索链的短调用，纳入预算反而饿死检索；口径见设计文档）；
- 超预算 = 快速拒绝（不排队不假等待）：GeneratorBusy → app 层映射 503
  GENERATOR_BUSY（retriable=true）；"忙"与"不可用"如实区分，不混用；
- 计数（active/rejected_total）线程安全，仅供 health/遥测如实展示；
- env 配置非法 → status="error" 如实不生效，不猜测（不静默取默认值）；
- 实例级语义：每实例独立闸，全链上限 = Σ(实例 N)，多实例扩容按实例预算线性叠加。
"""

from __future__ import annotations

import os
import threading
from contextlib import contextmanager
from typing import Iterator, Optional

BUDGET_ENV = "IKB_GEN_MAX_CONCURRENCY"


class GeneratorBusy(Exception):
    """生成并发预算已满（快速拒绝；非网关故障，勿与 GatewayUnavailable 混淆）。"""


class GenerationBudget:
    """进程内生成并发闸（无跨进程语义——cap 为实例级，多实例独立计数）。"""

    def __init__(self, max_concurrency: Optional[int]) -> None:
        self._max = max_concurrency
        self._sem: Optional[threading.BoundedSemaphore] = None
        self._lock = threading.Lock()
        self._active = 0
        self._rejected_total = 0
        self.error: Optional[str] = None
        if max_concurrency is not None:
            if max_concurrency < 1:
                self.error = f"{BUDGET_ENV} 必须 ≥1（实得 {max_concurrency}）；预算未生效"
            else:
                self._sem = threading.BoundedSemaphore(max_concurrency)

    @classmethod
    def from_env(cls, environ: Optional[dict] = None) -> "GenerationBudget":
        env = os.environ if environ is None else environ
        raw = str(env.get(BUDGET_ENV, "")).strip()
        if not raw:
            return cls(None)
        try:
            return cls(int(raw))
        except ValueError:
            budget = cls(None)
            budget.error = f"{BUDGET_ENV}={raw!r} 非正整数；预算未生效（fail-closed 不猜测）"
            return budget

    @property
    def enabled(self) -> bool:
        return self._sem is not None

    def _release(self) -> None:
        with self._lock:
            self._active -= 1
        self._sem.release()

    @contextmanager
    def slot(self) -> Iterator[None]:
        """取一个生成名额；未启用时零开销直通（行为与历史版本逐位一致）。

        正常退出/异常退出/取消统一经 finally 释放；未启用路径不触碰任何计数。
        """
        if self._sem is None:
            yield  # disabled：不设闸不计数
            return
        if not self._sem.acquire(blocking=False):
            with self._lock:
                self._rejected_total += 1
            raise GeneratorBusy(f"生成并发已达预算上限（{self._max}）；可稍后重试")
        with self._lock:
            self._active += 1
        try:
            yield
        finally:
            self._release()

    def status(self) -> dict:
        with self._lock:
            active, rejected = self._active, self._rejected_total
        return {"enabled": self.enabled,
                "max": self._max if self.enabled else None,
                "active": active,
                "rejected_total": rejected if self.enabled else None,
                "error": self.error}
