# -*- coding: utf-8 -*-
"""build_card_index 派生器单测（纯函数 build()，无网络/无凭据）。

覆盖（2026-12-04 refactor 后契约）：
1. 全量派生（restrict=None）——needs_human / 全字段空白 / 空 quote / 重复 id 各跳过分支；
2. restrict 派生（在役装载语料口径）——doc_id 白名单外卡计入 doc_not_in_scope；
   其余口径与全量逐字一致（同一卡在集合内必原样保留）；
3. 派生为空 → fail-closed ValueError（拒出空索引件）；
4. master sha16 绑定 + schema/count 键完备。
"""
from __future__ import annotations

import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))

from build_card_index import build  # noqa: E402


def _card(cid: str, doc_id: str, *, nh: bool = False, quote="原文引用",
          fields: dict | None = None) -> dict:
    return {"id": cid, "doc_id": doc_id, "doc_title": "制度", "clause_no": "第1条",
            "quote": quote, "needs_human": nh,
            "fields": fields or {"适用对象": "全员", "条件": "", "责任主体": "办公室",
                                 "时限或限值": "5个工作日", "例外": ""}}


def _master(cards: list[dict]) -> bytes:
    import json
    return json.dumps({"cards": cards}, ensure_ascii=False).encode("utf-8")


def test_full_derivation_skip_branches():
    out, skipped, _ = build(_master([
        _card("c1", "doc_a"),
        _card("c2", "doc_a", nh=True),
        _card("c3", "doc_a", fields={k: "" for k in (
            "适用对象", "条件", "责任主体", "时限或限值", "例外")}),
        _card("c4", "doc_a", quote="  "),
        _card("c1", "doc_a"),  # 重复 id
    ]))
    assert [c["id"] for c in out["cards"]] == ["c1"]
    assert skipped == {"needs_human": 1, "all_fields_blank": 1, "empty_quote": 1,
                       "dup_or_bad_id": 1, "doc_not_in_scope": 0}


def test_restrict_scope_narrows_only():
    cards = [_card("c1", "doc_a"), _card("c2", "doc_b"), _card("c3", "doc_a")]
    full, _, _ = build(_master(cards))
    narrow, _, _ = build(_master(cards), restrict_doc_ids={"doc_a"})
    assert [c["id"] for c in full["cards"]] == ["c1", "c2", "c3"]
    assert [c["id"] for c in narrow["cards"]] == ["c1", "c3"]
    # 集合内卡逐字一致（口径其余部分不变）
    assert narrow["cards"] == [c for c in full["cards"] if c["doc_id"] == "doc_a"]


def test_empty_derivation_fail_closed():
    try:
        build(_master([_card("c1", "doc_a")]), restrict_doc_ids={"doc_b"})
        raise AssertionError("expected fail-closed ValueError")
    except ValueError as exc:
        assert "fail-closed" in str(exc)


def test_master_sha16_binding_and_schema_keys():
    raw = _master([_card("c1", "doc_a")])
    out, _, sha = build(raw)
    import hashlib
    assert sha == hashlib.sha256(raw).hexdigest()[:16].upper()
    assert out["master_sha16"] == sha
    assert out["schema"] == "ragcore-card-index-v1"
    assert out["count"] == 1
