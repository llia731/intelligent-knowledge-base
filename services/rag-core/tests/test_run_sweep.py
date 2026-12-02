# -*- coding: utf-8 -*-
"""run_sweep 无答案误报口径（外部审查 G3 修订）测试。

要点：旧口径对 no_answer 题恒产 0（假零，top-5 全是无关块也不被计入）；
新口径 top-5 有任一命中即计 1，另录平均占用率；无 no_answer 题时返回 None。
"""
from ragcore.eval.metrics import QueryResult
from ragcore.eval.run_sweep import no_answer_fp_metrics


def _q(qid: str, denom: int = 0) -> QueryResult:
    return QueryResult(query_id=qid, relevant_ranks=[], recall_denominator=denom, retrieved_count=0)


def test_no_answer_with_unrelated_hits_is_not_zero():
    """G3 修订主案：无关块塞满 top-5，fp 必须非零（旧口径恒 0 即此处假零）。"""
    results = [
        _q("noans_a"),           # 无答案题：top-5 全命中无关块
        _q("noans_b"),           # 无答案题：同样命中 5 条
        _q("ansable", denom=2),  # 有答案题，不计入分母
    ]
    per_query = [
        {"id": "noans_a", "top10": [{"rank": i} for i in range(1, 11)]},
        {"id": "noans_b", "top10": [{"rank": i} for i in range(1, 6)]},  # 仅 5 条
        {"id": "ansable", "top10": [{"rank": 1, "chunk_id": "x"}]},
    ]
    fp5, occupancy, n = no_answer_fp_metrics(results, per_query)
    assert fp5 == 1.0
    # a 占满 5/5=1.0，b 5 条=1.0 → 平均占用率 1.0
    assert occupancy == 1.0
    assert n == 2


def test_no_answer_with_empty_top5_is_zero():
    """拒答真零：inproc 后端确实零命中（top10 空）→ fp=0、占用率 0。"""
    results = [_q("noans_a"), _q("noans_b")]
    per_query = [{"id": "noans_a", "top10": []}, {"id": "noans_b", "top10": []}]
    fp5, occupancy, n = no_answer_fp_metrics(results, per_query)
    assert fp5 == 0.0
    assert occupancy == 0.0
    assert n == 2


def test_mixed_partial_hits_average():
    """a 满 5 条、b 零命中 → fp=0.5、占用率=0.5。"""
    results = [_q("noans_a"), _q("noans_b")]
    per_query = [
        {"id": "noans_a", "top10": [{"rank": i} for i in range(1, 11)]},
        {"id": "noans_b", "top10": []},
    ]
    fp5, occupancy, n = no_answer_fp_metrics(results, per_query)
    assert fp5 == 0.5
    assert occupancy == 0.5
    assert n == 2


def test_all_answered_returns_none():
    """没有无答案题时指标不动（与旧版一致返回 None，不是假零 0.0）。"""
    results = [_q("ansable", denom=1)]
    per_query = [{"id": "ansable", "top10": [{"rank": 1}]}]
    fp5, occupancy, n = no_answer_fp_metrics(results, per_query)
    assert fp5 is None and occupancy is None and n == 0


def test_per_query_missing_entry_treated_as_empty():
    """per_query 缺该题记录时按零命中处理（防御性，不崩）。"""
    results = [_q("noans_orphan")]
    fp5, occupancy, n = no_answer_fp_metrics(results, [])
    assert fp5 == 0.0 and occupancy == 0.0 and n == 1
