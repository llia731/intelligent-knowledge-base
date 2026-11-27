"""FastAPI 应用（M0-M7：health + 检索 + M4 融合解析路径 + M5 单遍 QA + §16 重排腿
+ M7 ingestion 任务面（契约 v0.1 计划级对齐，fail-closed）。

fail-closed 约定：
- RAG_CORE_INTERNAL_TOKEN 未配置 → 全部受保护接口 401。
- 语料快照缺失/校验失败 → 服务可启动，但健康 'degraded' 且检索 503 KB_NOT_READY。
- dense/hybrid 依赖的后端未注册 → 503 EMBEDDING_UNAVAILABLE（retriable，如实）。
- 生成网关（内网）配置缺失/不可达/模型交集为空 → 503 GENERATOR_UNAVAILABLE。
- QA 重排腿（IKB_RERANK_ENABLED=1 opt-in）：候选池依赖腿缺失/重排网关异常 → 503
  RERANK_UNAVAILABLE（fail-closed，不退词法冒充开通）；默认关闭时 QA 行为与 M5 验收一致。
- ingestion 任务面：mode=plan 纯计算（门禁+分块计划，不写索引/存储）；mode=commit 需
  服务端显式启用（IKB_INGEST_COMMIT=1），且只登记内存态血缘记录、IndexRevision 不生成
  ——检索不可见，如实标注（M7 边界，见 stage 文档 §18）。
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Optional

import numpy as np

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from ragcore.adapters.search.base import BackendUnsupported
from ragcore.adapters.search.dense import InprocVectorBackend
from ragcore.adapters.search.es_lex import ElasticLexBackend
from ragcore.adapters.search.inproc_bm25 import Bm25Config, InprocBM25Backend
from ragcore.adapters.search.rrf_fusion import rrf_fuse_chunks
from ragcore.eval import corpus as corpus_mod
from ragcore.generative.gateway_client import (
    QA_SYSTEM_PROMPT,
    EmbeddingClient,
    GatewayClient,
    GatewayUnavailable,
    RerankClient,
    build_evidence_prompt,
)
from ragcore.pipeline.chunker import CHUNK_VERSION, chunk_document
from ragcore.pipeline.parse_gate import evaluate as parse_gate_evaluate
from ragcore.protocols.models import (
    AnswerRequest,
    AnswerResponse,
    ErrorBody,
    EvidenceRef,
    HealthComponents,
    HealthResponse,
    Hit,
    IngestionChunkPlan,
    IngestionJobResponse,
    IngestionRequest,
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

DENSE_CACHE_ENV = "IKB_DENSE_VECTOR_CACHE"      # npy 路径；顺序表为 <path>.ids.json
ES_URL_ENV = "IKB_ES_URL"
ES_INDEX_ENV = "IKB_ES_INDEX"
RERANK_ENABLED_ENV = "IKB_RERANK_ENABLED"       # QA 证据重排腿 opt-in（§14.2 红蓝方案）
INGEST_COMMIT_ENV = "IKB_INGEST_COMMIT"         # ingestion commit 模式显式 opt-in（M7）

ACTIVE_REVISION_PREFIX = "rev_"
RETRIABLE = {"EMBEDDING_UNAVAILABLE", "GENERATOR_UNAVAILABLE", "KB_NOT_READY",
             "RERANK_UNAVAILABLE"}
RERANK_POOL_PER_LEG = 60                        # §14.2：候选池 = 词法腿60 ∪ dense腿60
UNAUTHORIZED = 401
FORBIDDEN = 403
NOT_FOUND = 404
STALE = 409
UNPROCESSABLE = 422
UNAVAILABLE = 503


def _error(status: int, code: str, message: str, detail: Optional[dict] = None) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content=ErrorBody(error_code=code, message=message, retriable=code in RETRIABLE, detail=detail or {}).model_dump(),
    )


def create_app(snapshot_path: Optional[Path] = None,
               gateway: Optional[GatewayClient] = None,
               embed_transport=None,
               rerank_transport=None) -> FastAPI:
    """gateway/embed/rerank transport 可注入（测试不触网）；缺省=默认 urllib 的内网网关客户端。"""
    app = FastAPI(title="rag-core", version="0.0.1", docs_url=None, redoc_url=None)
    gw_client = gateway or GatewayClient()
    embed_client = EmbeddingClient(transport=embed_transport)
    state = {
        "backend": InprocBM25Backend(Bm25Config()),
        "snapshot": None,
        "chunks": [],
        "load_error": None,
        "es_backend": None,
        "embed_client": embed_client,
        # dense 腿：显式 opt-in（IKB_DENSE_VECTOR_CACHE + <path>.ids.json 严格对齐，
        # 不一致拒载 fail-closed；未配置=disabled 如实）
        "dense": {"status": "disabled", "reason": "IKB_DENSE_VECTOR_CACHE 未配置", "backend": None},
        # rerank 重排腿（QA 证据链路）：显式 opt-in（IKB_RERANK_ENABLED=1）；
        # enabled 时仅代表配置生效，live 健康不标称 up（与 generator 同口径）
        "rerank": {"enabled": False, "status": "disabled", "reason": "IKB_RERANK_ENABLED 未配置",
                   "client": None},
        # ingestion 任务面（M7）：plan 纯计算恒可用；commit 需 IKB_INGEST_COMMIT=1；
        # 任务记录为内存态（进程重启即失——如实标注，非持久化）
        "ingestion": {"commit": False, "jobs": {}, "seq": 0},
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

    # ---- ES 词法腿（env opt-in；hybrid 的 lexical 腿优先用 ES-ik，缺省退 inproc BM25） ----
    es_url, es_index = os.environ.get(ES_URL_ENV), os.environ.get(ES_INDEX_ENV)
    if es_url and es_index:
        state["es_backend"] = ElasticLexBackend(es_url, es_index)

    # ---- dense 腿装载（fail-closed：对不齐即不启用，绝不猜测顺序） ----
    cache = os.environ.get(DENSE_CACHE_ENV)
    if cache and state["chunks"]:
        try:
            ids = json.loads(Path(cache + ".ids.json").read_text(encoding="utf-8"))
            vec = np.load(cache)
            if len(ids) != vec.shape[0]:
                raise ValueError(f"ids/matrix misaligned: {len(ids)} != {vec.shape[0]}")
            rebuilt_ids = [c.chunk_id for c in state["chunks"]]
            if ids != rebuilt_ids:
                raise ValueError("cache chunk order != rebuilt chunk order (fail-closed)")
            state["dense"]["backend"] = InprocVectorBackend(
                ids, vec, {c.chunk_id: c.sensitivity for c in state["chunks"]})
            state["dense"]["status"] = "ready"
            state["dense"]["reason"] = None
        except Exception as exc:  # noqa: BLE001 — 装载失败如实降级（不猜测/不重建）
            state["dense"] = {"status": "error", "reason": f"dense cache load failed: {exc}",
                              "backend": None}

    # ---- rerank 重排腿（env opt-in；只影响 QA 证据链路，检索三策略不动） ----
    if os.environ.get(RERANK_ENABLED_ENV, "").strip().lower() in {"1", "true", "yes", "on"}:
        state["rerank"] = {
            "enabled": True,
            "status": "configured",
            "reason": None,
            "client": RerankClient(transport=rerank_transport),
        }

    # ---- ingestion commit 模式（M7；显式 opt-in，不启用则恒为 plan 语义） ----
    state["ingestion"]["commit"] = os.environ.get(INGEST_COMMIT_ENV, "").strip().lower() in {
        "1", "true", "yes", "on"}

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
        """词法检索 → 关联 chunk 元数据（answer 与 search 共用）。"""
        raw = state["backend"].lexical_search(query, top_k, filters)
        return join_hits(raw)

    def join_hits(scored: list[tuple[str, float]]) -> list[tuple]:
        by_chunk = {c.chunk_id: c for c in state["chunks"]}
        return [
            (rank, cid, score, entry)
            for rank, (cid, score) in enumerate(scored, start=1)
            if (entry := by_chunk.get(cid)) is not None
        ]

    def embed_query(query: str) -> tuple[list[float], str]:
        """查询向量化（网关 fail-closed；质量语义见 §13 评测口径，不冒充）。"""
        model_id = state["embed_client"].resolve_model()
        return state["embed_client"].embed([query], model_id)[0], model_id

    def _qa_retrieve_rerank(payload, filters):
        """§14.2 QA 证据重排腿（仅 IKB_RERANK_ENABLED 开启时调用）：

        候选池 = 词法腿 RERANK_POOL_PER_LEG 条（ES-ik 优先，不可用退 BM25 并注记）
                 ∪ dense 腿 RERANK_POOL_PER_LEG 条 → /rerank 重排 → 取 top_k 为证据。
        受权过滤（filters）先于重排生效：重排只调整池内顺序，不扩大受权范围。
        fail-closed：重排模型解析失败 / dense 腿未就绪 / 网关调用或协议异常
        → 统一 503 RERANK_UNAVAILABLE，不退词法冒充"已开通重排"。
        返回 (error_response|None, found[(rank,cid,score,entry)], notes)。
        """
        rr_client: RerankClient = state["rerank"]["client"]
        notes: list[str] = []
        try:
            rerank_model = rr_client.resolve_model()
        except GatewayUnavailable as exc:
            return (_error(UNAVAILABLE, "RERANK_UNAVAILABLE",
                           f"重排腿模型解析失败（fail-closed）：{exc}",
                           detail={"stage": "resolve_model"}), [], [])
        if state["dense"]["status"] != "ready":
            return (_error(
                UNAVAILABLE, "RERANK_UNAVAILABLE",
                f"rerank 候选池需要 dense 腿就绪（lex{RERANK_POOL_PER_LEG}∪dense{RERANK_POOL_PER_LEG}）；"
                f"当前 dense={state['dense']['status']}（{state['dense']['reason']}）",
                detail={"stage": "dense_pool"}), [], [])

        lex_raw: list[tuple[str, float]] = []
        lex_name = None
        lex_ms = 0
        for lname, backend in ([("es-ik", state["es_backend"])]
                               if state["es_backend"] else []) + [("bm25", state["backend"])]:
            t0 = time.perf_counter()
            try:
                lex_raw = backend.lexical_search(payload.query, RERANK_POOL_PER_LEG, filters)
                lex_name = lname
            except Exception as exc:  # noqa: BLE001 — 腿降级如实注记（与 hybrid 同语义）
                notes.append(f"rerank_pool_lex_degraded:{lname}:{type(exc).__name__}")
            lex_ms = int((time.perf_counter() - t0) * 1000)
            if lex_raw:
                break
        if not lex_name:
            notes.append("rerank_pool_lex_unavailable:候选池退化为 dense 单腿")

        t0 = time.perf_counter()
        try:
            qvec, _embed_model = embed_query(payload.query)
            dense_raw = state["dense"]["backend"].vector_search(
                qvec, RERANK_POOL_PER_LEG, filters)
        except (GatewayUnavailable, BackendUnsupported) as exc:
            return (_error(UNAVAILABLE, "RERANK_UNAVAILABLE",
                           f"重排候选池 dense 腿失败（fail-closed）：{exc}",
                           detail={"stage": "dense_pool"}), [], [])
        dense_ms = int((time.perf_counter() - t0) * 1000)

        pool: list[tuple[str, str]] = []
        seen: set[str] = set()
        chunks_by_id = {c.chunk_id: c for c in state["chunks"]}
        for src in (lex_raw, dense_raw):
            for cid, _score in src:
                if cid in seen or (entry := chunks_by_id.get(cid)) is None:
                    continue
                seen.add(cid)
                pool.append((cid, entry.text))
        if not pool:
            return (None, [], notes)  # 两腿全空 → 走既有 refused_no_evidence 语义

        t0 = time.perf_counter()
        try:
            scored = rr_client.rerank(payload.query, [t for _c, t in pool], rerank_model)
        except GatewayUnavailable as exc:
            return (_error(UNAVAILABLE, "RERANK_UNAVAILABLE",
                           f"重排腿调用失败（fail-closed）：{exc}",
                           detail={"stage": "rerank_call", "rerank_model": rerank_model}), [], [])
        rerank_ms = int((time.perf_counter() - t0) * 1000)

        notes.append(
            f"rerank leg: pool=({lex_name or 'none'}){len(lex_raw)}∪dense{len(dense_raw)}"
            f"→dedup{len(pool)} rerank_model={rerank_model} "
            f"leg_ms=lex{lex_ms}/dense{dense_ms}/rerank{rerank_ms}")
        found = [
            (rank, pool[i][0], score, chunks_by_id[pool[i][0]])
            for rank, (i, score) in enumerate(scored[: payload.top_k], start=1)
        ]
        return (None, found, notes)

    @app.get("/v1/health")
    def health(request: Request) -> JSONResponse:
        auth_resp = auth_guard(request)
        if auth_resp is not None:
            return auth_resp
        snap = state["snapshot"]
        gen_cfg = gw_client.config()
        gen_status: str = "disabled" if not (gen_cfg["base_url"] and gen_cfg["api_key"]) else "down"
        dense_ready = state["dense"]["status"] == "ready"
        rr = state["rerank"]
        strategies = ["bm25"] if snap else []
        if dense_ready:
            strategies += ["dense", "hybrid"]
        es = state["es_backend"]
        notes = [*([state["load_error"]] if state["load_error"] else []),
                 *(["generator configured; live health未实测（不标称 up）"] if gen_status == "down" else []),
                 *([f"dense leg: {state['dense']['status']}（{state['dense']['reason']}）"]
                   if not dense_ready else [f"dense leg: up（{state['dense']['backend'].describe()}）"]),
                 *(["es-ik lexical leg（IKB_ES_URL/IKB_ES_INDEX）已注册（hybrid 词法腿优先）"]
                   if es else []),
                 *([f"rerank leg（QA 证据链路）: {rr['status']}（live health未实测，不标称 up；"
                    f"QA 证据链路重排为 API 行为变更，红/蓝口径见 stage 文档 §15）"]
                   if rr["enabled"] and rr["status"] == "configured" else []),
                 *([f"rerank leg（QA 证据链路）: error（{rr['reason']}）"]
                   if rr["status"] in {"down", "error"} else []),
                 *([f"ingestion 任务面: plan 模式（门禁+分块计划纯计算）；commit 未启用"
                    f"（不写索引/存储，IndexRevision 不生成）"]
                   if not state["ingestion"]["commit"] else
                   ["ingestion 任务面: commit 模式已启用（仅登记内存态血缘记录；"
                    "无 IndexRevision，检索不可见——M7 边界如实标注）"])]
        body = HealthResponse(
            status="degraded" if (snap is None or state["load_error"]) else "ok",
            corpus_snapshot=(snap.corpus_version if snap else "none"),
            chunk_version=CHUNK_VERSION,
            strategy_available=strategies,
            components=HealthComponents(lexical_index=state["backend"].health(),
                                        dense_endpoint=("up" if dense_ready
                                                        else "down" if state["dense"]["status"] == "error"
                                                        else "disabled"),
                                        reranker=("disabled" if not rr["enabled"] else "down"),
                                        generator=gen_status,
                                        ingestion="up"),
        )
        notes_payload = body.model_dump()
        notes_payload["notes"] = notes
        return JSONResponse(status_code=200, content=notes_payload)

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

        dense_ready = state["dense"]["status"] == "ready"
        if payload.strategy != Strategy.bm25 and not dense_ready:
            return _error(
                UNAVAILABLE,
                "EMBEDDING_UNAVAILABLE",
                f"strategy={payload.strategy.value} 需要 dense 腿就绪；当前 {state['dense']['status']}"
                f"（{state['dense']['reason']}）；dense/hybrid 未开通时如实 503，可改用 strategy=bm25",
                detail={"strategy": payload.strategy.value,
                        "dense_reason": state["dense"]["reason"],
                        "fusion_note": "dense 腿未就绪不冒充 dense/hybrid；可改用 strategy=bm25"},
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
        comp_of: dict[str, dict] = {}
        fusion_note: list[str] = []
        stage = "lexical"
        if payload.strategy == Strategy.bm25:
            found = retrieve_hits(payload.query, payload.top_k, filters)
            comp_of = {cid: {"bm25": {"score": round(score, 6), "rank": rank}}
                       for rank, (_, cid, score, _e) in enumerate(found, start=1)}
        else:
            try:
                qvec, embed_model = embed_query(payload.query)
            except GatewayUnavailable as exc:
                return _error(
                    UNAVAILABLE, "EMBEDDING_UNAVAILABLE",
                    f"查询向量化失败（fail-closed）：{exc}",
                    detail={"strategy": payload.strategy.value})
            dense_backend = state["dense"]["backend"]
            try:
                dense_raw = dense_backend.vector_search(qvec, payload.top_k, filters)
            except BackendUnsupported as exc:
                return _error(
                    UNAVAILABLE, "EMBEDDING_UNAVAILABLE",
                    f"dense 腿向量维度不一致（缓存与当前 embedding 模型不匹配）：{exc}",
                    detail={"strategy": payload.strategy.value})
            if payload.strategy == Strategy.dense:
                stage = "dense"
                found = join_hits(dense_raw)
                comp_of = {cid: {"cosine": {"score": round(score, 6), "rank": rank},
                                  "embed_model": embed_model}
                           for rank, (cid, score) in enumerate(dense_raw, start=1)}
            else:
                stage = "hybrid"
                lex_raw: list[tuple[str, float]] = []
                lex_name = None
                for lname, backend in ([("es-ik", state["es_backend"])]
                                       if state["es_backend"] else []
                                       ) + [("bm25", state["backend"])]:
                    try:
                        lex_raw = backend.lexical_search(payload.query, payload.top_k, filters)
                        lex_name = lname
                        break
                    except Exception as exc:  # noqa: BLE001 — 腿降级如实注记（rrf fail-safe 语义）
                        fusion_note.append(f"lex_leg_degraded:{lname}:{type(exc).__name__}")
                rank_lists = [lst for lst in (lex_raw, dense_raw) if lst]
                if not rank_lists:
                    return _error(UNAVAILABLE, "KB_NOT_READY", "hybrid 两腿均无结果")
                if not lex_raw:
                    fusion_note.append("lex_leg_unavailable:hybrid 退化为 dense 单腿序")
                fused = rrf_fuse_chunks(rank_lists)
                fused = fused[: payload.top_k]
                found = join_hits(fused)
                lex_rank = {cid: r for r, (cid, _s) in enumerate(lex_raw, start=1)}
                dense_rank = {cid: (r, s) for r, (cid, s) in enumerate(dense_raw, start=1)}
                comp_of = {}
                for rank, (cid, score) in enumerate(fused, start=1):
                    d_rank, d_cos = dense_rank.get(cid), None
                    comp_of[cid] = {"rrf": {"score": round(score, 6), "rank": rank},
                                     "legs": {
                                         "lex": {"name": lex_name, "rank": lex_rank.get(cid)},
                                         "dense": {} if d_rank is None else {
                                             "rank": d_rank[0], "cosine": round(d_rank[1], 6),
                                             "embed_model": embed_model}}}
        latency_ms = int((time.perf_counter() - started) * 1000)
        hits = [
            Hit(
                chunk_id=cid,
                document_id=entry.document_id,
                document_version_id=entry.document_version_id,
                kb_id=entry.kb_id,
                stage=stage,
                rank=rank,
                score=score,
                text=entry.text,
                heading_path=None,
                source_locator=SourceLocator(),  # M0 无结构定位信息，全部字段 null（不编造）
                score_components=comp_of.get(cid, {"score": round(score, 6), "rank": rank}),
            )
            for rank, cid, score, entry in found
        ]
        post_filter = bool(filters.sensitivity_max or filters.tags)
        if fusion_note and stage == "hybrid":
            for comp in comp_of.values():
                comp["legs"]["fusion_note"] = list(fusion_note)
        return JSONResponse(
            status_code=200,
            content=SearchResponse(
                index_revision=active_revision() or "",
                strategy=payload.strategy.value,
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
        rr_notes: list[str] = []
        found: list[tuple]
        if state["rerank"]["enabled"]:
            rr_error, found, rr_notes = _qa_retrieve_rerank(payload, filters)
            if rr_error is not None:
                return rr_error
        else:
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
                notes=["受权范围内无检索证据；按红线拒答，不编造", *rr_notes],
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
                notes=[*rr_notes, "RAG_CORE_ANSWER_MODE=evidence_only：未调用生成模型；answer 为受权证据"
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

        notes = [*rr_notes,
                 "引用语义=evidence_listed：列出示给模型的证据；答案正文含【eN】标注",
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

    # ---- M7 ingestion 任务面（契约 v0.1 §二/§三对齐：计划级 + 受权从严） ----
    @app.post("/v1/ingestion/jobs")
    async def create_ingestion_job(request: Request) -> JSONResponse:
        """文本直提 → 解析门禁判定 + 分块计划（纯计算），commit 仅登记内存态血缘。

        fail-closed：
        - 写路径受权从严：kb_id ∉ scope.kb_ids → 403 SCOPE_KB_MISMATCH；
          申请 sensitivity > scope.max_sensitivity → 403 SCOPE_SENSITIVITY_EXCEEDED；
        - mode=commit 而服务端未启用（IKB_INGEST_COMMIT）→ 503 INGEST_COMMIT_DISABLED，
          不静默降级为 plan（请求歧义如实拒绝）；
        - 单通道直提 → 门禁 gate_skipped（不伪称已校验，与 §10.6 门禁语义同源）；
        - 不写检索索引/持久层：IndexRevision 不生成，正文不落服务端状态。
        """
        auth_resp = auth_guard(request)
        if auth_resp is not None:
            return auth_resp
        try:
            payload = IngestionRequest.model_validate(await request.json())
        except ValidationError as exc:
            return _error(
                UNPROCESSABLE, "INVALID_REQUEST",
                "请求体不满足 ingestion 接口校验（title/text/mime/sensitivity 等）",
                detail={"errors": exc.errors(include_url=False)[:5]},
            )
        try:
            verify_scope(payload.authorized_scope.model_dump(),
                         os.environ.get(HMAC_SECRET_ENV))
        except ScopeRejected as exc:
            return _error(UNAUTHORIZED, exc.code, exc.message)
        scope = payload.authorized_scope
        if scope.kb_ids and payload.kb_id not in scope.kb_ids:
            return _error(FORBIDDEN, "SCOPE_KB_MISMATCH",
                          f"kb_id={payload.kb_id} 不在 authorized_scope.kb_ids 内"
                          "（写路径受权从严）",
                          detail={"kb_ids": scope.kb_ids})
        if scope.max_sensitivity and SENSITIVITY_ORDER[payload.sensitivity] > \
                SENSITIVITY_ORDER[scope.max_sensitivity]:
            return _error(
                FORBIDDEN, "SCOPE_SENSITIVITY_EXCEEDED",
                f"申请 sensitivity={payload.sensitivity} 超出 scope 上限"
                f"（{scope.max_sensitivity}）；写路径受权从严",
                detail={"requested": payload.sensitivity, "scope_max": scope.max_sensitivity})
        commit_requested = payload.mode == "commit"
        if commit_requested and not state["ingestion"]["commit"]:
            return _error(
                UNAVAILABLE, "INGEST_COMMIT_DISABLED",
                "commit 模式未在服务端启用（IKB_INGEST_COMMIT）；计划结果可用 mode=plan 获取",
                detail={"commit_enabled": False})
        if state["snapshot"] is None or state["load_error"]:
            # 计划能力不依赖语料（纯计算），但与 KB_NOT_READY 口径一致：快照不可用不受理
            return _error(UNAVAILABLE, "KB_NOT_READY", "语料快照未就绪（装载失败）——"
                         "ingestion 计划暂不可用（fail-closed）")

        # 解析门禁（§10.6 门禁语义：gate_skipped 不得伪称已校验）
        if payload.primary_text is not None and payload.textlayer_text is not None:
            g = parse_gate_evaluate(payload.primary_text, payload.textlayer_text)
            gate_decision, gate_reasons = g.decision, list(g.reasons)
        else:
            gate_decision = "gate_skipped"
            gate_reasons = ["单通道直提文本：无主通道/文本层对照，门禁不适用（如实跳过）"]

        # id 语义（M7）：document/version id 由内容摘要确定性派生（同文幂等——
        # 重复计划/提交得到同一 id，便于去重判定）；job/parse_job id 逐次唯一。
        digest = hashlib.sha256(
            f"{payload.kb_id}|{payload.title}|{payload.text}".encode("utf-8")).hexdigest()
        now = int(time.time())
        ing = state["ingestion"]
        ing["seq"] += 1
        document_id = f"doc_{digest}"
        version_id = f"ver_{digest}"
        parse_job_id = f"pj_{ing['seq']:06d}"
        job_id = f"ing_{now}_{ing['seq']:06d}"

        chunks = chunk_document(document_id, payload.sensitivity, payload.text,
                                kb_id=payload.kb_id)
        status = "committed_unindexed" if commit_requested else "planned_dry_run"
        notes = [
            "任务面为计划级输出：parse_gate 判定 + chunker 分块计划；未写检索索引/存储",
            "IndexRevision 未生成：bm25/dense/hybrid 检索不含本文档（不冒充已入检索）",
            "任务记录为内存态（进程重启即失，非持久化）；正文不落服务端状态（数据最小化）",
        ]
        if commit_requested:
            notes.insert(0, "committed_unindexed：Document/Version/ParseJob/Chunk 血缘对象"
                            "已登记于任务记录；检索可见性待 index revision 打通（未实现）")
        else:
            notes.append("mode=plan：未提交入库；commit 需服务端 IKB_INGEST_COMMIT=1 且请求 mode=commit")
        if gate_decision == "fallback_required":
            notes.append("解析门禁 fallback_required：主通道数值覆盖不足，按既定门禁语义建议"
                         "切文本层通道；是否切由调用方决定（本接口不代判）")

        rec = IngestionJobResponse(
            job_id=job_id, status=status, kb_id=payload.kb_id,
            document_id=document_id, version_id=version_id, parse_job_id=parse_job_id,
            sensitivity=payload.sensitivity, mime=payload.mime,
            content_sha16=digest,
            gate_decision=gate_decision, gate_reasons=gate_reasons,
            chunk_count=len(chunks),
            chunks=[IngestionChunkPlan(chunk_id=c.chunk_id,
                                       heading=c.heading_path or "",
                                       size=len(c.text)) for c in chunks],
            created_at=now,
            notes=notes,
        )
        ing["jobs"][job_id] = rec.model_dump()
        return JSONResponse(status_code=201, content=rec.model_dump())

    @app.get("/v1/ingestion/jobs/{job_id}")
    def get_ingestion_job(job_id: str, request: Request) -> JSONResponse:
        auth_resp = auth_guard(request)
        if auth_resp is not None:
            return auth_resp
        rec = state["ingestion"]["jobs"].get(job_id)
        if rec is None:
            return _error(NOT_FOUND, "INGESTION_JOB_NOT_FOUND",
                          "任务不存在或进程已重启（任务记录为内存态，非持久化——如实）")
        return JSONResponse(status_code=200, content=rec)

    return app


app = create_app()
