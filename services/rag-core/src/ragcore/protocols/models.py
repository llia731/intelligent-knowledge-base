"""协议模型：请求/响应/错误的单一真源（对应 docs/architecture/rag-service-design-v0.2.md §3）。

M0 范围：检索（仅 strategy=bm25）、health。dense/hybrid 请求如实返回
EMBEDDING_UNAVAILABLE（503）——模型endpoint未实现，不得伪造结果。
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

# 敏感级：level 数值用于比较（public < internal < restricted）
SENSITIVITY_ORDER: dict[str, int] = {"public": 0, "internal": 1, "restricted": 2}


class Strategy(str, Enum):
    bm25 = "bm25"
    dense = "dense"
    hybrid = "hybrid"


class AuthorizedScope(BaseModel):
    """由可信业务后端签发；rag-core 只验签与下发过滤，不信任请求方声明。"""

    kb_ids: list[str] = Field(default_factory=list)
    max_sensitivity: Optional[str] = None  # public|internal|restricted
    document_ids_excluded: list[str] = Field(default_factory=list)
    issued_by: str = "ikb-app"
    issued_at: Optional[int] = None  # unix seconds
    expires_at: int  # unix seconds
    signature: str  # HMAC-SHA256 hex over canonical(self minus signature)


class ScopedFilters(BaseModel):
    sensitivity_max: Optional[str] = None
    tags: list[str] = Field(default_factory=list)


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    kb_id: str = "kb_seed"
    authorized_scope: AuthorizedScope
    filters: ScopedFilters = Field(default_factory=ScopedFilters)
    top_k: int = Field(default=10, ge=1, le=50)
    strategy: Strategy = Strategy.bm25
    index_revision: Optional[str] = None


class SourceLocator(BaseModel):
    """拿不到的维度保持 null，不编造（v0.1 §一）。M0 分块器无版面信息。"""

    page_start: Optional[int] = None
    page_end: Optional[int] = None
    block_span: Optional[list[int]] = None
    bbox: Optional[list[float]] = None
    heading_path: Optional[list[str]] = None


class Hit(BaseModel):
    chunk_id: str
    document_id: str
    document_version_id: str
    kb_id: str
    stage: str  # e.g. "lexical"
    rank: int
    score: float
    text: str
    heading_path: Optional[list[str]] = None
    source_locator: Optional[SourceLocator] = None
    score_components: dict[str, Any] = Field(default_factory=dict)


class SearchResponse(BaseModel):
    index_revision: str
    strategy: str
    filter_pushdown: Literal["native", "post_filter"] = "native"
    latency_ms: int
    hits: list[Hit]


class ErrorBody(BaseModel):
    error_code: str
    message: str
    retriable: bool = False
    detail: dict[str, Any] = Field(default_factory=dict)


class HealthComponents(BaseModel):
    lexical_index: Literal["up", "down", "empty"] = "empty"
    dense_endpoint: Literal["up", "down", "disabled"] = "disabled"
    reranker: Literal["up", "down", "disabled"] = "disabled"
    metadata_db: Literal["up", "down", "disabled"] = "disabled"
    mineru: Literal["up", "down", "disabled"] = "disabled"


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    corpus_snapshot: str
    chunk_version: str
    strategy_available: list[str]
    components: HealthComponents
    notes: list[str] = Field(default_factory=list)
