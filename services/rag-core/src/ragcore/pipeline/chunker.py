"""分块器：与 `src/lib/kb/chunk.ts`（main@b8f9e20）语义对齐的 Python 移植版。

chunk_version 语义：段落聚簇 + 硬切窗（默认 280/40，与 seed.ts 调用一致）。
parity fixtures（eval/fixtures/chunk-parity/batch-1.json）由真实 TS 版本 `chunkText`
的输出生成（tools/export-corpus.mjs 用 esbuild 打包 seed.ts 后导出），pytest 必须逐字相等。
任何分块参数变更必须：改 chunk_version → 全量重建 IndexRevision（评审纪律 v0.2 §5）。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

CHUNK_VERSION = "para-280-40-v1"  # 与 seed.ts chunkText(content, 280, 40) 一致


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    document_id: str
    document_version_id: str
    kb_id: str
    sensitivity: str
    text: str
    ordinal: int


def chunk_text(text: str, size: int = 280, overlap: int = 40) -> list[str]:
    """逐字对齐 chunk.ts 的 chunkText()；不含 chunk id。"""
    clean = text.replace("\r", "").strip()
    if not clean:
        return []
    paras = [p.strip() for p in re.split(r"\n+", clean) if p.strip()]
    take = max(120, size)
    lap = min(max(0, overlap), take // 2)
    merged: list[str] = []

    def push_hard(block: str) -> None:
        if len(block) <= take * 1.3:
            merged.append(block)
            return
        step = take - lap
        for i in range(0, len(block), step):
            merged.append(block[i:i + take])

    buf = ""
    for p in paras:
        nxt = f"{buf}\n{p}" if buf else p
        if len(nxt) > take and buf:
            push_hard(buf)
            tail = buf[max(0, len(buf) - lap):]
            buf = f"{tail}\n{p}".strip()
        else:
            buf = nxt
    if buf:
        push_hard(buf)

    return [m.strip() for m in merged if m.strip()]


def chunk_document(
    doc_id: str, sensitivity: str, content: str, kb_id: str = "kb_seed"
) -> list[Chunk]:
    version = "ver_1"
    return [
        Chunk(
            chunk_id=f"ck_{doc_id}:{ordinal:03d}",
            document_id=doc_id,
            document_version_id=version,
            kb_id=kb_id,
            sensitivity=sensitivity,
            text=text,
            ordinal=ordinal,
        )
        for ordinal, text in enumerate(chunk_text(content))
    ]
