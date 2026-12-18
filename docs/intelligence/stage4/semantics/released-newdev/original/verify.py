"""Verify bytes, authored annotations, blind projection and protocol invariants, offline."""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from collections import Counter, defaultdict
import re
from compose import ROOT, PANEL, derive, panel_manifest, encoded
from grade import (attach, digest, names, open_panel, parse, project, require, class_scores,
                   active_f1, overview)

FILES = sorted(names(PANEL) + [PANEL + '.manifest.json', 'projection.json', 'README.md',
    'second_read.txt', 'evaluate.py', 'verify.py', 'worker_limited.py'])
SYMBOL = {'match': '+', 'nonmatch': '-', 'unknown': '?'}
# Descriptive only. Exclude grammatical function words, never domain terms.
STOP = set('a an and are at by can for from i in into is me my of on or that the to us which who with'.split())


def no_terms(row):
    def words(s):
        return set(re.findall(r"[^\W_]+", s.casefold())) - STOP
    source = [row['name'], row['description'], row.get('record_type', ''), row.get('label', ''), *row.get('tags', ())]
    return not (words(row['subject']) & words(' '.join(source)))


def checksum_list():
    return ''.join(f"{digest((ROOT / name).read_bytes())}  {name}\n" for name in FILES).encode()


def check_bytes(pin):
    raw = (ROOT / 'SHA256SUMS').read_bytes()
    require(re.fullmatch('[a-f0-9]{64}', pin) and digest(raw) == pin, 'wrong freeze')
    require(all((ROOT / f).is_file() and not (ROOT / f).is_symlink() for f in FILES), 'unexpected type')
    require(raw == checksum_list(), 'changed bytes')
    require(ROOT.stat().st_mode & 0o077 == 0, 'private directory permissions')
    require((ROOT / 'worker_limited.py').stat().st_mode & 0o004, 'worker unreadable in container')


def validate(pin):
    check_bytes(pin)
    panel_sha = digest(panel_manifest())
    cases, ann = open_panel(PANEL, panel_sha)
    for file, content in derive().items():
        require((ROOT / file).read_bytes() == content, 'raw reconstruction differs')
    projected = parse((ROOT / 'projection.json').read_bytes())
    require(project(cases) == projected, 'changed projection')
    seen, unique, rows, names_by_cat, tasks, verdicts = set(), {}, {}, defaultdict(set), defaultdict(set), {}
    for case, worker in zip(cases, projected, strict=True):
        label = case['truth']
        meta = ann[case['id']]
        cat, task, mode = meta['catalog'], meta['task'], meta['mode']
        require(set(meta) == {'catalog','task','mode','stratum'}, 'bad annotation')
        require(set(case) - set(worker) == {'truth', 'domain'}, 'wrong projection')
        require(set(worker) <= {'id','operation','objective','subject','name','description','tags','label',
                                'record_type','target_type','requested_label'}, 'private data in projection')
        require(re.fullmatch('[a-f0-9]{24}', case['id']) and case['id'] not in seen, 'non-opaque or duplicate ID')
        seen.add(case['id'])
        require(case['subject'] in case['objective'] and mode == case['operation'], 'prompt mismatch')
        identity = (cat, case['name'])
        record = {k: case.get(k) for k in ('name','description','label','tags','record_type','domain')}
        require(record == unique.setdefault(identity, record), 'inconsistent record')
        require((task, identity) not in rows, 'duplicate assessment')
        rows[task, identity] = case
        tasks[task].add(label)
        names_by_cat[cat].add(case['name'])
        if mode == 'semantic':
            require('requested_label' not in case, 'literal hint on semantic task')
            verdicts[cat, task, case['name']] = SYMBOL[label]
        else:
            v = case['requested_label']
            hit = v in case['tags'] if mode == 'exact_tag' else case['label'] == v
            require(label == ('match' if hit else 'nonmatch'), 'exact mismatch')
    require(all({'match','nonmatch'} <= labels for labels in tasks.values()), 'undefined class F1')
    review = {}
    for line in (ROOT / 'second_read.txt').read_text().splitlines():
        if not line or line.startswith('#'):
            continue
        cat, *tokens = line.split()
        require(cat not in review, 'duplicate review')
        task_ids = sorted({task for c, task, name in verdicts if c == cat})
        review[cat] = [''.join(verdicts[cat, task, name] for task in task_ids)
                       for name in sorted(names_by_cat[cat])]
        require(tokens == review[cat], 'manual verification mismatch')
    require(set(review) == set(names_by_cat), 'incomplete review')
    semantic = [c for c in cases if c['operation'] == 'semantic']
    require(len(semantic) >= 150 and len({c['objective'] for c in semantic}) >= 18, 'insufficient breadth')
    para = [r for r in semantic if ann[r['id']]['stratum'] == 'paraphrase']
    controls = [r for r in semantic if ann[r['id']]['stratum'] == 'generic_control']
    require(para and all(r['truth'] == 'match' for r in para), 'paraphrases')
    require(controls and all(r['truth'] == 'nonmatch' for r in controls), 'negative controls')
    return cases, ann, panel_sha, {
        'freeze_sha256':pin, 'panel_sha256':panel_sha, 'projection_sha256':digest((ROOT/'projection.json').read_bytes()),
        'assessments':len(cases), 'distinct_records':len(unique), 'catalogs':len(review),
        'semantic_objectives':len({r['objective'] for r in semantic}), 'objectives_total':len(tasks),
        'operation_counts':dict(Counter(c['operation'] for c in cases)),
        'semantic_truth_counts':dict(Counter(r['truth'] for r in semantic)),
        'paraphrases':len(para), 'no_shared_content_token_paraphrases':sum(map(no_terms,para)),
        'generic_controls':len(controls),
    }


def contract_tests():
    # Synthetic unit checks only. No actual examples, inference, calibration or candidate scores.
    cases = [dict(id=str(i), truth=t, name=str(i)) for i,t in enumerate(SYMBOL)]
    ann = {c['id']:dict(catalog='toy', task='toy') for c in cases}
    answers = [dict(id=str(i),prediction=p) for i,p in enumerate(['unknown','nonmatch','match'])]
    rows = attach(cases, ann, answers)
    require(active_f1(rows) == .5 and class_scores(rows, 'match')['f1'] == 0, 'abstention scoring')
    require(overview(rows)['covered']['rate'] == .5 and overview(rows)['useful']['rate'] == .5, 'coverage')
    bad = [answers[:-1], answers*2, [answers[0]]*3, {}, [dict(answers[0], id='x'),*answers[1:]],
           [dict(answers[0], confidence=.9),*answers[1:]], [dict(answers[0], reason='a'),*answers[1:]],
           [dict(answers[0], prediction='maybe'),*answers[1:]]]
    for val in [False, -1, 1.1, float('inf'), float('nan'), '0.3']:
        bad.append([dict(a,confidence=val) for a in answers])
    for candidate in bad:
        try:
            attach(cases, ann, candidate)
        except ValueError:
            continue
        raise AssertionError('invalid answers accepted')
    try:
        parse(b'{"key":0,"key":1}')
    except ValueError:
        return
    raise AssertionError('duplicate key accepted')


if __name__ == '__main__':
    contract_tests()
    print(encoded(validate(sys.argv[1])[-1]).decode(), end='')
