"""统一搜索后端适配器接口（v0.1 §5 / v0.2 §4）。

每层显式声明自己实现了哪些能力；调用能力缺失时抛 BackendUnsupported，
由上层如实映射为错误代码（例如 M0 内置 BM25 收到 vector_search）。
"""

from __future__ import annotations

from typing import Protocol, Sequence

from ragcore.protocols.models import ScopedFilters


class BackendUnsupported(Exception):
    def __init__(self, capability: str) -> None:
        self.capability = capability
        super().__init__(f"backend does not support {capability}")


class IndexedChunk(Protocol):
    @property
    def chunk_id(self) -> str: ...

    @property
    def document_id(self) -> str: ...

    @property
    def document_version_id(self) -> str: ...

    @property
    def kb_id(self) -> str: ...

    @property
    def sensitivity(self) -> str: ...

    @property
    def text(self) -> str: ...


class LexHit(Protocol):
    chunk_id: str
    score: float
    rank: int


class SearchBackend(Protocol):
    def index_chunks(self, chunks: Sequence[IndexedChunk]) -> int:
        """全量载入（M0 简化）；返回索引条数。"""

    def delete_document_version(self, document_id: str, version_id: str) -> int:
        """删除并返回删掉的 chunk 数。"""

    def lexical_search(
        self, query: str, top_k: int, filters: ScopedFilters
    ) -> list[tuple[str, float]]:
        """返回 [(chunk_id, bm25_score)]，按分数降序。"""

    def vector_search(self, query_vector: Sequence[float], top_k: int) -> list[tuple[str, float]]:
        raise BackendUnsupported("vector_search")

    def health(self) -> str:
        """'up' | 'down' | 'empty'。"""
