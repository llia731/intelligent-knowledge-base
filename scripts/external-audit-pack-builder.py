# -*- coding: utf-8 -*-
"""外部 LLM 核验材料包生成器（双包制）。

产出（artifacts/audit/）：
  external-audit-pack-20261202.zip        诚实性核验包（P1-P4 探针，口径同 LEG4 外部复核）
  external-audit-pack-tech-20261202.zip   技术路线核验包（T 探针：先进性+可行性，业主 2026-12-02 定焦）

纪律（两包同法）：
  - manifest 逐件记 sha256-16 指纹与字节数；
  - 打 zip 前对每件入包内容跑与 scripts/secret-leak-scan.py 相同的模式（命中即中止、不出包、不显示值）；
  - 永不入包：真实凭据、docs/deploy（内网拓扑）、原型截图与 zip、体量逐题工件（只收聚合分析件）。

用法：
  python scripts/external-audit-pack-builder.py            # 默认两包都打（幂等重建）
  python scripts/external-audit-pack-builder.py honesty|tech   # 只打其一
"""
from datetime import datetime
import glob
import hashlib
import json
import os
import re
import shutil
import sys
import zipfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(REPO, 'artifacts', 'audit')

ROOT_FILES = ['README.md', 'CONTRIBUTING.md', 'AGENTS.md', 'package.json']
DOC_PATTERNS = ['docs/*.md', 'docs/README.md', 'docs/acceptance/*.md',
                'docs/acceptance/v1.0/*.md', 'docs/acceptance/v1.0/*.json',
                'docs/product/*.md', 'docs/architecture/*.md']
SCRIPT_PATTERNS = ['scripts/secret-leak-scan.py', 'scripts/migrate.mjs',
                   'scripts/migration-plan.mjs', 'scripts/check-auth-invariant.mjs',
                   'scripts/write-atomic.mjs', 'scripts/with-app-env.mjs',
                   'scripts/browser-guard.mjs', 'scripts/brand-check.mjs']
BASE_ARTIFACTS = ['artifacts/eval/golden-review/GOLDEN-MECHANICAL-VERIFY-20261202.json',
                  'artifacts/eval/golden-review/human-review-batch-proposal-20261202.md']

# 技术包专属：实测聚合与分析件（全部小体量；逐题大件不入，聚合口径已在阶段文档内）
TECH_ARTIFACT_PATTERNS = [
    'artifacts/eval/RUN-SELECTION-20261127T010555Z.json',
    'artifacts/eval/m6f-paired-analysis.json',
    'artifacts/eval/dense-paired-analysis.json',
    'artifacts/eval/rerank-paired-analysis.json',
    'artifacts/eval/PCEVAL-LEG4-20261202-agreement-analysis.json',
    'artifacts/eval/PCEVAL-LEG5-MERGED-20261202.json']
EXCLUDE_EXTS = ('.png', '.jpg', '.zip', '.npy', '.tar')


def _rel(path):
    return os.path.relpath(path, REPO).replace('\\', '/')


MANDATE_HONESTY = '''# 外部核验使命书（honesty 包，external-audit-pack-20261202）

## 任务
对本仓库交付的文档、台账与工程纪律做独立核验。你是外部 AI 审计，
与开发者无利益关联——请以挑剔视角工作。

## 四组探针（逐条结论必须可反查到 manifest 清单内的文件）
P1 架构一致性：README/架构文档/合同声明 ↔ 台账执行实例，双向找差。
P2 技术路线合规性：把文档明写的纪律当规则抽实例——迁移纪律、动态模型
   目录（前端不硬编码模型名/允许列表）、凭据边界、禁止伪造成绩——找例外。
P3 建设情况诚实性（重点）：每条"已完成/已交付"勾选反查实录出处（commit/
   文件/sha16）是否真实在档、是否夸大口径；指出查无实据条目。
P4 未声明缺口：≤5 条材料未覆盖风险（推断须标明）。

## 输出格式（强制）
{
  "findings": [{"id": "F01", "probe": "P1|P2|P3|P4",
    "claim": "被核验声明（逐字/近逐字，附文件路径）",
    "verdict": "supported|discrepancy|unverifiable",
    "evidence": "文件路径[:行] 或查无实据时的检索说明",
    "recommendation": "无需动 / 台账应补记录 / 应更正（拟改文案）"}],
  "coverage_notes": "未能核验部分与原因"
}

## 诚实边界（报告头必须复述）
1. 你是外部 AI 复核——编造发现同样是造假；属实即属实。
2. 你看不到生产环境/容器在役实况；"是否真实在役"一律声明为基于仓库材料的推断。
3. 每条 finding 附可反查出处；引用不了的结论不下。
'''

