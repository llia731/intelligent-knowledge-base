# -*- coding: utf-8 -*-
"""卡片证据索引构建器（形态 A 派生步骤·纯只读）。

读三线总档（merge-three-lines.py 产物）→ 过滤可作答池（非 needs_human 且
五字段至少一非空，与预研口径一致）→ 产出 ragcore-card-index-v1 索引文件。
总档随批次增长后重跑本脚本即为索引例行刷新；判值零改写、零契约变更。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8") if hasattr(sys.stdout, "reconfigure") else None
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ragcore.adapters.cards import CARD_SCHEMA, card_face_text  # noqa: E402


def build(master_bytes: bytes, restrict_doc_ids: set | None = None):
    """总档 → 卡片索引 dict。restrict_doc_ids 非 None 时只保留
    doc_id 命中白名单的卡片（在役装载语料口径派生用）；口径其余部分与
    全量派生逐字一致（needs_human 布尔 + 五字段至少一非空 + quote 非空 + id 去重）。"""
    master_sha16 = hashlib.sha256(master_bytes).hexdigest()[:16].upper()
    d = json.loads(master_bytes.decode("utf-8"))

    cards, skipped = [], {"needs_human": 0, "all_fields_blank": 0, "empty_quote": 0,
                          "dup_or_bad_id": 0, "doc_not_in_scope": 0}
    seen = set()
    for c in d.get("cards", []):
        cid = c.get("id")
        if not cid or cid in seen:
            skipped["dup_or_bad_id"] += 1
            continue
        seen.add(cid)
        if c.get("needs_human"):
            skipped["needs_human"] += 1
            continue
        if restrict_doc_ids is not None and \
                (c.get("doc_id") or "") not in restrict_doc_ids:
            skipped["doc_not_in_scope"] += 1
            continue
        fields = c.get("fields") or {}
        if not any((fields.get(k) or "").strip() for k in
                   ("适用对象", "条件", "责任主体", "时限或限值", "例外")):
            skipped["all_fields_blank"] += 1
            continue
        if not (c.get("quote") or "").strip():
            skipped["empty_quote"] += 1
            continue
        cards.append({
            "id": cid,
            "doc_id": c.get("doc_id") or "",
            "doc_title": c.get("doc_title") or "",
            "clause_no": c.get("clause_no") or "",
            "quote": c["quote"],
            "fields": {k: (fields.get(k) or "").strip() for k in
                       ("适用对象", "条件", "责任主体", "时限或限值", "例外")},
        })
    if not cards:
        raise ValueError("derived index would be empty (fail-closed, refuse to emit)")
    out = {"schema": CARD_SCHEMA,
           "built_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "master_sha16": master_sha16, "master_file": "<param>",
           "count": len(cards), "cards": cards}
    card_face_text(cards[0])  # 冒烟：首卡卡面可组装
    return out, skipped, master_sha16


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("master", help="三线总档 json（INSIGHTPRO-CARDS-THREELINES-*.json）")
    ap.add_argument("-o", "--out", required=True, help="输出卡片索引 json 路径")
    ap.add_argument("--restrict-doc-ids", default=None,
                    help="可选：doc-id 白名单 json（名单为 ids 数组）——只保留命中"
                         "卡片的在役装载语料口径派生（如装载快照 doc 集）；"
                         "不传=全量派生（缺省行为与既有产物同构）")
    args = ap.parse_args()

    master_path = Path(args.master)
    raw = master_path.read_bytes()
    restrict = None
    if args.restrict_doc_ids:
        ids = {"ids": []}
        payload = json.loads(Path(args.restrict_doc_ids).read_text(encoding="utf-8"))
        ids = payload["ids"] if isinstance(payload, dict) else payload
        restrict = set(x if isinstance(x, str) else x.get("id", "") for x in ids)
    out, skipped, master_sha16 = build(
        raw, restrict_doc_ids=restrict)
    out["master_file"] = master_path.name
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=1),
                              encoding="utf-8")
    digest = hashlib.sha256(Path(args.out).read_bytes()).hexdigest()[:16].upper()
    print(f"cards={len(out['cards'])} skipped={skipped}")
    print(f"master sha16={master_sha16}")
    print(f"index={args.out} sha16={digest}")


if __name__ == "__main__":
    main()

