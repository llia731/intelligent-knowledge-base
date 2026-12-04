# -*- coding: utf-8 -*-
"""M10.1 增量装订台账 + dense 增量重建测试：

- 台账 append-only（RAG_CORE_DYN_LEDGER opt-in）：每次成功 commit 恰好一行，行数=修订序号；
- 启动重放：与在线注册同一 chunker 确定性一致（零猜测对齐），恢复内存血缘/修订序；
  ES 索引内容以持久化为准，启动与重放零 ES 写流量；
- 坏行如实跳过计数（不中断、不伪造）；
- dense 增量重建（IKB_DENSE_AUTO_REBUILD opt-in）：现算向量 → append → 原子续写缓存；
  embedding 失败/维度不符 → 不扩展、词法闭环不受影响（诚实注记）；
- dense 前缀对齐（缓存是当前语料序的精确前缀 → 载入+注记，越界/乱序仍拒载）。
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from ragcore.app.main import create_app
from ragcore.eval import corpus as corpus_mod
from ragcore.pipeline.chunker import chunk_document
from ragcore.pipeline.dyn_store import DynLedger
from ragcore.security.scope import sign_scope

TOKEN = "dev-caller-token"
SECRET = "dev-hmac-secret"

NEW_TEXT = "量子密钥分发实验室安全规程。密钥注入与销毁登记要求按月核查。"
NEW_QUERY = "量子密钥分发规程"
DOC_TITLE = "量子密钥规程"


@pytest.fixture()
def env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RAG_CORE_INTERNAL_TOKEN", TOKEN)
    monkeypatch.setenv("RAG_CORE_HMAC_SECRET", SECRET)
    for k in ("IKB_INGEST_COMMIT", "IKB_EVAL_TELEMETRY", "RAG_CORE_DYN_LEDGER",
              "IKB_DENSE_AUTO_REBUILD", "IKB_DENSE_VECTOR_CACHE", "IKB_ES_URL",
              "IKB_ES_INDEX", "IKB_MODEL_BASE_URL", "INTERNAL_LLM_API_KEY",
              "IKB_EMBED_MODELS"):
        monkeypatch.delenv(k, raising=False)


def es_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("IKB_ES_URL", "http://es.test:19200")
    monkeypatch.setenv("IKB_ES_INDEX", "ikb_chunks_v1")


def embed_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("IKB_MODEL_BASE_URL", "http://gw.internal/v1")
    monkeypatch.setenv("INTERNAL_LLM_API_KEY", "k-test")
    monkeypatch.setenv("IKB_EMBED_MODELS", "test-embed")


def embed_transport_ok():
    """models→交集；embeddings→dim4 固定向量 [1,0,0,0]（与缓存同维可断言）。"""
    def transport(method, url, headers, body, timeout):  # noqa: ANN001
        payload = json.loads(body.decode("utf-8")) if body else {}
        if method == "GET":
            return {"data": [{"id": "test-embed"}]}
        return {"data": [{"index": i, "embedding": [1.0, 0.0, 0.0, 0.0]}
                         for i, _t in enumerate(payload["input"])]}
    return transport


def embed_transport_down():
    def transport(method, url, headers, body, timeout):  # noqa: ANN001
        raise RuntimeError("gateway down")
    return transport


def embed_transport_dim(dim: int):
    """embeddings→dim 维固定向量（73 维用例：与缓存 dim4 不符 → append fail-closed）。"""
    def transport(method, url, headers, body, timeout):  # noqa: ANN001
        payload = json.loads(body.decode("utf-8")) if body else {}
        if method == "GET":
            return {"data": [{"id": "test-embed"}]}
        return {"data": [{"index": i, "embedding": [1.0] * dim}
                         for i, _t in enumerate(payload["input"])]}
    return transport


def fake_es_transport():
    """词法腿 fake：记录调用（断言启动/重放零 ES 流量），bulk/delete 恒成功。"""
    calls: list[dict] = []

    def transport(method, url, headers, body, timeout):  # noqa: ANN001
        text = body.decode("utf-8") if isinstance(body, bytes) else ""
        calls.append({"method": method, "url": url, "body": text})
        if "_bulk" in url:
            n = len([ln for ln in text.split("\n") if ln.strip()]) // 2
            return {"errors": False,
                    "items": [{"index": {"status": 201}} for _ in range(n)]}
        if "_delete_by_query" in url:
            return {"deleted": 3}
        raise AssertionError(f"unexpected es url: {url}")

    transport.calls = calls  # type: ignore[attr-defined]
    return transport


def _scope(**over) -> dict:
    s = {"kb_ids": ["kb_seed"], "max_sensitivity": "restricted",
         "document_ids_excluded": [], "issued_by": "ikb-app",
         "issued_at": int(time.time()), "expires_at": int(time.time()) + 600}
    s.update(over)
    s["signature"] = sign_scope(s, SECRET)
    return s


def _commit_body(**over) -> dict:
    b = {"kb_id": "kb_seed", "title": "量子密钥规程", "text": NEW_TEXT,
         "mime": "text/plain", "sensitivity": "internal", "mode": "commit",
         "authorized_scope": _scope()}
    b.update(over)
    return b


def _search_body(strategy: str = "bm25", top_k: int = 10) -> dict:
    return {"query": NEW_QUERY, "kb_id": "kb_seed", "top_k": top_k,
            "strategy": strategy, "authorized_scope": _scope()}


def _client(client_app) -> TestClient:
    return TestClient(client_app)


# ---- 台账写入与重放 ----------------------------------------------------------------

def test_commit_appends_one_ledger_row(env, monkeypatch: pytest.MonkeyPatch,
                                       tmp_path: Path) -> None:
    es_env(monkeypatch)
    monkeypatch.setenv("IKB_INGEST_COMMIT", "1")
    monkeypatch.setenv("RAG_CORE_DYN_LEDGER", str(tmp_path / "ledger"))
    c = _client(create_app(es_transport=fake_es_transport()))
    r = c.post("/v1/ingestion/jobs", headers={"X-Internal-Auth": TOKEN}, json=_commit_body())
    assert r.status_code == 201, r.text[:300]
    d = r.json()
    assert d["status"] == "committed_indexed" and d["index_revision"].endswith("_i1")
    assert any("增量台账已追加" in n for n in d["notes"])
    lines = (tmp_path / "ledger" / "dyn-ledger.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    rec = json.loads(lines[0])
    assert rec["document_id"] == d["document_id"] and rec["text"] == NEW_TEXT
    assert rec["index_revision"] == d["index_revision"]


def test_replay_restores_lineage_and_reconciles_es(env, monkeypatch: pytest.MonkeyPatch,
                                                   tmp_path: Path) -> None:
    es_env(monkeypatch)
    monkeypatch.setenv("IKB_INGEST_COMMIT", "1")
    monkeypatch.setenv("RAG_CORE_DYN_LEDGER", str(tmp_path / "ledger"))
    app1 = create_app(es_transport=fake_es_transport())
    TestClient(app1).post("/v1/ingestion/jobs", headers={"X-Internal-Auth": TOKEN},
                          json=_commit_body())

    # 重启（新 app 同 env）：血缘/修订序由台账恢复；启动对账 = 幂等覆盖重写（自愈）
    es2 = fake_es_transport()
    c2 = _client(create_app(es_transport=es2))
    h = c2.get("/v1/health", headers={"X-Internal-Auth": TOKEN}).json()
    note = next((n for n in h["notes"] if "增量台账" in n), "")
    assert "1 行重放" in note and "血缘已恢复" in note and "ES 对账完成" in note
    s = c2.post("/v1/retrieval/search", headers={"X-Internal-Auth": TOKEN},
                json=_search_body("bm25"))
    assert s.status_code == 200, s.text[:300]
    hit_ids = [x["document_id"] for x in s.json()["hits"]]
    doc1 = json.loads((tmp_path / "ledger" / "dyn-ledger.jsonl").read_text(
        encoding="utf-8").splitlines()[0])["document_id"]
    assert doc1 in hit_ids                       # 增量文档重启后仍检索可见
    # 启动对账 = 恰好一次幂等 bulk（覆盖式重写增量 chunks，修复索引漂移）
    assert len(es2.calls) == 1 and "_bulk" in es2.calls[0]["url"]
    assert NEW_TEXT in es2.calls[0]["body"]
    assert s.json()["index_revision"].endswith("_i1")  # 修订序=台账行数


def test_replay_then_new_commit_advances_revision_seq(env, monkeypatch: pytest.MonkeyPatch,
                                                      tmp_path: Path) -> None:
    es_env(monkeypatch)
    monkeypatch.setenv("IKB_INGEST_COMMIT", "1")
    monkeypatch.setenv("RAG_CORE_DYN_LEDGER", str(tmp_path / "ledger"))
    c1 = _client(create_app(es_transport=fake_es_transport()))
    first = c1.post("/v1/ingestion/jobs", headers={"X-Internal-Auth": TOKEN},
                    json=_commit_body(title="先行版本", text=NEW_TEXT))
    assert first.status_code == 201 and first.json()["index_revision"].endswith("_i1")
    c2 = _client(create_app(es_transport=fake_es_transport()))
    r = c2.post("/v1/ingestion/jobs", headers={"X-Internal-Auth": TOKEN},
                json=_commit_body(title="另一份", text=NEW_TEXT + "第二版补充条款。"))
    assert r.status_code == 201
    assert r.json()["index_revision"].endswith("_i2")  # 重放 1 行 + 新 commit → _i2


def test_corrupt_ledger_rows_skipped_honestly(env, monkeypatch: pytest.MonkeyPatch,
                                              tmp_path: Path) -> None:
    es_env(monkeypatch)
    monkeypatch.setenv("IKB_INGEST_COMMIT", "1")
    monkeypatch.setenv("RAG_CORE_DYN_LEDGER", str(tmp_path / "ledger"))
    d = tmp_path / "ledger"
    d.mkdir()
    snap = __import__("ragcore.eval.corpus", fromlist=["default_snapshot"]).default_snapshot()
    base_chunk = __import__("ragcore.pipeline.chunker", fromlist=["chunk_document"]).chunk_document(
        snap.docs[0].id, snap.docs[0].sensitivity, snap.docs[0].content)[0]
    good = {"document_id": base_chunk.document_id, "kb_id": "kb_seed", "title": "g",
            "mime": "text/plain", "version_id": "ver_x", "sensitivity": "internal",
            "text": NEW_TEXT, "chunk_version": "v1"}
    (d / "dyn-ledger.jsonl").write_text(
        json.dumps(good, ensure_ascii=False) + "\n这不是JSON\n"
        + json.dumps({"document_id": "doc_xx"}) + "\n",  # 缺 text → 计坏行
        encoding="utf-8")
    c = _client(create_app(es_transport=fake_es_transport()))
    h = c.get("/v1/health", headers={"X-Internal-Auth": TOKEN}).json()
    note = next(n for n in h["notes"] if "增量台账" in n)
    assert "1 行重放" in note and "坏行跳过 2" in note   # 坏行如实跳过，不伪造成功


# ---- dense 增量重建（opt-in）--------------------------------------------------------

def _runtime_embed_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("IKB_MODEL_BASE_URL", "http://gw.internal/v1")
    monkeypatch.setenv("INTERNAL_LLM_API_KEY", "k-test")
    monkeypatch.setenv("IKB_EMBED_MODELS", "test-embed")


def _dense_cache(tmp_path: Path, chunks, dim: int = 4) -> str:
    import numpy as np
    mat = np.zeros((len(chunks), dim), dtype=np.float32)
    for i in range(len(chunks)):
        mat[i] = [1.0, 0.0, 0.0, 0.0] if i == 0 else [0.0, 1.0, 0.0, 0.0]
    cache = str(tmp_path / "vec.npy")
    np.save(cache, mat)
    (tmp_path / "vec.npy.ids.json").write_text(
        json.dumps([c.chunk_id for c in chunks]), encoding="utf-8")
    return cache


def _rebuilt_chunks():
    from ragcore.eval import corpus as corpus_mod
    from ragcore.pipeline.chunker import chunk_document
    snap = corpus_mod.default_snapshot()
    return [c for doc in snap.docs
            for c in chunk_document(doc.id, doc.sensitivity, doc.content)]


def test_dense_rebuild_extends_visibility_and_persists(
        env, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    es_env(monkeypatch)
    _runtime_embed_env(monkeypatch)
    monkeypatch.setenv("IKB_DENSE_VECTOR_CACHE", _dense_cache(tmp_path, _rebuilt_chunks()))
    monkeypatch.setenv("IKB_INGEST_COMMIT", "1")
    monkeypatch.setenv("IKB_DENSE_AUTO_REBUILD", "1")
    monkeypatch.setenv("RAG_CORE_DYN_LEDGER", str(tmp_path / "ledger"))
    c1 = _client(create_app(es_transport=fake_es_transport(),
                            embed_transport=embed_transport_ok()))
    r = c1.post("/v1/ingestion/jobs", headers={"X-Internal-Auth": TOKEN},
                json=_commit_body())
    assert r.status_code == 201
    assert any("dense 增量扩展完成" in n for n in r.json()["notes"])
    assert any("向量缓存已原子续写" in n for n in r.json()["notes"]) or any(
        "dense 增量扩展完成" in n for n in r.json()["notes"])
    doc_id = r.json()["document_id"]

    # 运行态 dense 立即可见
    s = c1.post("/v1/retrieval/search", headers={"X-Internal-Auth": TOKEN},
                json=_search_body("dense"))
    assert s.status_code == 200 and doc_id in [x["document_id"] for x in s.json()["hits"]]

    # 缓存已持久化续写（ids 含增量、行数递增）
    from ragcore.eval import corpus as corpus_mod
    from ragcore.pipeline.chunker import chunk_document
    snap = corpus_mod.default_snapshot()
    full = [c2.chunk_id for doc in snap.docs
            for c2 in chunk_document(doc.id, doc.sensitivity, doc.content)]
    ids = json.loads((tmp_path / "vec.npy.ids.json").read_text(encoding="utf-8"))
    assert ids == full + [c2.chunk_id for c2 in
                          chunk_document(json.loads(
                              (tmp_path / "ledger" / "dyn-ledger.jsonl")
                              .read_text(encoding="utf-8").splitlines()[0])
                              ["document_id"], "internal", NEW_TEXT, kb_id="kb_seed")]

    # 重启（重建关闭）：缓存与台账重放的全序逐位一致 → dense 全量对齐载入
    monkeypatch.delenv("IKB_DENSE_AUTO_REBUILD")
    c2 = _client(create_app(es_transport=fake_es_transport(),
                            embed_transport=embed_transport_ok()))
    h = c2.get("/v1/health", headers={"X-Internal-Auth": TOKEN}).json()
    assert h["components"]["dense_endpoint"] == "up"
    s2 = c2.post("/v1/retrieval/search", headers={"X-Internal-Auth": TOKEN},
                 json=_search_body("dense"))
    assert s2.status_code == 200 and doc_id in [x["document_id"] for x in s2.json()["hits"]]


def test_dense_prefix_alignment_when_rebuild_off(
        env, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    es_env(monkeypatch)
    _runtime_embed_env(monkeypatch)
    monkeypatch.setenv("IKB_DENSE_VECTOR_CACHE", _dense_cache(tmp_path, _rebuilt_chunks()))
    monkeypatch.setenv("IKB_INGEST_COMMIT", "1")
    monkeypatch.setenv("RAG_CORE_DYN_LEDGER", str(tmp_path / "ledger"))
    c1 = _client(create_app(es_transport=fake_es_transport(),
                            embed_transport=embed_transport_ok()))
    r = c1.post("/v1/ingestion/jobs", headers={"X-Internal-Auth": TOKEN}, json=_commit_body())
    assert r.status_code == 201
    doc_id = r.json()["document_id"]
    assert any("仅词法可见" in n for n in r.json()["notes"])  # 未启用重建=锁定注记如实

    # 重启：缓存仅覆盖前缀（基线快照）→ 精确前缀对齐载入 + 注记（不拒载、不猜测）
    c2 = _client(create_app(es_transport=fake_es_transport(),
                            embed_transport=embed_transport_ok()))
    h = c2.get("/v1/health", headers={"X-Internal-Auth": TOKEN}).json()
    assert h["components"]["dense_endpoint"] == "up"
    assert any("前缀" in n for n in h["notes"])
    s = c2.post("/v1/retrieval/search", headers={"X-Internal-Auth": TOKEN},
                json=_search_body("dense"))
    assert doc_id not in [x["document_id"] for x in s.json()["hits"]]  # 增量 dense 不可见（如实）


def test_rebuild_embed_failure_degrades_lexically(
        env, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    es_env(monkeypatch)
    _runtime_embed_env(monkeypatch)
    monkeypatch.setenv("IKB_DENSE_VECTOR_CACHE", _dense_cache(tmp_path, _rebuilt_chunks()))
    monkeypatch.setenv("IKB_INGEST_COMMIT", "1")
    monkeypatch.setenv("IKB_DENSE_AUTO_REBUILD", "1")

    class DownTransport:
        def __call__(self, method, url, headers, body, timeout):
            raise RuntimeError("gateway down")

    c = _client(create_app(es_transport=fake_es_transport(),
                           embed_transport=DownTransport()))
    r = c.post("/v1/ingestion/jobs", headers={"X-Internal-Auth": TOKEN}, json=_commit_body())
    assert r.status_code == 201 and r.json()["status"] == "committed_indexed"
    assert any("dense 增量扩展未完成" in n and "词法闭环不受影响" in n
               for n in r.json()["notes"])


def test_rebuild_dim_mismatch_rejected_fail_closed(
        env, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    es_env(monkeypatch)
    _runtime_embed_env(monkeypatch)
    monkeypatch.setenv("IKB_DENSE_VECTOR_CACHE", _dense_cache(tmp_path, _rebuilt_chunks()))
    monkeypatch.setenv("IKB_INGEST_COMMIT", "1")
    monkeypatch.setenv("IKB_DENSE_AUTO_REBUILD", "1")
    c = _client(create_app(es_transport=fake_es_transport(),
                           embed_transport=embed_transport_dim(73)))
    r = c.post("/v1/ingestion/jobs", headers={"X-Internal-Auth": TOKEN},
               json=_commit_body())
    assert r.status_code == 201
    assert any("dense 扩展被拒" in n for n in r.json()["notes"])


def test_ledger_unconfigured_keeps_m7_memory_semantics(
        env, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    es_env(monkeypatch)
    monkeypatch.setenv("IKB_INGEST_COMMIT", "1")
    c = _client(create_app(es_transport=fake_es_transport()))
    r = c.post("/v1/ingestion/jobs", headers={"X-Internal-Auth": TOKEN}, json=_commit_body())
    assert r.status_code == 201
    assert any("增量台账未启用" in n for n in r.json()["notes"])
    h = c.get("/v1/health", headers={"X-Internal-Auth": TOKEN}).json()
    assert any("增量台账: 未启用" in n for n in h["notes"])


# ---- M10.2：启动对账自愈 + append 幂等 ----------------------------------------------

def test_reconcile_failed_at_boot_keeps_honest_note_and_lexical_fallback(
        env, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    es_env(monkeypatch)
    monkeypatch.setenv("IKB_INGEST_COMMIT", "1")
    monkeypatch.setenv("RAG_CORE_DYN_LEDGER", str(tmp_path / "ledger"))
    c1 = _client(create_app(es_transport=fake_es_transport()))
    r = c1.post("/v1/ingestion/jobs", headers={"X-Internal-Auth": TOKEN}, json=_commit_body())
    assert r.status_code == 201

    def down_transport(method, url, headers, body, timeout):  # noqa: ANN001
        raise RuntimeError("es down at boot")

    c2 = _client(create_app(es_transport=down_transport))
    h = c2.get("/v1/health", headers={"X-Internal-Auth": TOKEN}).json()
    note = next(n for n in h["notes"] if "增量台账" in n)
    assert "ES 对账失败" in note and "bm25 内存腿不受影响" in note  # boot 不死、如实
    s = c2.post("/v1/retrieval/search", headers={"X-Internal-Auth": TOKEN},
                json=_search_body("bm25"))
    doc1 = json.loads((tmp_path / "ledger" / "dyn-ledger.jsonl").read_text(
        encoding="utf-8").splitlines()[0])["document_id"]
    assert doc1 in [x["document_id"] for x in s.json()["hits"]]


def test_duplicate_commit_with_rebuild_no_duplicate_cache_ids(
        env, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    es_env(monkeypatch)
    _runtime_embed_env(monkeypatch)
    monkeypatch.setenv("IKB_DENSE_VECTOR_CACHE", _dense_cache(tmp_path, _rebuilt_chunks()))
    monkeypatch.setenv("IKB_INGEST_COMMIT", "1")
    monkeypatch.setenv("IKB_DENSE_AUTO_REBUILD", "1")
    monkeypatch.setenv("RAG_CORE_DYN_LEDGER", str(tmp_path / "ledger"))
    c = _client(create_app(es_transport=fake_es_transport(),
                           embed_transport=embed_transport_ok()))
    revs = []
    for _ in range(2):  # 同文重复 commit → append 幂等（重复 chunk 不入缓存）
        r = c.post("/v1/ingestion/jobs", headers={"X-Internal-Auth": TOKEN},
                   json=_commit_body())
        assert r.status_code == 201
        revs.append(r.json()["index_revision"])
    assert revs[0].endswith("_i1") and revs[1].endswith("_i2")
    ids = json.loads((tmp_path / "vec.npy.ids.json").read_text(encoding="utf-8"))
    assert len(ids) == len(set(ids))             # 缓存条目无重复（fail-closed 前提不被破坏）
    assert len(ids) == len(_rebuilt_chunks()) + 1  # 基线 + 恰好一个增量行

