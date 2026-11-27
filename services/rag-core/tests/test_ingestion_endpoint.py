# -*- coding: utf-8 -*-
"""M7 ingestion 任务面端点测试：正/负例 + 受权从严 + fail-closed 诚实边界。

- mode=plan 恒可用（纯计算），mode=commit 未启用（IKB_INGEST_COMMIT）→ 503，
  不静默降级；启用后 committed_unindexed 且 IndexRevision 不生成（检索不含该文档）；
- 写路径受权从严：kb_id ∉ scope → 403；sensitivity 超上限 → 403（与检索读路径
  「范围内取交集」不同，写路径按最小授权从严拒绝）；
- 单通道直提 → gate_skipped（不伪称已校验）；双通道 → parse_gate 判定透传；
- 任务记录内存态：get 404 message 如实（非持久化）。
"""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from ragcore.app.main import create_app
from ragcore.pipeline.chunker import CHUNK_VERSION
from ragcore.security.scope import sign_scope

TOKEN = "dev-caller-token"
SECRET = "dev-hmac-secret"


@pytest.fixture()
def env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RAG_CORE_INTERNAL_TOKEN", TOKEN)
    monkeypatch.setenv("RAG_CORE_HMAC_SECRET", SECRET)
    monkeypatch.delenv("IKB_INGEST_COMMIT", raising=False)


def _scope(secret: str = SECRET, **over) -> dict:
    s = {"kb_ids": ["kb_seed"], "max_sensitivity": "restricted",
         "document_ids_excluded": [], "issued_by": "ikb-app",
         "issued_at": int(time.time()), "expires_at": int(time.time()) + 600,
         "signature": ""}
    s.update(over)
    s.pop("signature", None)
    s["signature"] = sign_scope(s, secret)
    return s


def _client() -> TestClient:
    return TestClient(create_app())


def _body(**over) -> dict:
    b = {"kb_id": "kb_seed", "title": "测试上传文档",
         "text": "第一段落，报销流程说明。\n\n第二段落，差旅标准与审批时限。",
         "mime": "text/plain", "sensitivity": "internal", "mode": "plan",
         "authorized_scope": _scope()}
    b.update(over)
    return b


H = {"X-Internal-Auth": TOKEN}


def test_plan_dry_run_happy_path(env) -> None:
    c = _client()
    r = c.post("/v1/ingestion/jobs", json=_body(), headers=H)
    assert r.status_code == 201
    d = r.json()
    assert d["status"] == "planned_dry_run"
    assert d["kb_id"] == "kb_seed"
    assert d["document_id"].startswith("doc_") and d["version_id"].startswith("ver_")
    assert d["parse_job_id"].startswith("pj_")
    assert d["gate_decision"] == "gate_skipped"  # 单通道直提：不伪称已门禁
    assert "如实跳过" in d["gate_reasons"][0]
    assert d["chunk_count"] >= 1
    assert d["chunks"][0]["chunk_id"].startswith("ck_")
    assert d["content_sha16"] == d["document_id"][4:]
    assert any("IndexRevision 未生成" in n for n in d["notes"])
    assert any("内存态" in n for n in d["notes"])  # 非持久化如实标注


def test_plan_idempotent_content_ids(env) -> None:
    """document/version id 由内容摘要确定性派生：同文重复计划 → 同 id（去重可判定）。"""
    c = _client()
    d1 = c.post("/v1/ingestion/jobs", json=_body(), headers=H).json()
    d2 = c.post("/v1/ingestion/jobs", json=_body(), headers=H).json()
    assert d1["document_id"] == d2["document_id"]
    assert d1["version_id"] == d2["version_id"]
    assert d1["job_id"] != d2["job_id"]  # 任务 id 逐次唯一


def test_commit_disabled_fail_closed(env) -> None:
    """commit 未启用 → 503，不静默降级为 plan（请求歧义如实拒绝）。"""
    r = _client().post("/v1/ingestion/jobs", json=_body(mode="commit"), headers=H)
    assert r.status_code == 503
    d = r.json()
    assert d["error_code"] == "INGEST_COMMIT_DISABLED"
    assert d["retriable"] is False
    assert "mode=plan" in d["message"]


def test_commit_enabled_registers_unindexed(env, monkeypatch: pytest.MonkeyPatch) -> None:
    """commit 启用 → committed_unindexed：血缘对象登记于任务记录，IndexRevision 不生成。"""
    monkeypatch.setenv("IKB_INGEST_COMMIT", "1")
    c = _client()
    r = c.post("/v1/ingestion/jobs", json=_body(mode="commit"), headers=H)
    assert r.status_code == 201
    d = r.json()
    assert d["status"] == "committed_unindexed"
    assert any("检索可见性待 index revision 打通（未实现）" in n for n in d["notes"])
    # 血缘四对象全部在任务记录（Document/Version/ParseJob/Chunk 计划）
    assert d["document_id"] and d["version_id"] and d["parse_job_id"]
    assert d["chunk_count"] >= 1
    # GET 可取回
    g = c.get(f"/v1/ingestion/jobs/{d['job_id']}", headers=H)
    assert g.status_code == 200
    assert g.json()["status"] == "committed_unindexed"


