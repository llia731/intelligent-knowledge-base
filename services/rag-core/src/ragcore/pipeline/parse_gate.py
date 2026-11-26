"""解析质量门禁（M6，策略 b：MinerU 为主、文本层兜底）。

决策来源：用户 2026-11-26 拍板（docs/acceptance/rag-pipeline-m3-m5-stage.md §10.6-1 → b）。
实证背景：GB18580 限量值 0.124mg/m³ 在 MinerU pipeline 产物中丢失（三个 span 被揉丢），
文本层（pymupdf pdf_textlayer_plain_v1）完整保留——即"静默丢失"真实存在。

门禁语义（诚实边界）：
- 纯函数、确定性、可复算；不上传/不修改任何产物，只产出判定与依据；
- 判定 = primary_ok（主通道放行）/ fallback_required（切换文本层通道，留审计）；
- 文本层为空时 = gate_skipped（如实提示无法门禁，不得伪称已校验）——调用方须自行
  决定是否接受未门禁产物（严禁把 gate_skipped 当 primary_ok）；
- 规则只做"丢失检测"，不判定语义正确性（语义正确性归人工抽检/审核流）。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Aspect: 数值 token（含整数/小数）。比较前先归一化，避免 LaTeX 包装误报。
_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")
_LATEX_NOISE_RE = re.compile(r"[\\\$\{\}\^_~]")

# 关键行触发词：命中即认为该行携带"业务限定值/规则"，其数值缺失要用作门禁证据。
# 收敛来源：GB18580 案例中丢失的行含"限量值为…"；扩充到常见标准/制度限定表述。
_CRITICAL_LINE_KEYWORDS = (
    "限量", "限值", "不得", "不应", "应在", "允许偏差", "精度", "公差",
    "阈值", "上限", "下限", "至少", "不超过",
)

DEFAULT_MIN_NUMERIC_COVERAGE = 0.80
DEFAULT_MAX_MISSING_CRITICAL_LINES = 0


def _normalize(text: str) -> str:
    """去 LaTeX/数学包装与多余空白，保留数字、字母、汉字与常规标点。"""
    cleaned = _LATEX_NOISE_RE.sub("", text)
    return re.sub(r"\s+", " ", cleaned)


def numeric_tokens(text: str) -> set[str]:
    """归一化后仍可读出的数值 token 集合。

    两个来源：原文直接扫描、LaTeX 去包装后再扫描（如 `^{3}` 上标内的数字）。
    """
    raw = _NUMBER_RE.findall(text)
    normal = set(_NUMBER_RE.findall(_normalize(text)))
    return set(raw) | normal


def _digit_forms(text: str) -> set[str]:
    """主通道数值提取的三个形态：原文、空白折叠、去空白挤压。

    挤压形态专治 MinerU LaTeX 渲染把数字逐位拆开的情况（实测 `( 5 0 0 \\pm 5 )`，
    若只按空白折叠会误报 500 缺失）。仅用于主通道"存在性"判定（放宽方向），不用于
    文本层 token 清单（避免把换行断开的"5.\\n2"拼成不存在的 5.2 幻影 token）。
    """
    squeezed = _NUMBER_RE.findall(_LATEX_NOISE_RE.sub("", re.sub(r"\s+", "", text)))
    return numeric_tokens(text) | set(squeezed)


@dataclass(frozen=True)
class GateResult:
    decision: str  # primary_ok | fallback_required | gate_skipped
    reasons: list[str] = field(default_factory=list)
    # 展示/审计字段（不出现在 gate_skipped 时）
    source_numeric_count: int = 0
    missing_numerics: tuple[str, ...] = ()
    numeric_coverage: float = 1.0
    missing_critical_lines: tuple[str, ...] = ()

    def as_dict(self) -> dict:
        return {
            "decision": self.decision,
            "reasons": self.reasons,
            "source_numeric_count": self.source_numeric_count,
            "missing_numerics": list(self.missing_numerics),
            "numeric_coverage": self.numeric_coverage,
            "missing_critical_lines": list(self.missing_critical_lines),
        }


def evaluate(mineru_text: str, textlayer_text: str, *,
             min_numeric_coverage: float = DEFAULT_MIN_NUMERIC_COVERAGE,
             max_missing_critical_lines: int = DEFAULT_MAX_MISSING_CRITICAL_LINES) -> GateResult:
    """主通道产物 vs 文本层产物的确定性丢失检测。

    规则（触发兜底任一即触发，指标全部随结果携带以便审计复算）：
    R1 数值覆盖率 < min_numeric_coverage；
    R2 任何一条"关键行"（含 R_CRITICAL_LINE_KEYWORDS）中的数值在主通道产物中缺失。
    """
    src = (textlayer_text or "").strip()
    if not src:
        return GateResult(
            decision="gate_skipped",
            reasons=["文本层证据为空，无法执行丢失检测（如实标注，不视为通过）"])

    primary_numbers = _digit_forms(mineru_text or "")

    tokens = numeric_tokens(src)
    missing_all = tuple(sorted((t for t in tokens if t not in primary_numbers)))
    coverage = 1.0 if not tokens else 1 - len(missing_all) / len(tokens)

    missing_lines: list[str] = []
    for raw_line in src.split("\n"):
        line = raw_line.strip()
        if not line or not any(k in line for k in _CRITICAL_LINE_KEYWORDS):
            continue
        line_tokens = numeric_tokens(line)
        lost = [t for t in line_tokens if t not in primary_numbers]
        if line_tokens and lost:
            missing_lines.append(line[:120])

    reasons: list[str] = []
    if tokens and coverage < min_numeric_coverage:
        reasons.append(
            f"数值覆盖率 {coverage:.2%} 低于阈值 {min_numeric_coverage:.2%}"
            f"（缺失 {len(missing_all)}/{len(tokens)}：{', '.join(missing_all[:8])}）")
    if len(missing_lines) > max_missing_critical_lines:
        reasons.append(
            f"关键行数值缺失 {len(missing_lines)} 条（阈值 {max_missing_critical_lines}）："
            + "；".join(missing_lines[:3]))

    if reasons:
        return GateResult(
            decision="fallback_required", reasons=reasons,
            source_numeric_count=len(tokens), missing_numerics=missing_all,
            numeric_coverage=coverage,
            missing_critical_lines=tuple(missing_lines))
    return GateResult(
        decision="primary_ok",
        source_numeric_count=len(tokens),
        numeric_coverage=coverage,
        missing_numerics=missing_all,
        missing_critical_lines=())
