"""FastAPI 应用（M0 范围：health + 检索，仅 bm25）。

fail-closed 约定：
- RAG_CORE_INTERNAL_TOKEN 未配置 → 全部受保护接口 401。
- 语料快照缺失/校验失败 → 服务可启动，但健康 'degraded' 且检索 503 KB_NOT_READY。
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from ragcore.adapters.search.inproc_bm25 import Bm25Config, InprocBM25Backend
from ragcore.eval import corpus as corpus_mod
from ragcore.pipeline.chunker import CHUNK_VERSION, chunk_document
from ragcore.protocols.models import (
    ErrorBody,
    HealthComponents,
    HealthResponse,
    Hit,
    ScopedFilters,
    SearchRequest,
    SearchResponse,
    SENSITIVITY_ORDER,
    SourceLocator,
    Strategy,
)
from ragcore.security.scope import (
    HMAC_SECRET_ENV,
    INTERNAL_TOKEN_ENV,
    ScopeRejected,
    verify_scope,
    verify_token,
)

ACTIVE_REVISION_PREFIX = "rev_"
RETRIABLE = {"EMBEDDING_UNAVAILABLE"}
UNAUTHORIZED = 401
STALE = 409
UNPROCESSABLE = 422
UNAVAILABLE = 503


def _error(status: int, code: str, message: str, detail: Optional[dict] = None) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content=ErrorBody(error_code=code, message=message, retriable=code in RETRIABLE, detail=detail or {}).model_dump(),
    )


def create_app(snapshot_path: Optional[Path] = None) -> FastAPI:
    app = FastAPI(title="rag-core", version="0.0.1", docs_url=None, redoc_url=None)
    state = {
        "backend": InprocBM25Backend(Bm25Config()),
        "snapshot": None,
        "chunks": [],
        "load_error": None,
    }
    try:
        snap = (
            corpus_mod.default_snapshot()
            if snapshot_path is None
            else corpus_mod.load_snapshot(snapshot_path)
        )
        state["snapshot"] = snap
        state["chunks"] = [
            c
            for doc in snap.docs
            for c in chunk_document(doc.id, doc.sensitivity, doc.content)
        ]
        state["backend"].index_chunks(state["chunks"])
    except Exception as exc:  # noqa: BLE001 — 明确归类为启动装载失败，健康接口如实报告
        state["load_error"] = f"corpus load failed: {exc}"

    def auth_guard(request: Request) -> JSONResponse | None:
        try:
            verify_token(request.headers.get("X-Internal-Auth"), os.environ.get(INTERNAL_TOKEN_ENV))
        except ScopeRejected as exc:
            return _error(UNAUTHORIZED, exc.code, exc.message)
        return None

    def active_revision() -> Optional[str]:
        snap = state["snapshot"]
        return None if snap is None else ACTIVE_REVISION_PREFIX + snap.corpus_version

    @app.get("/v1/health")
    def health(request: Request) -> JSONResponse:
        auth_resp = auth_guard(request)
        if auth_resp is not None:
            return auth_resp
        snap = state["snapshot"]
        body = HealthResponse(
            status="degraded" if (snap is None or state["load_error"]) else "ok",
            corpus_snapshot=(snap.corpus_version if snap else "none"),
            chunk_version=CHUNK_VERSION,
            strategy_available=["bm25"] if snap else [],
            components=HealthComponents(lexical_index=state["backend"].health()),
            notes=[state["load_error"]] if state["load_error"] else [],
        )
        return JSONResponse(status_code=200, content=body.model_dump())

    @app.post("/v1/retrieval/search")
    async def search(request: Request) -> JSONResponse:
        auth_resp = auth_guard(request)
        if auth_resp is not None:
            return auth_resp
        try:
            payload = SearchRequest.model_validate(await request.json())
        except ValidationError as exc:
            return _error(
                UNPROCESSABLE,
                "INVALID_REQUEST",
                "请求体不满足检索接口校验（query/types/枚举等）",
                detail={"errors": exc.errors(include_url=False)[:5]},
            )
        try:
            verify_scope(payload.authorized_scope.model_dump(), os.environ.get(HMAC_SECRET_ENV))
        except ScopeRejected as exc:
            return _error(UNAUTHORIZED, exc.code, exc.message)

        if payload.strategy != Strategy.bm25:
            return _error(
                UNAVAILABLE,
                "EMBEDDING_UNAVAILABLE",
                f"strategy={payload.strategy.value} 依赖向量模型端点，rag-core M0 尚未接入；如需继续可改用 strategy=bm25",
                detail={"strategy": payload.strategy.value},
            )

        if payload.index_revision and payload.index_revision != active_revision():
            return _error(
                STALE,
                "INDEX_REVISION_STALE",
                "请求携带的索引修订与当前激活版本不一致",
                detail={"expected": active_revision(), "actual": payload.index_revision},
            )

        snap = state["snapshot"]
        if snap is None or not state["chunks"] or state["load_error"]:
            return _error(UNAVAILABLE, "KB_NOT_READY", "语料索引未就绪（快照缺失或装载失败）")

        filters = payload.filters
        # scope 天花板强制参与过滤：effective = min(scope.max_sensitivity, filters.sensitivity_max)
        ceil = payload.authorized_scope.max_sensitivity
        eff = filters.sensitivity_max
        if ceil and (eff is None or SENSITIVITY_ORDER[eff] > SENSITIVITY_ORDER[ceil]):
            eff = ceil
        filters = ScopedFilters(sensitivity_max=eff, tags=filters.tags)
        started = time.perf_counter()
        raw_hits = state["backend"].lexical_search(payload.query, payload.top_k, filters)
        latency_ms = int((time.perf_counter() - started) * 1000)
        by_chunk = {c.chunk_id: c for c in state["chunks"]}
        hits = [
            Hit(
                chunk_id=cid,
                document_id=entry.document_id,
                document_version_id=entry.document_version_id,
                kb_id=entry.kb_id,
                stage="lexical",
                rank=rank,
                score=score,
                text=entry.text,
                heading_path=None,
                source_locator=SourceLocator(),  # M0 无结构定位信息，全部字段 null（不编造）
                score_components={"bm25": {"score": round(score, 6), "rank": rank}},
            )
            for rank, (cid, score) in enumerate(raw_hits, start=1)
            if (entry := by_chunk.get(cid)) is not None
        ]
        post_filter = bool(filters.sensitivity_max or filters.tags)
        return JSONResponse(
            status_code=200,
            content=SearchResponse(
                index_revision=active_revision() or "",
                strategy="bm25",
                filter_pushdown="post_filter" if post_filter else "native",
                latency_ms=latency_ms,
                hits=hits,
            ).model_dump(),
        )

    return app


app = create_app()
