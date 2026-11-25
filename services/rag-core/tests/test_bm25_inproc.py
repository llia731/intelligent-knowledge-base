"""进程内 BM25：行为、过滤语义与确定性。独立于 snapshot fixtures（玩具语料）。"""

from __future__ import annotations

from ragcore.adapters.search.inproc_bm25 import Bm25Config, InprocBM25Backend, tokenize
from ragcore.protocols.models import ScopedFilters
from ragcore.pipeline.chunker import Chunk

SENT_A = "年假申请需提前 3 个工作日提交"
SENT_B = "会议室预定使用企业微信工作台"


def _entry(doc: str, text: str, sensitivity: str = "internal") -> Chunk:
    return Chunk(
        chunk_id=f"ck_{doc}:000",
        document_id=doc,
        document_version_id="ver_1",
        kb_id="kb_seed",
        sensitivity=sensitivity,
        text=text,
        ordinal=0,
    )


def test_term_match_ranks_above_empty() -> None:
    backend = InprocBM25Backend(Bm25Config())
    backend.index_chunks([_entry("doc_a", SENT_A), _entry("doc_b", SENT_B)])
    hits = backend.lexical_search("年假申请提前步骤", 2, ScopedFilters())
    assert hits, "含词文档应命中"
    assert hits[0][0].startswith("ck_doc_a"), f"排序错误：{hits}"


def test_same_corpus_same_scores() -> None:
    corpus = [_entry("doc_a", SENT_A), _entry("doc_b", SENT_B)]
    backend = InprocBM25Backend()
    backend.index_chunks(corpus)
    first = backend.lexical_search("年假", 5, ScopedFilters())
    backend.index_chunks(corpus)
    second = backend.lexical_search("年假", 5, ScopedFilters())
    assert first == second


def test_sensitivity_filter_excludes_restricted() -> None:
    backend = InprocBM25Backend()
    backend.index_chunks(
        [
            _entry("doc_pub", "年假标准公开可见", sensitivity="public"),
            _entry("doc_restricted", "年假标准与密级规则细节", sensitivity="restricted"),
        ]
    )
    hits = backend.lexical_search("年假", 10, ScopedFilters(sensitivity_max="internal"))
    assert [cid for cid, _ in hits] == ["ck_doc_pub:000"]


def test_delete_document_version_rebuilds() -> None:
    backend = InprocBM25Backend()
    backend.index_chunks([_entry("doc_a", SENT_A)])
    assert backend.lexical_search("年假", 5, ScopedFilters())
    assert backend.delete_document_version("doc_a", "ver_1") == 1
    assert backend.lexical_search("年假", 5, ScopedFilters()) == []
    assert backend.health() == "empty"


def test_tokenize_strips_noise() -> None:
    # 记录 jieba cut_for_search 在 M0 的真实行为：「年假申请」→ ["年","假","申请"]（词典无「年假」单元，检索模式补碎粒）；
    # 该行为属实现观察，改变分词行为 = 新 configuration_hash（单变量纪律）。
    tokens = tokenize("年假申请 2024 以及 请问")
    assert tokens
    assert "2024" not in tokens  # 纯数字剔除
    assert "请问" not in tokens  # 停用词剔除
    assert "申请" in tokens, tokens


def test_pure_numeric_query_returns_empty() -> None:
    backend = InprocBM25Backend()
    backend.index_chunks([_entry("doc_a", "报销金额 500 元以上")])
    assert backend.lexical_search("2024", 5, ScopedFilters()) == []
