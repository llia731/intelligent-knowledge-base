# -*- coding: utf-8 -*-
"""外部 40 题裁决材料包生成器（2026-12-02，业主拍板"外部全裁、external-2 层、人审另排"）。

产出 artifacts/audit/external40-adjudication-20261202.zip：
  DOCUMENT-MANDATE.md        裁决任务书（五值域/输出模板/三条复述/problematic 处理）
  human40-review-pack-20261202.json  打分包原样（40 题逐题材料）
  snapshot-meta.json         语料快照元数据（corpus_version/provenance）
  docs/<doc_id>.txt          30 份被引快照文档全文（带 title/collection 抬头）
  manifest.json              逐件 sha16 指纹 + 泄漏门禁结论

纪律：入包逐件过泄漏模式（命中不出包、不显示值）；语料原文=业主自有业务文档
（internal 敏感级），是否交外部由业主决定（已拍板）。可复算：本脚本存档后重跑同位。
"""
import hashlib
import json
import os
import re
import shutil
import sys
import zipfile

REPO = r'D:\PythonProjects\intelligent-knowledge-base-dev'
PACK_PATH = os.path.join(REPO, 'artifacts', 'eval', 'golden-review',
                         'human40-review-pack-20261202.json')
SNAP_PATH = os.path.join(REPO, 'artifacts', 'eval', 'snapshot.json')
OUT_DIR = os.path.join(REPO, 'artifacts', 'audit')
PACK_SLUG = 'external40-adjudication-20261202'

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


def leak_hits(rel, text):
    out = []
    for lineno, line in enumerate(text.splitlines(), 1):
        for kind, pat in PATTERNS:
            if pat.search(line):
                out.append({'file': rel, 'line': lineno, 'pattern': kind})
    return out


MANDATE = '''# 40 题独立裁决任务书（external40-adjudication-20261202）

## 你的任务

这是一家知识库项目 RAG 评测题库里的 40 道题的标注复核包。每题已有一个 AI 标注
（`current_verdict`）。请以独立评审的身份逐题复核：原标注到底对不对。你是外部
AI 复核（人方将以 external-2 层记录你的结论，人工终审另行安排）——请照实裁，
不用照顾原标注的面子。

## 材料清单

1. `human40-review-pack-20261202.json` —— 40 道题。每题字段：
   - `id`、`query`（用户原问句）、`category`（属类）
   - `current_verdict`（原 AI 标注，五值之一，就是你要复核的对象）
   - `expected_docs`（原标注认为应命中的语料文档 id）
   - `review_reason` / `review_evidence`（这题被抽进复核批的原因与证据）
   - `measured`（线上实测：忠实度/证据支撑/完整度，部分题有幻觉旗标）
   - `evidence_snippet`（当时检索到的证据片段）
2. `docs/` 目录 —— 本批 40 题引用的全部语料快照原文（30 份，文件名=文档 id，
   抬头含 title/collection/sensitivity）。判断 relocate/expand、核对"答案该出自
   哪几份文档"，一律以这些原文为准，不以题目内文的转述为准。
3. `snapshot-meta.json` —— 语料快照元数据。

## 五个合法裁决值（值域之外的值会被拒收脚本直接拒绝）

- `keep` —— 原标注正确，保留；
- `questionable` —— 存疑；说明疑点。材料不足以确证时用这个，不要硬裁；
- `relocate` —— 原标注配错文档，正确的文档 id 列表填在 `corrected_docs`；
- `expand` —— 原标注只覆盖了一部分应属文档，补充列表填 `corrected_docs`；
- `no_answer` —— 本题问的其实语料没覆盖，正确处理是拒答而不是配文档。

## 输出格式（严格按模板；40 题全部裁决，缺题即拒）

{
  "provenance": {
    "reviewer_type": "external-llm",
    "reviewer_model": "<你的模型名与版本>",
    "reading_mode": "材料包逐题阅读",
    "notes": "把下面三句复述放这里，加你的处理说明"
  },
  "review": {
    "<题目id>": {
      "verdict": "keep 或 questionable 或 relocate 或 expand 或 no_answer",
      "rationale": "一句话依据：落到具体 doc id 或题目内文",
      "corrected_docs": "逗号分隔 doc id（仅 relocate/expand 需填）"
    }
  }
}

## 开工前复述三条（放 provenance.notes）

1. 我没有运行任何检索系统，裁决只依据题目材料与语料原文；
2. 我的裁决是外部 AI 复核（external-2 层），不能替代人工终审；
3. 我每题的 rationale 落到具体文档或题面，编不出出处就如实说明。

## 特殊情形

- 需要"真实线上检索"才能定的题 → `questionable` + 注明"需线上实测"；
- 题内 AI 评审理由与实测分相互矛盾的题（例如高分却标了拒答）→ 照实按你的
  判断裁，这类矛盾正是人方要捕的信号，放心标；裁 questionable 并说明矛盾
  点也完全可以。
- 对 `expected_docs` 的核对标准：正确 = 该题的可靠答案确实出自这些文档；
  不完全或不对应 → relocate/expand 并给出你的列表。
'''

