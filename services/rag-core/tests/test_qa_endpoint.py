# -*- coding: utf-8 -*-
"""M5 单遍 QA 端点测试：gateway 纯单测（注入 transport 不触网）+ 端点 fail-closed 正/负例。"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from ragcore.app.main import create_app
from ragcore.generative.gateway_client import (
    GatewayClient,
    GatewayUnavailable,
    QA_SYSTEM_PROMPT,
    _default_transport,
    build_evidence_prompt,
)
from ragcore.security.scope import sign_scope

TOKEN = "dev-caller-token"
SECRET = "dev-hmac-secret"
BASE = "http://gw.internal/v1"
KEY = "test-key"
ALLOW = "GLM-5.3"


# --------------------------------------------------------------------------
# fixture 与工具
# --------------------------------------------------------------------------

@pytest.fixture()
def env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RAG_CORE_INTERNAL_TOKEN", TOKEN)
    monkeypatch.setenv("RAG_CORE_HMAC_SECRET", SECRET)
    monkeypatch.setenv("IKB_MODEL_BASE_URL", BASE)
    monkeypatch.setenv("INTERNAL_LLM_API_KEY", KEY)
    monkeypatch.setenv("IKB_CHAT_MODELS", ALLOW)


def _fake_transport(model_reply: str = "依据【e1】，报销需 3 个工作日。") -> tuple[callable, list[dict]]:
    """可注入 transport：/models 返回在线列表；chat 返回固定应答；记录调用入参。"""
    calls: list[dict] = []

    def transport(method: str, url: str, headers: dict, body: bytes, timeout: int) -> dict:
        calls.append({"method": method, "url": url,
                      "auth": headers.get("Authorization"), "body": body.decode("utf-8")})
        if method == "GET":
            assert headers["Authorization"] == f"Bearer {KEY}"
            return {"data": [{"id": ALLOW}, {"id": "embedding-model-not-a-chat"}]}
        payload = json.loads(body)
        assert payload["model"] == ALLOW
        assert payload["messages"][0]["role"] == "system"
        assert payload["messages"][0]["content"] == QA_SYSTEM_PROMPT
        return {"choices": [{"message": {"content": model_reply}}]}

    return transport, calls


def _scope(**overrides) -> dict:
    base = {
        "kb_ids": ["kb_seed"], "max_sensitivity": "internal",
        "document_ids_excluded": [], "issued_by": "ikb-app",
        "issued_at": 1737800000, "expires_at": 9999999999,
    }
    base.update(overrides)
    return {**base, "signature": sign_scope(base, SECRET)}


def _headers() -> dict[str, str]:
    return {"X-Internal-Auth": TOKEN}


# --------------------------------------------------------------------------
# GatewayClient 纯单测
# --------------------------------------------------------------------------

def test_resolve_model_fails_closed_without_config(monkeypatch: pytest.MonkeyPatch) -> None:
    for env_k in ("IKB_MODEL_BASE_URL", "INTERNAL_LLM_API_KEY", "IKB_CHAT_MODELS"):
        monkeypatch.delenv(env_k, raising=False)
    gw = GatewayClient(transport=lambda *a, **k: {})
    with pytest.raises(GatewayUnavailable, match="config missing"):
        gw.resolve_model(None)


def test_resolve_model_allowlist_not_gateway(monkeypatch: pytest.MonkeyPatch) -> None:
    """允许列表非空但网关 /models 交集为空 → 如实不可用（不挑示例模型）。"""
    _gw_env = monkeypatch
    for k, v in (("IKB_MODEL_BASE_URL", BASE), ("INTERNAL_LLM_API_KEY", KEY),
                 ("IKB_CHAT_MODELS", "GLM-5.3")):
        _gw_env.setenv(k, v)
    gw = GatewayClient(transport=lambda *a, **k: {"data": [{"id": "other-vendor"}]})
    with pytest.raises(GatewayUnavailable, match="empty"):
        gw.resolve_model(None)


def test_resolve_model_default_follows_configured_order(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """缺省解析按 IKB_CHAT_MODELS 配置顺序取首个在线模型（2026-11-27 决断②，
    弃用字典序隐式默认——配置序 GLM-5.3 在前，但在线的是 qwen3-instruct 时应取后者；
    若两者都在线则严格取配置首项）。"""
    for k, v in (("IKB_MODEL_BASE_URL", BASE), ("INTERNAL_LLM_API_KEY", KEY),
                 ("IKB_CHAT_MODELS", "qwen3-instruct,GLM-5.3")):
        monkeypatch.setenv(k, v)
    both_online = GatewayClient(transport=lambda *a, **k: {"data": [
        {"id": "qwen3-instruct"}, {"id": "GLM-5.3"}]})
    assert both_online.resolve_model(None) == "qwen3-instruct"   # 严格配置序（非字典序）
    qwen_down = GatewayClient(transport=lambda *a, **k: {"data": [{"id": "GLM-5.3"}]})
    assert qwen_down.resolve_model(None) == "GLM-5.3"            # 首选下线 → 顺延次选


def test_resolve_model_requested_not_in_online_list(env) -> None:
    def transport(method: str, url: str, headers: dict, body: bytes, timeout: int) -> dict:
        if method == "GET":
            return {"data": [{"id": "past-registered"}]}  # 网关已下线 GLM-5.3
        raise AssertionError("chat 不应被调用")
    gw = GatewayClient(transport=transport)
    with pytest.raises(GatewayUnavailable, match="not currently online"):
        gw.resolve_model(ALLOW)


def test_chat_transport_failure_maps_to_unavailable(env) -> None:
    def broken(method: str, url: str, headers: dict, body: bytes, timeout: int) -> dict:
        raise ConnectionError("refused")
    gw = GatewayClient(transport=broken)
    with pytest.raises(GatewayUnavailable):
        gw.chat(ALLOW, QA_SYSTEM_PROMPT, "q")


def test_chat_extra_params_env_injected_and_merged(env, monkeypatch) -> None:
    """服务端 env 注入生成超参（GLM 思考模型治理）：合法 JSON 逐键合并进请求体顶层。"""
    captured: dict = {}

    def transport(method: str, url: str, headers: dict, body: bytes, timeout: int) -> dict:
        if method == "GET":
            return {"data": [{"id": ALLOW}]}
        captured["body"] = json.loads(body.decode("utf-8"))
        return {"choices": [{"message": {"content": "ok"}}]}

    monkeypatch.setenv("IKB_CHAT_EXTRA_PARAMS",
                       '{"chat_template_kwargs": {"enable_thinking": false}}')
    gw = GatewayClient(transport=transport)
    assert gw.chat(ALLOW, "sys", "q") == "ok"
    sent = captured["body"]
    assert sent["chat_template_kwargs"] == {"enable_thinking": False}
    assert sent["max_tokens"] == 1024 and sent["model"] == ALLOW  # 默认键不被污染


def test_chat_extra_params_invalid_json_fails_closed(env, monkeypatch) -> None:
    """注入参数非法（非对象/坏 JSON）→ fail-closed 拒绝注入，不静默用默认值继续。"""
    def transport(method: str, url: str, headers: dict, body: bytes, timeout: int) -> dict:
        if method == "GET":
            return {"data": [{"id": ALLOW}]}
        return {"choices": [{"message": {"content": "ok"}}]}

    gw = GatewayClient(transport=transport)
    monkeypatch.setenv("IKB_CHAT_EXTRA_PARAMS", "{not-json")
    with pytest.raises(GatewayUnavailable, match="IKB_CHAT_EXTRA_PARAMS 非法"):
        gw.chat(ALLOW, "sys", "q")
    monkeypatch.setenv("IKB_CHAT_EXTRA_PARAMS", '["array-not-object"]')
    with pytest.raises(GatewayUnavailable, match="IKB_CHAT_EXTRA_PARAMS 非法"):
        gw.chat(ALLOW, "sys", "q")


def test_default_transport_http_401_reports_status_honestly(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """网关 401（缺/错密钥）≠ 网络不可达：错误消息必须带 HTTP 状态码（不误报 transport failed）。"""
    import urllib.error

    def fake_urlopen(req, timeout):  # noqa: ANN001
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", None, None)

    monkeypatch.setattr("ragcore.generative.gateway_client.urllib.request.urlopen",
                        fake_urlopen)
    with pytest.raises(GatewayUnavailable, match=r"gateway HTTP 401"):
        _default_transport("GET", "http://gw.internal/v1/models", {}, b"", 5)


def test_default_transport_unreachable_reports_transport_failed(
        monkeypatch: pytest.MonkeyPatch) -> None:
    import urllib.error

    def fake_urlopen(req, timeout):  # noqa: ANN001
        raise urllib.error.URLError(ConnectionRefusedError(111))

    monkeypatch.setattr("ragcore.generative.gateway_client.urllib.request.urlopen",
                        fake_urlopen)
    with pytest.raises(GatewayUnavailable, match="transport failed"):
        _default_transport("GET", "http://127.0.0.1:1/models", {}, b"", 5)


def test_chat_malformed_payload_maps_to_unavailable(env) -> None:
    gw = GatewayClient(transport=lambda *a, **k: {"nope": True})
    with pytest.raises(GatewayUnavailable, match="malformed"):
        gw.chat(ALLOW, QA_SYSTEM_PROMPT, "q")


def test_requested_model_outside_allowlist_rejected(env) -> None:
    transport, _ = _fake_transport()
    gw = GatewayClient(transport=transport)
    with pytest.raises(GatewayUnavailable, match="not in server allowlist"):
        gw.resolve_model("rogue-model")


def test_evidence_prompt_numbering_and_truncation() -> None:
    p = build_evidence_prompt("年假几天", [
        {"evidence_no": 1, "chunk_id": "ck1", "document_id": "doc_leave",
         "heading_path": "第三节 假期", "text": "年假为 5 天。"},
        {"evidence_no": 2, "chunk_id": "ck2", "document_id": "doc_x",
         "heading_path": "", "text": "长" * 900},
    ])
    assert "[1]" in p and "ck1" in p and "第三节 假期" in p and "年假为 5 天" in p
    assert "[2]" in p and "长" * 800 in p and "长" * 801 not in p
    assert "【问题】年假几天" in p


# --------------------------------------------------------------------------
# /v1/qa/answer 端点
# --------------------------------------------------------------------------

def test_answer_requires_token() -> None:
    import os

    os.environ.update({"RAG_CORE_INTERNAL_TOKEN": TOKEN, "RAG_CORE_HMAC_SECRET": SECRET})
    try:
        c = TestClient(create_app())
        assert c.post("/v1/qa/answer", json={
            "query": "报销", "authorized_scope": _scope()}).status_code == 401
    finally:
        for k in ("RAG_CORE_INTERNAL_TOKEN", "RAG_CORE_HMAC_SECRET"):
            os.environ.pop(k, None)


def test_answer_generator_config_missing_503(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RAG_CORE_INTERNAL_TOKEN", TOKEN)
    monkeypatch.setenv("RAG_CORE_HMAC_SECRET", SECRET)
    for env_k in ("IKB_MODEL_BASE_URL", "INTERNAL_LLM_API_KEY", "IKB_CHAT_MODELS"):
        monkeypatch.delenv(env_k, raising=False)
    c = TestClient(create_app())
    res = c.post("/v1/qa/answer", json={"query": "报销", "authorized_scope": _scope()},
                 headers=_headers())
    assert res.status_code == 503
    body = res.json()
    assert body["error_code"] == "GENERATOR_UNAVAILABLE"
    assert body["retriable"] is True


def test_answer_refused_no_evidence(env) -> None:
    """报销只存在于 internal 文档；public 天花板过滤后零证据 → 拒答红线（不调网关）。"""
    refused_transport, calls = _fake_transport()
    assert refused_transport is not None
    c = TestClient(create_app(gateway=GatewayClient(transport=_no_chat_transport)))
    res = c.post("/v1/qa/answer", json={
        "query": "报销",
        "authorized_scope": _scope(max_sensitivity="public"),
        "filters": {"sensitivity_max": "public"},
    }, headers=_headers())
    assert res.status_code == 200
    data = res.json()
    assert data["answer_status"] == "refused_no_evidence"
    assert data["answer"] is None
    assert data["evidence_map"] == []


def _no_chat_transport(method: str, url: str, headers: dict, body: bytes, timeout: int) -> dict:
    """拒答场景下 chat 不得被调用（配置预检通过、检索零证据即返回）。"""
    if method == "GET":
        return {"data": [{"id": ALLOW}]}
    raise AssertionError("chat must not be called when no evidence")


def test_answer_generated_with_citations(env) -> None:
    """正例：注入 transport → 生成成功；/models 复验 + chat 调用均发生。"""
    transport, calls = _fake_transport()
    c = TestClient(create_app(gateway=GatewayClient(transport=transport)))
    res = c.post("/v1/qa/answer", json={
        "query": "年假申请需要提前几天", "authorized_scope": _scope()}, headers=_headers())
    assert res.status_code == 200
    data = res.json()
    assert data["answer_status"] in ("generated", "generated_low_evidence")
    assert data["answer"] and "报销" in data["answer"]
    assert data["model_id"] == ALLOW
    assert data["evidence_map"], "年假 query 应命中证据"
    assert data["citation_semantics"] == "evidence_listed"
    assert data["generation_latency_ms"] is not None
    assert any(c["method"] == "GET" for c in calls)   # 生成前 /models 在线复验
    assert any(c["method"] == "POST" for c in calls)  # chat/completions
    post_body = json.loads(next(c["body"] for c in calls if c["method"] == "POST"))
    assert "【检索证据】" in post_body["messages"][1]["content"]
    assert "【问题】年假申请需要提前几天" in post_body["messages"][1]["content"]


def test_answer_chat_failure_maps_503(env) -> None:
    def broken(method: str, url: str, headers: dict, body: bytes, timeout: int) -> dict:
        if method == "GET":
            return {"data": [{"id": ALLOW}]}
        raise ConnectionError("gateway down")
    c = TestClient(create_app(gateway=GatewayClient(transport=broken)))
    res = c.post("/v1/qa/answer", json={
        "query": "年假申请需要提前几天", "authorized_scope": _scope()}, headers=_headers())
    assert res.status_code == 503
    assert res.json()["error_code"] == "GENERATOR_UNAVAILABLE"
    assert res.json()["retriable"] is True


def test_health_reports_generator_down_when_configured(env) -> None:
    c = TestClient(create_app(gateway=GatewayClient(transport=_no_chat_transport)))
    data = c.get("/v1/health", headers=_headers()).json()
    assert data["components"]["generator"] == "down"  # 已配置但未实测，不标称 up
    assert any("未实测" in n for n in data["notes"])


# --------------------------------------------------------------------------
# evidence_only 降级模式（显式标注：非 LLM 生成）
# --------------------------------------------------------------------------

def test_answer_evidence_compiled_mode_skips_gateway(env, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RAG_CORE_ANSWER_MODE", "evidence_only")
    def never(method: str, url: str, headers: dict, body: bytes, timeout: int) -> dict:
        raise AssertionError("evidence_only 模式不得调用网关")
    c = TestClient(create_app(gateway=GatewayClient(transport=never)))
    res = c.post("/v1/qa/answer", json={
        "query": "年假申请需要提前几天", "authorized_scope": _scope()}, headers=_headers())
    assert res.status_code == 200
    data = res.json()
    assert data["answer_status"] == "evidence_compiled"
    assert data["model_id"] is None
    assert data["generation_latency_ms"] is None
    assert data["citation_semantics"] == "none_evidence_compiled"
    # answer 是证据原文汇编（含证据编号与原文），且 notes 明示非生成
    assert data["answer"] == data["answer"]  # 原文非空
    for ev in data["evidence_map"]:
        assert f"【{ev['evidence_no']}】" in data["answer"]
    assert any("未调用生成模型" in n for n in data["notes"])
    assert any("不是 LLM 生成内容" in n for n in data["notes"])


def test_answer_evidence_compiled_refused_still_no_evidence(
        env, monkeypatch: pytest.MonkeyPatch) -> None:
    """降级模式同样遵守拒答红线。"""
    monkeypatch.setenv("RAG_CORE_ANSWER_MODE", "evidence_only")
    c = TestClient(create_app(gateway=GatewayClient(transport=_no_chat_transport)))
    res = c.post("/v1/qa/answer", json={
        "query": "报销",
        "authorized_scope": _scope(max_sensitivity="public"),
        "filters": {"sensitivity_max": "public"},
    }, headers=_headers())
    assert res.status_code == 200
    data = res.json()
    assert data["answer_status"] == "refused_no_evidence"
    assert data["answer"] is None