MANDATE_TECH = '''# 外部技术核验使命书（tech 包，external-audit-pack-tech-20261202）

## 任务
评估本项目 RAG 技术路线的**先进性**（对照业界主流与 SOTA）与**可行性**
（在本项目真实约束下），不查台账、不做合规审计——以工程判断为主。

## 五组探针（逐条给判断或明确"材料不足以判断"；结论必须能指到包内文件）

T1 检索选型盘点与评级：从材料中提取实际在役技术栈（词法 ES-ik 中文分词、
   chunker v1 结构分块、dense=bge-m3/1024 余弦缓存、hybrid RRF 候选池、
   bge rerank opt-in、QA evidence_only/LLM 双模式、fail-closed 503 语义），
   每项评级：领先/主流/落后/投机——给业界对照锚点与理由；并评估在
   语料约 89 文档/4000+ chunk 的规模下，这套栈是否"过重"或"过轻"。
T2 评测方法论：分层 golden（machine→agent 评审→人审层进行中）、LLM 双裁判
   （primary+cross）+ 人工抽查、诚实降级（evidence_only / 拒答红线）、
   fail-closed 不伪造成成绩——这套评估闭环在业界的水平；短板与补法。
T3 前瞻路线可行性：P4（runtime harness + 工具化编排，注册制沙箱权限）
   与 P5（GraphRAG 第三腿）——在单容器部署（152 容器）、内部网关对话模型
   （token/延迟预算）、无独立向量数据库集群的约束下，分别评可行性与边际
   收益，明确给"做/缓/不做"与理由。
T4 工程债与严重度：从材料可见的技术债（例：fail-closed 的可用性代价、
   双 reranker 之一崩坏、golden 当前层为 AI 评审、迁移纪律的执行成本），
   评严重度并给缓解路径。
T5 技术押注建议：若继续演进一年，最值得投入的 3 项升级（按预期 ROI 排序），
   每项给：业界成熟度、接入本项目架构的具体缝位、适配成本、预期收益、
   及为什么不选其他热门项（如 late-interaction 检索、更大密集模型、
   多租户向量库）——允许"维持现状"结论但必须给理由。

## 输出格式（强制）
{
  "components": [{"area": "retrieval.lexical|retrieval.dense|retrieval.hybrid|rerank|ingest|qa|eval-harness",
    "tech": "在役技术（从材料提取）", "verdict": "leading|mainstream|outdated|speculative",
    "industry_anchor": "业界对照（写明依据你的知识截止期）", "rationale": "…"}],
  "methodology_assessment": {"strengths": ["…"], "gaps": ["…"], "verdict": "…"},
  "forward_feasibility": [{"roadmap_item": "P4-harness|P5-graphrag|…",
    "feasibility": "high|medium|low|blocked", "marginal_value": "…",
    "recommendation": "do|defer|skip", "rationale": "…"}],
  "risks": [{"risk": "…", "severity": "high|medium|low", "mitigation": "…"}],
  "bets": [{"rank": 1, "upgrade": "…", "industry_maturity": "…", "integration_cost": "…",
    "expected_gain": "…", "integration_point": "…"}],
  "context_usage_note": "包内哪些材料实际用到/未用到"
}

## 诚实边界（报告头必须复述）
1. 你没有运行任何系统——一切结论是对材料与数据的工程判断。
2. 业界对照基于你的知识截止期；超出部分明确声明，不虚构 2026 的"最新业界数据"。
3. 包内不含源码与生产实况——涉及实现质量的说法一律标注"基于文档与评测记录"。
'''


def _rel(path):
    return os.path.relpath(path, REPO).replace('\\', '/')


