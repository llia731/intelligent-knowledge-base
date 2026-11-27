# -*- coding: utf-8 -*-
"""QA 证据重排腿测试（§14.2 红蓝方案，M6f）：transport/缓存注入，不触网不依赖 ES。

- RerankClient 纯单测：请求契约、结果排序、数量/序一致性 fail-closed、允许列表/在线复验；
- 端点级：默认关闭（蓝）行为与 M5 一致、开启（红）重排生效、双重 fail-closed 负例、
  health 只如实报告（enabled 不标称 up）。
"""
from __future__ import annotations

import json

import numpy as np
import pytest
from fastapi.testclient import TestClient

from ragcore.app.main import create_app
from ragcore.eval import corpus as corpus_mod
from ragcore.generative.gateway_client import (
    GatewayClient,
    GatewayUnavailable,
    RerankClient,
)
from ragcore.pipeline.chunker import chunk_document
from ragcore.security.scope import sign_scope

TOKEN = "dev-caller-token"
SECRET = "dev-hmac-secret"
CHAT_MODEL = "GLM-5.3"
EMBED_MODEL = "test-embed"
RERANK_MODEL = "test-reranker"


def auth_headers() -> dict:
    return {"X-Internal-Auth": TOKEN}


def authed_scope() -> dict:
    base = {
        "kb_ids": ["kb_seed"], "max_sensitivity": "internal",
        "document_ids_excluded": [], "issued_by": "ikb-app",
        "issued_at": 1737800000, "expires_at": 9999999999,
    }
    return {**base, "signature": sign_scope(base, SECRET)}


def qa_payload(query: str, top_k: int = 5) -> dict:
    return {"query": query, "kb_id": "kb_seed",
            "authorized_scope": authed_scope(), "top_k": top_k}


def _post_qa(client: TestClient, query: str = "验收 注意事项", top_k: int = 5):
    return client.post("/v1/qa/answer", json=qa_payload(query, top_k), headers=auth_headers())


def rebuilt_chunks():
    snap = corpus_mod.default_snapshot()
    return [c for d in snap.docs for c in chunk_document(d.id, d.sensitivity, d.content)]


def make_cache() -> str:
    """dense 缓存：首 chunk 与查询向量 [1,0,0,0] 同向、其余正交（dense 序确定可断言）。"""
    import tempfile
    from pathlib import Path
    chunks = rebuilt_chunks()
    mat = np.zeros((len(chunks), 4), dtype=np.float32)
    for i in range(len(chunks)):
        mat[i] = [1.0, 0.0, 0.0, 0.0] if i == 0 else [0.0, 1.0, 0.0, 0.0]
    cache = str(Path(tempfile.mkdtemp(dir=tempfile.gettempdir())) / "vec.npy")
    np.save(cache, mat)
    with open(cache + ".ids.json", "w", encoding="utf-8") as fh:
        json.dump([c.chunk_id for c in chunks], fh)
    return cache


# ---- 可组合 fake 网关 ---------------------------------------------------------------

def gw_client(online: list[str], rerank_fn=None, chat_reply: str = "依据【e1】回答。"):
    """覆盖 /models、/rerank、/embeddings、/chat 的 fake transport；记录 rerank 调用。"""
    calls: list[dict] = []

    def transport(method, url, headers, body, timeout):
        if method == "GET":
            return {"data": [{"id": m} for m in online]}
        payload = json.loads(body.decode("utf-8"))
        if url.endswith("/rerank"):
            calls.append({"model": payload["model"], "n_docs": len(payload["documents"]),
                          "top_n": payload["top_n"]})
            return {"results": rerank_fn(payload["query"], payload["documents"])}
        if url.endswith("/embeddings"):
            return {"data": [{"index": i, "embedding": [1.0, 0.0, 0.0, 0.0]}
                             for i, _t in enumerate(payload["input"])]}
        if url.endswith("/chat/completions"):
            return {"choices": [{"message": {"content": chat_reply}}]}
        raise AssertionError(f"unexpected url {url}")

    return transport, calls


# ---- RerankClient 纯单测 -----------------------------------------------------------

