"""进程内 dense 向量后端（M6e 运行态 dense/hybrid 开通）。

诚实边界（2026-11-27 记录；2026-11-30 M10.1 更新）：
- 向量缓存（npy 矩阵 + chunk_id 顺序表）必须与 chunk 重建严格对齐，不一致即拒载
  （fail-closed），绝不做顺序猜测对齐；M10.1 起额外允许**精确前缀对齐**（缓存序 ==
  当前语料序的前缀，确定性子集关系而非猜测），缓存外增量仅词法可见并如实注记；
- M10.1 运行态增量扩展 `append`（IKB_DENSE_AUTO_REBUILD opt-in）：commit 时现算增量
  向量并入矩阵并原子续写回缓存；**多实例共享同一缓存文件时仅允许单实例开启**（无锁，
  并发写缓存 = 未定义行为）；扩展开启与否恒有如实注记（不静默）；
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
    """chunk_id 顺序 × 归一化矩阵的进程内余弦检索；只读检索 + M10.1 运行态 append（opt-in）。"""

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

    @property
    def chunk_ids(self) -> list[str]:
        """当前全序 id（M10.1 增量重建/持久化用；返回副本防误改）。"""
        return list(self._ids)

    def append(self, chunk_ids: Sequence[str], rows: "np.ndarray",
               sensitivity_by_chunk: dict[str, str]) -> int:
        """运行态增量扩展（M10.1，与 chunker 重建全序对齐由调用方保证）。

        id 追加 + 归一化行并入矩阵；维度不符 → BackendUnsupported（fail-closed，
        不做维度猜测对齐）。M10.2 幂等：已存在的 chunk_id（同文重复 commit）
        跳过不对（避免缓存重复条目破坏重启全序对齐）；返回扩展后的总 chunk 数。
        """
        rows = np.asarray(rows, dtype=np.float32)
        if rows.shape[0] != len(chunk_ids):
            raise ValueError(
                f"dense append misaligned: {len(chunk_ids)} ids vs {rows.shape[0]} rows")
        if rows.shape[0] == 0:
            return len(self._ids)
        if rows.shape[1] != self._m.shape[1]:
            raise BackendUnsupported(
                f"vector dim mismatch: append {rows.shape[1]} vs index {self._m.shape[1]}")
        have = set(self._ids)
        pairs = [(cid, r) for cid, r in zip(chunk_ids, rows) if cid not in have]
        self._sens.update(sensitivity_by_chunk)
        if not pairs:
            return len(self._ids)
        self._ids.extend(cid for cid, _ in pairs)
        new_rows = np.asarray([r for _, r in pairs], dtype=np.float32)
        n = np.linalg.norm(new_rows, axis=1, keepdims=True)
        n[n == 0] = 1.0
        self._m = np.vstack([self._m, new_rows / n])
        return len(self._ids)

    def contains(self, chunk_id: str) -> bool:
        return chunk_id in set(self._ids)

    def export_cache(self) -> tuple[list[str], "np.ndarray"]:
        """导出当前 (id 全序, 归一化矩阵副本)——M10.1 增量扩展后原子持久化回缓存文件。"""
        return list(self._ids), self._m.copy()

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
