"""呈现层清洗：GLM-5.3 在役答案英文元话语泄漏修法（G2 登记缺陷，2026-12-03 业主授权）。

G2 机检实证（LEG2 416 行，报告 artifacts/eval/g2-citation-support-20261202/）：
GLM-5.3 约 99% 答案以英文推理草稿开头（"The user asks…" 等 413/416），并回声内部
文档 ID（114 行）与 chunk 序号；qwen3-instruct 同链 882 行零泄漏。根因=提示词未
约束"只输出最终答案"+模型 thinking 草稿随 content 泄出。

修法两层（本模块=第二层防御，确定性、保守、fail-open）：
  第一层：QA_SYSTEM_PROMPT 硬化（root cause，见效于后续批次）；
  第二层：对模型回文做**确定的泄漏形态**清洗，只删/改可机检证实为泄漏的内容：
    S1 前部元话语块剥离（G2 边界启发式，实测 413/416；带谜语性安全闸：
       剥后为空或剥后无 CJK 而原文有 CJK → 放弃剥离开 fail-open）；
    S2 脚手架引用行归一（"[N] (doc=…, chunk 0XX):" → "【eN】"，保留引用语义）；
    S3 内部标识符回声清除（doc=/chunk=/语料前缀 ID 等确定形态，逐处计数）；
    S4 纯英文推理行过滤（无 CJK、无【eN】标注、以固定推理开头词起头——
       保守清单，仅删可判定为推理痕迹的行）。
  任何一步都不触碰 refusal/evidence_only 路径；清洗后正文为空一律回退原文并
  如实标注。所有变更逐项写入 notes，对调用方可见。

诚实边界：S1 边界是启发式（G2 同源口径）；S3/S4 删不掉语义级的英文混排
（混合 CJK 的英文行保守保留）；本模块不修饰答案内容本身，中文答案正文原样。
"""
import re

# 元话语块边界标记（G2 analyze.py 同源口径；2026-12-02 实测覆盖 413/416 前缀变体）
META_SPLIT_MARKERS = (
    "the user asks", "i need to answer", "looking at the evidence",
    "let me review the evidence", "review the evidence:",
    "looking at the provided", "based on the provided evidence",
    "based on this provided", "to answer this",
)

# S2：行首脚手架引用行 `[N] (doc=…, chunk 0XX)：` → 【eN】（LEG2 实测 30 行干净命中）
_SCAFFOLD_RE = re.compile(
    r"(?m)^([ \t]*)\[(\d+)\]\s*(?:[(（]\s*)?"
    r"(?:doc=\S+\s*)?([,，]\s*)?(?:chunk[= ]\S+\s*)?([)）]\s*)?[:：]\s*")

# S3：内部标识符的确定回声形态
_PAREN_ID_RE = re.compile(r"[（(]\s*(?:doc|chunk)[= ]\S+\s*[)）]")
_DOC_EQ_RE = re.compile(r"\bdoc[=]\S+")
_DOC_SP_RE = re.compile(r"\bdoc [A-Za-z0-9_\-]{6,}")
_CHUNK_SP_RE = re.compile(r"\bchunk[= ][0-9]{1,4}\b")
_CORPUS_ID_RE = re.compile(r"\b[a-z][a-z0-9]*_[0-9]{10,}\b")  # 语料前缀 ID（含截断形态，G2 同口径 ≥10 位）
_BARE_ID_RE = re.compile(r"(?<![0-9A-Za-z_.])[0-9]{16,}(?![0-9])")  # 裸 16+ 位内部 ID

# S4：纯英文推理行的开头词（保守固定清单；只配合"无 CJK 且无【eN】"条件删除）
_EN_LINE_OPENERS = (
    "the user", "i need", "i should", "i could", "i'll", "i will", "i'll",
    "let me", "looking at", "based on the", "to answer", "the question",
    "the chunk", "this chunk", "note:", "relevant evidence", "the evidence",
    "okay", "alright", "wait,", "hmm", "now,", "so,", "also,", "however",
    "there are", "there is", "it is", "it's", "this is", "i must", "i can't",
)


def _has_cjk(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in text)


def _cjk_count(text: str) -> int:
    return sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")


