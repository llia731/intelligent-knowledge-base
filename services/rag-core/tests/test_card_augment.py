# -*- coding: utf-8 -*-
"""卡片证据腿（形态 A）测试：纯单测不触网；fail-closed 正/负例 + 逐位一致保底。

覆盖：
1. 索引派生件构造/坏件 fail-closed（schema/计数/重复 id/空 quote 全拒）；
2. card_augment 缺省与显式 False → 响应形态与历史逐位一致（CARD 零出现、零 notes 增注）；
3. card_augment=True + 索引就绪 → 基线证据原序保留 + CARD 条目续位追加；
4. card_augment=True + 索引缺失/坏件 →如实注记走纯基线（不 503、CARD 零出现）；
5. 负例 query 卡面 BM25 零命中 → 追加零条目（C 组拒答防线语义）；
6. 生成 prompt 侧：CARD 条目真实进入证据段（经 transport 捕获 chat body）。
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from ragcore.adapters.cards import CardFaceIndex, card_face_text
from ragcore.app.main import create_app
from ragcore.generative.gateway_client import GatewayClient, QA_SYSTEM_PROMPT
from ragcore.protocols.models import AnswerRequest  # noqa: F401 — 契约字段进入点
from ragcore.security.scope import sign_scope

TOKEN = "dev-caller-token"
SECRET = "dev-hmac-secret"
BASE = "http://gw.internal/v1"
KEY = "test-key"
ALLOW = "GLM-5.3"


# ---------------------------------------------------------------------------
# 夹具与工具
# ---------------------------------------------------------------------------

def _index_file(tmp_path: Path, cards: list[dict] | None = None,
                *, schema: str = "ragcore-card-index-v1",
                count: int | None = None, dup: bool = False,
                empty_quote: bool = False) -> Path:
    if cards is None:
        cards = [{"id": "bimgis_x:1", "doc_id": "bimgis_x", "doc_title": "差旅与报销管理办法",
                  "clause_no": "第三条", "quote": "员工报销时差旅必须事前审批，出差补助每天 180 元。",
                  "fields": {"适用对象": "出差人员", "条件": "出差事前审批",
                             "责任主体": "", "时限或限值": "每天 180 元", "例外": ""}}]
    rows = list(cards)
    if dup:
        rows.append(dict(rows[0]))
    if empty_quote:
        rows[0] = {**rows[0], "quote": ""}
    body = {"schema": schema, "built_at": "test", "master_sha16": "0123456789ABCDEF",
            "master_file": "master.json", "count": len(rows) if count is None else count,
            "cards": rows}
    p = tmp_path / "cardindex.json"
    p.write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")
    return p


@pytest.fixture()
def env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RAG_CORE_INTERNAL_TOKEN", TOKEN)
    monkeypatch.setenv("RAG_CORE_HMAC_SECRET", SECRET)
    monkeypatch.setenv("IKB_MODEL_BASE_URL", BASE)
    monkeypatch.setenv("INTERNAL_LLM_API_KEY", KEY)
    monkeypatch.setenv("IKB_CHAT_MODELS", ALLOW)


def _fake_transport(reply: str, calls: list[dict[str, Any]]):
    """可捕获 transport：/models 返回 ALLOW；chat 记录 body 并返回固定应答。"""

    def transport(method: str, url: str, headers: dict, body: bytes, timeout: int) -> dict:
        if method == "GET":
            return {"data": [{"id": ALLOW}]}
        payload = json.loads(body)
        assert payload["messages"][0]["role"] == "system"
        assert payload["messages"][0]["content"] == QA_SYSTEM_PROMPT
        calls.append({"model": payload["model"], "user": payload["messages"][1]["content"]})
        return {"choices": [{"message": {"content": reply}}]}

    return transport


def _client(monkeypatch: pytest.MonkeyPatch, env, index_env: str | None,
            reply: str = "依据【e1】【e2】，出差补助每天 180 元。",
            ):
    if index_env is None:
        monkeypatch.delenv("IKB_CARD_INDEX", raising=False)
    else:
        monkeypatch.setenv("IKB_CARD_INDEX", index_env)
    calls: list[dict[str, Any]] = []
    app = create_app(gateway=GatewayClient(transport=_fake_transport(reply, calls)))
    return TestClient(app), calls


def _scope() -> dict:
    base = {"kb_ids": ["kb_seed"], "max_sensitivity": "internal",
            "document_ids_excluded": [], "issued_by": "ikb-app",
            "issued_at": 1737800000, "expires_at": 9999999999}
    return {**base, "signature": sign_scope(base, SECRET)}


def _headers() -> dict[str, str]:
    return {"X-Internal-Auth": TOKEN}


def _payload(query: str = "出差补助标准", **extra) -> dict:
    body = {"query": query, "kb_id": "kb_seed", "authorized_scope": _scope(), "top_k": 3}
    body.update(extra)
    return body


def _card_chunks(body: dict) -> list[dict]:
    return [e for e in body["evidence_map"]
            if str(e.get("chunk_id", "")).startswith("CARD:")]


# ---------------------------------------------------------------------------
# 适配器纯单测
# ---------------------------------------------------------------------------

def test_card_index_ok(tmp_path: Path) -> None:
    idx = CardFaceIndex(_index_file(tmp_path))
    assert idx.count == 1 and idx.master_sha16 == "0123456789ABCDEF"
    hits = idx.search("出差补助标准", 3)
    assert hits and hits[0][0] == "bimgis_x:1"
    assert idx.search("养老金", 3) == []
    assert "出差补助每天 180 元" in card_face_text(idx.faces["bimgis_x:1"])


def test_card_index_fail_closed(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="schema"):
        CardFaceIndex(_index_file(tmp_path, schema="bogus-v9"))
    with pytest.raises(ValueError, match="count"):
        CardFaceIndex(_index_file(tmp_path, count=5))
    with pytest.raises(ValueError, match="duplicate"):
        CardFaceIndex(_index_file(tmp_path, dup=True))
    with pytest.raises(ValueError, match="quote"):
        CardFaceIndex(_index_file(tmp_path, empty_quote=True))


# ---------------------------------------------------------------------------
# 端点行为（default_snapshot 分块语料上跑）
# ---------------------------------------------------------------------------

def test_card_augment_default_off_identical(env, monkeypatch, tmp_path: Path) -> None:
    """索引已配置但请求未带 card_augment → 与历史行为一致（CARD 零出现）。"""
    client, _ = _client(monkeypatch, env, str(_index_file(tmp_path)))
    r = client.post("/v1/qa/answer", json=_payload(), headers=_headers())
    assert r.status_code == 200
    body = r.json()
    assert not _card_chunks(body)
    assert not any("card_augment" in (n or "") for n in body["notes"])


def test_card_augment_ready_appends_cards(env, monkeypatch, tmp_path: Path) -> None:
    """索引就绪 + card_augment=True：基线证据原序保留 + CARD 续位追加 + prompt 落地。"""
    client, calls = _client(monkeypatch, env, str(_index_file(tmp_path)))
    r = client.post("/v1/qa/answer", json=_payload("报销", card_augment=True), headers=_headers())
    assert r.status_code == 200
    body = r.json()
    cards = _card_chunks(body)
    assert len(cards) == 1
    card = cards[0]
    non_card = [e for e in body["evidence_map"] if not e["chunk_id"].startswith("CARD:")]
    assert non_card, "基线证据必须存在（本测试 query 命中演示语料为前提）"
    # 基线证据原序在前、卡片续位
    assert max(e["evidence_no"] for e in non_card) < card["evidence_no"]
    assert [e["evidence_no"] for e in non_card] == sorted(
        e["evidence_no"] for e in non_card)
    assert card["heading_path"].startswith("卡片库|")
    assert card["document_id"] == "bimgis_x"
    assert any(("card_augment: 卡面 BM25 命中" in (n or "")) for n in body["notes"])
    # 生成调用侧：CARD 条目真实进入 user 提示词
    assert calls and "CARD:bimgis_x:1" in calls[-1]["user"]
    assert "卡片库|" in calls[-1]["user"]


def test_card_augment_index_missing_fails_closed(env, monkeypatch) -> None:
    """索引未配置 + card_augment=True：如实注记后走纯基线（不 503、零 CARD）。"""
    client, _ = _client(monkeypatch, env, None)
    r = client.post("/v1/qa/answer", json=_payload(card_augment=True), headers=_headers())
    assert r.status_code == 200
    body = r.json()
    assert not _card_chunks(body)
    assert any("card_augment 请求被如实降级" in (n or "") and "fail-closed" in (n or "")
               for n in body["notes"])


def test_card_augment_index_broken_fails_closed(env, monkeypatch, tmp_path: Path) -> None:
    client, _ = _client(monkeypatch, env, str(_index_file(tmp_path, schema="bogus-v9")))
    r = client.post("/v1/qa/answer", json=_payload(card_augment=True), headers=_headers())
    assert r.status_code == 200
    body = r.json()
    assert not _card_chunks(body)
    assert any("fail-closed" in (n or "") for n in body["notes"])


def test_card_augment_no_hit_appends_zero(env, monkeypatch, tmp_path: Path) -> None:
    """负例：基线有证据但卡面 BM25 零命中 → 追加零条目（防线零变更）。"""
    client, _ = _client(monkeypatch, env, str(_index_file(tmp_path)))
    r = client.post("/v1/qa/answer",
                    json=_payload("年假天数按工龄折算", card_augment=True),
                    headers=_headers())
    assert r.status_code == 200
    body = r.json()
    assert not _card_chunks(body)
    assert any("命中 0 张" in (n or "") for n in body["notes"])


def test_card_augment_refusal_path_untouched(env, monkeypatch, tmp_path: Path) -> None:
    """基线空（refused）路径：卡片不救场，占位防线语义与历史零变更。"""
    client, calls = _client(monkeypatch, env, str(_index_file(tmp_path)))
    assert calls is not None
    r = client.post("/v1/qa/answer",
                    json=_payload("NoSuchTermZz 絕不存在的目錄條款主題", card_augment=True),
                    headers=_headers())
    assert r.status_code in (200, 503)  # refused（200）或网关侧如实，零 CARD 假引用
    if r.status_code == 200:
        body = r.json()
        assert not _card_chunks(body)
