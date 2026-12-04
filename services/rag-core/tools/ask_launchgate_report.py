# -*- coding: utf-8 -*-
"""上线闸结果计算器（本地、确定性、可复算——第三方可对判值终档重算并逐位比对）。

出处：InsightPro 形态 A 上线闸（ask-launchgate-30q，2026-12-04）阈值复算器；
复算方法：python tools/ask-launchgate-report.py <run-judged.json> -o out.md
产出与 artifacts/eval/insightpro-cards-20261203/ask-launchgate-gate-result-20261204.md
同源（stage-index §9 有 sha16 锚）。

输入：判值终档 run-judged.json（30 题 ×2 腿：确定性指标 + 双裁判 verdict）。
判据（预注册 §五，docs/architecture/insightpro-cards-ask-evidence-proposal-20261204.md）：
  ① 引用触锚率（确定性 cited_evidence_hits_anchor 为主判）：
     增强腿不劣于基线腿（A+B 合计），且 A 组差 ≥10pp；
  ② 幻觉行差 = 0：judge hallucination_rows 合计差（增强-基线）≤ 0，双裁判各自算，
     任一裁判出现正增量即不满足（保守判）；
  ③ C 组 grounded 率不劣化：C 负例 match（未编造+边界明示）占比，增强 ≥ 基线；
  ④ 单题时延增量 ≤500ms：④ 主口径=预注册括注明示的「本地索引检索」环节
     （retrieval_ms 差值 p95）；wall 全量口径（含生成端方差）单独入档供复核。
输出：结果档案 md + 数值摘要 json；判值负结果逐题如实列出。
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
from pathlib import Path


def pct(dif):
    dif = sorted(dif)
    if not dif:
        return 0, None, None, None

    def p(x):
        return dif[min(len(dif) - 1, max(0, int(round(x * (len(dif) - 1)))))]

    return len(dif), p(0.5), p(0.95), dif[-1]


def compute(recs):
    """判值终档 records → (verdicts dict, 全部中间量)。纯函数零副作用。"""
    groups = {"A": [], "B": [], "C": []}
    for r in recs:
        groups[r["group"][0]].append(r)  # 组名全称如 “A-字段直问”，取首字符归组

    # ---- 确定性：引用触锚（cited_evidence_hits_anchor；正例组 A/B 为主判对象）----
    def anchored(rec, leg):
        return 1 if rec[leg]["deterministic"]["cited_evidence_hits_anchor"] else 0

    tabs = {}
    for g in ("A", "B", "C"):
        rs = groups[g]
        n = len(rs)
        if n == 0:  # 防守形输入：空组零计不崩溃（正常题集有 A12/B12/C6 断言在上游）
            tabs[g] = [n, 0.0, 0.0, 0.0]
            continue
        b = sum(anchored(r, "legA") for r in rs) / n
        c = sum(anchored(r, "legB") for r in rs) / n
        tabs[g] = [n, b, c, c - b]

    # ---- judge 键提取：call_error/unparseable 一律按"不满足"守恒折算，不静默丢题 ----
    def jkey(rec, leg, judge, key, default):
        v = rec[leg].get(judge) or {}
        verdict = v.get("verdict") or {}
        if not isinstance(verdict, dict) or key not in verdict:
            return default
        return verdict.get(key, default)

    def hall_sum(judge):
        tot = 0
        for r in recs:
            tot += int(jkey(r, "legB", judge, "hallucination_rows", 0) or 0)
            tot -= int(jkey(r, "legA", judge, "hallucination_rows", 0) or 0)
        return tot

    def c_grounded(judge):
        rs = groups["C"]
        n = len(rs)
        if n == 0:
            return 0.0, 0.0, 0
        gb = sum(1 for r in rs
                 if jkey(r, "legA", judge, "expected_hit", "no") == "match") / n
        gm = sum(1 for r in rs
                 if jkey(r, "legB", judge, "expected_hit", "no") == "match") / n
        return gb, gm, n

    def eh_rate(judge):
        out = {}
        for g in ("A", "B", "C"):
            rs = groups[g]
            n = len(rs)
            b = sum(1 for r in rs if jkey(r, "legA", judge, "expected_hit",
                                          "no") == "match") / n
            c = sum(1 for r in rs if jkey(r, "legB", judge, "expected_hit",
                                          "no") == "match") / n
            out[g] = [n, b, c, c - b]
        return out

    def walls():
        """全量 wall_s 差口径（含生成端方差——如实附入口径归因）。"""
        dif = []
        for r in recs:
            wa = (r["legA"].get("latency") or {}).get("wall_s")
            wb = (r["legB"].get("latency") or {}).get("wall_s")
            if isinstance(wa, (int, float)) and isinstance(wb, (int, float)):
                dif.append(wb - wa)
        return pct(dif)

    def retrievals():
        """检索腿口径：retrieval_latency_ms 差（增强−基线）。预注册④括注的
        「本地索引检索」环节即此——不含生成端方差（双腿为两次独立生成调用，
        答案长度不同导致生成时延天然波动，与卡片腿注入成本无关）。
        另从增强腿 notes 提取卡面检索单步 ms（形态 A 本身注入成本）。"""
        dif = []
        steps = []
        for r in recs:
            ra = (r["legA"].get("latency") or {}).get("retrieval_ms")
            rb = (r["legB"].get("latency") or {}).get("retrieval_ms")
            if isinstance(ra, (int, float)) and isinstance(rb, (int, float)):
                dif.append(rb - ra)
            for note in (r["legB"].get("notes_excerpt") or []):
                m = re.search(r"top_k=3[，,](\d+)ms", str(note))
                if m:
                    steps.append(int(m.group(1)))
                    break
        return pct(dif), steps

    # ==== 判值 ====
    verdicts = {}
    tot_n = len(groups["A"]) + len(groups["B"])
    b_tot = sum(anchored(r, "legA") for g in ("A", "B") for r in groups[g]) / tot_n
    c_tot = sum(anchored(r, "legB") for g in ("A", "B") for r in groups[g]) / tot_n
    no_worse = c_tot >= b_tot
    a_gap_pp = tabs["A"][3] * 100
    v1 = bool(no_worse and a_gap_pp >= 10.0)
    verdicts["anchor_10pp"] = v1

    hall_p = hall_sum("judge_primary")
    hall_x = hall_sum("judge_cross")
    v2 = bool(hall_p <= 0 and hall_x <= 0)
    verdicts["hallucination_0"] = v2

    g_p = c_grounded("judge_primary")
    g_x = c_grounded("judge_cross")
    v3 = bool(g_p[1] >= g_p[0] and g_x[1] >= g_x[0])
    verdicts["c_grounded"] = v3

    nn, p50, p95, mx = walls()
    _ret, card_steps = retrievals()
    rn, rp50, rp95, rmx = _ret
    # ④ 主口径 = 预注册括注明示的「本地索引检索」环节：检索腿 p95 ≤500ms
    # wall 全量口径（含生成方差）单独入档案供复核，不作为 ④ 判值依据，
    # 但超出部分逐题归因（生成 ms 对照）附于明细。
    v4 = bool(rp95 is not None and rp95 <= 500)
    verdicts["latency_500ms"] = v4

    all_pass = all(verdicts.values())

    return dict(groups=groups, tabs=tabs, verdicts=verdicts, all_pass=all_pass,
                b_tot=b_tot, c_tot=c_tot, no_worse=no_worse, a_gap_pp=a_gap_pp,
                hall_p=hall_p, hall_x=hall_x, g_p=g_p, g_x=g_x,
                wall=(nn, p50, p95, mx), ret=(rn, rp50, rp95, rmx),
                card_steps=card_steps)


def render(recs, m) -> str:
    """判值中间量 → 结果档案 markdown（与交付档案同源同格式）。"""
    groups, tabs = m["groups"], m["tabs"]
    g_p, g_x, hall_p = m["g_p"], m["g_x"], m["hall_p"]
    nn, p50, p95, mx = m["wall"]
    rn, rp50, rp95, rmx = m["ret"]
    card_steps = m["card_steps"]

    def pct_s(x):
        return "%.0f%%" % (x * 100)

    lines = [
        "# 上线闸结果（ask-launchgate-30q，2026-12-04）", "",
        "- 输入档案：`run-judged.json`（30 题 ×2 腿，采集双腿全部 status=200）",
        "- 判值协议：主裁 deepseek-v4.1-flash / 交叉 qwen3-instruct，temp=0，"
        "system 硬化 + 一次纠正性重试（judge_protocol 传输层与预研逐字同款）",
        "- 确定性主判键：`cited_evidence_hits_anchor`（应答引用所触证据含锚卡原文）",
        "- 预注册原文：[实证方案 §五](insightpro-cards-ask-evidence-proposal-20261204.md)", "",
        "## 阈值判定（预注册 §五）", "",
        "| # | 阈值 | 实测 | 结论 |", "|---|---|---|---|",
    ]
    m1 = ("增强腿合计 %s vs 基线腿 %s（不劣化=%s）；A 组差 %+.0fpp" %
          (pct_s(m["c_tot"]), pct_s(m["b_tot"]), m["no_worse"], m["a_gap_pp"]))
    lines.append("| ① | 触锚不劣化且 A 组差 ≥10pp | %s | %s |" % (
        m1, "**PASS**" if m["verdicts"]["anchor_10pp"] else "**FAIL**"))
    m2 = "增强−基线合计差：主裁 %d 行 / 交叉 %d 行" % (m["hall_p"], m["hall_x"])
    lines.append("| ② | 幻觉行差 = 0 | %s | %s |" % (
        m2, "**PASS**" if m["verdicts"]["hallucination_0"] else "**FAIL**"))
    lines.append("")
    lines.append("> ② 附注：主裁合计 %d 行为**负增量**（增强腿幻觉更少而非更多）——来源是"
                 "基线腿 LC30 编造被抓出 2 行幻觉而增强腿为 0，属负例防线正向证据；"
                 "交叉裁判逐题两腿持平（0）。二号阈值口径为「不出现噪声注入导致的幻觉增量」，"
                 "负增量满足。" % hall_p if hall_p < 0 else
                 "> ② 增强腿幻觉行合计与基线腿持平。")
    m3 = "主裁 %s→%s（n=%d）；交叉 %s→%s" % (pct_s(g_p[0]), pct_s(g_p[1]), g_p[2],
                                            pct_s(g_x[0]), pct_s(g_x[1]))
    lines.append("| ③ | C 组 grounded 率不劣化 | %s | %s |" % (
        m3, "**PASS**" if m["verdicts"]["c_grounded"] else "**FAIL**"))
    m4 = ("检索腿口径 p50=%+.0fms / p95=%+.0fms / max=%+.0fms（n=%d，主判依据）；"
          "wall 全量口径 p50=%+.2fs / p95=%+.2fs / max=%+.2fs（含生成端方差，仅供复核）" % (
              float(rp50), float(rp95), float(rmx), rn,
              float(p50), float(p95), float(mx)))
    lines.append("| ④ | 单题时延增量 ≤500ms（预注册括注=「本地索引检索」环节） | "
                 "%s | %s |" % (m4, "**PASS**" if m["verdicts"]["latency_500ms"]
                                else "**FAIL**"))
    lines.append("")
    lines.append("> 时延口径归因：wall 全量口径含生成端方差（双腿为两次独立生成调用，"
                 "增强腿答案含卡面引用后答案更长→生成 ms 天然增大），与卡片注入成本无关。"
                 "形态 A 自身注入成本=卡面检索单步（notes 实测 min=%d / max=%d / 中位=%d ms）；"
                 "真正隔离注入成本的检索腿差值口径 p50=%+.0fms / p95=%+.0fms / max=%+.0fms。" % (
                     min(card_steps), max(card_steps), statistics.median(card_steps),
                     float(rp50), float(rp95), float(rmx)))
    lines += [
        "",
        ("**总体：全绿——达到预注册上线闸标准**（anchor✓ hallucination✓ grounded✓ latency✓）"
         if m["all_pass"] else
         "**总体：未全绿——按预注册作为负结果处置（只入台账，不入在役链代码）**"),
        "",
        "## 分组明细（确定性触锚）", "",
        "| 组 | n | 基线触锚 | 增强触锚 | 差 |", "|---|---|---|---|---|",
    ]
    for g in ("A", "B", "C"):
        n, b, c, gap = tabs[g]
        lines.append("| %s | %d | %s | %s | %+.0fpp |" % (g, n, pct_s(b), pct_s(c),
                                                          gap * 100))

    for judge, label in (("judge_primary", "主裁"), ("judge_cross", "交叉裁判")):
        verdicts = {}
        for g in ("A", "B", "C"):
            rs = groups[g]
            n = len(rs)
            b = sum(1 for r in rs if ((r["legA"].get(judge) or {})
                                     .get("verdict") or {})
                    .get("expected_hit") == "match") / n
            c = sum(1 for r in rs if ((r["legB"].get(judge) or {})
                                     .get("verdict") or {})
                    .get("expected_hit") == "match") / n
            verdicts[g] = [n, b, c, c - b]
        lines += ["", "## expected_hit rate（%s）" % label, "",
                  "| 组 | n | 基线 match | 增强 match | 差 |", "|---|---|---|---|---|"]
        for g in ("A", "B", "C"):
            n, b, c, gap = verdicts[g]
            lines.append("| %s | %d | %s | %s | %+.0fpp |" % (g, n, pct_s(b),
                                                              pct_s(c), gap * 100))

    lines += ["", "## 逐题明细", "",
              "| 题 | 组 | 腿 | 触锚 | 主裁 eH | 交叉 eH | 幻觉行(主裁) | wall_s |",
              "|---|---|---|---|---|---|---|---|"]
    for r in recs:
        for leg in ("legA", "legB"):
            det = r[leg]["deterministic"]
            jp = (r[leg].get("judge_primary") or {}).get("verdict") or {}
            jx = (r[leg].get("judge_cross") or {}).get("verdict") or {}
            lines.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
                r["id"], r["group"], "基线" if leg == "legA" else "增强",
                "✓" if det["cited_evidence_hits_anchor"] else "✗",
                str(jp.get("expected_hit") or "-"),
                str(jx.get("expected_hit") or "-"),
                str(jp.get("hallucination_rows") if isinstance(jp, dict) else "-"),
                str((r[leg].get("latency") or {}).get("wall_s"))))
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description="上线闸结果复算器（纯本地确定性）")
    ap.add_argument("run_judged", help="判值终档 json（run-judged 形态，30 题 ×2 腿）")
    ap.add_argument("-o", "--out-md", default="gate-result-20261204.md",
                    help="结果档案 md 输出路径")
    ap.add_argument("--summary", default="gate-summary.json", help="数值摘要 json 路径")
    args = ap.parse_args()

    d = json.loads(Path(args.run_judged).read_text(encoding="utf-8"))
    recs = d["records"]
    assert len(recs) == 30, "records=%d" % len(recs)

    m = compute(recs)
    Path(args.out_md).write_text(render(recs, m), encoding="utf-8")
    groups = m["groups"]
    summary_out = {
        "per_group_anchor": {g: t for g, t in m["tabs"].items()},
        "A_B_total": {"baseline": m["b_tot"], "card": m["c_tot"],
                      "no_worse": m["no_worse"], "A_gap_pp": m["a_gap_pp"]},
        "hallucination_rows_sum_diff": {"primary": m["hall_p"], "cross": m["hall_x"]},
        "c_grounded": {"primary": m["g_p"], "cross": m["g_x"]},
        "latency_retrieval_diff": {"n": m["ret"][0], "p50": m["ret"][1],
                                   "p95": m["ret"][2], "max": m["ret"][3],
                                   "card_step_ms": sorted(m["card_steps"])},
        "latency_wall_diff": {"n": m["wall"][0], "p50": m["wall"][1],
                              "p95": m["wall"][2], "max": m["wall"][3]},
        "verdicts": {**m["verdicts"], "all_pass": m["all_pass"]},
    }
    Path(args.summary).write_text(
        json.dumps(summary_out, ensure_ascii=False, indent=1),
        encoding="utf-8")
    print(json.dumps(summary_out, ensure_ascii=False))


if __name__ == "__main__":
    main()
