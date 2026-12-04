"""协议模型：请求/响应/错误的单一真源（对应 docs/architecture/rag-service-design-v0.2.md §3）。

M0 范围：检索（strategy=bm25）、health。dense/hybrid 请求如实返回
EMBEDDING_UNAVAILABLE（503）——模型endpoint未实现，不得伪造结果。
M4/M5 增量：Answer 请求/响应（单遍 QA），策略枚举不变；引用语义为
evidence-map（列出示给模型的证据 chunk，模型未做逐句归属时如实标注）。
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


class AnswerRequest(BaseModel):
    """M5 单遍 QA：检索（受权过滤）→ 证据拼装 → 内网网关生成。

    card_augment（形态 A，opt-in）：卡片库证据增强请求位。默认 False——不带该
    字段时全链与历史版本逐位一致；True 时 ragcore 从卡片索引（env IKB_CARD_INDEX
    派生件）按卡面 BM25 取 top 卡片，在基线证据**原序原文本保留**之后追加
    「卡片库|文书名|条款号」前缀的 CARD 条目（只加不改）。索引未配置=功能不存在
    （请求 True 也如实注记后走纯基线，不 503、不静默）。
    """

    query: str = Field(min_length=1, max_length=2000)
    kb_id: str = "kb_seed"
    authorized_scope: AuthorizedScope
    filters: ScopedFilters = Field(default_factory=ScopedFilters)
    model_id: Optional[str] = None  # 缺省=允许列表∩网关在线列表的确定序首个
    top_k: int = Field(default=5, ge=1, le=20)
    index_revision: Optional[str] = None
    card_augment: bool = False


class EvidenceRef(BaseModel):
    """引用语义（诚实标注）：列出示给模型的证据，并非模型自述的逐句归属。"""

    evidence_no: int
    chunk_id: str
    document_id: str
    heading_path: str = ""


class AnswerResponse(BaseModel):
    index_revision: str
    answer_status: Literal[
        "generated", "refused_no_evidence", "generated_low_evidence", "evidence_compiled"
    ]
    answer: Optional[str] = None  # refused 时为 null（不编造）
    model_id: Optional[str] = None
    evidence_map: list[EvidenceRef] = Field(default_factory=list)
    retrieval_latency_ms: int
    generation_latency_ms: Optional[int] = None
    citation_semantics: Literal["evidence_listed", "none_evidence_compiled"] = "evidence_listed"
    notes: list[str] = Field(default_factory=list)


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
    generator: Literal["up", "down", "disabled"] = "disabled"
    ingestion: Literal["up", "down"] = "up"


# ---- M7 ingestion 任务面（契约 v0.1 §二/§三对齐：计划级输出，不写持久层/索引） ----

class IngestionRequest(BaseModel):
    """文本直提上传（与前端上传能力一致：UTF-8 TXT/Markdown/CSV）。

    - mode=plan（缺省）：只产出解析门禁判定 + 分块计划，**不写任何索引/存储**；
    - mode=commit：服务端需显式启用（IKB_INGEST_COMMIT=1）。M10 起 commit 分两种
      如实结果：**检索可见**（ES 词法腿已配置：写入索引成功 → 事务性登记内存血缘 +
      IndexRevision 推进，committed_indexed）或 **不可见**（无 ES 腿：仅登记内存态
      血缘，committed_unindexed，检索不含该文档）。
    """

    kb_id: str = "kb_seed"
    title: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=200_000)
    mime: Literal["text/plain", "text/markdown", "text/csv"] = "text/plain"
    sensitivity: Literal["public", "internal", "restricted"] = "internal"
    mode: Literal["plan", "commit"] = "plan"
    primary_text: Optional[str] = None  # 解析主通道产物；缺省=单通道直提（门禁如实 skip）
    textlayer_text: Optional[str] = None  # 文本层对照通道

    authorized_scope: AuthorizedScope


class IngestionChunkPlan(BaseModel):
    chunk_id: str
    heading: str = ""
    size: int


class IngestionEvent(BaseModel):
    """任务状态事件（契约 v0.1 IngestionEvent 对齐）：真实驱动的状态迁移留痕。"""

    state: str  # planned / committed_unindexed / committed_indexed / index_write_failed
    occurred_at: int  # unix seconds
    detail: dict[str, Any] = Field(default_factory=dict)


class IngestionJobResponse(BaseModel):
    job_id: str
    status: Literal["planned_dry_run", "committed_unindexed", "committed_indexed"]
    kb_id: str
    document_id: str
    version_id: str
    parse_job_id: str
    sensitivity: str
    mime: str
    content_sha16: str
    gate_decision: str
    gate_reasons: list[str] = Field(default_factory=list)
    chunk_count: int
    chunks: list[IngestionChunkPlan] = Field(default_factory=list)
    created_at: int
    index_revision: Optional[str] = None  # committed_indexed 时为该次写入推进后的激活修订
    events: list[IngestionEvent] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    corpus_snapshot: str
    chunk_version: str
    strategy_available: list[str]
    components: HealthComponents
    notes: list[str] = Field(default_factory=list)
