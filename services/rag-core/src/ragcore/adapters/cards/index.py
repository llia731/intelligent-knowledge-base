"""卡片证据索引适配器（insightpro-cards-ask-evidence-proposal §三 形态 A）。

职责：读派生卡片索引文件（tools/build_card_index.py 产物，schema
ragcore-card-index-v1）→ 卡面 BM25（复用仓内 Okapi 实现：同 tokenizer/同 config
hash 纪律）→ 向 QA 证据装配返回 top_k 卡片。

fail-closed 纪律：
- schema/计数/字段缺失/重复 id → 载入即抛（调用方如实降级纯基线，不猜测）；
- 检索只查卡面文本，零改写、零生成参与；
- 卡片不含 scope 语义（卡面非语料 chunk；sensitivity=public 使 ScopedFilters
  过滤位失效——上线闸口径：卡片层不与受权过滤耦合，边界注记进 health notes）。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from ragcore.adapters.search.inproc_bm25 import Bm25Config, InprocBM25Backend
from ragcore.protocols.models import ScopedFilters

CARD_SCHEMA = "ragcore-card-index-v1"
FIVED = ["适用对象", "条件", "责任主体", "时限或限值", "例外"]


def card_face_text(card: dict[str, Any]) -> str:
    """卡面文本（与预研对照腿注入口径一致：题名+条款号+原文摘录+五字段要素）。"""
    parts: list[str] = [card.get("doc_title") or "", card.get("clause_no") or "",
                        card.get("quote") or ""]
    fields = card.get("fields") or {}
    parts.extend(str(fields.get(k) or "") for k in FIVED)
    return "\n".join(p for p in (s.strip() for s in parts) if p)


class _CardEntry:
    """复用 InprocBM25Backend 所需的最小 entry 形状（非语料 chunk，无 scope 语义）。"""

    def __init__(self, card: dict[str, Any], index_sha: str) -> None:
        self.chunk_id = f"CARD:{card['id']}"
        self.document_id = card.get("doc_id") or ""
        self.document_version_id = f"cardindex:{index_sha}"
        self.kb_id = "card_index"
        self.sensitivity = "public"
        self.text = card_face_text(card)


class CardFaceIndex:
    """卡片库内存索引（只读派生件；进程内 BM25，无增量语义）。"""

    def __init__(self, path: Path) -> None:
        raw = Path(path).read_bytes()
        self.file_sha16 = hashlib.sha256(raw).hexdigest()[:16].upper()
        body = json.loads(raw.decode("utf-8"))
        if body.get("schema") != CARD_SCHEMA:
            raise ValueError(f"card index schema mismatch: {body.get('schema')!r}")
        cards = body.get("cards")
        if not isinstance(cards, list) or not cards:
            raise ValueError("card index cards empty/not list")
        for c in cards:
            if not c.get("id") or not (c.get("quote") or "").strip():
                raise ValueError(f"card missing id/quote: {c.get('id')!r}")
        ids = [c["id"] for c in cards]
        if len(set(ids)) != len(ids):
            raise ValueError("card index duplicate ids")
        if body.get("count") != len(cards):
            raise ValueError(f"count mismatch: header={body.get('count')} actual={len(cards)}")
        self.master_sha16 = body.get("master_sha16") or ""
        self.built_at = body.get("built_at") or ""
        self.faces = {c["id"]: c for c in cards}
        # 复用在役 BM25（同 tokenizer/同停用词/同 k1b），filter 传空 ScopedFilters
        self.backend = InprocBM25Backend(Bm25Config())
        self.backend.index_chunks([_CardEntry(c, self.file_sha16) for c in cards])
        self.count = len(cards)

    def search(self, query: str, top_k: int) -> list[tuple[str, float]]:
        """卡面 BM25 检索；返回 [(card_id, score)] 按（-score, id）确定序。"""
        hits = self.backend.lexical_search(query, top_k, ScopedFilters())
        return [(cid[5:] if cid.startswith("CARD:") else cid, score) for cid, score in hits]
