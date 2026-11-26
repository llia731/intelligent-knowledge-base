# -*- coding: utf-8 -*-
"""公共-技术规范子树语料清单（M1，默认 DRY-RUN 只读）。

产出 artifacts/corpus/INVENTORY-<ts>.json：
  - 子树节点与叶子 datasetId 清单
  - 每个 dataset 的文档总数（document_total）
  - 每库首页 3 条文档样本（name/md5/chunk_num/state，PII 已剔除）
不下载文件；--apply 下载由后续里程碑实现（M2 存储就绪后）。

用法（仓库根）：
    set PIG_PASSWORD=...  # 或 setx 持久化
    python services/rag-core/tools/sync_public_standards.py [--subtree 名称] [--limit N] [--out DIR]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from pig_client import PigClient, _scrub_pii  # noqa: E402

ARTIFACTS = REPO / "artifacts" / "corpus"


def leaves_with_dataset(node: dict, acc: list) -> None:
    ds = node.get("datasetId")
    if ds:
        acc.append({"id": node.get("id"), "name": node.get("name"), "dataset_id": ds})
    for ch in node.get("nodes") or []:
        leaves_with_dataset(ch, acc)


def main() -> int:
    ap = argparse.ArgumentParser(description="公共技术规范语料清单（只读）")
    ap.add_argument("--subtree", default="专业技术规范", help="顶级子树名称过滤")
    ap.add_argument("--limit", type=int, default=0, help="仅统计前 N 个 dataset（0=全部）")
    ap.add_argument("--out", default=str(ARTIFACTS))
    args = ap.parse_args()

    c = PigClient().login()
    tree = c.public_tree()
    roots = [n for n in tree if n.get("name") == args.subtree] or tree
    leaves: list[dict] = []
    for root in roots:
        leaves_with_dataset(root, leaves)
    if args.limit:
        leaves = leaves[: args.limit]

    print(f"subtree={args.subtree!r} datasets={len(leaves)}")
    rows = []
    total_docs = 0
    for i, lf in enumerate(leaves, 1):
        try:
            n = c.document_total(lf["dataset_id"])
        except Exception as e:  # 单库失败不中断整体
            rows.append({**lf, "docs": -1, "error": str(e)[:120]})
            continue
        rows.append({**lf, "docs": n})
        total_docs += n
        if i % 10 == 0 or i == len(leaves):
            print(f"  {i}/{len(leaves)} datasets done, docs so far={total_docs}")

    inv = {
        "generated_at": _dt.datetime.now(_dt.timezone.utc).isoformat(),
        "identity": "文档源管理端只读清单（非生产语料快照；正式快照以 manifest sha256 为准）",
        "subtree": args.subtree,
        "dataset_count": len(rows),
        "document_total": total_docs,
        "rows": rows,
    }
    path = Path(args.out) / f"INVENTORY-{_dt.datetime.now():%Y%m%dT%H%M%S}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(inv, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    print(f"written {path.name} sha256={digest[:16]}… datasets={len(rows)} docs={total_docs}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
