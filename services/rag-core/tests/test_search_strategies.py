# -*- coding: utf-8 -*-
"""运行态 dense/hybrid 策略端点测试——transport/本地临时缓存注入，不触网不依赖 ES。"""
from __future__ import annotations

import json

import numpy as np
import pytest
from fastapi.testclient import TestClient

from ragcore.adapters.search.dense import InprocVectorBackend
from ragcore.adapters.search.es_lex import ElasticLexBackend
from ragcore.eval import corpus as corpus_mod
from ragcore.generative.gateway_client import GatewayUnavailable
from ragcore.pipeline.chunker import chunk_document
from ragcore.protocols.models import ScopedFilters
from ragcore.security.scope import sign_scope

SECRET = "dev-hmac-secret"
TOKEN = "dev-caller-token"


def rebuilt_chunks():
    snap = corpus_mod.default_snapshot()
    return [c for d in snap.docs for c in chunk_document(d.id, d.sensitivity, d.content)]


def auth_headers() -> dict:
    return {"X-Internal-Auth": "dev-caller-token"}


def authed_scope(**overrides) -> dict:
    base = {
        "kb_ids": ["kb_seed"], "max_sensitivity": "internal",
        "document_ids_excluded": [], "issued_by": "ikb-app",
        "issued_at": 1737800000, "expires_at": 9999999999,
    }
    base.update(overrides)
    return {**base, "signature": sign_scope(base, SECRET)}


def embed_transport_ok() -> callable:
    """models→交集；embeddings→dim4 固定向量 [1,0,0,0]（与缓存首行同向可断言）。"""
    def transport(method, url, headers, body, timeout):
        payload = json.loads(body.decode("utf-8")) if body else {}
        if method == "GET":
            return {"data": [{"id": "test-embed"}]}
        return {"data": [{"index": i, "embedding": [1.0, 0.0, 0.0, 0.0]}
                         for i, _t in enumerate(payload["input"])]}
    return transport


def embed_transport_gateway_down() -> callable:
    def transport(method, url, headers, body, timeout):
        if method == "GET":
            return {"data": []}
        raise GatewayUnavailable("gateway HTTP 503 (embedding worker down)")
    return transport


def make_cache(chunks, dim: int = 4, name: str = "vec.npy") -> str:
    mat = np.zeros((len(chunks), dim), dtype=np.float32)
    for i in range(len(chunks)):
        mat[i] = [1.0, 0.0, 0.0, 0.0] if i == 0 else [0.0, 1.0, 0.0, 0.0]
    import tempfile
    d = tempfile.mkdtemp(dir=str(__import__("pathlib").Path(
        __import__("os").environ.get("PYTEST_TMPDIR", "artifacts/dev"))
        if False else "/tmp") if __import__("os").name != "nt" else tempfile.gettempdir())
    cache = str(__import__("pathlib").Path(d) / name)
    np.save(cache, mat)
    with open(cache + ".ids.json", "w", encoding="utf-8") as fh:
        json.dump([c.chunk_id for c in chunks], fh)
    return cache


# ---- InprocVectorBackend 纯单测 ---------------------------------------------------

def test_vector_backend_dim_misaligned_rejected():
    with pytest.raises(ValueError, match="misaligned"):
        InprocVectorBackend(["a"], np.zeros((2, 4), dtype=np.float32), {})
    with pytest.raises(ValueError, match="invalid shape"):
        InprocVectorBackend(["a"], np.zeros((1, 0), dtype=np.float32), {"a": "internal"})


def test_vector_backend_cosine_and_sensitivity_filter():
    sens = {"a": "internal", "b": "restricted"}
    be = InprocVectorBackend(["a", "b"], np.array([[1, 0, 0, 0], [0, 1, 0, 0]],
                                                  dtype=np.float32), sens)
    hits = be.vector_search([1.0, 0, 0, 0], 2, ScopedFilters())
    assert hits[0][0] == "a" and abs(hits[0][1] - 1.0) < 1e-6
    hits2 = be.vector_search([1.0, 0, 0, 0], 5, ScopedFilters(sensitivity_max="internal"))
    assert [cid for cid, _ in hits2] == ["a"]
    hits3 = be.vector_search([1.0, 0, 0, 0], 5, ScopedFilters(sensitivity_max="public"))
    assert hits3 == []


