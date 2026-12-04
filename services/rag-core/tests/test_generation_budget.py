# -*- coding: utf-8 -*-
"""C1 生成并发预算测试（opt-in 语义、快速拒绝、事件循环解阻塞）。

关键负例：
1. 未配置 IKB_GEN_MAX_CONCURRENCY → 预算 disabled，两路并发均放行（历史行为）；
2. max=1 时第二个同循环并发 QA 请求 → 503 GENERATOR_BUSY（retriable），零排队；
3. 生成调用不阻塞事件循环：长生成在途时 health 即时响应（头阻塞回归线）；
4. env 非法（非整数/0/负数） → 预算 error 如实不生效，不猜测。

并发形态：httpx ASGITransport 与在役 uvicorn 同构（单事件循环真任务并发）；
transport 注入不触网；chat 腿进入即置位 entered 并阻塞在 gate。
"""

from __future__ import annotations

import asyncio
import threading
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from ragcore.app.main import create_app
from ragcore.generative.budget import GeneratorBusy, GenerationBudget
from ragcore.generative.gateway_client import GatewayClient
from ragcore.security.scope import sign_scope

TOKEN = "dev-caller-token"
SECRET = "dev-hmac-secret"
BASE = "http://gw.internal/v1"
KEY = "test-key"
ALLOW = "GLM-5.3"
HEADERS = {"X-Internal-Auth": TOKEN}


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RAG_CORE_INTERNAL_TOKEN", TOKEN)
    monkeypatch.setenv("RAG_CORE_HMAC_SECRET", SECRET)
    monkeypatch.setenv("IKB_MODEL_BASE_URL", BASE)
    monkeypatch.setenv("INTERNAL_LLM_API_KEY", KEY)
    monkeypatch.setenv("IKB_CHAT_MODELS", ALLOW)


def _scope() -> dict:
    base = {
        "kb_ids": ["kb_seed"], "max_sensitivity": "internal",
        "document_ids_excluded": [], "issued_by": "ikb-app",
        "issued_at": 1737800000, "expires_at": 9999999999,
    }
    return {**base, "signature": sign_scope(base, SECRET)}


def _qa_body() -> dict:
    # query 取既有 QA 测试实测有证据命中的问题（确保到达生成腿而非拒答路径）
    return {"query": "年假申请需要提前几天", "authorized_scope": _scope()}


def _gated_transport(gate: threading.Event, entered: threading.Event):
    """/models 即回；chat 进入后置位 entered（仅一次），阻塞在 gate 上。"""

    def transport(method, url, headers, body, timeout):
        if method == "GET":
            return {"data": [{"id": ALLOW}]}
        entered.set()
        gate.wait(timeout=10)
        return {"choices": [{"message": {"content": "【e1】依据证据作答。"}}]}

    return transport


def _models_only_transport():
    return lambda *a, **k: {"data": [{"id": ALLOW}]}  # noqa: E731


def _make_app(transport):
    return create_app(gateway=__import__(
        "ragcore.generative.gateway_client", fromlist=["GatewayClient"]
    ).GatewayClient(transport=transport))


# --------------------------------------------------------------------------
# GenerationBudget 纯单测
# --------------------------------------------------------------------------

def test_budget_disabled_by_default():
    b = GenerationBudget.from_env({})
    assert b.enabled is False
    with b.slot():
        with b.slot():  # disabled：可任意并发直通，无异常
            pass
    assert b.status() == {"enabled": False, "max": None, "active": 0,
                          "rejected_total": None, "error": None}


def test_budget_rejects_over_max_and_releases():
    b = GenerationBudget(1)
    with b.slot():
        assert b.status()["active"] == 1
        with pytest.raises(GeneratorBusy):
            with b.slot():
                pass
        assert b.status()["rejected_total"] == 1
    assert b.status()["active"] == 0  # 退出即释放
    with b.slot():                     # 释放后可再取
        assert b.status()["active"] == 1


def test_budget_releases_on_exception():
    b = GenerationBudget(1)
    with pytest.raises(RuntimeError), b.slot():
        raise RuntimeError("boom")
    assert b.status()["active"] == 0
    with b.slot():  # 异常路径也正确释放
        pass


@pytest.mark.parametrize("raw", ["abc", "0", "-2"])
def test_budget_invalid_env_fail_closed(monkeypatch: pytest.MonkeyPatch, raw: str):
    monkeypatch.setenv("IKB_GEN_MAX_CONCURRENCY", raw)
    b = GenerationBudget.from_env()
    assert b.enabled is False
    assert b.error is not None and "预算未生效" in b.error


# --------------------------------------------------------------------------
# 端点级：满额快速拒绝 / 事件循环解阻塞（同一事件循环真任务并发）
# --------------------------------------------------------------------------