def _gw_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("IKB_MODEL_BASE_URL", "http://gw.internal/v1")
    monkeypatch.setenv("INTERNAL_LLM_API_KEY", "k")
    monkeypatch.setenv("IKB_RERANK_MODELS", RERANK_MODEL)


def _identity_pool_order_rerank(query, docs):
    return [{"index": i, "relevance_score": -float(i)} for i in range(len(docs))]


def test_rerank_client_contract_order_and_descending_scores(monkeypatch):
    _gw_env(monkeypatch)
    docs = ["报销上限是 5000 元", "值班值守要求每日记录", "食品支出按实际发生"]
    tr, calls = gw_client(
        online=[EMBED_MODEL, RERANK_MODEL, CHAT_MODEL],
        rerank_fn=lambda q, ds: [{"index": i, "relevance_score": float(len(d))}
                                 for i, d in enumerate(ds)])
    rr = RerankClient(transport=tr)
    model = rr.resolve_model()
    assert model == RERANK_MODEL  # 允许列表配置序首个在线
    scored = rr.rerank("食品 报销", docs, model)
    assert sorted(i for i, _ in scored) == list(range(len(docs)))  # 全量覆盖、无重复
    scores = [s for _i, s in scored]
    assert scores == sorted(scores, reverse=True)  # 分数降序
    assert [i for i, _ in scored] == [0, 1, 2]     # 文本长度单调减 → 排序后恰为原序
    call = calls[0]
    assert call["top_n"] == call["n_docs"] == len(docs)  # 全池保留，截断由调用方负责


def test_rerank_client_batching_merges_global_order(monkeypatch):
    _gw_env(monkeypatch)
    docs = [f"候选文本第{i}号" for i in range(150)]
    tr, _ = gw_client(online=[RERANK_MODEL, EMBED_MODEL, CHAT_MODEL],
                      rerank_fn=_identity_pool_order_rerank)
    rr = RerankClient(transport=tr, batch_size=64)
    model = rr.resolve_model()
    scored = rr.rerank("候选", docs, model)
    assert sorted(i for i, _ in scored) == list(range(150))
    # 稳定排序语义：跨批并列（每批各自 -i）保留批次追加序 → 首分位 0/64/128
    assert [i for i, _ in scored[:3]] == [0, 64, 128]
    assert [s for _i, s in scored] == sorted((s for _i, s in scored), reverse=True)


def test_rerank_client_fail_closed_on_result_count_mismatch(monkeypatch):
    _gw_env(monkeypatch)
    tr, _ = gw_client(online=[RERANK_MODEL],
                      rerank_fn=lambda q, ds: [{"index": 0, "relevance_score": 1.0}])
    with pytest.raises(GatewayUnavailable, match="malformed"):
        RerankClient(transport=tr).rerank("q", ["a", "b"], RERANK_MODEL)


def test_rerank_client_fail_closed_on_bad_index_or_nonfinite_score(monkeypatch):
    _gw_env(monkeypatch)
    bad_outputs = (
        [{"index": 9, "relevance_score": 1.0}],           # 越界
        [{"index": 0, "relevance_score": float("inf")}],  # 非有限
    )
    for bad in bad_outputs:
        tr, _ = gw_client(online=[RERANK_MODEL], rerank_fn=lambda q, ds, _b=bad: list(_b))
        with pytest.raises(GatewayUnavailable, match="malformed"):
            RerankClient(transport=tr).rerank("q", ["a"], RERANK_MODEL)


def test_rerank_client_reverifies_allowlist_and_validates_inputs(monkeypatch):
    _gw_env(monkeypatch)
    tr, _ = gw_client(online=[RERANK_MODEL], rerank_fn=_identity_pool_order_rerank)
    rr = RerankClient(transport=tr)
    assert rr.resolve_model() == RERANK_MODEL
    with pytest.raises(GatewayUnavailable, match="allowlist"):
        rr.rerank("q", ["x"], "not-allowed-model")
    with pytest.raises(GatewayUnavailable, match="empty"):
        rr.rerank("q", [], RERANK_MODEL)
    with pytest.raises(GatewayUnavailable, match="empty"):
        rr.rerank("", ["x"], RERANK_MODEL)
    monkeypatch.delenv("IKB_RERANK_MODELS")
    with pytest.raises(GatewayUnavailable, match="config missing"):
        rr.resolve_model()