# ---- ElasticLexBackend 纯单测 ------------------------------------------------------

def test_es_lex_backend_search_post_filters_secret():
    calls = []

    def transport(method, url, headers, body, timeout):
        calls.append({"method": method, "url": url, "body": body.decode("utf-8")})
        return {"hits": {"hits": [
            {"_score": 12.5, "_source": {"chunk_id": "ck_d1:000", "sensitivity": "internal"}},
            {"_score": 7.0, "_source": {"chunk_id": "ck_d2:001", "sensitivity": "restricted"}},
            {"_score": 5.0, "_source": {"document_id": "d3", "ordinal": 2,
                                        "sensitivity": "internal"}},
        ]}}
    be = ElasticLexBackend("http://es:19200", "ikb_chunks_v1", transport=transport)
    hits = be.lexical_search("管道 验收", 10, ScopedFilters(sensitivity_max="internal"))
    assert [h[0] for h in hits] == ["ck_d1:000", "ck_d3:002"]
    assert calls[0]["method"] == "POST" and "ikb_chunks_v1/_search" in calls[0]["url"]


def test_es_lex_backend_health_down_on_transport_error():
    def transport(method, url, headers, body, timeout):
        raise OSError("conn refused")
    assert ElasticLexBackend("http://es:19200", "idx", transport=transport).health() == "down"


# ---- 端点级 -----------------------------------------------------------------------

def _runtime_env(monkeypatch, chunks_path_factory=None, extra: dict | None = None):
    monkeypatch.setenv("RAG_CORE_INTERNAL_TOKEN", TOKEN)
    monkeypatch.setenv("RAG_CORE_HMAC_SECRET", SECRET)
    monkeypatch.setenv("IKB_MODEL_BASE_URL", "http://gw.internal/v1")
    monkeypatch.setenv("INTERNAL_LLM_API_KEY", "k-test")
    monkeypatch.setenv("IKB_CHAT_MODELS", "GLM-5.3")
    monkeypatch.setenv("IKB_EMBED_MODELS", "test-embed")
    monkeypatch.delenv("IKB_ES_URL", raising=False)
    monkeypatch.delenv("IKB_ES_INDEX", raising=False)
    for k, v in (extra or {}).items():
        monkeypatch.setenv(k, v)


def make_dense_cache(tmp_path, chunks) -> str:
    mat = np.zeros((len(chunks), 4), dtype=np.float32)
    for i in range(len(chunks)):
        mat[i] = [1.0, 0.0, 0.0, 0.0] if i == 0 else [0.0, 1.0, 0.0, 0.0]
    cache = str(tmp_path / "vec.npy")
    np.save(cache, mat)
    (tmp_path / "vec.npy.ids.json").write_text(
        json.dumps([c.chunk_id for c in chunks]), encoding="utf-8")
    return cache


@pytest.fixture()
def dense_env(monkeypatch, tmp_path):
    _runtime_env(monkeypatch)
    chunks = rebuilt_chunks()
    cache = make_dense_cache(tmp_path, chunks)
    monkeypatch.setenv("IKB_DENSE_VECTOR_CACHE", cache)


def test_health_reports_dense_ready(dense_env):
    from ragcore.app.main import create_app
    r = TestClient(create_app(embed_transport=embed_transport_ok())).get(
        "/v1/health", headers=auth_headers())
    body = r.json()
    assert r.status_code == 200
    assert body["components"]["dense_endpoint"] == "up"
    assert set(body["strategy_available"]) >= {"bm25", "dense", "hybrid"}


def test_dense_strategy_search(dense_env):
    from ragcore.app.main import create_app
    r = TestClient(create_app(embed_transport=embed_transport_ok())).post(
        "/v1/retrieval/search", headers=auth_headers(), json={
            "query": "验收要求", "top_k": 3, "strategy": "dense",
            "authorized_scope": authed_scope(), "filters": {}})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["strategy"] == "dense"
    assert body["filter_pushdown"] == "post_filter"
    top = body["hits"][0]
    assert top["stage"] == "dense"
    assert abs(top["score"] - 1.0) < 1e-4
    assert top["score_components"]["cosine"]["rank"] == 1


