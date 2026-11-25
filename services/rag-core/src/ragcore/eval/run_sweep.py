"""评测驱动（离线；单命令出基线矩阵）。不负责产品检索服务。

用法（在 services/rag-core 下）：
  .venv/Scripts/python -m ragcore.eval.run_sweep --strategy bm25

输出：<repo>/artifacts/eval/RUN-<UTC>-<config_hash>.json
单变量纪律：Bm25Config、chunk_version、分词停用词任一变更 → 新 configuration_hash → 新行。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import yaml

from ragcore.adapters.search.inproc_bm25 import Bm25Config, InprocBM25Backend
from ragcore.eval import corpus as corpus_mod
from ragcore.eval.metrics import QueryResult, aggregate
from ragcore.pipeline.chunker import CHUNK_VERSION, chunk_document
from ragcore.protocols.models import ScopedFilters

REPO_ROOT = Path(corpus_mod.__file__).resolve().parents[5]
ARTIFACTS_DIR = REPO_ROOT / "artifacts" / "eval"


def config_hash(strategy: str, bm25: Bm25Config, corpus_sha: str, top_k: int) -> str:
    payload = {
        "chunk_version": CHUNK_VERSION,
        "bm25": bm25.describe(),
        "corpus_sha256": corpus_sha,
        "strategy": strategy,
        "top_k": top_k,
    }
    data = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()[:16]


def resolve_relevant_chunks(chunks, expected_docs: list[str], snippet: str | None) -> list[str]:
    """机器推导 chunk 级标注（machine-draft，待人工复核）：snippet 命中即算相关。"""
    if not snippet:
        return []
    return [
        c.chunk_id
        for c in chunks
        if c.document_id in expected_docs and snippet in c.text
    ]


def p95(samples: list[float]) -> float:
    ranked = sorted(samples)
    idx = max(0, int(0.95 * len(ranked) + 0.999999) - 1)
    return ranked[idx]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--strategy", choices=["bm25"], default="bm25")
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    snapshot = corpus_mod.default_snapshot()
    chunks = []
    for doc in snapshot.docs:
        chunks.extend(chunk_document(doc.id, doc.sensitivity, doc.content))
    backend = InprocBM25Backend(Bm25Config())
    backend.index_chunks(chunks)

    golden_path = corpus_mod.FIXTURE_DIR / "queries" / "golden-v1.yaml"
    golden = yaml.safe_load(golden_path.read_text(encoding="utf-8"))
    queries = golden["queries"]
    if golden.get("annotated_status") != "machine-draft":
        raise SystemExit("golden-v1.yaml 状态异常：非 machine-draft 的人工集需另立文件")

    doc_id_by_chunk = {c.chunk_id: c.document_id for c in chunks}
    results: list[QueryResult] = []
    per_query: list[dict[str, object]] = []
    latencies: list[float] = []
    filters = ScopedFilters()  # M0 基线不带权限过滤（scope 验签在服务层另行负例测试）

    # 预热一次（jieba/bm25s 迟加载不计入延迟抽样）
    backend.lexical_search(queries[0]["query"], args.top_k, filters)
    for q in queries:
        relevant = resolve_relevant_chunks(chunks, q.get("expected_docs", []), q.get("evidence_snippet"))
        start = time.perf_counter()
        hits = backend.lexical_search(q["query"], args.top_k, filters)
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        latencies.append(elapsed_ms)
        top_ids = [cid for cid, _ in hits]
        qr = QueryResult(
            query_id=q["id"],
            relevant_ranks=[i + 1 for i, cid in enumerate(top_ids) if cid in relevant],
            recall_denominator=len(relevant),
            retrieved_count=len(top_ids),
        )
        results.append(qr)
        per_query.append(
            {
                "id": q["id"],
                "category": q.get("category", "factual"),
                "expected_docs": q.get("expected_docs", []),
                "evidence_snippet": q.get("evidence_snippet"),
                "relevant_chunks_derived": relevant,
                "top10": [
                    {"rank": i + 1, "chunk_id": cid, "document_id": doc_id_by_chunk.get(cid), "score": round(score, 6)}
                    for i, (cid, score) in enumerate(hits)
                ],
                "latency_ms": round(elapsed_ms, 3),
            }
        )

    answered = [r for r in results if r.recall_denominator > 0]
    agg = aggregate(answered)
    no_answer = [r for r in results if r.recall_denominator == 0]
    fp5 = None
    if no_answer:
        fp5 = round(
            sum(len([r for r in r0.relevant_ranks if r <= 5]) / 5 for r0 in no_answer) / len(no_answer), 4
        )

    cfg = Bm25Config()
    cfg_hash = config_hash(args.strategy, cfg, snapshot.sha256, args.top_k)
    now = datetime.now(timezone.utc)
    out_dir: Path = args.output if args.output is not None else REPO_ROOT / "artifacts" / "eval"
    out_dir.mkdir(parents=True, exist_ok=True)
    report = {
        "run_id": now.strftime("%Y%m%dT%H%M%SZ") + "-" + cfg_hash,
        "run_at_utc": now.isoformat(),
        "data_identity": "固定快照演示语料（seed.ts@b8f9e20）——非生产数据、非真实服务结果",
        "corpus": {
            "version": snapshot.corpus_version,
            "sha256": snapshot.sha256,
            "docs": len(snapshot.docs),
            "chunks": len(chunks),
        },
        "golden": {
            "path": str(golden_path.relative_to(REPO_ROOT)),
            "annotated_status": golden.get("annotated_status"),
            "machine_draft_note": "chunk 级标注由 evidence_snippet 推导生成，尚未人工复核；复核通过后本报告才可用于选型决策",
            "n_queries": len(queries),
        },
        "configuration": {"strategy": args.strategy, "top_k": args.top_k, "chunk_version": CHUNK_VERSION, **cfg.describe()},
        "configuration_hash": cfg_hash,
        "metrics": {**agg, "fp@5_no_answer": fp5},
        "latency_ms_p95": round(p95(latencies), 3),
        "latency_ms_mean": round(sum(latencies) / len(latencies), 3),
        "per_query": per_query,
    }
    out_file = out_dir / f"RUN-{report['run_id']}.json"
    out_file.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows GBK 控制台
    print(f"[sweep] report -> {out_file}")
    print(f"[sweep] metrics: {json.dumps(report['metrics'], ensure_ascii=False)}")
    print(f"[sweep] corpus sha256={snapshot.sha256} chunks={len(chunks)} config_hash={cfg_hash}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