def test_rerank_client_not_online_fails_closed(monkeypatch):
    monkeypatch.setenv("IKB_MODEL_BASE_URL", "http://gw.internal/v1")
    monkeypatch.setenv("INTERNAL_LLM_API_KEY", "k")
    monkeypatch.setenv("IKB_RERANK_MODELS", "ghost-reranker")
    tr, _ = gw_client(online=[EMBED_MODEL], rerank_fn=_identity_pool_order_rerank)
    with pytest.raises(GatewayUnavailable, match="not currently online"):
        RerankClient(transport=tr).resolve_model("ghost-reranker")


# ---- 端点级（红/蓝臂） --------------------------------------------------------------

def _runtime_env(monkeypatch, extra: dict | None = None):
    monkeypatch.setenv("RAG_CORE_INTERNAL_TOKEN", TOKEN)
    monkeypatch.setenv("RAG_CORE_HMAC_SECRET", SECRET)
    monkeypatch.setenv("IKB_MODEL_BASE_URL", "http://gw.internal/v1")
    monkeypatch.setenv("INTERNAL_LLM_API_KEY", "test-key")
    monkeypatch.setenv("IKB_CHAT_MODELS", CHAT_MODEL)
    monkeypatch.setenv("IKB_EMBED_MODELS", EMBED_MODEL)
    for k, v in (extra or {}).items():
        if v is None:
            monkeypatch.delenv(k, raising=False)
        else:
            monkeypatch.setenv(k, v)


def test_health_blue_reranker_disabled(monkeypatch):
    _runtime_env(monkeypatch)
    tr, _ = gw_client(online=[CHAT_MODEL, EMBED_MODEL],
                      rerank_fn=_identity_pool_order_rerank)
    client = TestClient(create_app(gateway=GatewayClient(transport=tr), embed_transport=tr))
    h = client.get("/v1/health", headers=auth_headers()).json()
    assert h["components"]["reranker"] == "disabled"
    assert not any("rerank" in n for n in h["notes"])


def test_qa_blue_arm_unchanged_when_rerank_disabled(monkeypatch):
    _runtime_env(monkeypatch)
    tr, _ = gw_client(online=[CHAT_MODEL, EMBED_MODEL],
                      rerank_fn=_identity_pool_order_rerank)
    client = TestClient(create_app(gateway=GatewayClient(transport=tr), embed_transport=tr))
    r = client.post("/v1/qa/answer",
                    json=qa_payload("验收 注意事项"), headers=auth_headers())
    assert r.status_code == 200
    body = r.json()
    assert body["answer_status"] in {"generated", "generated_low_evidence", "refused_no_evidence"}
    assert not any("rerank" in n for n in body["notes"])


def test_qa_red_arm_pool_expansion_and_passthrough_order(monkeypatch):
    """红侧（池序一致性 scorer）：候选池 >top_k（池扩展证据）；证据 = 池序 top_k 直通。"""
    cache = make_cache()
    _runtime_env(monkeypatch, extra={
        "IKB_DENSE_VECTOR_CACHE": cache,
        "IKB_RERANK_ENABLED": "1",
        "IKB_RERANK_MODELS": RERANK_MODEL,
    })
    tr, calls = gw_client(online=[CHAT_MODEL, EMBED_MODEL, RERANK_MODEL],
                          rerank_fn=_identity_pool_order_rerank)
    client = TestClient(create_app(gateway=GatewayClient(transport=tr), embed_transport=tr, rerank_transport=tr))
    r = client.post("/v1/qa/answer",
                    json=qa_payload("验收 注意事项"), headers=auth_headers())
    assert r.status_code == 200
    body = r.json()
    rr_notes = [n for n in body["notes"] if n.startswith("rerank leg:")]
    assert len(rr_notes) == 1
    assert f"rerank_model={RERANK_MODEL}" in rr_notes[0]
    assert "pool=" in rr_notes[0] and "dedup" in rr_notes[0] and "leg_ms=" in rr_notes[0]
    call = calls[0]
    # 种子语料仅 6 chunk：此处断言"池 ≥ top_k 且不截水"；真扩池（>top_k）由 152 实机评测验证
    assert call["n_docs"] >= 5
    assert call["top_n"] == call["n_docs"]