def test_dense_strategy_fails_closed_on_gateway_down(dense_env, monkeypatch):
    def transport(method, url, headers, body, timeout):
        if method == "GET":
            return {"data": [{"id": "test-embed"}]}
        raise GatewayUnavailable("gateway HTTP 503 (worker down)")
    from ragcore.app.main import create_app
    r = TestClient(create_app(embed_transport=transport)).post(
        "/v1/retrieval/search", headers=auth_headers(), json={
            "query": "验收要求", "top_k": 3, "strategy": "dense",
            "authorized_scope": authed_scope(), "filters": {}})
    assert r.status_code == 503
    assert r.json()["error_code"] == "EMBEDDING_UNAVAILABLE"
    assert r.json()["retriable"] is True


def test_dense_cache_misaligned_disables_leg(monkeypatch, tmp_path):
    _runtime_env(monkeypatch)
    chunks = rebuilt_chunks()
    cache = make_dense_cache(tmp_path, chunks)
    ids = json.loads((tmp_path / "vec.npy.ids.json").read_text(encoding="utf-8"))
    ids[0], ids[1] = ids[1], ids[0]                      # 破坏顺序表 → 拒载
    (tmp_path / "vec.npy.ids.json").write_text(json.dumps(ids), encoding="utf-8")
    monkeypatch.setenv("IKB_DENSE_VECTOR_CACHE", cache)
    from ragcore.app.main import create_app
    client = TestClient(create_app(embed_transport=embed_transport_ok()))
    body = client.get("/v1/health", headers=auth_headers()).json()
    assert body["components"]["dense_endpoint"] == "down"
    r = client.post("/v1/retrieval/search", headers=auth_headers(), json={
        "query": "验收要求", "top_k": 3, "strategy": "dense",
        "authorized_scope": authed_scope(), "filters": {}})
def test_dense_cache_count_mismatch_crash_window_disables_leg(monkeypatch, tmp_path):
    """G5 负例①/②（backlog G 段写闸五类负例）：两件分开写的 crash window。

    dense 缓存替换 = 先矩阵后 ID 表两次同目录原子替换（main.py 重写段）。
    增量 append 场景两代行数必不同——任一侧滞留旧代（行数不一致），重启装载
    必须 fail-closed 拒载（宁可 dense 不可用，绝不静默错位检索）。
    """
    _runtime_env(monkeypatch)
    chunks = rebuilt_chunks()
    cache = make_dense_cache(tmp_path, chunks)
    monkeypatch.setenv("IKB_DENSE_VECTOR_CACHE", cache)
    from ragcore.app.main import create_app

    # 方向一：矩阵已换代（+1 行）、ID 表旧（崩在两次 replace 之间）
    mat = np.load(cache)
    np.save(cache, np.vstack([mat, np.zeros((1, 4), dtype=np.float32)]))
    client = TestClient(create_app(embed_transport=embed_transport_ok()))
    body = client.get("/v1/health", headers=auth_headers()).json()
    assert body["components"]["dense_endpoint"] == "down"
    assert "misaligned" in json.dumps(body)
    r = client.post("/v1/retrieval/search", headers=auth_headers(), json={
        "query": "验收要求", "top_k": 3, "strategy": "dense",
        "authorized_scope": authed_scope(), "filters": {}})
    assert r.status_code == 503

    # 反向：ID 表已换代（+1）、矩阵旧 → 同样拒载
    ids2 = json.loads((tmp_path / "vec.npy.ids.json").read_text(encoding="utf-8"))
    ids2.append("ck_ghost:1")
    (tmp_path / "vec.npy.ids.json").write_text(json.dumps(ids2), encoding="utf-8")
    np.save(cache, mat[: mat.shape[0] - 1])     # 崩在另一半：ID 表新、矩阵旧
    client2 = TestClient(create_app(embed_transport=embed_transport_ok()))
    body2 = client2.get("/v1/health", headers=auth_headers()).json()
    assert body2["components"]["dense_endpoint"] == "down"
    assert "misaligned" in json.dumps(body2)


def test_hybrid_strategy_rrf_and_leg_notes(dense_env):
    from ragcore.app.main import create_app
    r = TestClient(create_app(embed_transport=embed_transport_ok())).post(
        "/v1/retrieval/search", headers=auth_headers(), json={
            "query": "验收要求", "top_k": 4, "strategy": "hybrid",
            "authorized_scope": authed_scope(), "filters": {}})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["strategy"] == "hybrid"
    for h in body["hits"]:
        legs = h["score_components"]["legs"]
        assert legs["lex"]["name"] == "bm25"          # 未配 ES：如退 inproc BM25 腿
        assert legs["dense"]["embed_model"] == "test-embed"
        assert "rrf" in h["score_components"]


