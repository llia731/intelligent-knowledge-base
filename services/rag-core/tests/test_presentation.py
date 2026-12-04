# -*- coding: utf-8 -*-
"""呈现层清洗测试（G2 登记缺陷修法）：英文元话语剥离 / 脚手架引用归一 / 内部 ID 清除 /
英文推理行过滤 + fail-open 保险 + 端点级 notes 透出。样本形态取自 LEG2 在役实测。"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from ragcore.app.main import create_app
from ragcore.generative.gateway_client import (
    GatewayClient,
    QA_SYSTEM_PROMPT,
)
from ragcore.generative.presentation import sanitize_answer, strip_leading_meta
from ragcore.security.scope import sign_scope

TOKEN = "dev-caller-token"
SECRET = "dev-hmac-secret"
BASE = "http://gw.internal/v1"
KEY = "test-key"
ALLOW = "GLM-5.3"


@pytest.fixture()
def env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RAG_CORE_INTERNAL_TOKEN", TOKEN)
    monkeypatch.setenv("RAG_CORE_HMAC_SECRET", SECRET)
    monkeypatch.setenv("IKB_MODEL_BASE_URL", BASE)
    monkeypatch.setenv("INTERNAL_LLM_API_KEY", KEY)
    monkeypatch.setenv("IKB_CHAT_MODELS", ALLOW)


def _scope(**overrides) -> dict:
    base = {
        "kb_ids": ["kb_seed"], "max_sensitivity": "internal",
        "document_ids_excluded": [], "issued_by": "ikb-app",
        "issued_at": 1737800000, "expires_at": 9999999999,
    }
    base.update(overrides)
    return {**base, "signature": sign_scope(base, SECRET)}


def _headers() -> dict[str, str]:
    return {"X-Internal-Auth": TOKEN}


# LEG2 实测形态样本：GLM 前部英文元话语块 + 脚手架引用行 + 内部 ID 回声
GLM_SHAPED_ANSWER = (
    "The user asks: 员工在离职过程中需要履行哪些具体的保密义务和交接程序？\n"
    "\n"
    "I need to answer based only on the provided evidence, citing with 【eN】.\n"
    "\n"
    "Looking at the evidence:\n"
    "\n"
    "[1] (doc=bimgis_2047576407170662401, chunk 022): 报告失泄密事件内容要求："
    "向厅保密委员会报告，重大涉密事件事发 2 小时内上报。\n"
    "\n"
    "I should organize the answer by sections.\n"
    "\n"
    "离岗审批：员工离职需经原单位审查批准，脱密期管理自批准之日起算【e1】。\n"
    "- 未经批准不得擅自发表涉及原单位未公开工作内容的文章【e1】。\n"
    "\n"
    "Let me structure the answer now.\n"
    "\n"
    "交接程序：泄密事件发生后，应当及时向保密部门报告（doc bimgis_2047585185）"
    "并配合查处工作【e1】。\n"
)

CLEAN_QWEN_ANSWER = "依据【e1】，报销需 3 个工作日；差旅费标准见【e2】。"


def test_strip_meta_boundary_and_safety_gate() -> None:
    stripped, changed = strip_leading_meta(GLM_SHAPED_ANSWER)
    assert changed
    assert "the user asks" not in stripped.lower()
    assert "【eN】" not in stripped  # 标记行本身所在元话语块不保留
    assert "离岗审批" in stripped

    # 安全闸：剥后为空 → 原样
    answer_no_tail = "The user asks: X\nI need to answer based only on evidence."
    same, changed = strip_leading_meta(answer_no_tail)
    assert not changed and same == answer_no_tail

    # 安全闸：原文含 CJK 而剥后无 CJK → 原样（防止把中文正文误剥成纯英文）
    cjk_head_english_tail = (
        "The user asks: 该手册涵盖哪些标准？\n"
        "I need to answer based only on evidence.\n"
        "some english tail only"
    )
    same, changed = strip_leading_meta(cjk_head_english_tail)
    assert not changed and same == cjk_head_english_tail


def test_sanitize_glm_shaped_answer() -> None:
    cleaned, notes = sanitize_answer(GLM_SHAPED_ANSWER)
    joined = "".join(notes)
    assert "剥离答案前部英文元话语块" in joined
    assert "脚手架引用行归一" in joined
    assert "内部标识符回声" in joined
    assert "纯英文推理" in joined
    # 泄漏形态全部消失
    assert "The user asks" not in cleaned
    assert "I should" not in cleaned
    assert "Let me" not in cleaned
    assert "doc=" not in cleaned
    assert "doc " not in cleaned
    assert "chunk " not in cleaned
    assert "bimgis_" not in cleaned
    assert "(doc" not in cleaned
    # 引用语义保留：脚手架行归一为【e1】，正文引用标注原样
    assert "【e1】" in cleaned
    assert "离岗审批" in cleaned
    assert "交接程序" in cleaned


def test_sanitize_leaves_clean_answer_untouched() -> None:
    cleaned, notes = sanitize_answer(CLEAN_QWEN_ANSWER)
    assert cleaned == CLEAN_QWEN_ANSWER
    assert notes == []


def test_sanitize_id_forms_covered() -> None:
    # LEG2 实测全部 ID 回声形态：doc= 等号形 / doc 空格形 / (doc …) 括号形 /
    # chunk 序号形 / 语料前缀完整 19 位 / 截断 10 位
    answer = (
        "The user asks: 问题？\n\nI need to answer based on the evidence.\n\n"
        "出处一（doc=bimgis_2047576407170662401）与出处二（doc bimgis_2047572498310021121）"
        "均涉及脱密期管理，另有 chunk 011 的条款【e1】。\n"
        "报告要点见 doc=2047585185 及 chunk=022 附录【e1】。\n"
        "正文提到 ID 形影子编号 123 与 2026 年份不受影响。\n"
        "答案正文：脱密期为两年【e1】。"
    )
    cleaned, notes = sanitize_answer(answer)
    assert "剥离答案前部英文元话语块" in "".join(notes)
    assert "内部标识符回声" in "".join(notes)
    for leaked in ("doc=", "doc bimgis", "chunk 011", "chunk=022",
                   "bimgis_", "2047576407", "2047585185"):
        assert leaked not in cleaned
    # 短小数字与年份是正文内容，不得误删
    assert "123" in cleaned and "2026" in cleaned
    assert "脱密期为两年【e1】" in cleaned


def test_sanitize_english_line_filter_keeps_citations_and_cjk() -> None:
    answer = (
        "依据【e1】本规程适用于全公司。\n"
        "I need to check each clause carefully.\n"
        "GB/T 22080-2025/ISO/IEC 27001:2022《信息安全管理体系要求》【e2】\n"
        "Note: some English remark about structure.\n"
        "考核结果按【e3】执行。"
    )
    cleaned, notes = sanitize_answer(answer)
    # 无元话语前缀标记 → 不触发剥离，但纯英文推理行被删
    assert "I need to check" not in cleaned
    assert "Note: some English remark" not in cleaned
    # 有 CJK 的标准行与引用行原样保留
    assert "GB/T 22080-2025/ISO/IEC 27001:2022《信息安全管理体系要求》【e2】" in cleaned
    assert "依据【e1】本规程适用于全公司。" in cleaned
    assert "考核结果按【e3】执行。" in cleaned
    assert "".join(notes).count("纯英文推理") == 1


def test_sanitize_fail_open_when_cleaning_empties_body() -> None:
    # 整答只有英文推理行（无 CJK、无引用标注）：剥离安全闸放行后逐行清空 → 回退原文
    reply = (
        "The user asks: hello\n"
        "I need to answer based only on the provided evidence.\n"
        "Looking at the evidence:\n"
        "Let me structure the answer."
    )
    cleaned, notes = sanitize_answer(reply)
    assert cleaned == reply
    assert any("回退为模型原始输出" in n for n in notes)


def test_sanitize_empty_and_blank_replies() -> None:
    assert sanitize_answer("") == ("", [])
    cleaned, notes = sanitize_answer("   \n  ")
    assert cleaned == "   \n  "
    assert notes == []


def test_qa_system_prompt_contains_presentation_constraints() -> None:
    assert "直接输出最终答案正文" in QA_SYSTEM_PROMPT
    assert "不要输出思考过程" in QA_SYSTEM_PROMPT
    assert "doc/chunk 等内部标识符" in QA_SYSTEM_PROMPT


def _meta_transport(model_reply: str):
    calls: list[dict] = []

    def transport(method: str, url: str, headers: dict, body: bytes, timeout: int) -> dict:
        calls.append({"method": method, "url": url,
                      "auth": headers.get("Authorization"), "body": body.decode("utf-8")})
        if method == "GET":
            return {"data": [{"id": ALLOW}]}
        return {"choices": [{"message": {"content": model_reply}}]}

    return transport, calls


def test_answer_endpoint_notes_expose_presentation_cleanup(env) -> None:
    """端点级：污染回文被清洗且 notes 逐项透出；干净回文零注记。"""
    transport, calls = _meta_transport(GLM_SHAPED_ANSWER)
    c = TestClient(create_app(gateway=GatewayClient(transport=transport)))
    res = c.post("/v1/qa/answer", json={
        "query": "年假申请需要提前几天", "authorized_scope": _scope()}, headers=_headers())
    assert res.status_code == 200
    data = res.json()
    assert data["answer_status"] == "generated"
    assert "The user asks" not in data["answer"]
    assert any("呈现清洗" in note for note in data["notes"])
    assert json.dumps(calls[1]["body"])  # chat 调用发生过

    transport, _ = _meta_transport(CLEAN_QWEN_ANSWER)
    c = TestClient(create_app(gateway=GatewayClient(transport=transport)))
    res = c.post("/v1/qa/answer", json={
        "query": "年假申请需要提前几天", "authorized_scope": _scope()}, headers=_headers())
    assert res.status_code == 200
    data = res.json()
    assert data["answer"] == CLEAN_QWEN_ANSWER
    assert not any("呈现清洗" in note for note in data["notes"])
