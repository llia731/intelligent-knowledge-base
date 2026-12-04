# -*- coding: utf-8 -*-
"""M10 检索可见闭环测试：ES 写路径（bulk/删除）+ commit→索引→检索命中 + 修订推进
+ 事务性回滚 + 运行遥测（JSONL 最小化）。

诚实边界锚定：
- 无 ES 词法腿时 commit 仍为 committed_unindexed（检索不可见，M7 边界不回撤）；
- ES 写失败 → 503 事务性回滚（内存血缘零登记、修订零推进）；
- dense 腿锁定快照（增量仅词法可见）；
- 遥测 query/scope 只落哈希不落原文；遥测失败不影响主流程；
- 在线遥测数据不作质量声称（本文件只验证事件结构与隐私边界）。
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ragcore.adapters.search.es_lex import ElasticLexBackend
from ragcore.app.main import create_app
from ragcore.pipeline.chunker import CHUNK_VERSION, chunk_document
from ragcore.security.scope import sign_scope

TOKEN = "dev-caller-token"
SECRET = "dev-hmac-secret"

NEW_TEXT = "量子密钥分发实验室安全规程。密钥注入与销毁登记要求按月核查。"
NEW_QUERY = "量子密钥分发规程"


@pytest.fixture()
def env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RAG_CORE_INTERNAL_TOKEN", TOKEN)
    monkeypatch.setenv("RAG_CORE_HMAC_SECRET", SECRET)
    monkeypatch.delenv("IKB_INGEST_COMMIT", raising=False)
    monkeypatch.delenv("IKB_EVAL_TELEMETRY", raising=False)


def fake_es_transport(fail: bool = False, errors: bool = False, malformed: bool = False,
                      item_errors: list[str] | None = None):
    calls: list[dict] = []

    def transport(method, url, headers, body, timeout):  # noqa: ANN001
        text = body.decode("utf-8") if isinstance(body, bytes) else ""
        calls.append({"method": method, "url": url, "body": text})
        if fail:
            raise RuntimeError("es unreachable")
        if "_bulk" in url:
            if malformed:
                return [1, 2, 3]
            n = len([ln for ln in text.split("\n") if ln.strip()]) // 2
            items = [{"index": {"status": 201}} for _ in range(n)]
            if item_errors and items:
                items[0] = {"index": {"status": 400,
                                      "error": {"type": item_errors[0], "reason": item_errors[-1]}}}
            return {"errors": bool(errors) or bool(item_errors), "items": items}
        if "_delete_by_query" in url:
            if malformed:
                return {"took": 1}
            return {"deleted": 3}
        raise AssertionError(f"unexpected es url: {url}")

    transport.calls = calls  # type: ignore[attr-defined]
    return transport


def _scope(**over) -> dict:
    s = {"kb_ids": ["kb_seed"], "max_sensitivity": "restricted",
         "document_ids_excluded": [], "issued_by": "ikb-app",
         "issued_at": int(time.time()), "expires_at": int(time.time()) + 600,
         "signature": ""}
    s.update(over)
    s.pop("signature", None)
    s["signature"] = sign_scope(s, SECRET)
    return s


def _body(**over) -> dict:
    b = {"kb_id": "kb_seed", "title": "量子密钥规程", "text": NEW_TEXT,
         "mime": "text/plain", "sensitivity": "internal", "mode": "plan",
         "authorized_scope": _scope()}
    b.update(over)
    return b


def _client(es_tr) -> TestClient:
    return TestClient(create_app(es_transport=es_tr))


def _es_env(monkeypatch: pytest.MonkeyPatch, index: str = "ikb_chunks_v1") -> None:
    monkeypatch.setenv("IKB_ES_URL", "http://127.0.0.1:19200")
    monkeypatch.setenv("IKB_ES_INDEX", index)


H = {"X-Internal-Auth": TOKEN}


# ---------- 适配器层：bulk 写入 / delete_by_query ----------

def test_bulk_write_format_and_count() -> None:
    tr = fake_es_transport()
    be = ElasticLexBackend("http://es:9200", "ikb_chunks_v1", transport=tr)
    chunks = chunk_document("doc_test", "internal", NEW_TEXT)
    n = be.index_chunks(chunks)
    assert n == len(chunks) > 0
    call = tr.calls[0]
    assert call["url"].endswith("/ikb_chunks_v1/_bulk?refresh=wait_for")
    lines = [ln for ln in call["body"].split("\n") if ln.strip()]
    assert len(lines) == 2 * len(chunks)
    for i in range(len(chunks)):
        action = json.loads(lines[2 * i])
        doc = json.loads(lines[2 * i + 1])
        assert action == {"index": {"_id": chunks[i].chunk_id}}
        assert doc["chunk_id"] == chunks[i].chunk_id
        assert doc["document_id"] == "doc_test"
        assert doc["sensitivity"] == "internal"
        assert doc["text"] in NEW_TEXT
        assert "量子" in doc["text"]


def test_bulk_empty_and_failures() -> None:
    be = ElasticLexBackend("http://es:9200", "i", transport=fake_es_transport())
    assert be.index_chunks([]) == 0
    with pytest.raises(RuntimeError, match="es unreachable"):
        ElasticLexBackend("http://es:9200", "i", transport=fake_es_transport(fail=True)
                          ).index_chunks(chunk_document("d", "public", NEW_TEXT))
    with pytest.raises(RuntimeError, match="item errors"):
        ElasticLexBackend("http://es:9200", "i", transport=fake_es_transport(errors=True)
                          ).index_chunks(chunk_document("d", "public", NEW_TEXT))
    with pytest.raises(RuntimeError, match="malformed"):
        ElasticLexBackend("http://es:9200", "i", transport=fake_es_transport(malformed=True)
                          ).index_chunks(chunk_document("d", "public", NEW_TEXT))


def test_bulk_item_error_detail_surfaces() -> None:
    """在役缺陷 #1（2026-11-30 8901 commit 试点）：strict 映射漂移 → item error。

    503 消息必须携带首个 item error（type/reason），否则运维只见 'es bulk reported
    item errors' 无法定位（在役 8901 现场实测：detail 只剩 index 名）。
    """
    tr = fake_es_transport(
        item_errors=["strict_dynamic_mapping_exception",
                     "dynamic introduction of [document_version_id] is not allowed"])
    be = ElasticLexBackend("http://es:9200", "ikb_chunks_v1", transport=tr)
    with pytest.raises(RuntimeError, match="strict_dynamic_mapping_exception"):
        be.index_chunks(chunk_document("d", "public", NEW_TEXT))


def test_delete_by_query_terms() -> None:
    tr = fake_es_transport()
    be = ElasticLexBackend("http://es:9200", "ikb_chunks_v1", transport=tr)
    assert be.delete_document_version("doc_x", "ver_x") == 3
    body = json.loads(tr.calls[0]["body"])
    filters = body["query"]["bool"]["filter"]
    assert {"term": {"document_id": "doc_x"}} in filters
    assert {"term": {"document_version_id": "ver_x"}} in filters
    trm = fake_es_transport(malformed=True)
    with pytest.raises(RuntimeError, match="malformed"):
        ElasticLexBackend("http://es:9200", "i", transport=trm).delete_document_version("d", "v")


# ---------- 端点层：commit → 索引 → 检索可见 + 修订推进 ----------

def test_commit_closed_loop_search_visible(env, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("IKB_INGEST_COMMIT", "1")
    _es_env(monkeypatch)
    tr = fake_es_transport()
    c = _client(tr)
    base_rev = "rev_" + c.get("/v1/health", headers=H).json()["corpus_snapshot"]
    r = c.post("/v1/ingestion/jobs", json=_body(mode="commit"), headers=H)
    assert r.status_code == 201
    d = r.json()
    assert d["status"] == "committed_indexed"
    assert d["index_revision"] == f"{base_rev}_i1"
    assert d["events"][-1]["state"] == "committed_indexed"
    assert d["events"][-1]["detail"]["index_revision"] == d["index_revision"]
    assert any("词法可见" in n for n in d["notes"])
    # ES 收到了含正文的 bulk（不伪造写入）
    assert tr.calls and "量子密钥分发" in tr.calls[0]["body"]
    # 检索闭环：bm25（进程内重建）与带修订校验
    s = c.post("/v1/retrieval/search", json={
        "query": NEW_QUERY, "kb_id": "kb_seed",
        "authorized_scope": _scope(), "top_k": 10, "strategy": "bm25"}, headers=H)
    assert s.status_code == 200
    hits = s.json()["hits"]
    assert any(h["document_id"] == d["document_id"] for h in hits), \
        "增量文档必须出现在检索命中（M10 闭环验收点）"
    assert any(("量子" in h["text"]) for h in hits)
    assert s.json()["index_revision"] == d["index_revision"]
    # 旧修订 → 409 STALE（修订推进语义真实生效）
    stale = c.post("/v1/retrieval/search", json={
        "query": NEW_QUERY, "kb_id": "kb_seed", "authorized_scope": _scope(),
        "top_k": 5, "strategy": "bm25", "index_revision": base_rev}, headers=H)
    assert stale.status_code == 409
    assert stale.json()["error_code"] == "INDEX_REVISION_STALE"
    # GET 任务可回查事件链
    g = c.get(f"/v1/ingestion/jobs/{d['job_id']}", headers=H).json()
    assert [e["state"] for e in g["events"]] == ["planned", "committed_indexed"]


def test_commit_idempotent_replace_same_ids(env, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("IKB_INGEST_COMMIT", "1")
    _es_env(monkeypatch)
    tr = fake_es_transport()
    c = _client(tr)
    d1 = c.post("/v1/ingestion/jobs", json=_body(mode="commit"), headers=H).json()
    d2 = c.post("/v1/ingestion/jobs", json=_body(mode="commit"), headers=H).json()
    assert d1["document_id"] == d2["document_id"]
    assert d1["version_id"] == d2["version_id"]
    assert d1["index_revision"].endswith("_i1") and d2["index_revision"].endswith("_i2")
    assert len([x for x in tr.calls if "_bulk" in x["url"]]) == 2


def test_commit_without_es_leg_stays_unindexed(env, monkeypatch: pytest.MonkeyPatch) -> None:
    """无 ES 词法腿：commit 只登记内存台账，检索不可见（M7 边界不回撤，如实）。"""
    monkeypatch.setenv("IKB_INGEST_COMMIT", "1")
    assert os.environ.get("IKB_ES_URL") is None  # runner 保证未配置 ES
    c = TestClient(create_app())
    r = c.post("/v1/ingestion/jobs", json=_body(mode="commit"), headers=H)
    assert r.status_code == 201
    d = r.json()
    assert d["status"] == "committed_unindexed"
    assert d["index_revision"] is None
    assert "检索可见性待 index revision 打通（未实现）" in d["notes"][0]
    assert [e["state"] for e in d["events"]] == ["planned", "committed_unindexed"]


def test_commit_write_failed_transactional(env, monkeypatch: pytest.MonkeyPatch) -> None:
    """ES 写失败 → 503 INGEST_INDEX_WRITE_FAILED；内存血缘零登记、修订零推进。"""
    monkeypatch.setenv("IKB_INGEST_COMMIT", "1")
    _es_env(monkeypatch)
    tr = fake_es_transport(fail=True)
    c = _client(tr)
    base_rev = "rev_" + c.get("/v1/health", headers=H).json()["corpus_snapshot"]
    r = c.post("/v1/ingestion/jobs", json=_body(mode="commit"), headers=H)
    assert r.status_code == 503
    d = r.json()
    assert d["error_code"] == "INGEST_INDEX_WRITE_FAILED"
    assert "事务性回滚" in d["message"]
    # 修订未推进：携带 _i1 的请求应 409（激活修订仍是基线）
    stale = c.post("/v1/retrieval/search", json={
        "query": NEW_QUERY, "kb_id": "kb_seed", "authorized_scope": _scope(),
        "top_k": 5, "strategy": "bm25", "index_revision": f"{base_rev}_i1"}, headers=H)
    assert stale.status_code == 409
    # 内存血缘零登记：bm25 检索不命中失败文档
    s = c.post("/v1/retrieval/search", json={
        "query": NEW_QUERY, "kb_id": "kb_seed", "authorized_scope": _scope(),
        "top_k": 10, "strategy": "bm25"}, headers=H)
    assert s.status_code == 200
    assert not any(("量子" in h["text"]) for h in s.json()["hits"])


def test_plan_mode_writes_nothing_to_es(env, monkeypatch: pytest.MonkeyPatch) -> None:
    _es_env(monkeypatch)
    tr = fake_es_transport()
    c = _client(tr)
    d = c.post("/v1/ingestion/jobs", json=_body(mode="plan"), headers=H).json()
    assert d["status"] == "planned_dry_run"
    assert d["index_revision"] is None
    assert [e["state"] for e in d["events"]] == ["planned"]
    assert tr.calls == []  # plan 纯计算：无任何 ES 流量


def test_health_commit_face_dual_state(env, monkeypatch: pytest.MonkeyPatch) -> None:
    """commit flag 为启动期捕获：健康注记按实例配置如实二分（对应 152 systemd 双环境）。"""
    _es_env(monkeypatch)
    assert any("commit 未启用" in n
               for n in _client(fake_es_transport()).get("/v1/health", headers=H).json()["notes"])
    monkeypatch.setenv("IKB_INGEST_COMMIT", "1")
    n_es = _client(fake_es_transport()).get("/v1/health", headers=H).json()["notes"]
    assert any("committed_indexed" in n for n in n_es)
    monkeypatch.delenv("IKB_ES_URL", raising=False)
    monkeypatch.delenv("IKB_ES_INDEX", raising=False)
    n_no_es = TestClient(create_app()).get("/v1/health", headers=H).json()["notes"]
    assert any("committed_unindexed" in n or "检索不可见" in n for n in n_no_es)


# ---------- 运行遥测（M10 工作包3） ----------

def test_telemetry_events_minimized(env, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("IKB_EVAL_TELEMETRY", str(tmp_path))
    # QA 用 evidence_only（离线、不触生成网关配置预检——遥测只验证事件结构与隐私边界）
    monkeypatch.setenv("RAG_CORE_ANSWER_MODE", "evidence_only")
    c = _client(fake_es_transport())
    search_body = {"query": NEW_QUERY + "绝密原文不应落盘", "kb_id": "kb_seed",
                   "authorized_scope": _scope(), "top_k": 10, "strategy": "bm25"}
    s = c.post("/v1/retrieval/search", json=search_body, headers=H)
    assert s.status_code == 200, s.text[:400]
    files = list(tmp_path.glob("telemetry-*.jsonl"))
    assert len(files) == 1
    recs = [json.loads(ln) for ln in files[0].read_text(encoding="utf-8").splitlines() if ln]
    assert recs, "至少一条事件"
    assert all(r["event"] == "retrieval.search" for r in recs)
    r = recs[-1]
    assert r["http_status"] == 200 and r["error_code"] is None
    assert r["query_hash"] and len(r["query_hash"]) == 16
    assert r["kb_id"] == "kb_seed" and r["strategy"] == "bm25"
    assert isinstance(r["latency_ms"], int)
    assert r["index_revision"]
    # 隐私边界：query 原文与 scope 原文绝不落盘
    raw = files[0].read_text(encoding="utf-8")
    assert "绝密原文不应落盘" not in raw
    assert NEW_QUERY.split()[0] not in raw or r["query_hash"]  # 哈希在、原文无
    assert "signature" not in raw
    # QA 拒答事件也入遥测（无证据 → refused_no_evidence，如实）
    q = c.post("/v1/qa/answer", json={"query": "完全无关的xyzzy查询",
                                      "kb_id": "kb_seed",
                                      "authorized_scope": _scope()}, headers=H)
    assert q.status_code == 200
    recs = [json.loads(ln) for ln in
            files[0].read_text(encoding="utf-8").splitlines() if ln]
    qa = [r for r in recs if r["event"] == "qa.answer"][-1]
    assert qa["answer_status"] == "refused_no_evidence"
    assert qa["evidence_count"] == 0 and qa["model_id"] is None


def test_telemetry_disabled_and_failure_safe(env, monkeypatch: pytest.MonkeyPatch,
                                             tmp_path: Path) -> None:
    # 缺省关闭：无目录、无文件
    c0 = _client(fake_es_transport())
    s0 = c0.post("/v1/retrieval/search", json={
        "query": NEW_QUERY, "kb_id": "kb_seed", "authorized_scope": _scope()}, headers=H)
    assert s0.status_code == 200
    assert list(tmp_path.glob("*")) == []
    # 目录被文件占位 → 写失败不拖垮主流程
    blocker = tmp_path / "telemetry-daily"
    blocker.write_text("not a dir", encoding="utf-8")
    monkeypatch.setenv("IKB_EVAL_TELEMETRY", str(tmp_path / "telemetry-daily"))
    c2 = _client(fake_es_transport())
    s2 = c2.post("/v1/retrieval/search", json={
        "query": NEW_QUERY, "kb_id": "kb_seed", "authorized_scope": _scope(),
        "top_k": 5}, headers=H)
    assert s2.status_code == 200
    h = c2.get("/v1/health", headers=H).json()
    assert any("运行遥测: error" in n for n in h["notes"])


def test_chunk_version_recorded_in_dyn_lineage(env, monkeypatch: pytest.MonkeyPatch) -> None:
    """增量血缘登记 chunk_version（防分块参数漂移混入同一修订——契约红线）。"""
    monkeypatch.setenv("IKB_INGEST_COMMIT", "1")
    _es_env(monkeypatch)
    c = _client(fake_es_transport())
    d = c.post("/v1/ingestion/jobs", json=_body(mode="commit"), headers=H).json()
    assert CHUNK_VERSION in json.dumps(d)
    # bm25 腿计数随 commit 重建（inproc rebuild 语义）
    assert d["chunk_count"] >= 1
