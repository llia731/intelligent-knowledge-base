# -*- coding: utf-8 -*-
"""外部 LLM 核验包生成器（external-audit-pack-20261202）。

产出（artifacts/audit/）：
  external-audit-pack-20261202/     展开目录：文档/脚本选集 + AUDIT-MANDATE.md + manifest.json
  external-audit-pack-20261202.zip  交付 zip（业主上传给外部 LLM）

纪律：
  - manifest 逐件记 sha256-16 指纹与字节数；
  - 打 zip 前对每件入包内容跑与 scripts/secret-leak-scan.py 相同的模式（命中即中止、不出包、不显示值）；
  - 永不入包：真实凭据、docs/deploy（内网拓扑）、原型截图与 zip、体量工件（png/json 大件）。

用法：python scripts/external-audit-pack-builder.py
"""
import glob
import hashlib
import json
import os
import re
import shutil
import sys
import zipfile
from datetime import datetime

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STAMP = '20261202'
PACK_NAME = 'external-audit-pack-' + STAMP
OUT = os.path.join(REPO, 'artifacts', 'audit')

ROOT_FILES = ['README.md', 'CONTRIBUTING.md', 'AGENTS.md', 'package.json']
DOC_PATTERNS = ['docs/*.md', 'docs/README.md', 'docs/acceptance/*.md',
                'docs/acceptance/v1.0/*.md', 'docs/acceptance/v1.0/*.json',
                'docs/product/*.md', 'docs/architecture/*.md']
SCRIPT_PATTERNS = ['scripts/secret-leak-scan.py', 'scripts/migrate.mjs',
                   'scripts/migration-plan.mjs', 'scripts/check-auth-invariant.mjs',
                   'scripts/write-atomic.mjs', 'scripts/with-app-env.mjs',
                   'scripts/browser-guard.mjs', 'scripts/brand-check.mjs']
ARTIFACT_PATTERNS = ['artifacts/eval/golden-review/GOLDEN-MECHANICAL-VERIFY-20261202.json',
                     'artifacts/eval/golden-review/human-review-batch-proposal-20261202.md']
EXCLUDE_PREFIXES = ('docs/acceptance/v1.0/ui-reference/',)
EXCLUDE_EXTS = ('.png', '.jpg', '.zip', '.npy', '.tar')

MANDATE_HEAD = '''# 外部核验使命书（external-audit-pack-20261202）

## 你的任务
对本仓库交付的文档、台账与工程纪律做独立核验。你是外部 AI 审计，
与本项目开发者无利益关联——请以挑剔视角工作。

## 四组探针（逐一回答；每条结论必须可反查到 manifest 清单内的文件）

P1 架构一致性：README/架构文档/服务合同声明的模块划分、认证链、接口契约，
   与验收台账记录的执行实例对照，找出出入（含"文档说有但实录缺"与
   "实录有但文档漏"两类）。
P2 技术路线合规性：把文档明写的纪律当规则去抽实例——数据库迁移纪律
   （未确认环境不得执行带迁移的 build）、动态模型目录（前端不硬编码模型名、
   允许列表筛选）、凭据边界（密钥不进 Git/日志/浏览器）、评估口径
   （不得伪造检索/任务/分享状态）——找例外与未声明的违反。
P3 建设情况诚实性（重点）：roadmap/backlog/成果索引中每个"已完成/已交付"
   勾选，抽查其指向的实录出处（commit/文件/sha16）是否真实在档、是否夸大
   口径（如把"文档起草"称为"功能交付"）；指出查无实据的条目。
P4 未声明缺口：≤5 条本材料集未覆盖的风险，标注哪些是推断、哪些有据。

## 输出格式（强制，否则无法机械回灌）

{
  "findings": [
    {
      "id": "F01",
      "probe": "P1|P2|P3|P4",
      "claim": "被核验声明（逐字或近逐字引用，附文件路径）",
      "verdict": "supported|discrepancy|unverifiable",
      "evidence": "依据（文件路径[:行号]；查无实据时写明检索过程）",
      "recommendation": "无需动 / 台账应补记录 / 应更正（拟改文案）"
    }
  ],
  "coverage_notes": "未能核验的部分与原因（材料缺失/上下文限制）"
}

## 诚实边界（你的报告头必须复述这三条）

1. 你是外部 AI 复核——编造发现同样是造假；属实即属实。
2. 你看不到生产环境、容器实况与真实服务在役状态；涉及"是否真实在役"的
   判断一律声明为仅基于仓库材料的推断。
3. 每条 finding 附可反查出处；引用不了的结论不要下。
'''


