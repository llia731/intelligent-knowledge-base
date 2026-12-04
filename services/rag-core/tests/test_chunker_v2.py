# -*- coding: utf-8 -*-
"""chunker v2（结构感知）单测：标题识别 / 切节路径 / 文本前缀 / v1 parity 不受影响。"""
from __future__ import annotations

from ragcore.pipeline.chunker import (
    CHUNK_VERSION,
    CHUNK_VERSION_V2,
    chunk_document,
    chunk_document_v2,
    chunk_text,
    heading_level,
    is_heading,
    parse_sections,
)


def test_is_heading_recognizes_document_conventions():
    assert is_heading("第一章 总则")
    assert is_heading("第十二条 包装要求")
    assert is_heading("3.2.1 试验方法")
    assert is_heading("附件2 抽样规则")
    assert not is_heading("本条内容说明，包含逗号与句号。")
    assert not is_heading("x" * 80)
    assert not is_heading("普通正文段落文字")


def test_heading_level_semantics():
    assert heading_level("第一篇 总纲") == 0
    assert heading_level("第二章 总则") == 0
    assert heading_level("第二节 分则") == 1
    assert heading_level("第十二条 义务") == 1
    assert heading_level("3.1 概述") == 2
    assert heading_level("3.2.1 试验") == 3
    assert heading_level("3. 条款") == 1
    assert heading_level("附件2 抽样") == 0


def test_parse_sections_builds_paths():
    doc = "第一章 总则\n第一段文字。\n第二节 细则\n第二段文字。\n2.1 子节\n第三段文字。"
    secs = parse_sections(doc)
    assert secs[0][0] == "第一章 总则"
    assert secs[1][0] == "第一章 总则／第二节 细则"
    assert secs[2][0] == "第一章 总则／第二节 细则／2.1 子节"


def test_chunk_document_v2_prefixes_text_and_keeps_ids():
    doc = "第一章 总则\n内容甲。\n第二章 义务\n内容乙。"
    chunks = chunk_document_v2("doc1", "internal", doc)
    assert [c.ordinal for c in chunks] == list(range(len(chunks)))
    assert chunks[0].chunk_id == "ck_doc1:000"
    assert chunks[0].heading_path == "第一章 总则"
    assert chunks[0].text.startswith("【第一章 总则】")
    assert "内容乙" in chunks[1].text
    assert chunks[1].heading_path == "第二章 义务"


def test_chunk_document_v2_flat_doc_equals_v1_texts():
    flat = "只有一段\n第二段\n第三段"
    v1 = [c.text for c in chunk_document("d", "internal", flat)]
    v2 = [c.text for c in chunk_document_v2("d", "internal", flat)]
    assert v1 == v2 and v1 and "【" not in v2[0]


def test_v2_chunk_ids_and_version_absolute():
    flat = "内容甲\n内容乙"
    out = chunk_document_v2("doc9", "internal", flat)
    # v1 聚簇语义：相邻短段合并为单个 chunk
    assert [c.chunk_id for c in out] == ["ck_doc9:000"]
    assert "内容甲" in out[0].text and "内容乙" in out[0].text
    assert out[0].document_version_id == "ver_1"
    assert CHUNK_VERSION_V2 == "para-280-40-v2-struct"
    assert CHUNK_VERSION == "para-280-40-v1"  # v1 锚定不动


def test_v2_windowing_within_section():
    body = "第一章 总则\n" + ("。" .join(["样本句子" * 3] * 40)) + "。"
    out = chunk_document_v2("d10", "internal", body)
    assert len(out) > 1  # 长节内容仍按 v1 窗口切分
    assert all(c.heading_path == "第一章 总则" for c in out)
    assert all(c.text.startswith("【第一章 总则】") for c in out)