def test_write_path_kb_mismatch_forbidden(env) -> None:
    """写路径受权从严：kb_id ∉ scope.kb_ids → 403（读路径同场景是合法空集，写路径拒绝）。"""
    body = _body(kb_id="kb_other", authorized_scope=_scope(kb_ids=["kb_seed"]))
    r = _client().post("/v1/ingestion/jobs", json=body, headers=H)
    assert r.status_code == 403
    assert r.json()["error_code"] == "SCOPE_KB_MISMATCH"


def test_write_path_sensitivity_exceeded_forbidden(env) -> None:
    body = _body(sensitivity="restricted", authorized_scope=_scope(max_sensitivity="public"))
    r = _client().post("/v1/ingestion/jobs", json=body, headers=H)
    assert r.status_code == 403
    assert r.json()["error_code"] == "SCOPE_SENSITIVITY_EXCEEDED"


def test_auth_failures(env) -> None:
    c = _client()
    # 无 token
    r0 = c.post("/v1/ingestion/jobs", json=_body())
    assert r0.status_code == 401
    # token 错误
    r1 = c.post("/v1/ingestion/jobs", json=_body(), headers={"X-Internal-Auth": "wrong"})
    assert r1.status_code == 401
    # scope 签名无效（fail-closed，不信任请求方声明）
    bad = _body(authorized_scope=_scope(secret="other-secret"))
    r2 = c.post("/v1/ingestion/jobs", json=bad, headers=H)
    assert r2.status_code == 401
    # scope 过期
    expired = _body(authorized_scope=_scope(
        issued_at=int(time.time()) - 7200, expires_at=int(time.time()) - 3600))
    r3 = c.post("/v1/ingestion/jobs", json=expired, headers=H)
    assert r3.status_code == 401


def test_invalid_request_422(env) -> None:
    c = _client()
    r0 = c.post("/v1/ingestion/jobs", json=_body(title=""), headers=H)
    assert r0.status_code == 422
    assert r0.json()["error_code"] == "INVALID_REQUEST"
    r1 = c.post("/v1/ingestion/jobs", json=_body(text=""), headers=H)
    assert r1.status_code == 422
    r2 = c.post("/v1/ingestion/jobs", json=_body(mime="application/pdf"), headers=H)
    assert r2.status_code == 422
    r3 = c.post("/v1/ingestion/jobs", json=_body(mode="index_now"), headers=H)
    assert r3.status_code == 422
    r4 = c.post("/v1/ingestion/jobs", json=_body(sensitivity="top_secret"), headers=H)
    assert r4.status_code == 422


def test_parse_gate_double_channel_passthrough(env) -> None:
    """双通道 → parse_gate 判定透传：主通道丢限量值 → fallback_required（留审计）。"""
    primary = "车间空气中甲醛限量值为0.124mg/m³，应每月检测。"
    textlayer = "车间空气中甲醛限量值为0.124mg/m³，应每月检测。"
    c = _client()
    d_ok = c.post("/v1/ingestion/jobs", json=_body(
        primary_text=primary, textlayer_text=textlayer), headers=H).json()
    assert d_ok["gate_decision"] == "primary_ok"
    lost = "车间空气中甲醛应每月检测。"  # 主通道把数值揉丢（复刻 GB18580 静默丢失形态）
    d_lost = c.post("/v1/ingestion/jobs", json=_body(
        primary_text=lost, textlayer_text=textlayer), headers=H).json()
    assert d_lost["gate_decision"] == "fallback_required"
    assert any("建议" in n or "切文本层" in n for n in d_lost["notes"])


def test_get_missing_job_404_honest_message(env) -> None:
    r = _client().get("/v1/ingestion/jobs/ing_none_000001", headers=H)
    assert r.status_code == 404
    d = r.json()
    assert d["error_code"] == "INGESTION_JOB_NOT_FOUND"
    assert "内存态" in d["message"]  # 非持久化如实，不冒充可恢复


def test_kb_not_ready_fail_closed(env, monkeypatch: pytest.MonkeyPatch) -> None:
    """快照装载失败 → 503 KB_NOT_READY（与检索同口径，ingestion 不越权受理）。"""
    bad = "definitely_missing_snapshot.json"
    client = TestClient(create_app(snapshot_path=__import__("pathlib").Path(bad)))
    r = client.post("/v1/ingestion/jobs", json=_body(), headers=H)
    assert r.status_code == 503
    assert r.json()["error_code"] == "KB_NOT_READY"


def test_health_reports_ingestion_face(env, monkeypatch: pytest.MonkeyPatch) -> None:
    c = _client()
    h0 = c.get("/v1/health", headers=H).json()
    assert h0["components"]["ingestion"] == "up"
    assert any("commit 未启用" in n for n in h0["notes"])
    monkeypatch.setenv("IKB_INGEST_COMMIT", "1")
    h1 = _client().get("/v1/health", headers=H).json()
    assert any("committed_unindexed" in n or "检索不可见" in n for n in h1["notes"])