def test_endpoint_busy_fast_reject(env, monkeypatch: pytest.MonkeyPatch):
    """max=1：第一路生成在途时第二路 → 503 GENERATOR_BUSY（retriable），零排队。"""
    monkeypatch.setenv("IKB_GEN_MAX_CONCURRENCY", "1")
    gate, entered = threading.Event(), threading.Event()
    app = _make_app(_gated_transport(gate, entered))
    out: dict = {}

    async def scenario():
        async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://t") as ac:
            t1 = asyncio.create_task(
                ac.post("/v1/qa/answer", json=_qa_body(), headers=HEADERS))
            while not entered.is_set():  # 等第一路真实进入生成腿
                await asyncio.sleep(0.01)
            t2 = asyncio.create_task(
                ac.post("/v1/qa/answer", json=_qa_body(), headers=HEADERS))
            out["second"] = await asyncio.wait_for(t2, timeout=10)
            gate.set()
            out["first"] = await asyncio.wait_for(t1, timeout=10)

    asyncio.run(scenario())
    assert out["second"].status_code == 503
    body = out["second"].json()
    assert body["error_code"] == "GENERATOR_BUSY"
    assert body["retriable"] is True
    assert body["detail"]["budget"]["max"] == 1
    assert body["detail"]["budget"]["rejected_total"] == 1
    assert out["first"].status_code == 200


def test_endpoint_unlimited_when_env_unset(env, monkeypatch: pytest.MonkeyPatch):
    """未配置预算：两路并发生成均放行（历史行为逐位一致）。"""
    monkeypatch.delenv("IKB_GEN_MAX_CONCURRENCY", raising=False)
    gate = threading.Event()
    entered_count = {"n": 0}

    def transport(method, url, headers, body, timeout):
        if method == "GET":
            return {"data": [{"id": ALLOW}]}
        entered_count["n"] += 1
        gate.wait(timeout=10)
        return {"choices": [{"message": {"content": "【e1】依据证据作答。"}}]}

    app = _make_app(transport)
    out: dict = {}

    async def scenario():
        async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://t") as ac:
            t1 = asyncio.create_task(
                ac.post("/v1/qa/answer", json=_qa_body(), headers=HEADERS))
            t2 = asyncio.create_task(
                ac.post("/v1/qa/answer", json=_qa_body(), headers=HEADERS))
            while entered_count["n"] < 2:  # 两路均须真实进入生成（无闸拦截）
                if time.monotonic() - T0[0] > 10:
                    pytest.fail("second generation never entered transport")
                await asyncio.sleep(0.02)
            gate.set()
            r1 = await t1
            r2 = await t2
            out["first"], out["second"] = r1.status_code, r2.status_code

    T0 = [time.monotonic()]
    asyncio.run(scenario())
    assert out == {"first": 200, "second": 200}


def test_event_loop_not_blocked_by_generation(env, monkeypatch: pytest.MonkeyPatch):
    """头阻塞回归线：生成在途期间 health 即时响应（事件循环解阻塞回归线）。"""
    monkeypatch.delenv("IKB_GEN_MAX_CONCURRENCY", raising=False)
    gate, entered = threading.Event(), threading.Event()
    app = _make_app(_gated_transport(gate, entered))
    out: dict = {}

    async def scenario():
        async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://t") as ac:
            t1 = asyncio.create_task(
                ac.post("/v1/qa/answer", json=_qa_body(), headers=HEADERS))
            while not entered.is_set():
                await asyncio.sleep(0.01)
            t0 = time.perf_counter()
            h = await asyncio.wait_for(ac.get("/v1/health", headers=HEADERS),
                                       timeout=5)
            out["health_ms"] = (time.perf_counter() - t0) * 1000
            out["health_status"] = h.status_code
            gate.set()
            await asyncio.wait_for(t1, timeout=10)

    asyncio.run(scenario())
    assert out["health_status"] == 200
    assert out["health_ms"] < 1500, (
        f"health took {out['health_ms']:.0f}ms while generating — "
        "head-of-line blocking regression")


def test_health_note_reports_budget(env, monkeypatch: pytest.MonkeyPatch):
    """health 注记：enabled 时如实带 max/rejected_total；未配置不编造条目。"""
    monkeypatch.setenv("IKB_GEN_MAX_CONCURRENCY", "2")
    c = TestClient(_make_app(_models_only_transport()))
    note = [n for n in c.get("/v1/health", headers=HEADERS).json()["notes"]
            if "生成并发预算" in n]
    assert len(note) == 1 and "max=2" in note[0]

    monkeypatch.delenv("IKB_GEN_MAX_CONCURRENCY", raising=False)
    c2 = TestClient(_make_app(_models_only_transport()))
    body2 = c2.get("/v1/health", headers=HEADERS).json()
    assert not [n for n in body2["notes"] if "生成并发预算" in n]