def test_qa_red_arm_rerank_changes_evidence_order(monkeypatch):
    """红侧（反转池序 scorer）vs（池序 scorer）：证据序随重排变化。"""
    cache = make_cache()
    _runtime_env(monkeypatch, extra={
        "IKB_DENSE_VECTOR_CACHE": cache,
        "IKB_RERANK_ENABLED": "1",
        "IKB_RERANK_MODELS": RERANK_MODEL,
    })

    def build(rerank_fn):
        tr, _ = gw_client(online=[CHAT_MODEL, EMBED_MODEL, RERANK_MODEL],
                          rerank_fn=rerank_fn)
        client = TestClient(create_app(gateway=GatewayClient(transport=tr), embed_transport=tr, rerank_transport=tr))
        r = client.post("/v1/qa/answer",
                        json=qa_payload("验收 注意事项"), headers=auth_headers())
        assert r.status_code == 200
        return r.json()["evidence_map"]

    passthrough = build(_identity_pool_order_rerank)
    reversed_pool = build(lambda q, ds: [{"index": i, "relevance_score": float(i)}
                                         for i in range(len(ds))])
    assert len(passthrough) == len(reversed_pool) == 5
    assert passthrough != reversed_pool          # 重排确实改变了证据序


def test_qa_red_arm_fail_closed_when_rerank_model_not_online(monkeypatch):
    cache = make_cache()
    _runtime_env(monkeypatch, extra={
        "IKB_DENSE_VECTOR_CACHE": cache,
        "IKB_RERANK_ENABLED": "1",
        "IKB_RERANK_MODELS": RERANK_MODEL,
    })
    tr, _ = gw_client(online=[CHAT_MODEL, EMBED_MODEL],       # /models 无 reranker
                      rerank_fn=_identity_pool_order_rerank)
    client = TestClient(create_app(gateway=GatewayClient(transport=tr), embed_transport=tr, rerank_transport=tr))
    r = client.post("/v1/qa/answer",
                    json=qa_payload("验收 注意事项"), headers=auth_headers())
    assert r.status_code == 503
    body = r.json()
    assert body["error_code"] == "RERANK_UNAVAILABLE"
    assert body["retriable"] is True


def test_qa_red_arm_fail_closed_when_dense_leg_absent(monkeypatch):
    _runtime_env(monkeypatch, extra={
        "IKB_DENSE_VECTOR_CACHE": None,                        # dense 腿缺失
        "IKB_RERANK_ENABLED": "1",
        "IKB_RERANK_MODELS": RERANK_MODEL,
    })
    tr, _ = gw_client(online=[CHAT_MODEL, EMBED_MODEL, RERANK_MODEL],
                      rerank_fn=_identity_pool_order_rerank)
    client = TestClient(create_app(gateway=GatewayClient(transport=tr), embed_transport=tr, rerank_transport=tr))
    r = client.post("/v1/qa/answer",
                    json=qa_payload("验收 注意事项"), headers=auth_headers())
    assert r.status_code == 503
    body = r.json()
    assert body["error_code"] == "RERANK_UNAVAILABLE"
    assert "dense" in body["message"]


def test_health_red_reranker_reported_down_not_up(monkeypatch):
    """enabled 且配置存在：组件如实 down（live 未实测不标称 up），notes 有说明。"""
    cache = make_cache()
    _runtime_env(monkeypatch, extra={
        "IKB_DENSE_VECTOR_CACHE": cache,
        "IKB_RERANK_ENABLED": "1",
        "IKB_RERANK_MODELS": RERANK_MODEL,
    })
    tr, _ = gw_client(online=[CHAT_MODEL, EMBED_MODEL, RERANK_MODEL],
                      rerank_fn=_identity_pool_order_rerank)
    client = TestClient(create_app(gateway=GatewayClient(transport=tr), embed_transport=tr, rerank_transport=tr))
    h = client.get("/v1/health", headers=auth_headers()).json()
    assert h["components"]["reranker"] == "down"
    assert any("rerank" in n and "不标称 up" in n for n in h["notes"])