PATTERNS = [(kind, re.compile(rx)) for kind, rx in
            [('github-pat-classic', r"gh[pousr]_[A-Za-z0-9]{20,}"),
             ('github-pat-finegrained', r"github_pat_[A-Za-z0-9_]{20,}"),
             ('gateway-key-hardcoded', r"INTERNAL_LLM_API_KEY\s*=\s*['\"][^'\"]{16,}['\"]"),
             ('generic-bearer-paste', r"Bearer\s+[A-Za-z0-9_\-.]{32,}")]]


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
        for kind, pat in PATTERNS:
            if pat.search(line):
                hits.append({'file': _rel(path), 'line': lineno, 'pattern': kind})
    return hits


def _rel(path):
    return os.path.relpath(path, REPO).replace('\\', '/')


def main():
    os.makedirs(OUT, exist_ok=True)
    pack_dir = os.path.join(OUT, PACK_NAME)
    if os.path.exists(pack_dir):
        shutil.rmtree(pack_dir)
    os.makedirs(pack_dir)

    picked = []
    for name in ROOT_FILES:
        if os.path.exists(os.path.join(REPO, name)):
            picked.append(os.path.join(REPO, name))
    for pattern in (['docs/*.md', 'docs/README.md', 'docs/acceptance/*.md',
                     'docs/product/*.md', 'docs/architecture/*.md',
                     'docs/acceptance/v1.0/*.md', 'docs/acceptance/v1.0/*.json',
                     'scripts/secret-leak-scan.py', 'scripts/migrate.mjs',
                     'scripts/migration-plan.mjs', 'scripts/check-auth-invariant.mjs',
                     'scripts/write-atomic.mjs', 'scripts/with-app-env.mjs',
                     'scripts/browser-guard.mjs', 'scripts/brand-check.mjs',
                     'artifacts/eval/golden-review/GOLDEN-MECHANICAL-VERIFY-20261202.json',
                     'artifacts/eval/golden-review/human-review-batch-proposal-20261202.md']):
        for p in glob.glob(os.path.join(REPO, pattern.replace('/', os.sep))):
            picked.append(p)
    rels = sorted({_rel(p) for p in picked})
    rels = [r for r in rels
            if not r.lower().endswith(EXCLUDE_EXTS)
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
        print('%d hit(s) — 核验包打包中止' % len(hits_all))
        return 1

    mandate_path = os.path.join(pack_dir, 'AUDIT-MANDATE.md')
    with open(mandate_path, 'w', encoding='utf-8') as fh:
        fh.write(MANDATE_HEAD)

    mpath = os.path.join(pack_dir, 'manifest.json')
    with open(mpath, 'w', encoding='utf-8') as fh:
        json.dump({'pack': PACK_NAME,
                   'generated_at': datetime.now().isoformat(timespec='seconds'),
                   'leak_gate': 'clean (0 hits) over all included files',
                   'note': '排除 docs/deploy（内网拓扑不入包）、截图/zip/体量工件；不含 secrets',
                   'files': files_reg},
                  fh, ensure_ascii=False, indent=2)

    zip_path = os.path.join(OUT, PACK_NAME + '.zip')
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        for rel in rels:
            dst = os.path.join(pack_dir, *rel.split('/'))
            if os.path.exists(dst):
                zf.write(dst, os.path.join(PACK_NAME, *rel.split('/')))
        zf.write(mandate_path, os.path.join(PACK_NAME, 'AUDIT-MANDATE.md'))
        zf.write(mpath, os.path.join(PACK_NAME, 'manifest.json'))
    print('files: %d | zip: %s (%d B)' % (len(files_reg), zip_path,
                                          os.path.getsize(zip_path)))
    print('manifest sha16:', sha16(mpath).upper())
    print('zip sha16:', hashlib.sha256(open(zip_path, 'rb').read()).hexdigest()[:16].upper())
    return 0


if __name__ == '__main__':
    sys.exit(main())
