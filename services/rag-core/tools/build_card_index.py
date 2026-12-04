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

ap = argparse.ArgumentParser()
ap.add_argument("master", help="三线总档 json（INSIGHTPRO-CARDS-THREELINES-*.json）")
ap.add_argument("-o", "--out", required=True, help="输出卡片索引 json 路径")
args = ap.parse_args()

master_path = Path(args.master)
raw = master_path.read_bytes()
master_sha16 = hashlib.sha256(raw).hexdigest()[:16].upper()
d = json.loads(raw.decode("utf-8"))

cards, skipped = [], {"needs_human": 0, "all_fields_blank": 0, "empty_quote": 0,
                      "dup_or_bad_id": 0}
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

out = {"schema": CARD_SCHEMA, "built_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
       "master_sha16": master_sha16, "master_file": master_path.name,
       "count": len(cards), "cards": cards}
card_face_text(cards[0])  # 冒烟：首卡卡面可组装
Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
digest = hashlib.sha256(Path(args.out).read_bytes()).hexdigest()[:16].upper()
print(f"cards={len(cards)} skipped={skipped}")
print(f"master sha16={master_sha16}")
print(f"index={args.out} sha16={digest}")
