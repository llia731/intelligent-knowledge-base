# -*- coding: utf-8 -*-
"""EmbeddingClient（网关 dense 腿）单元测试——全部 transport 注入，不触网。"""
from __future__ import annotations

import json

from ragcore.generative.gateway_client import EmbeddingClient, GatewayUnavailable


def fake_transport(responses: dict, calls: list | None = None):
    """responses: {'models': dict|Exception, 'embeddings': dict|Exception}。"""
    def transport(method, url, headers, body, timeout):
        key = "models" if url.endswith("/models") else "embeddings"
        item = responses[key]
        if isinstance(item, Exception):
            raise item
        return item
    return transport


def recording_transport(recorder: list):
    """按请求 input 生成应答（index 有序、dim=4、值随 index 变），并刻意倒序返回。"""
    def transport(method, url, headers, body, timeout):
        payload = json.loads(body.decode("utf-8"))
        payload["_url"] = url
        recorder.append(payload)
        texts = payload["input"]
        data = {"data": [{"index": i, "embedding": [1.0 + i] * 4}
                         for i in range(len(texts))]}
        data["data"].reverse()
        return data
    return transport


def env_setup(monkeypatch, embed_allow: str = "bge-m3,qwen3-embed"):
    monkeypatch.setenv("IKB_MODEL_BASE_URL", "http://gw.internal/v1")
    monkeypatch.setenv("INTERNAL_LLM_API_KEY", "k-test")
    monkeypatch.setenv("IKB_CHAT_MODELS", "glm-5.3")
    monkeypatch.setenv("IKB_EMBED_MODELS", embed_allow)


def vec(dim: int, seed: float) -> list[float]:
    return [round(seed, 4)] * dim


def models_payload(ids: list[str]) -> dict:
    return {"data": [{"id": i} for i in ids]}


def embed_payload(*vecs: list[float]) -> dict:
    return {"data": [{"index": i, "embedding": v} for i, v in enumerate(vecs)]}


def test_resolve_default_follows_configured_order(monkeypatch):
    env_setup(monkeypatch)
    responses = {"models": {"data": [{"id": "glm-5.3"}, {"id": "bge-m3"},
                                     {"id": "qwen3-embed"}]},
                 "embeddings": embed_payload(vec(4, 0.5))}
    client = EmbeddingClient(transport=fake_transport(responses))
    assert client.resolve_model() == "bge-m3"
    assert client.resolve_model("qwen3-embed") == "qwen3-embed"


def test_resolve_default_order_not_lexicographic(monkeypatch):
    # 判别用例：配置序 qwen3-embed 在前；旧字典序默认（bge-m3）已弃用（2026-11-27 决断②）
    env_setup(monkeypatch, embed_allow="qwen3-embed,bge-m3")
    responses = {"models": {"data": [{"id": "bge-m3"}, {"id": "qwen3-embed"}]},
                 "embeddings": embed_payload(vec(4, 0.5))}
    client = EmbeddingClient(transport=fake_transport(responses))
    assert client.resolve_model() == "qwen3-embed"


def test_resolve_empty_intersection_fails(monkeypatch):
    responses = {"models": {"data": [{"id": "glm-5.3"}]}, "embeddings": None}
    env_setup(monkeypatch)
    client = EmbeddingClient(transport=fake_transport(responses))
    try:
        client.resolve_model()
        raise AssertionError("expected fail: allowlist ∩ online empty")
    except GatewayUnavailable as exc:
        assert "empty" in str(exc)


def test_resolve_missing_embed_allowlist_fails(monkeypatch):
    responses = {"models": {"data": [{"id": "bge-m3"}]}, "embeddings": {}}
    env_setup(monkeypatch)
    monkeypatch.delenv("IKB_EMBED_MODELS")
    client = EmbeddingClient(transport=fake_transport(responses))
    try:
        client.resolve_model()
        raise AssertionError("expected fail: config missing")
    except GatewayUnavailable as exc:
        assert "config missing" in str(exc)


def test_embed_batches_order_and_batching(monkeypatch):
    calls = []
    env_setup(monkeypatch)
    client = EmbeddingClient(transport=recording_transport(calls))
    out = client.embed(["a", "b", "c"], "bge-m3", batch_size=2)
    # 倒序应答被按 index 归位：三条分别对应 index 0/1/2 的向量
    assert len(out) == 3
    assert out[0] == [1.0] * 4
    assert out[1] == [2.0] * 4
    # 批内 index 重启：第二批只有 index 0（对应单条 "c"），归位后即其值
    assert out[2] == [1.0] * 4
    posts = [p for p in calls if p["_url"] == "http://gw.internal/v1/embeddings"]
    assert [p["input"] for p in posts] == [["a", "b"], ["c"]]
    assert {p["model"] for p in posts} == {"bge-m3"}


def test_embed_count_mismatch_fails_closed(monkeypatch):
    env_setup(monkeypatch)
    responses = {"models": {"data": [{"id": "bge-m3"}]},
                 "embeddings": {"data": [{"index": 0, "embedding": vec(4, 0.0)}]}}
    client = EmbeddingClient(transport=fake_transport(responses))
    try:
        client.embed(["a", "b"], "bge-m3")
        raise AssertionError("expected fail: count mismatch")
    except GatewayUnavailable as exc:
        assert "malformed" in str(exc)


def test_embed_dim_inconsistent_fails_closed(monkeypatch):
    env_setup(monkeypatch)
    responses = {"models": {"data": [{"id": "bge-m3"}]},
                 "embeddings": {"data": [{"index": 0, "embedding": vec(4, 0.0)},
                                         {"index": 1, "embedding": vec(8, 0.0)}]}}
    client = EmbeddingClient(transport=fake_transport(responses))
    try:
        client.embed(["a", "b"], "bge-m3")
        raise AssertionError("expected fail: dim inconsistent")
    except GatewayUnavailable as exc:
        assert "dim" in str(exc)


def test_embed_http_401_distinct_from_transport(monkeypatch):
    env_setup(monkeypatch)
    # 401：fake 抛出与默认 transport（e19ecea 语义）同构的分类异常
    responses_401 = {"models": {"data": [{"id": "bge-m3"}]},
                     "embeddings": GatewayUnavailable("gateway HTTP 401 (Unauthorized)")}
    client = EmbeddingClient(transport=fake_transport(responses_401))
    try:
        client.embed(["q"], "bge-m3")
        raise AssertionError("expected fail: 401")
    except GatewayUnavailable as exc:
        assert "HTTP 401" in str(exc)
    responses_tr = {"models": {"data": [{"id": "bge-m3"}]},
                    "embeddings": GatewayUnavailable("gateway transport failed: URLError")}
    client_tr = EmbeddingClient(transport=fake_transport(responses_tr))
    try:
        client_tr.embed(["q"], "bge-m3")
        raise AssertionError("expected fail: transport")
    except GatewayUnavailable as exc:
        assert "transport failed" in str(exc)


def test_embed_rejects_model_outside_allowlist(monkeypatch):
    env_setup(monkeypatch, embed_allow="qwen3-embed")
    responses = {"models": {"data": [{"id": "bge-m3"}, {"id": "qwen3-embed"}]},
                 "embeddings": {"data": [{"index": 0, "embedding": vec(4, 0.0)}]}}
    client = EmbeddingClient(transport=fake_transport(responses))
    try:
        client.embed(["x"], "bge-m3")
        raise AssertionError("expected fail: model not in embed allowlist")
    except GatewayUnavailable as exc:
        assert "allowlist" in str(exc)
