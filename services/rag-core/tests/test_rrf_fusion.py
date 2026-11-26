"""M4 RRF 融合后端单测：融合正确性、fail-safe 降级、空腿上抛、健康聚合。

正例腿 = 显式排名注入的 fake backend（不触网、不依赖 ES）；
负例腿 = 抛异常 backend（验证契约 §6 fail-safe 降级与如实登记）。
"""

from __future__ import annotations

import pytest

from ragcore.adapters.search.rrf_fusion import RRF_K, RrfFusionBackend, rrf_fuse_chunks


class _FakeLeg:
    def __init__(self, ranking: list[tuple[str, float]], fail: bool = False,
                 health: str = "up") -> None:
        self._ranking = ranking
        self._fail = fail
        self._health = health

    def index_chunks(self, chunks) -> int:  # noqa: ANN001
        return 0

    def delete_document_version(self, document_id: str, version_id: str) -> int:
        return 0

    def lexical_search(self, query: str, top_k: int, filters) -> list[tuple[str, float]]:  # noqa: ANN001
        if self._fail:
            raise RuntimeError("leg_down")
        return self._ranking[:top_k]

    def vector_search(self, query_vector, top_k):  # noqa: ANN001
        raise NotImplementedError

    def health(self) -> str:
        return self._health


def test_rrf_fuse_chunks_math_and_order() -> None:
    a = [("ck1", 9.0), ("ck2", 8.0)]
    b = [("ck2", 7.0), ("ck3", 6.0)]
    fused = rrf_fuse_chunks([a, b], k=RRF_K)
    scores = dict(fused)
    assert abs(scores["ck1"] - 1 / (RRF_K + 1)) < 1e-9
    assert abs(scores["ck2"] - (1 / (RRF_K + 2) + 1 / (RRF_K + 1))) < 1e-9
    assert abs(scores["ck3"] - 1 / (RRF_K + 2)) < 1e-9
    assert [cid for cid, _ in fused] == ["ck2", "ck1", "ck3"]  # ck2 双腿在列


def test_fusion_backend_merges_and_limits_top_k() -> None:
    a = _FakeLeg([("ck_a1", 5.0), ("ck_a2", 4.0), ("ck_a3", 3.0)])
    b = _FakeLeg([("ck_b1", 5.0), ("ck_a1", 4.5), ("ck_b2", 4.0)])
    fusion = RrfFusionBackend([("bm25", a), ("es", b)])
    out = fusion.lexical_search("q", top_k=3, filters=None)  # type: ignore[arg-type]
    # RRF：ck_a1=1/61+1/62 双腿第一；随后 ck_b1=1/61 > ck_a2=1/62
    assert [cid for cid, _ in out] == ["ck_a1", "ck_b1", "ck_a2"]
    assert len(out) == 3
    assert all(s > 0 for _, s in out)


def test_fusion_failsafe_degrades_with_note() -> None:
    a = _FakeLeg([("ck_a1", 5.0), ("ck_a2", 4.0)])
    broken = _FakeLeg([], fail=True)
    fusion = RrfFusionBackend([("bm25", a), ("es", broken)])
    out = fusion.lexical_search("q", top_k=2, filters=None)  # type: ignore[arg-type]
    assert [cid for cid, _ in out] == ["ck_a1", "ck_a2"]
    assert fusion.fallback_note and fusion.fallback_note[0].startswith("leg_degraded:es:")


def test_fusion_all_legs_down_raises() -> None:
    fusion = RrfFusionBackend([("bm25", _FakeLeg([], fail=True)),
                               ("es", _FakeLeg([], fail=True))])
    with pytest.raises(RuntimeError, match="all_fusion_legs_unavailable"):
        fusion.lexical_search("q", top_k=3, filters=None)  # type: ignore[arg-type]


def test_fusion_health_and_describe_honest() -> None:
    fusion = RrfFusionBackend([("bm25", _FakeLeg([], health="up")),
                               ("es", _FakeLeg([], health="down"))])
    assert fusion.health() == "down"
    d = fusion.describe()
    assert d["fusion"] == "rrf" and d["dense_leg"] is None
    assert "不得表述为 dense hybrid" in d["dense_note"]


def test_fusion_requires_legs() -> None:
    with pytest.raises(ValueError):
        RrfFusionBackend([])