def strip_leading_meta(answer: str) -> tuple[str, bool]:
    """S1：剥离答案前部的英文元话语块。

    边界取所有标记的最后出现位置（G2 同源口径），跳过标记行本身。
    安全闸（fail-open）：剥后为空、或原文含 CJK 而剥后不含 → 放弃剥离原样返回。
    返回 (结果, 是否发生了剥离)。
    """
    if not answer:
        return answer, False
    low = answer.lower()
    cut = -1
    for marker in META_SPLIT_MARKERS:
        pos = low.rfind(marker)
        if pos > cut:
            cut = pos
    if cut < 0:
        return answer, False
    body = answer[cut:]
    newline = body.find("\n")
    tail = body[newline + 1:] if newline >= 0 else ""
    tail = tail.lstrip("\n")
    if not tail.strip():
        return answer, False
    if _has_cjk(answer) and not _has_cjk(tail):
        return answer, False
    return tail, True


def _normalize_scaffold_citation(body: str) -> tuple[str, int]:
    """S2：脚手架引用行归一为数语义的【eN】，返回 (结果, 命中数)。"""
    hits = [0]

    def _sub(match: re.Match) -> str:
        hits[0] += 1
        return f"{match.group(1)}【e{match.group(2)}】"

    return _SCAFFOLD_RE.sub(_sub, body), hits[0]


def _scrub_internal_ids(body: str) -> tuple[str, int]:
    """S3：清除内部标识符回声，返回 (结果, 清除处数)。"""
    hits = [0]

    def _sub(_m: re.Match) -> str:
        hits[0] += 1
        return ""

    scrubbed = _PAREN_ID_RE.sub(_sub, body)
    scrubbed = _DOC_EQ_RE.sub(_sub, scrubbed)
    scrubbed = _DOC_SP_RE.sub(_sub, scrubbed)
    scrubbed = _CHUNK_SP_RE.sub(_sub, scrubbed)
    scrubbed = _CORPUS_ID_RE.sub(_sub, scrubbed)
    scrubbed = _BARE_ID_RE.sub(_sub, scrubbed)
    return scrubbed, hits[0]


def _drop_english_reasoning_lines(body: str) -> tuple[str, int]:
    """S4：删除纯英文推理行（无 CJK、无【eN】、固定开头词），返回 (结果, 删除行数)。"""
    kept_lines = []
    dropped = 0
    for line in body.split("\n"):
        if not line.strip():
            kept_lines.append(line)
            continue
        if _has_cjk(line) or "【e" in line:
            kept_lines.append(line)
            continue
        ascii_letters = sum(1 for ch in line if ch.isascii() and ch.isalpha())
        if ascii_letters and ascii_letters / max(len(line.replace(" ", "")), 1) < 0.6:
            kept_lines.append(line)
            continue
        lowered = line.lstrip(" \t-*>").lower()
        if any(lowered.startswith(op) for op in _EN_LINE_OPENERS):
            dropped += 1
            continue
        kept_lines.append(line)
    return "\n".join(kept_lines), dropped


def sanitize_answer(reply: str) -> tuple[str, list[str]]:
    """对模型回文做呈现层清洗，返回 (清洗后答案, 变更注记列表)。

    注记只在实际发生变更时出现（对调用方诚实可见）；清洗结果为空一律回退
    原始回文并如实标注（fail-open）。qwen3-instruct 类干净回文零触碰零注记。
    """
    if not reply:
        return reply, []
    notes: list[str] = []
    text = reply

    text, stripped = strip_leading_meta(text)
    if stripped:
        notes.append("呈现清洗：剥离答案前部英文元话语块（G2 登记缺陷修法，呈现层；答案内容不变）")

    text, scaffolds = _normalize_scaffold_citation(text)
    if scaffolds:
        notes.append(f"呈现清洗：{scaffolds} 处脚手架引用行归一为【eN】（清除内部 doc/chunk 标识回声，保留引用位置）")

    text, scrubs = _scrub_internal_ids(text)
    if scrubs:
        notes.append(f"呈现清洗：清除 {scrubs} 处内部标识符回声（doc=/chunk=/语料前缀 ID 形态）")

    text, dropped = _drop_english_reasoning_lines(text)
    if dropped:
        notes.append(f"呈现清洗：去除 {dropped} 行纯英文推理痕迹（保守清单，仅删无 CJK 无引用标注行）")

    if notes:
        text = text.strip("\n")
        if not text.strip():
            return reply, ["呈现清洗结果为空，回退为模型原始输出（fail-open，如实标注）"]
    return text, notes
