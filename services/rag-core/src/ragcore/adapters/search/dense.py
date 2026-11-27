"""进程内 dense 向量后端（M6e 运行态 dense/hybrid 开通）。

诚实边界（2026-11-27 记录）：
- 向量缓存（npy 矩阵 + chunk_id 顺序表）必须与 chunk 重建严格对齐，不一致即拒载
  （fail-closed），绝不做顺序猜测对齐；
- 查询向量由 app 层经 EmbeddingClient 现算（网关 fail-closed），后端只做余弦检索；
- ScopedFilters 沿用 M0 后置过滤语义（sensitivity_max；tags 为上层语义约束，
  与 inproc BM25 backend 同口径，如 tags 过滤生效一律 filter_pushdown="post_filter"）；
- 仅服务固定快照演示语料规模（<10k chunks）的内存矩阵（float32 归一化），
  不做 ANN/分片/训练；4071×1024 float32 ≈ 16MB。
"""

from __future__ import annotations

from typing import Sequence

import numpy as np

from ragcore.adapters.search.base import BackendUnsupported
from ragcore.protocols.models import ScopedFilters, SENSITIVITY_ORDER


class InprocVectorBackend:
    """chunk_id 顺序 × 归一化矩阵的进程内余弦检索；只读（写作由离线评测/装载管）。"""

    def __init__(self, chunk_ids: Sequence[str], matrix: "np.ndarray",
                 sensitivity_by_chunk: dict[str, str]) -> None:
        if len(chunk_ids) != matrix.shape[0]:
            raise ValueError(
                f"dense cache misaligned: {len(chunk_ids)} ids vs {matrix.shape[0]} rows")
        if matrix.ndim != 2 or matrix.shape[1] == 0:
            raise ValueError(f"dense cache invalid shape: {matrix.shape}")
        self._ids = list(chunk_ids)
        n = np.linalg.norm(matrix, axis=1, keepdims=True)
        n[n == 0] = 1.0
        self._m = np.asarray(matrix, dtype=np.float32) / n
        self._sens = dict(sensitivity_by_chunk)

    @property
    def dim(self) -> int:
        return int(self._m.shape[1])

    def vector_search(self, query_vector: Sequence[float], top_k: int,
                      filters: ScopedFilters) -> list[tuple[str, float]]:
        q = np.asarray(query_vector, dtype=np.float32)
        if q.shape[0] != self._m.shape[1]:
            raise BackendUnsupported(
                f"vector dim mismatch: query {q.shape[0]} vs index {self._m.shape[1]}")
        nq = float(np.linalg.norm(q))
        qn = q / nq if nq > 0 else q
        sims = self._m @ qn
        order = np.argsort(-sims)[: len(self._ids)]  # 全序，交由后置过滤截取
        max_sens = filters.sensitivity_max
        out: list[tuple[str, float]] = []
        for idx in order:
            cid = self._ids[idx]
            if max_sens is not None and SENSITIVITY_ORDER.get(self._sens.get(cid, ""), 0) > \
                    SENSITIVITY_ORDER.get(max_sens, 0):
                continue
            out.append((cid, float(sims[idx])))
            if len(out) >= top_k:
                break
        return out

    def health(self) -> str:
        return "up" if self._ids else "empty"

    def describe(self) -> dict[str, object]:
        return {"type": "inproc-cosine", "n_chunks": len(self._ids), "dim": self.dim}
