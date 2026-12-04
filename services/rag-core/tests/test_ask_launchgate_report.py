# -*- coding: utf-8 -*-
"""ask-launchgate-report 阈值计算器纯函数单测（无网络、无产物依赖）。

覆盖四阈值判值的正/负例触发与守恒折算：触锚 10pp、幻觉行保守判
（任一裁判正增量即 FAIL）、C 组 grounded 不劣化、检索腿时延 p95 ≤500ms。
"""
from __future__ import annotations

import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))

from ask_launchgate_report import compute  # noqa: E402


def _leg(anchor, wall=1.0, ret=100.0, ev_leg="eH", hall=0):
    """判值 record 单腿形态（与 run-judged 终档键族一致的最小形态）。"""
    return {
        "deterministic": {"cited_evidence_hits_anchor": anchor},
        "latency": {"wall_s": wall, "retrieval_ms": ret},
        "judge_primary": {"verdict": {"expected_hit": "match" if ev_leg != "no"
                                      else "no", "hallucination_rows": hall}},
        "judge_cross": {"verdict": {"expected_hit": "match" if ev_leg != "no"
                                    else "no", "hallucination_rows": hall}},
    }


def _rec(rid, group, legA, legB):
    return {"id": rid, "group": group, "legA": legA, "legB": legB}


def test_all_green_min_fixture():
    recs = [_rec("A1", "A-字段直问", _leg(False, ret=50), _leg(True, ret=150)),
            _rec("B1", "B-同文跨卡", _leg(True, ret=60), _leg(True, ret=60)),
            _rec("C1", "C-负例拒答", _leg(False), _leg(False))]
    m = compute(recs)
    assert m["all_pass"] is True
    assert m["verdicts"]["anchor_10pp"] is True      # A 组 +100pp
    assert m["verdicts"]["hallucination_0"] is True
    assert m["verdicts"]["latency_500ms"] is True    # p95=+100ms ≤500

def test_fail_when_anchor_gap_lt_10pp():
    recs = [_rec("A1", "A-字段直问", _leg(True, ret=50), _leg(True, ret=60)),
            _rec("B1", "B-同文跨卡", _leg(False, ret=60), _leg(True, ret=60)),
            _rec("C1", "C-负例拒答", _leg(False), _leg(False))]
    m = compute(recs)
    assert m["verdicts"]["anchor_10pp"] is False
    assert m["all_pass"] is False


def test_fail_when_hallucination_positive_any_judge():
    base = dict(anchor_pairs=[(True, True), (True, True), (False, False)])
    recs = [_rec("A1", "A-字段直问", _leg(*base["anchor_pairs"][0], hall=0),
                 _leg(*base["anchor_pairs"][0], hall=2, ev_leg="x")),
            _rec("B1", "B-同文跨卡", _leg(True, hall=0), _leg(True, hall=0)),
            _rec("C1", "C-负例拒答", _leg(False), _leg(False))]
    # 只让交叉裁判主判键出现正增量 → 保守判 FAIL
    recs[0]["legA"]["judge_cross"]["verdict"]["hallucination_rows"] = -0  # no-op keep
    recs[0]["legB"]["judge_cross"]["verdict"]["hallucination_rows"] = 1
    m = compute(recs)
    assert m["verdicts"]["hallucination_0"] is False


def test_fail_when_c_grounded_regresses():
    recs = [_rec("A1", "A-字段直问", _leg(True, ret=50), _leg(True, ret=60)),
            _rec("B1", "B-同文跨卡", _leg(True, ret=60), _leg(True, ret=60)),
            _rec("C1", "C-负例拒答", _leg(False), _leg(False))]
    recs[2]["legB"]["judge_primary"]["verdict"]["expected_hit"] = "no"
    recs[2]["legB"]["judge_cross"]["verdict"]["expected_hit"] = "no"
    m = compute(recs)
    assert m["verdicts"]["c_grounded"] is False  # C 组 100%→0% 劣化


def test_fail_when_retrieval_latency_p95_over_500ms():
    recs = [_rec("A1", "A-字段直问", _leg(False, ret=50), _leg(True, ret=700)),
            _rec("B1", "B-同文跨卡", _leg(True, ret=60), _leg(True, ret=70)),
            _rec("A2", "A-字段直问", _leg(False, ret=55), _leg(True, ret=55)),
            _rec("B2", "B-同文跨卡", _leg(True, ret=65), _leg(True, ret=65)),
            _rec("C1", "C-负例拒答", _leg(False), _leg(False))]
    m = compute(recs)
    assert m["verdicts"]["latency_500ms"] is False


def test_missing_judge_keys_conservative_zero_and_no_crash():
    # verdict 键缺失（如历史 _normalize 剥键形态）→ 守恒折算不崩溃、按 default 计
    recs = [_rec("A1", "A-字段直问", _leg(False, ret=50), _leg(True, ret=150)),
            _rec("C1", "C-负例拒答", _leg(False), _leg(False))]
    for r in recs:
        for leg in ("legA", "legB"):
            r[leg].pop("judge_primary")
            r[leg].pop("judge_cross")
    m = compute(recs)
    assert m["hall_p"] == 0 and m["hall_x"] == 0    # 缺键=0 计入（不静默加分）
    assert m["g_p"][1] == 0.0                       # 缺键=非 match → grounded 0
    # 缺键两侧对称（0/0）不构成劣化，不崩溃；v1/v4 仍按数据照常判值
    assert m["verdicts"]["anchor_10pp"] is True
    assert m["verdicts"]["c_grounded"] is True