TEMPLATE_README = '''README：把裁决结果 JSON 直接贴回对话即可；或存成 external40-answers.json 交付。
回灌脚本将做三层核对：40/40 覆盖闸、五值域闸、合成标记闸（TEST-FIXTURE 零产物）。
'''

META = {
    'corpus_version': None,
    'provenance': None,
    'note': '本包仅含 40 题引用的 30/89 份文档全文；业务语料（internal 敏感级），'
            '业主 2026-12-02 拍板交外部裁决；裁决产出记 external-2 层，不升 human-confirmed。',
}


def main():
    pack = json.load(open(PACK_PATH, encoding='utf-8'))
    snap = json.load(open(SNAP_PATH, encoding='utf-8'))
    doc_ids = sorted({d for it in pack['items'] for d in it.get('expected_docs', [])})
    by_id = {d['id']: d for d in snap['docs']}
    missing = [d for d in doc_ids if d not in by_id]
    if missing:
        print('FAIL: 快照缺文档', missing[:5])
        return 1
    print('40 题被引文档: %d 份全部在快照' % len(doc_ids))

    META['corpus_version'] = snap.get('corpus_version')
    META['provenance'] = snap.get('provenance')

    stage = os.path.join(OUT_DIR, PACK_SLUG)
    if os.path.exists(stage):
        shutil.rmtree(stage)
    os.makedirs(os.path.join(stage, 'docs'))

    files = []

    def emit(rel, text_bytes):
        dst = os.path.join(stage, *rel.split('/'))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, 'wb') as fh:
            fh.write(text_bytes)
        files.append(rel)

    # 1) 任务书/说明/meta（文本）
    for rel, txt in (('DOCUMENT-MANDATE.md', MANDATE),
                     ('README-output.md', TEMPLATE_README),
                     ('snapshot-meta.json',
                      json.dumps(META, ensure_ascii=False, indent=2))):
        hits = leak_hits(rel, txt)
        if hits:
            print('LEAK-GATE:', hits)
            return 1
        emit(rel, txt.encode('utf-8'))

    # 2) 打分包（原样字节）
    pack_bytes = open(PACK_PATH, 'rb').read()
    hits = leak_hits('human40-review-pack-20261202.json',
                     pack_bytes.decode('utf-8', errors='replace'))
    if hits:
        print('LEAK-GATE:', hits)
        return 1
    emit('human40-review-pack-20261202.json', pack_bytes)

    # 3) 30 份被引文档全文（txt，带抬头）
    for did in doc_ids:
        d = by_id[did]
        header = ('title: %s\ncollection: %s\nsensitivity: %s\ndoc_id: %s\n'
                  '----- 原文 ----- \n' % (d.get('title', ''), d.get('collection', ''),
                                           d.get('sensitivity', ''), did))
        text = header + (d.get('content') or '')
        hits = leak_hits('docs/%s.txt' % did, text)
        if hits:
            print('LEAK-GATE:', hits[:3])
            return 1
        emit('docs/%s.txt' % did, text.encode('utf-8'))

    # 4) manifest
    manifest = {'pack': PACK_SLUG,
                'generated_for': 'external LLM 40-题独立裁决（external-2 层）',
                'leak_gate': 'clean (0 hits) over all included files',
                'items': len(pack['items']),
                'docs': len(doc_ids),
                'files': [{'file': rel, 'sha256_16': sha16(os.path.join(stage, *rel.split('/'))),
                           'bytes': os.path.getsize(os.path.join(stage, *rel.split('/')))}
                          for rel in sorted(files)]}
    mpath = os.path.join(stage, 'manifest.json')
    with open(mpath, 'w', encoding='utf-8') as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2)

    zip_path = os.path.join(OUT_DIR, PACK_SLUG + '.zip')
    if os.path.exists(zip_path):
        os.remove(zip_path)
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        for rel in sorted(files) + ['manifest.json']:
            zf.write(os.path.join(stage, *rel.split('/')), os.path.join(PACK_SLUG, *rel.split('/')))
    print('files=%d (40题包+30文档+3说明+manifest) zip=%s (%d B)' % (
        len(files) + 1, zip_path, os.path.getsize(zip_path)))
    print('zip sha16:', sha16(zip_path).upper())
    print('manifest sha16:', sha16(mpath).upper())
    return 0


if __name__ == '__main__':
    sys.exit(main())
