"""语料快照装载：哈希校验与篡改负例。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ragcore.eval.corpus import default_snapshot, load_snapshot


def test_snapshot_loads_and_checks_sha(tmp_path: Path) -> None:
    snap = default_snapshot()
    assert len(snap.docs) == 6
    assert snap.corpus_version == "seed-2026-11"
    assert all(d.sensitivity in {"public", "internal", "restricted"} for d in snap.docs)
    # 复读一致性
    again = load_snapshot(snap.path)
    assert again.sha256 == snap.sha256


def test_tampered_snapshot_is_rejected(tmp_path: Path) -> None:
    src_dir = default_snapshot().path.parent
    cop = tmp_path / "corpus-tamper"
    cop.mkdir()
    body = json.loads(src_dir.joinpath("snapshot.json").read_text(encoding="utf-8"))
    body["docs"][0]["content"] += "\n被篡改的一行"
    (cop / "snapshot.json").write_text(JSON := json.dumps(body, ensure_ascii=False, indent=2), encoding="utf-8")
    manifest = json.loads((src_dir / "manifest.json").read_text(encoding="utf-8"))
    (cop / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    try:
        load_snapshot(cop / "snapshot.json")
    except ValueError as exc:
        assert "语料快照被修改" in str(exc)
    else:
        raise AssertionError("被篡改的快照未被哈希校验拦截")
    assert JSON  # 保持 lint 安静
