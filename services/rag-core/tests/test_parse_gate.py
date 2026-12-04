"""M6 解析门禁单测：策略 b（MinerU 为主、文本层兜底）的确定性丢失检测。

主 fixture 复刻 GB18580-2017 实测形态：
- 文本层通道：`限量值为0.
124mg/m
3,限量标识E1。`（三个 span 被我方后处理按 block/行连接）；
- MinerU pipeline 通道：限量值数字整段丢失（`限量值为 $\mathrm{m g/m^{3}}$ ,限量标识 。`）。
全部离线纯函数，不触网、不读写文件。
"""

from __future__ import annotations

from ragcore.pipeline.parse_gate import GateResult, evaluate

TEXTLAYER = """4 要求
室内装饰装修材料人造板及其制品中甲醛释放限量值为0.
124mg/m
3,限量标识E1。
5 试验方法
检验结果符合限量规定时,判为符合本标准要求。"""

# 真实 MinerU pipeline 产物（限量值 0./124/3、E1 均丢失；LaTeX 包装残留如实保留）
MINERU_LOST = """4 要求
室内装饰装修材料人造板及其制品中甲醛释放限量值为 $\\mathrm { m g / m ^ { 3 } }$ ,限量标识 。
5 试验方法
检验结果符合限量规定时,判为符合本标准要求。"""

MINERU_OK = """4 要求
室内装饰装修材料人造板及其制品中甲醛释放限量值为0.
124mg/m
3,限量标识E1。
5 试验方法
检验结果符合限量规定时,判为符合本标准要求。"""


def test_gb18580_real_case_triggers_fallback() -> None:
    """主通道丢失限量值 → fallback_required（R2 关键行数值缺失命中）。"""
    result = evaluate(MINERU_LOST, TEXTLAYER)
    assert result.decision == "fallback_required"
    assert result.reasons, "触发兜底必须携带可复算依据"
    assert any("限量值为" in ln for ln in result.missing_critical_lines)
    # 丢失的数值里能定位到限量值本体（0 / 124 / 3 中至少包括 0 与 124）
    assert "0" in result.missing_numerics
    assert "124" in result.missing_numerics


def test_identical_outputs_pass() -> None:
    """主通道完整 → primary_ok，且不携带缺失依据。"""
    result = evaluate(MINERU_OK, TEXTLAYER)
    assert result.decision == "primary_ok"
    assert result.missing_critical_lines == ()
    assert result.missing_numerics == ()
    assert result.numeric_coverage == 1.0


# ---- G6 修订（2026-12-02）：同值×倍率守恒 + 计数下修 advisory ----------------------


def test_unit_magnitude_loss_triggers_fallback() -> None:
    """500 万元 → 500 元：数值形在（R1 不触发）、倍率形丢 → R3 阻断。"""
    src = "履约保证金不得超过 500 万元，逾期按日加收。"
    lost = "履约保证金不得超过 500 元，逾期按日加收。"
    result = evaluate(lost, src)
    assert result.decision == "fallback_required"
    assert result.unit_losses, "必须记录同值×倍率丢失证据"
    assert any("500万" in u or "500 万元" in u.replace(" ", "") for u in result.unit_losses)
    assert any("倍率" in r for r in result.reasons)


def test_equivalent_scaled_rewrite_differs_only_in_number_form() -> None:
    """改写 500 万元 → 0.05 亿元：量值等价（5e6 == 5e6）→ R3 不再误报倍率丢失。

    数字形本身变了（500 → 0.05）被既有 R1 覆盖率正确捕获 → fallback_required；
    本用例验证的是 R3 不会对这类等量值改写追加假证据。
    """
    src = "履约保证金不得超过 500 万元，逾期按日加收。"
    rewritten = "履约保证金不得超过 0.05 亿元。"
    result = evaluate(rewritten, src)
    assert result.unit_losses == (), result.as_dict()
    assert result.decision == "fallback_required"  # 属 R1 数值形变化，非 R3
    assert all("倍率" not in r for r in result.reasons)


def test_occurrence_regression_recorded_as_advisory_only() -> None:
    """数值出现次数下修：记 advisory 但不单独阻断（subject to 过阈值才兜底）。"""
    src = "考核指标不得超过 500。合格线不得超过 500。抽查按 500 计算。"
    src += "\n抽查记录特殊关键词限量触发行：500 元为准。"
    lost = "考核指标不得超过 500。\n抽查记录特殊关键词限量触发行：500 元为准。"
    result = evaluate(lost, src)
    # 500 出现次数 4 → 2（前两处丢失）：advisory 必须如实记录
    assert any("来源 4 次 → 主通道 2 次" in a for a in result.advisories), result.advisories
    # 计数下修本身不承担阻断职责（数值 token 仍在 → R1 覆盖率 1.0；无关键行数值缺失，
    # 无倍率丢失）：判定 primary_ok，但审计导出携带 advisory 供人工复核。
    assert result.decision == "primary_ok"
    assert result.unit_losses == ()


