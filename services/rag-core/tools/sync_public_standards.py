# -*- coding: utf-8 -*-
"""公共-技术规范子树语料清单与受控采样下载（rag-core M1）。

默认 dry-run：只产出只读 INVENTORY 清单（每 dataset 文档计数）。
--apply：在清单基础上做受控样例下载——每 dataset 前 N 份、总字节预算封顶，
逐文件 md5 与管理端登记值复核、sha256 登记进 manifest；原子写（tmp+rename）。

安全与隐私边界：
- 只调用登录/库树/文档分页/下载四个只读 API；不提供 upload/parse/enabled/delete。
- 产物行统一经 pig_client.PII 出字段掩码；手机号形态字符串不落盘。
- 产出 identity 明确标注"非生产语料快照"；产物目录 artifacts/corpus 已 gitignore。

用法（仓库根）：
    $env:PIG_PASSWORD='...'            # PowerShell，凭据不进 Git/日志
    python services/rag-core/tools/sync_public_standards.py             # 仅清单
    python services/rag-core/tools/sync_public_standards.py --apply     # 含采样下载
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from pig_client import PigClient  # noqa: E402

ARTIFACTS = REPO / "artifacts" / "corpus"
_UNSAFE = re.compile(r'[\\/:*?"<>|\s]+')

# 采样只取解析完成的文件（DONE 是"值得采集"的代理信号）
SAMPLE_STATE = "DONE"


def leaves_with_dataset(node: dict, acc: list) -> None:
    if node.get("datasetId"):
        acc.append({
            "id": node.get("id"),
            "name": node.get("name"),
            "dataset_id": node["datasetId"],
        })
    for ch in node.get("nodes") or []:
        leaves_with_dataset(ch, acc)


def safe_name(dataset_id: str, doc_name: str) -> str:
    return f"{dataset_id[:12]}__{_UNSAFE.sub('_', doc_name or 'unnamed')}"


def write_json_atomic(path: Path, obj) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def collect_inventory(c: PigClient, subtree: str, limit: int):
    tree = c.public_tree()
    roots = [n for n in tree if n.get("name") == subtree] or list(tree)
    leaves: list[dict] = []
    for root in roots:
        leaves_with_dataset(root, leaves)
    if limit:
        leaves = leaves[:limit]

    rows = []
    total_docs = 0
    for i, lf in enumerate(leaves, 1):
        try:
            n = c.document_total(lf["dataset_id"])
        except Exception as e:  # 单库失败不中断：记错误行继续
            rows.append({**lf, "docs": -1, "error": str(e)[:160]})
            continue
        rows.append({**lf, "docs": n})
        total_docs += n
        if i % 20 == 0 or i == len(leaves):
            print(f"  {i}/{len(leaves)} datasets counted, docs={total_docs}")
    return rows, total_docs


def sample_download(c: PigClient, rows: list[dict], files_dir: Path,
                    per_dataset: int, budget: int) -> tuple[list[dict], int]:
    entries: list[dict] = []
    got = 0
    for lf in rows:
        if got >= budget or lf.get("docs", 0) <= 0:
            continue
        ds = lf["dataset_id"]
        try:
            docs = c.document_paged(ds, current=1, size=per_dataset, state=SAMPLE_STATE)
        except Exception as e:
            entries.append({"dataset_id": ds, "error": str(e)[:160]})
            continue
        for doc in docs:
            if got >= budget:
                break
            try:
                fsize = int(doc.get("size") or 0)
            except (TypeError, ValueError):
                fsize = 0
            if fsize > budget - got:
                entries.append({"dataset_id": ds, "name": doc.get("name"),
                                "skipped": f"size {fsize} 超剩余预算 {budget - got}"})
                continue
            try:
                blob = c.download_document(ds, doc["id"])
            except Exception as e:
                entries.append({"dataset_id": ds, "name": doc.get("name"),
                                "error": str(e)[:160]})
                continue
            rel = safe_name(ds, doc.get("name") or doc["id"])
            target = files_dir / rel
            tmp = Path(str(target) + ".tmp")
            tmp.write_bytes(blob)
            tmp.replace(target)
            actual_md5 = hashlib.md5(blob).hexdigest()
            entry = {
                "dataset_id": ds,
                "dataset_name": lf.get("name"),
                "doc_id": doc["id"],
                "file": f"files/{rel}",
                "bytes": len(blob),
                "md5": actual_md5,
                "sha256": hashlib.sha256(blob).hexdigest(),
                "src_md5": doc.get("md5") or "",
                "src_md5_match": (not doc.get("md5")) or actual_md5 == doc["md5"],
            }
            entries.append(entry)
            got += len(blob)
    return entries, got


def main() -> int:
    ap = argparse.ArgumentParser(description="公共技术规范语料清单（只读；--apply 受控采样下载）")
    ap.add_argument("--subtree", default="专业技术规范", help="顶级子树名称过滤")
    ap.add_argument("--limit", type=int, default=0, help="仅统计前 N 个 dataset（0=全部）")
    ap.add_argument("--apply", action="store_true", help="下载样例原文件并写 snapshot manifest")
    ap.add_argument("--sample-files", type=int, default=2, help="apply 模式每 dataset 最多下载文件数")
    ap.add_argument("--max-total-mb", type=float, default=30.0, help="下载总预算（MB）")
    ap.add_argument("--out", default=str(ARTIFACTS))
    args = ap.parse_args()

    c = PigClient().login()
    rows, total_docs = collect_inventory(c, args.subtree, args.limit)
    print(f"subtree={args.subtree!r} datasets={len(rows)} docs_total={total_docs}")

    inv: dict = {
        "generated_at": _dt.datetime.now(_dt.timezone.utc).isoformat(),
        "identity": "文档源管理端只读清单（非生产语料快照；正式快照以 manifest sha256 为准）",
        "subtree": args.subtree,
        "dataset_count": len(rows),
        "document_total": total_docs,
        "rows": rows,
    }

    if args.apply:
        snap_dir = Path(args.out) / f"SNAPSHOT-{_dt.datetime.now():%Y%m%dT%H%M%S}"
        files_dir = snap_dir / "files"
        files_dir.mkdir(parents=True, exist_ok=True)
        entries, got = sample_download(
            c, rows, files_dir,
            per_dataset=args.sample_files,
            budget=int(args.max_total_mb * 1024 * 1024),
        )
        inv["snapshot"] = {
            "dir": snap_dir.name,
            "identity": "固定采样演示语料（文档源管理端公共库只读取样；非生产数据）",
            "budget_mb": args.max_total_mb,
            "downloaded_bytes": got,
            "file_count": sum(1 for e in entries if "file" in e),
            "md5_mismatch": [e["file"] for e in entries
                             if "src_md5_match" in e and not e["src_md5_match"]],
            "entries": entries,
        }
        digest = write_json_atomic(snap_dir / "manifest.json", inv)
        print(f"manifest {snap_dir.name}/manifest.json sha256={digest[:16]}… "
              f"files={inv['snapshot']['file_count']} bytes={got}")
    else:
        path = Path(args.out) / f"INVENTORY-{_dt.datetime.now():%Y%m%dT%H%M%S}.json"
        digest = write_json_atomic(path, inv)
        print(f"written {path.name} sha256={digest[:16]}…")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
