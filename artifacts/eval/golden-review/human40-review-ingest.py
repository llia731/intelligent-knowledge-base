# -*- coding: utf-8 -*-
"""human40 人审回灌：裁决差分报告 + golden v1.1(human-confirmed 层)沉积 + 重跑对照清单。

用法：python human40-review-ingest.py <golden-human40-review-answers.json> [--apply] [--out DIR]
  默认（无 --apply）：只产报告到 --out 目录（默认 out-dryrun/，用于机制自测）。
  --apply：差分核对通过后，在 queries/ 下写 golden-v1.1-human-confirmed.yaml
          （在 v1-agent-reviewed 之上打 human_* 字段，不覆盖 v1 原文件）。

诚实纪律：
  - 回灌未覆盖 40 题 → 不生成报告，只出覆盖度清单（防半成品冒充终审）；
  - 合成自测输入必须在 provenance 内声明 TEST-FIXTURE，自测产物只进 --out，不入档。
"""
import collections
import datetime
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
GP = os.path.join(REPO, 'artifacts', 'corpus', 'bimgis-zhidu-2026-11', 'queries')
PACK_PATH = os.path.join(HERE, 'human40-review-pack-20261202.json')
VERDICTS = ('keep', 'questionable', 'relocate', 'expand', 'no_answer')


def sha16(path):
    return hashlib.sha256(open(path, 'rb').read()).hexdigest()[:16].upper()


def main():
    if len(sys.argv) < 2:
        print('usage: python human40-review-ingest.py <answers.json> [--apply] [--out DIR]')
        return 2
    ans_path = sys.argv[1]
    apply_mode = '--apply' in sys.argv
    out_dir = os.path.join(HERE, 'out-dryrun')
    if '--out' in sys.argv:
        out_dir = sys.argv[sys.argv.index('--out') + 1]

    pack = json.load(open(PACK_PATH, encoding='utf-8'))
    items = pack['items']
    ids40 = {it['id'] for it in items}

    ans = json.load(open(ans_path, encoding='utf-8'))
    provenance = ans.get('provenance', {})
    review = ans.get('review', {})
    if not isinstance(review, dict) or not review:
        print('FAIL: answers JSON 无 review 字段（应为工作台导出原样）')
        return 2
    unknown = sorted(k for k in review if k not in ids40)
    coverage = len(review) - len(unknown)
    print('回灌来源: %s (answers sha16 %s)' % (os.path.basename(ans_path), sha16(ans_path)))
    print('provenance: %s' % json.dumps(provenance, ensure_ascii=False)[:200])
    if coverage < 40:
        missing = sorted(ids40 - set(review))
        print('FAIL: 回灌覆盖 %d/40（缺 %d：%s）——不生成差分报告' % (coverage, 40 - coverage, missing))
        return 1

    verdicts = collections.Counter((review.get(it['id']) or {}).get('verdict') for it in items)
    diffs = []
    keeps = []
    for it in items:
        r = review.get(it['id']) or {}
        hv = r.get('verdict')
        if hv not in VERDICTS:
            print('FAIL: %s 裁决值非法: %r' % (it['id'], hv))
            return 2
        rec = {
            'id': it['id'],
            'current': it['current_verdict'],
            'human': hv,
            'corrected_docs': r.get('corrected_docs') or None,
            'note': r.get('note') or None,
        }
        if hv != it['current_verdict'] or (r.get('corrected_docs') or '').strip():
            diffs.append(rec)
        else:
            keeps.append(rec)
    verdict_dist = collections.Counter((r or {}).get('verdict') for it in items
                                       for r in [review.get(it['id']) or {}])

    out = {
        'report': 'HUMAN40-REVIEW-INGEST',
        'generated_at': datetime.datetime.now().isoformat(timespec='seconds'),
        'answers_sha16': sha16(ans_path),
        'answers_provenance': provenance,
        'coverage': {'answered': coverage, 'unknown_ids': unknown},
        'verdict_distribution': dict(verdicts),
        'diffs': diffs,
        'keeps': keeps,
        'rerun_list': sorted(d['id'] for d in diffs),
    }
    os.makedirs(out_dir, exist_ok=True)
    jpath = os.path.join(out_dir, 'human40-ingest-report.json')
    with open(jpath, 'w', encoding='utf-8') as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
    lines = ['# golden 40 题人审回灌差分报告（%s）' % out['generated_at'], '',
             '覆盖 %d/40；AI 评审层差分 %d 题；重跑对照 %d 题' % (
                 coverage, len(diffs), len(out['rerun_list'])),
             '', '## 差分清单（人工裁决≠现标注 或 docs 改判）']
    for d in diffs:
        lines.append('- **%s**: %s → %s%s%s' % (
            d['id'], d['current'], d['human'],
            '（docs 改判: %s）' % d['corrected_docs'] if d['corrected_docs'] else '',
            '｜备注: %s' % d['note'] if d['note'] else ''))
    lines += ['', '## 维持 %d 题' % len(keeps),
              ', '.join(k['id'] for k in keeps)]
    mdp = os.path.join(out_dir, 'human40-ingest-report.md')
    with open(mdp, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(lines))
    print('verdict 分布:', json.dumps(out['verdict_distribution'], ensure_ascii=False))
    print('差分 %d 题；重跑对照 %d 题' % (len(diffs), len(out['rerun_list'])))
    print('written:', os.path.basename(jpath))
    if apply_mode:
        if 'TEST-FIXTURE' in json.dumps(provenance):
            print('FAIL: provenance 带.TEST-FIXTURE 标记的合成输入禁止 --apply 写入正式 golden——机制自测只允许 dry-run')
            return 1
        import yaml
        v1 = yaml.safe_load(open(os.path.join(GP, 'golden-v1-agent-reviewed.yaml'),
                                 encoding='utf-8'))
        for q in v1['queries']:
            qid = q['id']
            if qid not in review:
                continue
            q['human_verdict'] = review[qid].get('verdict')
            cd = (review[qid] or {}).get('corrected_docs')
            if cd and cd.strip():
                q['human_expected_docs'] = [x.strip() for x in cd.split(',') if x.strip()]
            if (review[qid] or {}).get('note'):
                q['human_note'] = review[qid]['note']
        v1['version'] = 'v1.1-human-confirmed'
        v1['based_on'] = ('golden-v1-agent-reviewed.yaml + human40-review-pack-20261202.json '
                          '(owner answers %s @ %s)' % (sha16(ans_path),
                                                       datetime.datetime.now().isoformat(timespec='seconds')))
        dst = os.path.join(GP, 'golden-v1.1-human-confirmed.yaml')
        with open(dst, 'w', encoding='utf-8') as fh:
            yaml.safe_dump(v1, fh, allow_unicode=True, sort_keys=False, width=100)
        print('APPLIED ->', dst)
        print('  sha16:', sha16(dst))
    return 0


if __name__ == '__main__':
    sys.exit(main())
