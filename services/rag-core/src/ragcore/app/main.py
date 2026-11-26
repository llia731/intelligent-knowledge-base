"""FastAPI 应用（M0-M5：health + 检索 + M4 融合解析路径 + M5 单遍 QA）。

fail-closed 约定：
- RAG_CORE_INTERNAL_TOKEN 未配置 → 全部受保护接口 401。
- 语料快照缺失/校验失败 → 服务可启动，但健康 'degraded' 且检索 503 KB_NOT_READY。
- dense/hybrid 依赖的后端未注册 → 503 EMBEDDING_UNAVAILABLE（retriable，如实）。
- 生成网关（内网）配置缺失/不可达/模型交集为空 → 503 GENERATOR_UNAVAILABLE。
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
from ragcore.generative.gateway_client import (
    QA_SYSTEM_PROMPT,
    GatewayClient,
    GatewayUnavailable,
    build_evidence_prompt,
)
from ragcore.pipeline.chunker import CHUNK_VERSION, chunk_document
from ragcore.protocols.models import (
    AnswerRequest,
    AnswerResponse,
    ErrorBody,
    EvidenceRef,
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
RETRIABLE = {"EMBEDDING_UNAVAILABLE", "GENERATOR_UNAVAILABLE", "KB_NOT_READY"}
UNAUTHORIZED = 401
STALE = 409
UNPROCESSABLE = 422
UNAVAILABLE = 503


def _error(status: int, code: str, message: str, detail: Optional[dict] = None) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content=ErrorBody(error_code=code, message=message, retriable=code in RETRIABLE, detail=detail or {}).model_dump(),
    )


def create_app(snapshot_path: Optional[Path] = None,
               gateway: Optional[GatewayClient] = None) -> FastAPI:
    """gateway 可注入（测试不触网）；缺省=默认 urllib transport 的内网网关客户端。"""
    app = FastAPI(title="rag-core", version="0.0.1", docs_url=None, redoc_url=None)
    gw_client = gateway or GatewayClient()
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

    def effective_filters(scoped_max: Optional[str], filters: ScopedFilters) -> ScopedFilters:
        """scope 天花板强制参与过滤：effective = min(scope.max_sensitivity, filters)。"""
        ceil = scoped_max
        eff = filters.sensitivity_max
        if ceil and (eff is None or SENSITIVITY_ORDER[eff] > SENSITIVITY_ORDER[ceil]):
            eff = ceil
        return ScopedFilters(sensitivity_max=eff, tags=filters.tags)

    def retrieve_hits(query: str, top_k: int, filters: ScopedFilters) -> list[tuple]:
        """词法检索 → 关联 chunk 元数据（answer 与 search 共用；融合腿注册后自动升级）。"""
        raw = state["backend"].lexical_search(query, top_k, filters)
        by_chunk = {c.chunk_id: c for c in state["chunks"]}
        return [
            (rank, cid, score, entry)
            for rank, (cid, score) in enumerate(raw, start=1)
            if (entry := by_chunk.get(cid)) is not None
        ]

    @app.get("/v1/health")
    def health(request: Request) -> JSONResponse:
        auth_resp = auth_guard(request)
        if auth_resp is not None:
            return auth_resp
        snap = state["snapshot"]
        gen_cfg = gw_client.config()
        gen_status: str = "disabled" if not (gen_cfg["base_url"] and gen_cfg["api_key"]) else "down"
        body = HealthResponse(
            status="degraded" if (snap is None or state["load_error"]) else "ok",
            corpus_snapshot=(snap.corpus_version if snap else "none"),
            chunk_version=CHUNK_VERSION,
            strategy_available=["bm25"] if snap else [],
            components=HealthComponents(lexical_index=state["backend"].health(),
                                        generator=gen_status),
            notes=[*([state["load_error"]] if state["load_error"] else []),
                   *(["generator configured; live health未实测（不标称 up）"] if gen_status == "down" else [])],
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
                f"strategy={payload.strategy.value} 需要 dense 腿后端（embedding endpoint）已注册；"
                "当前未注册（M4 融合后端已实现但 dense 腿未开通）；如需继续可改用 strategy=bm25",
                detail={"strategy": payload.strategy.value,
                        "fusion_note": "RRF 多通道融合适配器已就位；dense 腿注册前不冒充 hybrid"},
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

        filters = effective_filters(payload.authorized_scope.max_sensitivity, payload.filters)
        started = time.perf_counter()
        found = retrieve_hits(payload.query, payload.top_k, filters)
        latency_ms = int((time.perf_counter() - started) * 1000)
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
            for rank, cid, score, entry in found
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

    @app.post("/v1/qa/answer")
    async def answer(request: Request) -> JSONResponse:
        """M5 单遍 QA（契约 §6 单遍语义）：受权检索 → 证据拼装 → 内网网关生成。

        fail-closed：检索无证据 → refused_no_evidence（answer=null，不编造）；
        网关未配置/不可达/模型交集为空 → 503 GENERATOR_UNAVAILABLE。
        引用语义 = evidence_listed（示给模型的证据清单；模型未做逐句归属时如实标注）。
        """
        auth_resp = auth_guard(request)
        if auth_resp is not None:
            return auth_resp
        try:
            payload = AnswerRequest.model_validate(await request.json())
        except ValidationError as exc:
            return _error(
                UNPROCESSABLE,
                "INVALID_REQUEST",
                "请求体不满足 QA 接口校验（query/model_id/top_k 等）",
                detail={"errors": exc.errors(include_url=False)[:5]},
            )
        try:
            verify_scope(payload.authorized_scope.model_dump(), os.environ.get(HMAC_SECRET_ENV))
        except ScopeRejected as exc:
            return _error(UNAUTHORIZED, exc.code, exc.message)

        if payload.index_revision and payload.index_revision != active_revision():
            return _error(STALE, "INDEX_REVISION_STALE",
                          "请求携带的索引修订与当前激活版本不一致",
                          detail={"expected": active_revision(), "actual": payload.index_revision})

        snap = state["snapshot"]
        if snap is None or not state["chunks"] or state["load_error"]:
            return _error(UNAVAILABLE, "KB_NOT_READY", "语料索引未就绪（快照缺失或装载失败）")

        # ---- 生成模式判定（在配置预检之前：降级模式不触碰网关） ----
        answer_mode = os.environ.get("RAG_CORE_ANSWER_MODE", "llm").strip().lower()
        if answer_mode != "evidence_only":
            # 生成腿配置预检（fail-closed：先于检索发现不可用，避免无谓成本）
            try:
                chosen_model = gw_client.resolve_model(payload.model_id)
            except GatewayUnavailable as exc:
                return _error(UNAVAILABLE, "GENERATOR_UNAVAILABLE",
                              f"生成腿不可用（fail-closed）：{exc}",
                              detail={"model_id": payload.model_id})

        filters = effective_filters(payload.authorized_scope.max_sensitivity, payload.filters)
        r_start = time.perf_counter()
        found = retrieve_hits(payload.query, payload.top_k, filters)
        retrieval_ms = int((time.perf_counter() - r_start) * 1000)

        if not found:
            return JSONResponse(status_code=200, content=AnswerResponse(
                index_revision=active_revision() or "",
                answer_status="refused_no_evidence",
                answer=None,
                model_id=(chosen_model if answer_mode != "evidence_only" else None),
                evidence_map=[],
                retrieval_latency_ms=retrieval_ms,
                notes=["受权范围内无检索证据；按红线拒答，不编造"],
            ).model_dump())

        evidence = [
            {"evidence_no": i, "chunk_id": cid, "document_id": entry.document_id,
             "heading_path": entry.heading_path or "", "text": entry.text}
            for i, (_, cid, _score, entry) in enumerate(found, start=1)
        ]

        # ---- 生成模式：llm（默认，需内网网关密钥）| evidence_only（诚实降级，明示非生成） ----
        if answer_mode == "evidence_only":
            compiled = "\n\n".join(
                f"【{e['evidence_no']}】" + (f"（{e['heading_path']}）" if e["heading_path"] else "")
                + e["text"]
                for e in evidence
            )
            return JSONResponse(status_code=200, content=AnswerResponse(
                index_revision=active_revision() or "",
                answer_status="evidence_compiled",
                answer=compiled,
                model_id=None,
                evidence_map=[EvidenceRef(
                    evidence_no=e["evidence_no"], chunk_id=e["chunk_id"],
                    document_id=e["document_id"], heading_path=e["heading_path"])
                    for e in evidence],
                retrieval_latency_ms=retrieval_ms,
                generation_latency_ms=None,
                citation_semantics="none_evidence_compiled",
                notes=["RAG_CORE_ANSWER_MODE=evidence_only：未调用生成模型；answer 为受权证据"
                       "原文汇编，不是 LLM 生成内容；接通内网网关密钥后应切回 llm 模式"],
            ).model_dump())

        prompt = build_evidence_prompt(payload.query, evidence)
        g_start = time.perf_counter()
        try:
            reply = gw_client.chat(chosen_model, QA_SYSTEM_PROMPT, prompt)
        except GatewayUnavailable as exc:
            return _error(UNAVAILABLE, "GENERATOR_UNAVAILABLE",
                          f"生成腿调用失败（fail-closed）：{exc}",
                          detail={"model_id": chosen_model})
        generation_ms = int((time.perf_counter() - g_start) * 1000)

        notes = ["引用语义=evidence_listed：列出示给模型的证据；答案正文含【eN】标注",
                 "生成内容来自 LLM，未经审核通过（audit_status）的版本证据需人工复核"]
        if len(found) < 3:
            notes.append("检索证据偏少（<3 条），answer_status 记为 generated_low_evidence")
        status = "generated_low_evidence" if len(found) < 3 else "generated"
        return JSONResponse(status_code=200, content=AnswerResponse(
            index_revision=active_revision() or "",
            answer_status=status,
            answer=reply,
            model_id=chosen_model,
            evidence_map=[
                EvidenceRef(evidence_no=e["evidence_no"], chunk_id=e["chunk_id"],
                            document_id=e["document_id"], heading_path=e["heading_path"])
                for e in evidence
            ],
            retrieval_latency_ms=retrieval_ms,
            generation_latency_ms=generation_ms,
            notes=notes,
        ).model_dump())

    return app


app = create_app()
