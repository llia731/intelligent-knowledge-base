"""FastAPI 应用（M0-M7：health + 检索 + M4 融合解析路径 + M5 单遍 QA + §16 重排腿
+ M7 ingestion 任务面（契约 v0.1 计划级对齐，fail-closed）+ M10 检索可见闭环 + 运行遥测。

fail-closed 约定：
- RAG_CORE_INTERNAL_TOKEN 未配置 → 全部受保护接口 401。
- 语料快照缺失/校验失败 → 服务可启动，但健康 'degraded' 且检索 503 KB_NOT_READY。
- dense/hybrid 依赖的后端未注册 → 503 EMBEDDING_UNAVAILABLE（retriable，如实）。
- 生成网关（内网）配置缺失/不可达/模型交集为空 → 503 GENERATOR_UNAVAILABLE。
- 生成并发预算（C1，opt-in IKB_GEN_MAX_CONCURRENCY=正整数）：满额 → 503
  GENERATOR_BUSY（retriable=true，可稍后重试；快速如实拒绝，不排队不假等待）；
  未配置 → 不限并发（行为与历史版本一致）。生成调用经线程池执行（事件循环在
  长生成期间保持响应，health/检索不再被头阻塞）。
- QA 重排腿（IKB_RERANK_ENABLED=1 opt-in）：候选池依赖腿缺失/重排网关异常 → 503
  RERANK_UNAVAILABLE（fail-closed，不退词法冒充开通）；默认关闭时 QA 行为与 M5 验收一致。
- ingestion 任务面：mode=plan 纯计算（门禁+分块计划，不写索引/存储）；mode=commit 需
  服务端显式启用（IKB_INGEST_COMMIT=1）。M10 起 commit 结果**如实二分**：
  ES 词法腿已配置 → 索引写入成功（事务性：内存血缘登记 + IndexRevision 推进，
  committed_indexed，检索可见）；无 ES 腿 → 仅登记内存态血缘（committed_unindexed，
  检索不可见，同 M7 边界）。dense 腿锁定快照版本（增量文档仅词法可见，如实注记）。
- 运行遥测（IKB_EVAL_TELEMETRY=<目录> opt-in）：JSONL 按日滚动，事件最小化
  （query/scope 只落哈希），best-effort 写失败不影响主流程；在线数据不作质量声称。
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
from starlette.concurrency import run_in_threadpool

from ragcore.adapters.search.base import BackendUnsupported
from ragcore.adapters.search.dense import InprocVectorBackend
from ragcore.adapters.search.es_lex import ElasticLexBackend
from ragcore.adapters.search.inproc_bm25 import Bm25Config, InprocBM25Backend
from ragcore.adapters.search.rrf_fusion import rrf_fuse_chunks
from ragcore.adapters.cards import CardFaceIndex, card_face_text
from ragcore.eval import corpus as corpus_mod
from ragcore.eval.telemetry import TELEMETRY_ENV, TelemetrySink, sha16
from ragcore.generative.budget import GeneratorBusy, GenerationBudget
from ragcore.generative.gateway_client import (
    QA_SYSTEM_PROMPT,
    EmbeddingClient,
    GatewayClient,
    GatewayUnavailable,
    RerankClient,
    build_evidence_prompt,
)
from ragcore.generative.presentation import sanitize_answer
from ragcore.pipeline.chunker import CHUNK_VERSION, chunk_document
from ragcore.pipeline.dyn_store import DynLedger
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
    IngestionEvent,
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
TELEMETRY_DIR_ENV = TELEMETRY_ENV               # 运行遥测目录 opt-in（M10 工作包3）
DENSE_REBUILD_ENV = "IKB_DENSE_AUTO_REBUILD"    # dense 腿增量重建 opt-in（M10.1）
DYN_LEDGER_ENV = "RAG_CORE_DYN_LEDGER"          # 增量装订台账目录 opt-in（M10.1）
CARD_INDEX_ENV = "IKB_CARD_INDEX"               # 卡片证据腿派生索引 opt-in（ask 形态 A）
CARD_TOP_K = 3                                  # 预研对照腿口径：top-3 卡片追加

ACTIVE_REVISION_PREFIX = "rev_"
RETRIABLE = {"EMBEDDING_UNAVAILABLE", "GENERATOR_UNAVAILABLE", "GENERATOR_BUSY",
             "KB_NOT_READY", "RERANK_UNAVAILABLE"}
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
               rerank_transport=None,
               es_transport=None) -> FastAPI:
    """gateway/embed/rerank/es transport 可注入（测试不触网）；缺省=默认 urllib 的内网客户端。"""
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
        "dense": {"status": "disabled", "reason": "IKB_DENSE_VECTOR_CACHE 未配置",
                  "backend": None},
        # M10.1 dense 增量重建状态与持久化锚点（raw_matrix 为装载时原始矩阵，
        # 增量行 vstack 后原子替换回缓存文件；顺序表与台账重放全序对齐）
        "dense_raw": None,
        "dense_rebuild": {"enabled": False, "note": None},
        # 增量装订台账（M10.1）：RAG_CORE_DYN_LEDGER=<目录> opt-in；无台账时保持 M7
        # 内存语义（健康注记如实说明重启后果）
        "ledger": DynLedger(os.environ.get(DYN_LEDGER_ENV)),
        # rerank 重排腿（QA 证据链路）：显式 opt-in（IKB_RERANK_ENABLED=1）；
        # enabled 时仅代表配置生效，live 健康不标称 up（与 generator 同口径）
        "rerank": {"enabled": False, "status": "disabled", "reason": "IKB_RERANK_ENABLED 未配置",
                   "client": None},
        # ingestion 任务面（M7）：plan 纯计算恒可用；commit 需 IKB_INGEST_COMMIT=1；
        # 任务记录为内存态（进程重启即失——如实标注，非持久化）
        "ingestion": {"commit": False, "jobs": {}, "seq": 0},
        # M10 增量语料注册表（检索可见闭环）：ES 写入成功后事务性登记；
        # chunks 为 chunk 对象表，docs 为文档级血缘与修订登记（均为内存态）
        "dyn": {"chunks": {}, "docs": {}},
        # IndexRevision 推进序号：0=快照基线修订；每次成功的索引写入递增
        "revision_seq": 0,
        # 生成并发预算（C1，opt-in IKB_GEN_MAX_CONCURRENCY）：create_app 期捕获，
        # 与重排/commit/rebuild 同"启动期开关"语义（改 env 需重启实例如实生效）
        "gen_budget": GenerationBudget.from_env(),
        # 运行遥测（M10 工作包3）：IKB_EVAL_TELEMETRY=<目录> opt-in，best-effort
        "telemetry": TelemetrySink(os.environ.get(TELEMETRY_DIR_ENV)),
        # 卡片证据腿（ask 形态 A，opt-in IKB_CARD_INDEX=<派生索引文件>）：
        # 未配置=功能不存在（零注记、行为与历史逐位一致）；配置但载入失败=fail-closed
        # 如实 error 状态，card_augment 请求注记后走纯基线（不静默、不 503）
        "cards": {"status": "disabled", "reason": None, "index": None},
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

    # ---- 增量台账重放（M10.1，opt-in RAG_CORE_DYN_LEDGER=目录）----
    # 已 commit 增量跨重启恢复：重放用同一 chunker（chunk id 内容摘要确定性派生 →
    # 与在线注册逐字一致，零猜测对齐）；重放行数 = 修订推进序号。
    # ES 索引内容以持久化为准（不重写、启动零 ES 写流量）；词汇腿重建含增量。
    rows = state["ledger"].load() if state["load_error"] is None else []
    replayed = 0
    for row in rows:
        try:
            rc = chunk_document(row["document_id"], row["sensitivity"], row["text"],
                                kb_id=row.get("kb_id"))
        except Exception:  # noqa: BLE001 — 坏行如实跳过（不中断重放、不伪造成功）
            state["ledger"].skipped += 1
            continue
        for c in rc:
            state["dyn"]["chunks"][c.chunk_id] = c
        state["dyn"]["docs"][row["document_id"]] = {
            "title": row.get("title", ""), "mime": row.get("mime", ""),
            "kb_id": row.get("kb_id", ""), "version_id": row.get("version_id", ""),
            "sensitivity": row.get("sensitivity", ""),
            "chunk_count": len(rc), "chunk_version": row.get("chunk_version", ""),
            "committed_at": row.get("committed_at", ""), "replayed": True,
        }
        replayed += 1
    state["revision_seq"] = replayed  # 每次成功 commit 恰好一行 → 行数即序号
    state["ledger_replay"] = {"rows": replayed,
                              "docs": len(state["dyn"]["docs"]),
                              "skipped": state["ledger"].skipped}
    if replayed:
        state["backend"].index_chunks(
            list(state["chunks"]) + list(state["dyn"]["chunks"].values()))

    # ---- ES 词法腿（env opt-in；hybrid 的 lexical 腿优先用 ES-ik，缺省退 inproc BM25；
    #      M10 起亦为 ingestion commit 的索引写目标） ----
    es_url, es_index = os.environ.get(ES_URL_ENV), os.environ.get(ES_INDEX_ENV)
    if es_url and es_index:
        state["es_backend"] = ElasticLexBackend(es_url, es_index, transport=es_transport)
        # M10.2 启动对账（自愈）：台账重放恢复的增量对 ES **幂等覆盖重写**（bulk
        # _id=chunk_id 覆盖式）——修复运维误删索引/数据漂移造成的增量词法缺口；
        # 失败不 fatal（不 boot 失败）：note 如实，bm25 内存腿已含增量。
        if state["ledger_replay"]["rows"] and state["dyn"]["chunks"]:
            try:
                state["es_backend"].index_chunks(list(state["dyn"]["chunks"].values()))
                state["ledger_replay"]["es_reconciled"] = True
            except Exception as exc:  # noqa: BLE001 — 对账失败如实注记（增量以索引现状为准）
                state["ledger_replay"]["es_error"] = str(exc)[:160]

    # ---- dense 腿装载（fail-closed：对不齐即不启用，绝不猜测顺序） ----
    # ---- dense 腿装载（fail-closed：对不齐即不启用，绝不猜测顺序；M10.1 起允许
    #      精确前缀对齐——台账重放/重建未续写时的确定性子集，见下方注记） ----
    cache = os.environ.get(DENSE_CACHE_ENV)
    if cache and state["chunks"]:
        try:
            ids = json.loads(Path(cache + ".ids.json").read_text(encoding="utf-8"))
            vec = np.load(cache)
            if len(ids) != vec.shape[0]:
                raise ValueError(f"ids/matrix misaligned: {len(ids)} != {vec.shape[0]}")
            # 当前语料全序 = 快照基线 + 台账重放增量（插入序 = commit 序）
            full_ids = ([c.chunk_id for c in state["chunks"]]
                        + list(state["dyn"]["chunks"].keys()))
            if ids == full_ids:
                prefix_only = False
            elif len(ids) <= len(full_ids) and full_ids[: len(ids)] == ids:
                # 精确前缀对齐（M10.1）：缓存覆盖基线（或基线+部分增量）且顺序逐位一致——
                # 缓存外的增量文档 dense 不可见（仅词法），这是可判定的确定性子集关系，
                # 非"顺序猜测"；越界/乱序仍拒载 fail-closed。
                prefix_only = True
            else:
                raise ValueError("cache chunk order != rebuilt chunk order (fail-closed)")
            sens = {c.chunk_id: c.sensitivity
                    for c in state["chunks"] + list(state["dyn"]["chunks"].values())}
            state["dense"]["backend"] = InprocVectorBackend(
                ids, vec, {i: sens[i] for i in ids})
            state["dense"]["status"] = "ready"
            state["dense"]["reason"] = None
            if prefix_only:
                state["dense"]["prefix_note"] = (
                    f"dense 缓存覆盖当前语料序前缀（{len(ids)}/{len(full_ids)}）："
                    "后续增量仅词法可见（重建未启用或缓存未续写）")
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

    # ---- 卡片证据腿载入（ask 形态 A；opt-in IKB_CARD_INDEX=<派生索引文件>）----
    if os.environ.get(CARD_INDEX_ENV):
        cards_path = Path(os.environ[CARD_INDEX_ENV])
        try:
            state["cards"] = {"status": "ready", "reason": None,
                              "index": CardFaceIndex(cards_path)}
        except Exception as exc:  # noqa: BLE001 — fail-closed：坏索引如实 error 不猜测
            state["cards"] = {"status": "error", "reason": f"card index load failed: {exc}",
                              "index": None}

    # ---- dense 增量重建 opt-in（M10.1；启动期捕获，与 commit 同"开关式 API 行为"）----
    state["dense_rebuild"]["enabled"] = os.environ.get(DENSE_REBUILD_ENV, "").strip().lower() in {
        "1", "true", "yes", "on"}

    def auth_guard(request: Request) -> JSONResponse | None:
        try:
            verify_token(request.headers.get("X-Internal-Auth"), os.environ.get(INTERNAL_TOKEN_ENV))
        except ScopeRejected as exc:
            return _error(UNAUTHORIZED, exc.code, exc.message)
        return None

    def _tele_record(request: Request, resp: JSONResponse, event: str) -> None:
        """端点级遥测封装（M10 工作包3，best-effort）：

        meta 未设置（未过 token/scope 验签）→ 跳过（观测面是运营数据，不含未授权噪声）；
        解析响应体抽取运营字段（延迟/命中数/拒绝/证据数），不二次读请求体；
        固定 schema 见 eval/telemetry.py —— query/scope 只落哈希，不落原文。
        """
        meta = getattr(request.state, "tele", None)
        if meta is None:
            return
        try:
            data = json.loads(resp.body)
        except Exception:  # noqa: BLE001 — 遥测失败不影响主响应（sink 状态如实进 health）
            data = {}
        ok = resp.status_code == 200
        attrs: dict = {**meta,
                       "http_status": resp.status_code,
                       "index_revision": active_revision(),
                       "error_code": data.get("error_code") if not ok else None,
                       "latency_ms": data.get("latency_ms") if ok else None,
                       "hit_count": len(data.get("hits") or []) if ok else None,
                       "hit_doc_ids": (sorted({h.get("document_id")
                                               for h in (data.get("hits") or [])
                                               if h.get("document_id")})[:10] if ok else None),
                       "retrieval_ms": data.get("retrieval_latency_ms"),
                       "evidence_count": len(data.get("evidence_map") or []),
                       "answer_status": data.get("answer_status"),
                       "model_id": data.get("model_id"),
                       "generation_ms": data.get("generation_latency_ms")}
        state["telemetry"].emit(event, attrs)

    def active_revision() -> Optional[str]:
        """激活修订：快照基线 rev_<corpus_version>；增量索引写入推进 _i<n> 后缀（M10）。"""
        snap = state["snapshot"]
        if snap is None:
            return None
        base = ACTIVE_REVISION_PREFIX + snap.corpus_version
        seq = state["revision_seq"]
        return base if seq == 0 else f"{base}_i{seq}"

    def merged_chunk_map() -> dict:
        """检索可见 chunk 全集 = 快照语料 + 已 commit 入 ES 的增量（M10 闭环）。"""
        merged = {c.chunk_id: c for c in state["chunks"]}
        merged.update(state["dyn"]["chunks"])
        return merged

    def dense_locked_note() -> Optional[str]:
        """dense 腿增量可见性的如实注记（按重建 opt-in 二分）。"""
        if state["dyn"]["chunks"] and state["dense"]["status"] == "ready":
            if state["dense_rebuild"]["enabled"]:
                return ("dense 腿增量重建已启用（opt-in IKB_DENSE_AUTO_REBUILD）：commit 时"
                        "现算 increment 向量并入 dense 腿并原子续写向量缓存；"
                        "扩展失败时该增量回退仅词法可见（commit 词法闭环不受影响）")
            return (f"dense 腿锁定快照 {state['snapshot'].corpus_version}（向量缓存全序对齐，"
                    f"未启用增量重建）：增量文档仅词法（bm25/ES-ik）可见，dense/hybrid 的 dense "
                    f"腿与 rerank dense 池不含增量；重建策略见索引 §7 待办")

    def dense_extend(chunks) -> Optional[str]:
        """dense 腿增量扩展（M10.1 opt-in）：现算 chunk 向量 → append → 原子续写缓存。

        返回 None=成功；否则返回如实失败原因。**不回滚 commit**（ES/内存词法闭环已成立，
        dense 扩展是增强步）；embedding/维度/对齐失败一律 fail-closed 如实注记。
        缓存续写要求本进程是缓存唯一写者（多实例共享同一缓存文件时只允许一个实例开启
        IKB_DENSE_AUTO_REBUILD，诚实约束见 README）。
        """
        d = state["dense"]
        if d["status"] != "ready":
            return f"dense 腿未就绪（{d['status']}：{d['reason']}），跳过增量扩展"
        if state["dense_rebuild"].get("enabled") is not True:
            return None
        try:
            model_id = state["embed_client"].resolve_model()
            vecs = state["embed_client"].embed([c.text for c in chunks], model_id)
        except Exception as exc:  # noqa: BLE001 — embedding fail-closed，增量回退词法可见
            return f"embedding 不可用：{exc}"
        be = d["backend"]
        try:
            be.append([c.chunk_id for c in chunks], np.asarray(vecs, dtype=np.float32),
                      {c.chunk_id: c.sensitivity for c in chunks})
        except Exception as exc:  # noqa: BLE001 — 维度/对齐拒绝即不扩展（不猜测）
            return f"dense 扩展被拒（fail-closed）：{exc}"
        cache = os.environ.get(DENSE_CACHE_ENV)
        if not cache:
            state["dense_rebuild"]["note"] = "缓存路径未配置：扩展仅运行态（重启即失，如实）"
            return None
        try:
            ids_mat, mat = be.export_cache()
            tmp_n, tmp_i = cache + ".m10tmp", cache + ".ids.json.m10tmp"
            with open(tmp_n, "wb") as fh:
                np.save(fh, mat)
            with open(tmp_i, "w", encoding="utf-8") as fh:
                json.dump(ids_mat, fh, ensure_ascii=False)
            Path(tmp_n).replace(cache)          # 同目录原子替换
            Path(tmp_i).replace(cache + ".ids.json")
            state["dense_raw"] = {"chunks": len(ids_mat), "dim": be.dim, "model": model_id}
            return None
        except Exception as exc:  # noqa: BLE001 — 续写失败：运行态已生效，持久化滞后如实报
            return f"向量缓存续写失败（运行态已生效，重启后需依台账重放续写）：{exc}"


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
        by_chunk = merged_chunk_map()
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
        chunks_by_id = merged_chunk_map()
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
        tele = state["telemetry"]
        bud = state["gen_budget"].status()
        notes = [*([state["load_error"]] if state["load_error"] else []),
                 *(["generator configured; live health未实测（不标称 up）"] if gen_status == "down" else []),
                 *([f"dense leg: {state['dense']['status']}（{state['dense']['reason']}）"]
                   if not dense_ready else [f"dense leg: up（{state['dense']['backend'].describe()}）"]),
                 *(["es-ik lexical leg（IKB_ES_URL/IKB_ES_INDEX）已注册（hybrid 词法腿优先）"]
                   if es else []),
                 *([dense_locked_note()] if dense_locked_note() else []),
                 *([state["dense"]["prefix_note"]] if state["dense"].get("prefix_note") else []),
                 *([f"dense 增量重建: enabled（opt-in：commit 时现算增量向量扩展 dense 腿并为"
                    f"原子续写缓存；多实例共享同一缓存文件时只允许单实例开启）"]
                   if state["dense_rebuild"]["enabled"] else []),
                 *([(f"增量台账: {state['ledger_replay']['rows']} 行重放"
                     + (f"（坏行跳过 {state['ledger_replay']['skipped']}）"
                        if state["ledger_replay"]["skipped"] else "")
                     + f"，{state['ledger_replay']['docs']} 个增量文档血缘已恢复，"
                     "修订序=台账行数；"
                     + ("ES 对账完成（幂等覆盖重写增量 chunks，索引漂移已修复）"
                        if state["ledger_replay"].get("es_reconciled") else
                        f"ES 对账失败（{state['ledger_replay'].get('es_error', 'es 腿未配置')}）"
                        "——增量词法可见性以索引现状为准，bm25 内存腿不受影响（如实）"))
                   ] if state["ledger_replay"]["rows"] else []),
                 *(["增量台账: 未启用（RAG_CORE_DYN_LEDGER）——commit 增量内存血缘重启即失，"
                    "需离线装载对账（如实）"]
                   if state["ledger"].path is None and state["ingestion"]["commit"] else []),
                 *([f"rerank leg（QA 证据链路）: {rr['status']}（live health未实测，不标称 up；"
                    f"QA 证据链路重排为 API 行为变更，红/蓝口径见 stage 文档 §15）"]
                   if rr["enabled"] and rr["status"] == "configured" else []),
                 *([f"rerank leg（QA 证据链路）: error（{rr['reason']}）"]
                   if rr["status"] in {"down", "error"} else []),
                 *([f"ingestion 任务面: commit 模式已启用"
                    + ("（ES 词法腿已配置：commit 事务性写入索引并推进 IndexRevision，"
                       "增量文档词法可见——committed_indexed）"
                       if es else
                       "（无 ES 词法腿可写：commit 仅登记内存态血缘，检索不可见"
                       "——committed_unindexed，M7/M10 边界如实标注）")]
                   if state["ingestion"]["commit"] else
                   ["ingestion 任务面: plan 模式（门禁+分块计划纯计算）；commit 未启用"
                    "（不写索引/存储，IndexRevision 不生成）"]),
                 *([f"运行遥测: {tele.status}（{tele.describe()['base_dir']}；JSONL 按日滚动；"
                    f"query/scope 仅落哈希不落原文；在线数据不作质量声称）"]
                   if tele.status == "ready" else
                    ([f"运行遥测: error（{tele.reason}）"] if tele.status == "error" else [])),
                  *([f"生成并发预算: max={bud['max']}（opt-in IKB_GEN_MAX_CONCURRENCY；"
                     f"实例级闸只限生成 chat；满额=快速 503 GENERATOR_BUSY 可重试；"
                     f"active={bud['active']} rejected_total={bud['rejected_total']}）"]
                    if bud["enabled"] else
                    ([f"生成并发预算: error（{bud['error']}）——当前不限并发（如实）"]
                     if bud["error"] else [])),
                 *([f"卡片证据腿（形态 A）: ready（cards={state['cards']['index'].count}，"
                    f"top_k={CARD_TOP_K}，index_file={os.environ.get(CARD_INDEX_ENV)}，"
                    f"sha16={state['cards']['index'].file_sha16}，"
                    f"master={state['cards']['index'].master_sha16}；卡面预研口径注记"
                    "（quote+五字段，基线证据原序保留后追加））"]
                   if state["cards"]["status"] == "ready" else
                   ([f"卡片证据腿（形态 A）: error（{state['cards']['reason']}）——"
                     "card_augment 请求将如实注记后走纯基线（fail-closed）"]
                    if state["cards"]["status"] == "error" else []))]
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
        resp = await _search_impl(request)
        _tele_record(request, resp, "retrieval.search")
        return resp

    async def _search_impl(request: Request) -> JSONResponse:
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
        request.state.tele = {"query_hash": sha16(payload.query), "kb_id": payload.kb_id,
                              "strategy": payload.strategy.value, "top_k": payload.top_k}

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
                if rank_lists:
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
                else:
                    # 两腿均正常返回空 → 受权范围内真没有资料，200 空结果（与 bm25/dense
                    # 空结果同语义），不再误报 503 KB_NOT_READY（外部审查 G1 修订）。
                    # 词法腿真故障仍由上面 try/except 记 lex_leg_degraded，随响应头透出。
                    fusion_note.append("hybrid_both_legs_empty")
                    found = []
                    comp_of = {}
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
        resp = SearchResponse(
            index_revision=active_revision() or "",
            strategy=payload.strategy.value,
            filter_pushdown="post_filter" if post_filter else "native",
            latency_ms=latency_ms,
            hits=hits,
        ).model_dump()
        content = JSONResponse(status_code=200, content=resp)
        if stage == "hybrid" and not hits and fusion_note:
            # 空结果时融合注记无处附着的命中小节，改由响应头如实透出（G1 修订配套）。
            content.headers["X-Rag-Fusion-Note"] = ";".join(fusion_note)[:512]
        return content

    @app.post("/v1/qa/answer")
    async def answer(request: Request) -> JSONResponse:
        resp = await _answer_impl(request)
        _tele_record(request, resp, "qa.answer")
        return resp

    async def _answer_impl(request: Request) -> JSONResponse:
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
        request.state.tele = {"query_hash": sha16(payload.query), "kb_id": payload.kb_id,
                              "strategy": "rerank" if state["rerank"]["enabled"] else "bm25",
                              "top_k": payload.top_k,
                              "rr_used": False}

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

        # ---- 卡片证据腿（ask 形态 A；只加不改：基线证据原序原文本保留，CARD 追加）----
        # 口径 = 预研对照腿 v2 实测语义（基线证据原序 + top-3 卡片摘录追加，零缺失）。
        # fail-closed：请求 card_augment 而腿未就绪 → notes 如实注记后走纯基线；
        # 基线空（refused）路径不引入卡片——拒答防线语义与预研 C 组口径一致，零变更。
        notes_cards: list[str] = []
        if payload.card_augment:
            cs = state["cards"]
            if cs["status"] != "ready" or cs["index"] is None:
                notes_cards = [f"card_augment 请求被如实降级（fail-closed：卡片腿未就绪，"
                               f"status={cs['status']}，{cs['reason'] or 'IKB_CARD_INDEX 未配置'}）——"
                               "本答走纯基线证据，无卡片条目"]
            else:
                cidx: CardFaceIndex = cs["index"]
                t0_cards = time.perf_counter()
                card_hits = cidx.search(payload.query, CARD_TOP_K)
                card_ms = int((time.perf_counter() - t0_cards) * 1000)
                notes_cards = [f"card_augment: 卡面 BM25 命中 {len(card_hits)} 张"
                               f"（top_k={CARD_TOP_K}，{card_ms}ms，"
                               f"index sha16={cidx.file_sha16}，master={cidx.master_sha16}）"
                               "——基线证据原序保留，卡片以「卡片库|文书|条款」前缀追加"]
                for no, (card_id, _score) in enumerate(
                        card_hits[:CARD_TOP_K], start=len(evidence) + 1):
                    face = cidx.faces[card_id]
                    fields_txt = "；".join(
                        f"{k}={(face.get('fields') or {}).get(k)}"
                        for k in ("适用对象", "条件", "责任主体", "时限或限值", "例外")
                        if ((face.get("fields") or {}).get(k) or "").strip())
                    evidence.append({
                        "evidence_no": no,
                        "chunk_id": f"CARD:{card_id}",
                        "document_id": face.get("doc_id") or "",
                        "heading_path": (f"卡片库|{face.get('doc_title') or ''}"
                                         f"|{face.get('clause_no') or ''}"),
                        "text": (card_face_text(face)
                                 + (f"\n【卡片要素】{fields_txt}" if fields_txt else "")),
                    })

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
                notes=[*rr_notes, *notes_cards, "RAG_CORE_ANSWER_MODE=evidence_only：未调用生成模型；answer 为受权证据"
                       "原文汇编，不是 LLM 生成内容；接通内网网关密钥后应切回 llm 模式"],
            ).model_dump())

        prompt = build_evidence_prompt(payload.query, evidence)
        g_start = time.perf_counter()
        try:
            # C1：生成调用经线程池执行（事件循环保持响应），并发预算包裹（opt-in）
            with state["gen_budget"].slot():
                reply = await run_in_threadpool(
                    gw_client.chat, chosen_model, QA_SYSTEM_PROMPT, prompt)
        except GeneratorBusy as exc:
            return _error(
                UNAVAILABLE, "GENERATOR_BUSY",
                f"生成并发已达预算上限（快速如实拒绝，不排队；可稍后重试）：{exc}",
                detail={"model_id": chosen_model,
                        "budget": state["gen_budget"].status()})
        except GatewayUnavailable as exc:
            return _error(UNAVAILABLE, "GENERATOR_UNAVAILABLE",
                          f"生成腿调用失败（fail-closed）：{exc}",
                          detail={"model_id": chosen_model})
        generation_ms = int((time.perf_counter() - g_start) * 1000)

        # 呈现层清洗（G2 登记缺陷修法）：只对已成功生成的回文做确定的泄漏形态
        # 清理（英文元话语前缀/脚手架 ID 回声），逐项计数入 notes；qwen 类干净
        # 回文零触碰。refusal/evidence_only 路径不经过此步。
        reply, presentation_notes = sanitize_answer(reply)
        notes = [*rr_notes, *notes_cards, *presentation_notes,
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
        """文本直提 → 解析门禁判定 + 分块计划（纯计算）；commit 走检索可见闭环（M10）。

        fail-closed：
        - 写路径受权从严：kb_id ∉ scope.kb_ids → 403 SCOPE_KB_MISMATCH；
          申请 sensitivity > scope.max_sensitivity → 403 SCOPE_SENSITIVITY_EXCEEDED；
        - mode=commit 而服务端未启用（IKB_INGEST_COMMIT）→ 503 INGEST_COMMIT_DISABLED，
          不静默降级为 plan（请求歧义如实拒绝）；
        - commit 时无 ES 词法腿（IKB_ES_URL/IKB_ES_INDEX 未配置）→ committed_unindexed
          （仅内存台账，检索不可见，M7 边界）；ES 写入失败 → 503 INGEST_INDEX_WRITE_FAILED，
          事务性回滚（内存血缘零登记、修订零推进）；
        - 单通道直提 → 门禁 gate_skipped（不伪称已校验，与 §10.6 门禁语义同源）。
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
        events = [IngestionEvent(state="planned", occurred_at=now,
                                 detail={"chunk_count": len(chunks),
                                         "gate_decision": gate_decision})]
        status = "planned_dry_run"
        index_revision = None
        notes = [
            "任务面输出：parse_gate 判定 + chunker 分块计划；任务记录为内存态"
            "（进程重启即失，非持久化）；正文不落服务端状态（数据最小化）",
        ]
        if not commit_requested:
            notes += [
                "mode=plan：未写索引/存储；IndexRevision 未生成——检索不含本文档（如实）",
                "commit 需服务端 IKB_INGEST_COMMIT=1 且请求 mode=commit"
                "（ES 词法腿已配置时为检索可见闭环）",
            ]
        elif state["es_backend"] is None:
            # 无 ES 腿可写：保持 M7 学习边界（仅内存台账，检索不可见）——如实
            status = "committed_unindexed"
            notes.insert(0, "committed_unindexed：Document/Version/ParseJob/Chunk 血缘对象"
                            "已登记于任务记录；本机未配置 ES 词法腿（IKB_ES_URL/IKB_ES_INDEX），"
                            "检索可见性待 index revision 打通（未实现），检索不含本文档")
            events.append(IngestionEvent(state="committed_unindexed", occurred_at=now,
                                         detail={"reason": "es_lex_leg_not_configured"}))
        else:
            # M10 检索可见闭环（事务性）：先写 ES，成功后登记内存血缘并推进修订；
            # 写失败 → 503，内存与修订零变更（不部分提交）。
            try:
                state["es_backend"].index_chunks(chunks)
            except Exception as exc:  # noqa: BLE001 — 写路径 fail-closed（不部分提交）
                return _error(
                    UNAVAILABLE, "INGEST_INDEX_WRITE_FAILED",
                    f"检索索引写入失败（事务性回滚：内存血缘未登记、IndexRevision 未推进）：{exc}",
                    detail={"index": state["es_backend"].describe().get("index")})
            for c in chunks:
                state["dyn"]["chunks"][c.chunk_id] = c
            state["dyn"]["docs"][document_id] = {
                "title": payload.title, "mime": payload.mime, "kb_id": payload.kb_id,
                "version_id": version_id, "sensitivity": payload.sensitivity,
                "chunk_count": len(chunks), "chunk_version": CHUNK_VERSION,
                "committed_at": now,
            }
            # bm25 词法腿全量重建（含增量；同文幂等：chunk 相同文本不触发重排）
            rebuilt = list(state["chunks"]) + list(state["dyn"]["chunks"].values())
            state["backend"].index_chunks(rebuilt)
            state["revision_seq"] += 1
            index_revision = active_revision()
            status = "committed_indexed"
            notes.insert(0, "committed_indexed：增量文档已写入 ES 词法腿（refresh=wait_for）"
                            "并推进激活修订；bm25/ES 词法检索可见该文档"
                            f"（chunk_version={CHUNK_VERSION}，分块参数变更须先改版本号触发全量修订）")
            # dense 增量扩展（M10.1 opt-in；失败/未启用均如实注记，不回滚词法闭环）
            ext_err = dense_extend(chunks)
            if state["dense_rebuild"]["enabled"]:
                if ext_err is None:
                    notes.append("dense 增量扩展完成（IKB_DENSE_AUTO_REBUILD）：增量文档 "
                                 "dense/hybrid 可见，向量缓存已原子续写")
                else:
                    notes.append(f"dense 增量扩展未完成：{ext_err}（词法闭环不受影响，如实）")
            else:
                notes.append("dense 腿锁定快照（IKB_DENSE_AUTO_REBUILD 未启用）：增量文档"
                             "仅词法可见，dense/hybrid 的 dense 腿不含增量（如实）")
            # 增量台账（M10.1 opt-in）：重启恢复锚点——每次成功 commit 恰好一行，
            # 行数即修订推进序号；重放与在线注册同一 chunker 确定性一致
            if state["ledger"].path is None:
                notes.append("增量台账未启用（RAG_CORE_DYN_LEDGER）：ES 增量为持久写入，"
                             "但内存血缘/修订登记重启即失，需离线装载对账（如实）")
            else:
                ledger_rec = {
                    "document_id": document_id, "title": payload.title,
                    "mime": payload.mime, "kb_id": payload.kb_id,
                    "version_id": version_id, "sensitivity": payload.sensitivity,
                    "text": payload.text,
                    "chunk_ids": [c.chunk_id for c in chunks],
                    "chunk_version": CHUNK_VERSION, "committed_at": now,
                    "index_revision": index_revision,
                }
                try:
                    state["ledger"].append(ledger_rec)
                    notes.append(f"增量台账已追加（{state['ledger'].path.name}）：重启后"
                                 "以台账重放恢复内存血缘与修订序")
                except Exception as exc:  # noqa: BLE001 — 修订已推进；恢复缺行如实告知
                    notes.append(f"增量台账追加失败（修订已推进，重启重放将缺此行）：{exc}")
            notes.append("任务记录为内存态（进程重启即失，非持久化）；ES 索引写入是持久化的"
                         "（服务重启后增量仍在索引内，但内存血缘/修订登记重建依赖离线装载对账）")
            events.append(IngestionEvent(state="committed_indexed", occurred_at=now,
                                         detail={"index_revision": index_revision,
                                                 "indexed_chunks": len(chunks),
                                                 "index": state["es_backend"].describe().get("index")}))
        if gate_decision == "fallback_required":
            notes.append("解析门禁 fallback_required：主通道数值覆盖不足，按既定门禁语义建议"
                         "切文本层通道；是否切由调用方决定（本接口不代判）")
        if commit_requested:
            notes += [
                "任务记录为内存态（进程重启即失，非持久化）；正文不落服务端状态（数据最小化）",
            ]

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
            index_revision=index_revision,
            events=events,
            notes=notes,
        )
        ing["jobs"][job_id] = rec.model_dump()
        state["telemetry"].emit("ingestion.job", {
            "job_id": job_id, "mode": payload.mode, "status": status,
            "kb_id": payload.kb_id, "document_hash": document_id[4:12],
            "gate_decision": gate_decision, "chunk_count": len(chunks),
            "index_revision": index_revision,
        })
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