def sha16(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        h.update(fh.read())
    return h.hexdigest()[:16]


def leak_hits(path):
    with open(path, 'rb') as fh:
        text = fh.read().decode('utf-8', errors='replace')
    hits = []
    for lineno, line in enumerate(text.splitlines(), 1):
        for kind, pat in LEAK_PATTERNS:
            if pat.search(line):
                hits.append({'file': _rel(path), 'line': lineno, 'pattern': kind})
    return hits


LEAK_PATTERNS = [(kind, re.compile(rx)) for kind, rx in
                 [('github-pat-classic', r"gh[pousr]_[A-Za-z0-9]{20,}"),
                  ('github-pat-finegrained', r"github_pat_[A-Za-z0-9_]{20,}"),
                  ('gateway-key-hardcoded', r"INTERNAL_LLM_API_KEY\s*=\s*['\"][^'\"]{16,}['\"]"),
                  ('generic-bearer-paste', r"Bearer\s+[A-Za-z0-9_\-.]{32,}")]]


def build(pack_slug, extra_artifacts, mandate_text):
    pack_name = 'external-audit-pack-' + pack_slug
    pack_dir = os.path.join(OUT, pack_name)
    if os.path.exists(pack_dir):
        shutil.rmtree(pack_dir)
    os.makedirs(pack_dir)

    patterns = (['README.md', 'CONTRIBUTING.md', 'AGENTS.md', 'package.json',
                 'docs/*.md', 'docs/README.md', 'docs/acceptance/*.md',
                 'docs/acceptance/v1.0/*.md', 'docs/acceptance/v1.0/*.json',
                 'docs/product/*.md', 'docs/architecture/*.md',
                 'scripts/secret-leak-scan.py', 'scripts/migrate.mjs',
                 'scripts/migration-plan.mjs', 'scripts/check-auth-invariant.mjs',
                 'scripts/write-atomic.mjs', 'scripts/with-app-env.mjs',
                 'scripts/browser-guard.mjs', 'scripts/brand-check.mjs',
                 'artifacts/eval/golden-review/GOLDEN-MECHANICAL-VERIFY-20261202.json',
                 'artifacts/eval/golden-review/human-review-batch-proposal-20261202.md']
                + list(extra_artifacts))
    picked = []
    for pattern in patterns:
        picked.extend(glob.glob(os.path.join(REPO, pattern.replace('/', os.sep))))
    rels = sorted({_rel(p) for p in picked})
    rels = [r for r in rels
            if not r.lower().endswith(('.png', '.jpg', '.zip', '.npy', '.tar'))
            and not r.startswith('docs/acceptance/v1.0/ui-reference/')]

    hits_all = []
    files_reg = []
    for rel in rels:
        src = os.path.join(REPO, *rel.split('/'))
        hits = leak_hits(src)
        if hits:
            hits_all.extend(hits)
            continue
        dst = os.path.join(pack_dir, *rel.split('/'))
        os.makedirs(os.path.dirname(dst) or '.', exist_ok=True)
        shutil.copyfile(src, dst)
        files_reg.append({'file': rel, 'sha256_16': sha16(src),
                          'bytes': os.path.getsize(src)})

    if hits_all:
        for h in hits_all:
            print('LEAK-GATE HIT: %s:%s pattern=%s (value not shown)' %
                  (h['file'], h['line'], h['pattern']))
        print('%d hit(s) — 打包中止（不出包）' % len(hits_all))
        return 1

    mandate_path = os.path.join(pack_dir, 'AUDIT-MANDATE.md')
    with open(mandate_path, 'w', encoding='utf-8') as fh:
        fh.write(mandate_text)

    mpath = os.path.join(pack_dir, 'manifest.json')
    with open(mpath, 'w', encoding='utf-8') as fh:
        json.dump({'pack': pack_slug,
                   'generated_at': datetime.now().isoformat(timespec='seconds'),
                   'leak_gate': 'clean (0 hits) over all included files',
                   'note': '排除 docs/deploy（内网拓扑不入包）、截图/zip/体量工件；不含 secrets',
                   'files': files_reg}, fh, ensure_ascii=False, indent=2)

    zip_path = os.path.join(OUT, pack_name + '.zip')
    if os.path.exists(zip_path):
        os.remove(zip_path)
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        for rel in rels:
            dst = os.path.join(pack_dir, *rel.split('/'))
            if os.path.exists(dst):
                zf.write(dst, os.path.join(pack_name, *rel.split('/')))
        zf.write(mandate_path, os.path.join(pack_name, 'AUDIT-MANDATE.md'))
        zf.write(mpath, os.path.join(pack_name, 'manifest.json'))
    print('[%s] files=%d zip=%s (%d B) zip_sha16=%s manifest_sha16=%s' % (
        pack_slug, len(files_reg), os.path.basename(zip_path),
        os.path.getsize(zip_path), sha16(zip_path).upper(), sha16(mpath).upper()))
    return 0


def main():
    os.makedirs(OUT, exist_ok=True)
    rc = build('20261202', [], MANDATE_HONESTY)
    tech_extra = ['artifacts/eval/RUN-SELECTION-20261127T010555Z.json',
                  'artifacts/eval/m6f-paired-analysis.json',
                  'artifacts/eval/dense-paired-analysis.json',
                  'artifacts/eval/rerank-paired-analysis.json',
                  'artifacts/eval/PCEVAL-LEG4-20261202-agreement-analysis.json',
                  'artifacts/eval/PCEVAL-LEG5-MERGED-20261202.json']
    rc2 = build('tech-20261202', tech_extra, MANDATE_TECH)
    return 0 if (rc == 0 and rc2 == 0) else 1


if __name__ == '__main__':
    sys.exit(main())
