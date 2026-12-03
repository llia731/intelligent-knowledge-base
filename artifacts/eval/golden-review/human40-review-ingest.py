# -*- coding: utf-8 -*-
"""human40 人审回灌：裁决差分报告 + golden 层沉积 + 重跑对照清单。

用法：python human40-review-ingest.py <golden-human40-review-answers.json> [--apply] [--out DIR] [--layer external]

默认（无 --apply）：只产报告到 --out 目录（默认 out-dryrun/，用于机制自测）。
--apply（默认层=human）：差分核对通过后，在 queries/ 下写 golden-v1.1-human-confirmed.yaml
        （在 v1-agent-reviewed 之上打 human_* 字段，不覆盖 v1 原文件）。
--apply --layer external：业主采纳 external-2 全裁的**真实命名层** golden-v1.2-external-adjudicated.yaml：
        - 全 40 题打 external_* 字段（verbatim 外部裁决）；
        - 32 题非 questionable：working_verdict=外部终值（与现值相同则为透明重复）；
        - 8 题 questionable：working_verdict 显式维持现值（不改 verdict 语义）+
          external_questionable 旗标——按 2026-12-03 业主定位"评审=改进工具"，
          这批转为重点复查清单，不改评测可比性——业主可随时改选"按倾向值落"；
        - corrected_docs 提供时落到 working_expected_docs（verdict 无关）；
        - 文件头带业主采纳记录（accepted_by_owner + 日期 + 采纳基于 external
          answers sha16），**不出现 human-confirmed 字样**（诚实红线：
          机器裁决不冒充人审；这层定位=业主背书的工作层，不是对外验收链）。

诚实纪律：
  - 回灌未覆盖 40 题 → 不生成报告，只出覆盖度清单（防半成品冒充终审）；
  - 合成自测输入必须在 provenance 内声明 TEST-FIXTURE，任何 --apply 均拒收；
  - 自测产物只进 --out，不入档。
"""
import collections
import datetime
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# 2026-12-03 修版：HERE=<repo>/artifacts/eval/golden-review，仓根要上跳三层；
# 旧版上跳两层 → GP 双 artifacts（human 路径从未真实落盘，潜伏至 external 层首跑暴露）
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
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
    layer = 'human'
    if '--layer' in sys.argv:
        layer = sys.argv[sys.argv.index('--layer') + 1]
        if layer not in ('human', 'external'):
            print('FAIL: --layer 只支持 human | external')
            return 2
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

    def _note(r):
        # human 工作台导出用 note；external-2 产出用 rationale——两者兼容
        return r.get('note') or r.get('rationale') or None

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
            'note': _note(r),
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
        if layer == 'human':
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
        else:
            # 业主采纳 external-2 全裁（2026-12-03）：真实命名层，不冒充 human-confirmed。
            dst = os.path.join(GP, 'golden-v1.2-external-adjudicated.yaml')
            for q in v1['queries']:
                qid = q['id']
                if qid not in review:
                    continue
                r = review[qid] or {}
                ev = r.get('verdict')
                q['external_verdict'] = ev
                _reason = _note(r)
                if _reason:
                    q['external_reason'] = _reason
                cd = (r.get('corrected_docs') or '').strip()
                if cd:
                    q['working_expected_docs'] = [x.strip() for x in cd.split(',') if x.strip()]
                if ev == 'questionable':
                    # 采纳口径 2026-12-03（业主定位"评审=改进工具"）：questionable
                    # 不改 verdict 语义，显式维持现值并打旗标 → 重点复查清单
                    q['external_questionable'] = True
                    q['working_verdict'] = q.get('verdict')
                else:
                    q['external_questionable'] = False
                    q['working_verdict'] = ev
            v1['version'] = 'v1.2-external-adjudicated'
            v1['accepted_by_owner'] = ('owner accepted the external LLM adjudication as the '
                                       'working golden layer on 2026-12-03 (stance: reviews '
                                       'serve project improvement, not external acceptance); '
                                       'this layer is NOT human-confirmed')
            v1['based_on'] = ('golden-v1-agent-reviewed.yaml + external40-answers-GPT6-20261202.json '
                              '(external answers %s) + owner acceptance 2026-12-03 @ %s; '
                              'questionable = keep current verdict + flag (review pointers)'
                              % (sha16(ans_path),
                                 datetime.datetime.now().isoformat(timespec='seconds')))
            v1['rerun_reference'] = ('差分 10 题受影响重跑对照已完成（2026-12-03）：'
                                     'RERUN10-20261203T011158Z 293BE5FAED4357A5 + '
                                     '裁判重放 RERUN10-JUDGE2-20261203T014553Z 8A3F7C3AD6FE5F79；'
                                     '检索 30/30 doc_seq 与 LEG1 零漂移、裁判分与 LEG3R 持平')
            with open(dst, 'w', encoding='utf-8') as fh:
                yaml.safe_dump(v1, fh, allow_unicode=True, sort_keys=False, width=100)
            # 自检（诚实红线）：version/based_on/accepted_by_owner 不得出现
            # **非否定式**的 human-confirmed 声明；显式否定式
            # （"NOT human-confirmed"）是诚实标注，必须保留。
            blob = open(dst, encoding='utf-8').read()
            n_occ = blob.count('human-confirmed')
            n_neg = blob.count('NOT human-confirmed')
            assert n_occ == n_neg, (
                '诚实红线：external 层出现 %d 处 human-confirmed，其中 %d 处非显式否定式'
                % (n_occ, n_occ - n_neg))
            n_flag = blob.count('external_questionable: true')
            n_keep = sum(1 for q in v1['queries'] if q.get('external_questionable'))
            print('APPLIED ->', dst)
            print('  sha16:', sha16(dst))
            print('  questionable 旗标: %d（working_verdict 显式维持现值）' % n_flag)
            assert n_flag == n_keep, '计数不一致：%d != %d' % (n_flag, n_keep)
    return 0


if __name__ == '__main__':
    sys.exit(main())
