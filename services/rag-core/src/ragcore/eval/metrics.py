"""检索评测指标（M0 定案 D3：自写，不引 RAGAS）。

相关性定义：golden 集每条 query 给 expected_docs（文档级，人工标注）与可选
evidence_snippet（事实性原文片段）。首先把 expected_docs ∩ snippet 命中的
chunk 解析为 expected_chunks（机器推导的 chunk 级标注，状态记为
machine-draft，正式采用前需人工复核——结果文件带 annotated_status 字段）。
无答案类（expected_docs 为空）单独统计 fp@5（top5 命中率，越低越好），
不进入 recall/MRR/nDCG 聚合。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field


@dataclass
class QueryResult:
    query_id: str
    relevant_ranks: list[int] = field(default_factory=list)  # 1-based 相关命中位次（chunk 级）
    recall_denominator: int = 0
    retrieved_count: int = 0


def _dcg(ranks: list[int], k: int) -> float:
    gains = (1.0 / math.log2(r + 1) for r in ranks if r <= k)
    return sum(gains)


def recall_at_k(res: QueryResult, k: int) -> float | None:
    if res.recall_denominator <= 0:
        return None
    return sum(1 for r in res.relevant_ranks if r <= k) / res.recall_denominator


def precision_at_k(res: QueryResult, k: int) -> float | None:
    if res.retrieved_count == 0:
        return None
    return len([r for r in res.relevant_ranks if r <= k]) / k


def mrr_at_k(res: QueryResult, k: int) -> float:
    first = next((r for r in res.relevant_ranks if r <= k), None)
    return 0.0 if first is None else 1.0 / first


def ndcg_at_k(res: QueryResult, k: int) -> float:
    if res.recall_denominator <= 0:
        return None
    idcg = _dcg(list(range(1, min(res.recall_denominator, k) + 1)), k)
    if idcg <= 0:
        return 0.0
    return _dcg(res.relevant_ranks, k) / idcg


def aggregate(results: list[QueryResult]) -> dict[str, float | None]:
    """聚合时遇 None 的 query（无标注）从该指标剔除；全无标注 → None。"""
    if not results:
        return {"recall@5": None, "recall@10": None, "mrr@10": None, "ndcg@10": None, "p@5": None, "n": 0}

    def _avg(fn, k: int) -> float | None:
        vals = [v for r in results for v in [fn(r, k)] if v is not None]
        return round(sum(vals) / len(vals), 4) if vals else None

    return {
        "recall@5": _avg(recall_at_k, 5),
        "recall@10": _avg(recall_at_k, 10),
        "mrr@10": (lambda vals: round(sum(vals) / len(vals), 4) if vals else None)([mrr_at_k(r, 10) for r in results]),
        "ndcg@10": _avg(ndcg_at_k, 10),
        "p@5": _avg(precision_at_k, 5),
        "n": len(results),
    }
