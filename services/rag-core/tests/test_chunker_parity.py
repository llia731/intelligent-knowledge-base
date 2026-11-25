"""chunker 与 src/lib/kb/chunk.ts 真实输出的逐字 parity 校验。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ragcore.eval.corpus import Snapshot, load_snapshot
from ragcore.pipeline.chunker import CHUNK_VERSION, chunk_document, chunk_text

FIXTURES = Path(__file__).resolve().parents[1] / "eval" / "fixtures"


def _snapshot() -> Snapshot:
    return load_snapshot(FIXTURES / "corpus-2026-11" / "snapshot.json")


def test_chunker_matches_real_ts_output() -> None:
    snap = _snapshot()
    parity = (FIXTURES / "chunk-parity" / "batch-1.json").read_text(encoding="utf-8")
    cases = {c["doc_id"]: c["chunks"] for c in __import__("json").loads(parity)["cases"]}
    for doc in _snapshot().docs:
        produced = [c.text for c in chunk_document(doc.id, doc.sensitivity, doc.content)]
        assert produced == cases[doc.id], f"chunk 断点与 TS 原实现不一致：{doc.id}"


def test_chunker_edge_cases() -> None:
    assert chunk_text("") == []
    assert chunk_text("只有一段") == ["只有一段"]
    long = "长" * 500
    parts = chunk_text(long, size=280, overlap=40)
    assert max(len(p) for p in parts) <= 364  # take * 1.3 上限内的硬切例外已由 push_hard 拆分
    assert sum(len(p) for p in parts) >= 500  # 重叠窗口保证覆盖完整


def test_chunk_version_registered() -> None:
    assert CHUNK_VERSION == "para-280-40-v1"


def test_document_chunk_ids_stable() -> None:
    doc = _snapshot().docs[0]
    first = chunk_document(doc.id, doc.sensitivity, doc.content)
    second = chunk_document(doc.id, doc.sensitivity, doc.content)
    assert [c.chunk_id for c in first] == [c.chunk_id for c in second]
    assert first[0].ordinal == 0
