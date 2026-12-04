"""API 端到端（httpx TestClient）：健康、检索、鉴权与错误语义负例。"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from ragcore.app.main import create_app
from ragcore.security.scope import sign_scope

TOKEN = "dev-caller-token"
SECRET = "dev-hmac-secret"


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("RAG_CORE_INTERNAL_TOKEN", TOKEN)
    monkeypatch.setenv("RAG_CORE_HMAC_SECRET", SECRET)
    return TestClient(create_app())


def _scope(**overrides) -> dict:
    from ragcore.protocols.models import SENSITIVITY_ORDER  # noqa: F401  确保模型可导入

    base = {
        "kb_ids": ["kb_seed"],
        "max_sensitivity": "internal",
        "document_ids_excluded": [],
        "issued_by": "ikb-app",
        "issued_at": 1737800000,
        "expires_at": 9999999999,
    }
    base.update(overrides)
    return {**base, "signature": sign_scope(base, SECRET)}


def _headers(token: str | None = TOKEN) -> dict[str, str]:
    if token is None:
        return {}
    return {"X-Internal-Auth": token}


def test_health_requires_token(client: TestClient) -> None:
    assert client.get("/v1/health").status_code == 401
    body = client.get("/v1/health", headers=_headers())
    assert body.status_code == 200
    data = body.json()
    assert data["status"] == "ok"
    assert data["components"]["lexical_index"] == "up"
    assert data["components"]["reranker"] == "disabled"


def test_search_requires_token(client: TestClient) -> None:
    req = {"query": "年假", "authorized_scope": _scope(), "strategy": "bm25"}
    assert client.post("/v1/retrieval/search", json=req).status_code == 401


def test_search_bm25_returns_sources(client: TestClient) -> None:
    req = {"query": "年假申请需要提前几天", "authorized_scope": _scope()}
    res = client.post("/v1/retrieval/search", json=req, headers=_headers())
    assert res.status_code == 200
    data = res.json()
    assert data["strategy"] == "bm25"
    assert data["index_revision"].startswith("rev_")
    hits = data["hits"]
    assert hits, "黄金语料应命中年假相关 chunk"
    top = hits[0]
    assert top["document_id"] == "doc_leave"
    assert top["score"] > 0
    assert top["source_locator"]["page_start"] is None  # M0 无结构定位，如实为 null


def test_dense_strategy_honestly_unavailable(client: TestClient) -> None:
    req = {"query": "年假", "authorized_scope": _scope(), "strategy": "dense"}
    res = client.post("/v1/retrieval/search", json=req, headers=_headers())
    assert res.status_code == 503
    body = res.json()
    assert body["error_code"] == "EMBEDDING_UNAVAILABLE"
    assert body["retriable"] is True


def test_scope_tamper_triggers_401(client: TestClient) -> None:
    scope = _scope()
    scope["signature"] = "00" * 32
    req = {"query": "年假", "authorized_scope": scope, "strategy": "bm25"}
    res = client.post("/v1/retrieval/search", json=req, headers=_headers())
    assert res.status_code == 401
    assert res.json()["error_code"] == "UNAUTHORIZED_SCOPE"


def test_expired_scope_rejected(client: TestClient) -> None:
    req = {
        "query": "年假",
        "authorized_scope": _scope(expires_at=1),
        "strategy": "bm25",
    }
    res = client.post("/v1/retrieval/search", json=req, headers=_headers())
    assert res.status_code == 401


def test_stale_index_revision(client: TestClient) -> None:
    req = {
        "query": "年假",
        "authorized_scope": _scope(),
        "strategy": "bm25",
        "index_revision": "rev_does_not_exist",
    }
    res = client.post("/v1/retrieval/search", json=req, headers=_headers())
    assert res.status_code == 409
    body = res.json()
    assert body["error_code"] == "INDEX_REVISION_STALE"
    assert body["detail"]["actual"] == "rev_does_not_exist"


def test_restricted_chunk_hidden_for_internal(client: TestClient) -> None:
    req = {
        "query": "知识分三级 密级",
        "authorized_scope": _scope(max_sensitivity="internal"),
        "strategy": "bm25",
        "top_k": 20,
    }
    data = client.post("/v1/retrieval/search", json=req, headers=_headers()).json()
    assert data["filter_pushdown"] == "post_filter"
    assert all(hit["document_id"] != "doc_secret" for hit in data["hits"])


def test_quiet_query_validation(client: TestClient) -> None:
    req = {"query": "", "authorized_scope": _scope(), "strategy": "bm25"}
    res = client.post("/v1/retrieval/search", json=req, headers=_headers())
    assert res.status_code == 422
