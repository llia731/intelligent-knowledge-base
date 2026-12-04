"""分块器：与 `src/lib/kb/chunk.ts`（main@b8f9e20）语义对齐的 Python 移植版。

chunk_version 语义：
- v1（para-280-40-v1）：段落聚簇 + 硬切窗（默认 280/40，与 seed.ts 调用一致）。
  parity fixtures（eval/fixtures/chunk-parity/batch-1.json）由真实 TS 版本 `chunkText`
  的输出生成（tools/export-corpus.mjs 用 esbuild 打包 seed.ts 后导出），pytest 必须逐字相等。
- v2（para-280-40-v2-struct）：结构感知——先按标题行切节（标题层级路径），节内沿用 v1
  聚簇/切窗；chunk 文本前缀注入标题路径（提升规范类文档"条文定位"检索召回）。

评审纪律：任何分块参数变更必须改 chunk_version → 全量重建 IndexRevision（契约 v0.2 §3/§5）。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

CHUNK_VERSION = "para-280-40-v1"  # 与 seed.ts chunkText(content, 280, 40) 一致
CHUNK_VERSION_V2 = "para-280-40-v2-struct"  # v2：结构感知（标题路径注入 chunk 文本）


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    document_id: str
    document_version_id: str
    kb_id: str
    sensitivity: str
    text: str
    ordinal: int
    heading_path: str = ""  # v2：所在章节标题路径（空=无标题结构）


def chunk_text(text: str, size: int = 280, overlap: int = 40) -> list[str]:
    """逐字对齐 chunk.ts 的 chunkText()；不含 chunk id（v1 语义，勿改：parity 锚定）。"""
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


# ---------------------------------------------------------------------------
# v2：结构感知（M3）
# ---------------------------------------------------------------------------

# 标题行识别（中文规范/制度类文档）：篇/章/节/条/款；数字层级；附件/附录。
# 收紧条件：长度 ≤64 且不含句号/分号，防正文段落误判。
_HEADING_RE = re.compile(
    r"^(?:(?:第[一二三四五六七八九十百零\d]{1,4}[篇章节条款部分编])"
    r"|(?:\d+(?:\.\d+){0,3}))\s?\S{0,60}$"
)
_APPENDIX_RE = re.compile(r"^(附件|附录)\s?[一二三四五六七八九十\dA-Z]{0,4}\s?\S{0,50}$")

_MAX_PATH_DEPTH = 3
_PATH_PREFIX_MAX = 48  # 注入文本的标题路径前缀长度上限（超长截尾节名）


def is_heading(line: str) -> bool:
    """标题行判别：短行 + 章节/条款/数字层级/附件形态；含句读的行一律视为正文。"""
    if len(line) > 64 or ("。" in line) or ("；" in line) or ("，" in line):
        return False
    return bool(_HEADING_RE.match(line) or _APPENDIX_RE.match(line))


def heading_level(line: str) -> int:
    """标题层级：篇/章=0，节/条=1，数字层级=点数，附件/附录=0。"""
    if _APPENDIX_RE.match(line):
        return 0
    if re.match(r"^第[^\s节条款]{1,4}[篇章节部分编]", line):
        return 0 if re.match(r"^第[^\s节条款]{1,4}[篇章部分编]", line) else 1
    dots = re.match(r"^(\d+(?:\.\d+)*)", line)
    return min(len(dots.group(1).split(".")), 4) if dots else 1


def _path_join(path: list[str]) -> str:
    keep = path[-_MAX_PATH_DEPTH:]
    joined = "／".join(keep)
    return joined if len(joined) <= _PATH_PREFIX_MAX else f"…{keep[-1]}"


def parse_sections(content: str) -> list[tuple[str, list[str]]]:
    """切节：[(标题路径, 节内段落列表)]；无标题内容归入 ("", 段落)。"""
    clean = content.replace("\r", "").strip()
    if not clean:
        return []
    sections: list[tuple[str, list[str]]] = []
    path: list[str] = []
    cur_paras: list[str] = []
    for raw in clean.split("\n"):
        line = raw.strip()
        if not line:
            continue
        if is_heading(line):
            if cur_paras:
                sections.append((_path_join(path), cur_paras))
                cur_paras = []
            lvl = heading_level(line)
            path = path[:lvl] + [line]
        else:
            cur_paras.append(line)
    if cur_paras:
        sections.append((_path_join(path), cur_paras))
    return sections


def chunk_document_v2(
    doc_id: str, sensitivity: str, content: str, kb_id: str = "kb_seed",
    version_id: str = "ver_1",
) -> list[Chunk]:
    """结构感知分块：标题路径前缀 + 节内沿用 v1 聚簇/切窗；chunk_id/ordinal 语义与 v1 一致。
    version_id 可注入真实血缘版本号（e2e 登记用；默认 ver_1 与测试锚定）。"""
    out: list[Chunk] = []
    ordinal = 0
    for heading_path, paras in parse_sections(content):
        prefix = f"【{heading_path}】" if heading_path else ""
        for text in chunk_text("\n".join(paras)):
            out.append(
                Chunk(
                    chunk_id=f"ck_{doc_id}:{ordinal:03d}",
                    document_id=doc_id,
                    document_version_id=version_id,
                    kb_id=kb_id,
                    sensitivity=sensitivity,
                    text=f"{prefix}{text}" if prefix else text,
                    ordinal=ordinal,
                    heading_path=heading_path,
                )
            )
            ordinal += 1
    return out