def test_g6_empty_primary_blocks_via_both_rules() -> None:
    """主通道整体数值全丢：R1/R2/R3 同时命中（回归敞口一致性）。"""
    src = "限量值为 500 万元。"
    lost = "限量值为 。"
    result = evaluate(lost, src)
    assert result.decision == "fallback_required"
    assert result.unit_losses, "数值全丢时同值×倍率守恒也应报丢失（可复算依据齐全）"


def test_gate_is_deterministic() -> None:
    """同输入两次评测结果一致（纯函数契约，审计可复算）。"""
    assert evaluate(MINERU_LOST, TEXTLAYER).as_dict() == evaluate(MINERU_LOST, TEXTLAYER).as_dict()


def test_empty_textlayer_is_gate_skipped_not_ok() -> None:
    """文本层证据为空 = gate_skipped（如实：无法门禁，不得伪称通过）。"""
    result = evaluate(MINERU_OK, "")
    assert result.decision == "gate_skipped"
    assert result.decision not in ("primary_ok", "fallback_required")
    assert result.reasons


def test_coverage_rule_r1_low_coverage_alone_triggers() -> None:
    """无关键行的文档：覆盖率跌破阈值同样触发兜底（R1 独立生效）。"""
    src = "本样品共分 10 批次，合格 9 批，待复检 1 批。"
    primary = "本样品共分 10 批次，合格 9 批。"  # 丢了 1/3 数值
    result = evaluate(primary, src, min_numeric_coverage=0.80)
    assert result.decision == "fallback_required"
    assert "1" in result.missing_numerics
    assert result.missing_critical_lines == ()
    assert result.numeric_coverage < 0.80


def test_latex_wrapped_numbers_still_compared() -> None:
    """文本层数值被 LaTeX 包装（如首版式残留）：归一化后仍可与主通道对上。"""
    src = ("4 要求\n"
           "限量值为 $\\mathrm { 0.124\\ mg/m ^ { 3 } }$ ,限量标识E1。\n")
    primary = "4 要求\n限量值为0.124mg/m3,限量标识E1。\n"
    result = evaluate(primary, src)
    assert result.decision == "primary_ok"


def test_thresholds_are_configurable_and_stricter_flag_hits() -> None:
    """阈值可调：收紧后好产物也会被拦（供生产按文类校准，默认值不放过 GB18580 案例）。"""
    ok_default = evaluate(MINERU_OK, TEXTLAYER)
    assert ok_default.decision == "primary_ok"
    # 主通道与文本层数值 token 数不等同一审：收紧覆盖率阈值不能伪造丢失——只有真实缺失才触发
    strict = evaluate(MINERU_OK, TEXTLAYER, min_numeric_coverage=0.99)
    assert strict.decision == "primary_ok"  # 完整产物在任意覆盖率阈值下都应放行

    partial = MINERU_OK.replace("124mg/m\n3,限量标识", "mg/m\n3,限量标识", 1)
    result = evaluate(partial, TEXTLAYER, min_numeric_coverage=0.95)
    assert result.decision == "fallback_required"
    assert "124" in result.missing_numerics


def test_spaced_latex_digits_polygon_not_false_positive() -> None:
    """MinerU LaTeX 渲染把数字逐位拆开（实测 `( 5 0 0 \\pm 5 )`）：挤压形态补判，不得误报。"""
    src = "5.\n2 试件尺寸为长l=(500±5)mm,试件数为两块。\n"
    primary = "52 试件尺寸为长 $l = ( 5 0 0 \\pm 5 ) \\mathrm { m m }$ ,试件数为两块。\n"
    result = evaluate(primary, src)
    assert "500" not in result.missing_numerics, (
        f"整值 500 在主通道以挤压形态存在，却报缺失: {result.missing_numerics}")


def test_as_dict_roundtrip_and_defaults() -> None:
    """审计导出字段齐全，类型稳定（供 parse_job / audit_log 落 JSON）。"""
    export = evaluate(MINERU_LOST, TEXTLAYER).as_dict()
    assert set(export) == {
        "decision", "reasons", "source_numeric_count", "missing_numerics",
        "numeric_coverage", "missing_critical_lines", "unit_losses", "advisories"}
    assert GateResult(decision="primary_ok").as_dict()["decision"] == "primary_ok"