def test_hybrid_both_legs_empty_200_with_note(tmp_path, monkeypatch):
    """G1 修订（外部审查）：hybrid 两腿均无结果 ≠ 服务故障。

    自定义全 internal 快照 + public 天花板：词法腿（gibberish 查询零命中）与
    dense 腿（整库滤空）双双出空时，应返回 200 空结果（与 bm25/dense 空同语义）
    + X-Rag-Fusion-Note 透出注记，不得再误报 503 KB_NOT_READY 混淆"无资料"与"坏了"。
    """
    _runtime_env(monkeypatch)
    import hashlib

    import numpy as np

    docs = [
        {"id": "doc_int_1", "title": "t1", "collection": "c1",
         "sensitivity": "internal", "content": "考勤管理办法。请假须提前一天报备人事部门。"},
        {"id": "doc_int_2", "title": "t2", "collection": "c2",
         "sensitivity": "internal", "content": "会议室使用规范。临时调整须提前申请审批。"},
    ]
    chunks = [c for d in docs for c in chunk_document(d["id"], d["sensitivity"], d["content"])]
    snap_dir = tmp_path / "snap"
    snap_dir.mkdir()
    body = {"corpus_version": "test-corpus", "docs": docs}
    raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
    (snap_dir / "corpus.json").write_bytes(raw)
    (snap_dir / "manifest.json").write_text(json.dumps(
        {"snapshot_sha256": hashlib.sha256(raw).hexdigest()}), encoding="utf-8")
    cache = tmp_path / "vec.npy"
    mat = np.zeros((len(chunks), 4), dtype=np.float32)
    for i in range(len(chunks)):
        mat[i] = [1.0, 0.0, 0.0, 0.0] if i == 0 else [0.0, 1.0, 0.0, 0.0]
    np.save(cache, mat)
    (tmp_path / "vec.npy.ids.json").write_text(
        json.dumps([c.chunk_id for c in chunks]), encoding="utf-8")
    monkeypatch.setenv("IKB_DENSE_VECTOR_CACHE", str(cache))

    from ragcore.app.main import create_app
    client = TestClient(create_app(snapshot_path=snap_dir / "corpus.json",
                                   embed_transport=embed_transport_ok()))
    gib = "zzqqxx虚拟词零命中"

    # 两腿均空：一次性 200 空结果 + 注记头（不再 503 KB_NOT_READY）。
    r = client.post("/v1/retrieval/search", headers=auth_headers(), json={
        "query": gib, "top_k": 3, "strategy": "hybrid",
        "authorized_scope": authed_scope(max_sensitivity="public"), "filters": {}})
    assert r.status_code == 200, r.text
    assert r.json()["hits"] == []
    assert "hybrid_both_legs_empty" in r.headers.get("X-Rag-Fusion-Note", "")

    # 对照：internal 天花板下 dense 腿有真数据（查询向量与首块同向）→ 有命中，
    # 不带该注记（说明注记仅在两腿均空时出现，不是到处加的噪音）。
    r2 = client.post("/v1/retrieval/search", headers=auth_headers(), json={
        "query": gib, "top_k": 3, "strategy": "hybrid",
        "authorized_scope": authed_scope(), "filters": {}})
    assert r2.status_code == 200, r2.text
    assert r2.json()["hits"], r2.text
    assert "hybrid_both_legs_empty" not in r2.headers.get("X-Rag-Fusion-Note", "")


def test_hybrid_without_dense_leg_503(monkeypatch):
    _runtime_env(monkeypatch)
    monkeypatch.delenv("IKB_DENSE_VECTOR_CACHE", raising=False)
    monkeypatch.delenv("IKB_EMBED_MODELS", raising=False)
    from ragcore.app.main import create_app
    r = TestClient(create_app(embed_transport=embed_transport_ok())).post(
        "/v1/retrieval/search", headers=auth_headers(), json={
            "query": "验收要求", "top_k": 3, "strategy": "hybrid",
            "authorized_scope": authed_scope(), "filters": {}})
    assert r.status_code == 503
    assert r.json()["error_code"] == "EMBEDDING_UNAVAILABLE"
    assert r.json()["detail"]["fusion_note"]
