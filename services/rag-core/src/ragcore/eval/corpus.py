"""固定语料快照加载（eval 与服务端共用；语料文件只读）。"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class SnapshotDoc:
    id: str
    title: str
    collection: str
    sensitivity: str
    content: str


@dataclass(frozen=True)
class Snapshot:
    corpus_version: str
    sha256: str
    docs: tuple[SnapshotDoc, ...]
    manifest: dict[str, Any]
    path: Path


def load_snapshot(path: Path) -> Snapshot:
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    body = json.loads(raw.decode("utf-8"))
    manifest = json.loads((path.parent / "manifest.json").read_text("utf-8"))
    recorded = manifest.get("snapshot_sha256")
    if not recorded:
        raise ValueError(f"manifest 缺少 snapshot_sha256: {path.parent / 'manifest.json'}")
    if recorded != digest:
        raise ValueError(f"语料快照被修改: 期望 {recorded} 实际 {digest}")
    docs = tuple(
        SnapshotDoc(
            id=d["id"],
            title=d["title"],
            collection=d["collection"],
            sensitivity=d["sensitivity"],
            content=d["content"],
        )
        for d in body["docs"]
    )
    return Snapshot(
        corpus_version=body["corpus_version"], sha256=digest, docs=docs, manifest=manifest, path=path
    )


FIXTURE_DIR = Path(__file__).resolve().parents[3] / "eval" / "fixtures"


def default_snapshot() -> Snapshot:
    return load_snapshot(FIXTURE_DIR / "corpus-2026-11" / "snapshot.json")
