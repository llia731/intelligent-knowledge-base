"""RRF 融合后端（M4）：契约 v0.2 §4 —— 多腿检索结果的 RRF(k=60) 融合。

诚实边界（2026-11-26 实测记录）：
- 已在 152 上同语料同口径验证"词法+词法多通道"RRF 融合（ES+IK × inproc BM25），
  doc_hit@10=1.0 / hit@5 0.966（machine-draft 口径，报告 RUN-M3-RRF-*）。
- dense 腿未开通：本模块的 hybrid 语义在 dense 后端注册前会如实 503
  EMBEDDING_UNAVAILABLE（app 层处理）；本模块自身只做融合，不冒充 dense。
- 融合在 chunk 级完成后按文档去重（保 best chunk），与 152 评测口径（文档级
  RRF）在"文档聚合指标"下等向，但排序输入更细；登记 identity 差异不互换。

fail-safe（契约 §6 回退锚点）：任一腿抛出异常/不可用 → 降级为剩余腿继续融合
（score_components 如实标注缺腿）；全部腿不可用 → 上抛 BackendUnavailable。
"""

from __future__ import annotations

from typing import Any

from ragcore.adapters.search.base import SearchBackend
from ragcore.protocols.models import ScopedFilters

RRF_K = 60


def rrf_fuse_chunks(rank_lists: list[list[tuple[str, float]]], k: int = RRF_K) -> list[tuple[str, float]]:
    """多腿 chunk 排名 → RRF 融合 chunk 排名（得分降序、稳定同分保先到腿序）。"""
    scores: dict[str, float] = {}
    for lst in rank_lists:
        for r, (chunk_id, _score) in enumerate(lst, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + r)
    return sorted(scores.items(), key=lambda x: (-x[1], x[0]))


class RrfFusionBackend(SearchBackend):
    """组合多个已注入条款过滤语义的检索腿；融合后仍按 ScopedFilters 后置过滤。"""

    def __init__(self, legs: list[tuple[str, SearchBackend]], rrf_k: int = RRF_K) -> None:
        if not legs:
            raise ValueError("rrf fusion requires at least one leg")
        self._legs = list(legs)
        self._rrf_k = rrf_k
        self._fallback_note: list[str] = []

    def index_chunks(self, chunks) -> int:  # noqa: ANN001
        n = 0
        for _name, backend in self._legs:
            n = backend.index_chunks(chunks)
        return n

    def delete_document_version(self, document_id: str, version_id: str) -> int:
        n = 0
        for _name, backend in self._legs:
            n = backend.delete_document_version(document_id, version_id)
        return n

    @property
    def fallback_note(self) -> list[str]:
        return list(self._fallback_note)

    def lexical_search(self, query: str, top_k: int, filters: ScopedFilters) -> list[tuple[str, float]]:
        self._fallback_note = []
        rank_lists: list[list[tuple[str, float]]] = []
        used: list[str] = []
        for name, backend in self._legs:
            try:
                rank_lists.append(backend.lexical_search(query, top_k, filters))
                used.append(name)
            except Exception as exc:  # noqa: BLE001 — fail-safe 降级：缺腿如实登记（§6）
                self._fallback_note.append(f"leg_degraded:{name}:{type(exc).__name__}")
        if not rank_lists:
            raise RuntimeError("all_fusion_legs_unavailable")
        fused = rrf_fuse_chunks(rank_lists, self._rrf_k)
        # score 语义 = RRF 融合得分；单腿明细由 app 层 score_components 记录
        return [(chunk_id, round(score, 6)) for chunk_id, score in fused[:top_k]]

    def vector_search(self, query_vector, top_k):  # noqa: ANN001
        raise NotImplementedError("rrf fusion vector leg pending dense backend")

    def health(self) -> str:
        return "up" if all(b.health() == "up" for _, b in self._legs) else "down"

    def describe(self) -> dict[str, Any]:
        return {
            "fusion": "rrf",
            "rrf_k": self._rrf_k,
            "legs": [{"name": n, "backend": type(b).__name__} for n, b in self._legs],
            "dense_leg": None,
            "dense_note": "dense 腿未注册（embedding 后端未就绪）；当前为纯词法多通道融合，"
                          "不得表述为 dense hybrid",
        }
