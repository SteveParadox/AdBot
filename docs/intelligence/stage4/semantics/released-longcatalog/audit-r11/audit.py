"""Offline, post-trial integrity and independent arithmetic audit. Python 3.11+."""
import collections
import fractions
import hashlib
import json
import math
from pathlib import Path
import random
import statistics

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
WORKER = ROOT / 'worker-r11'
TRIAL = WORKER / 'receipts' / 'trial-001'
LOCK = '4589fa57ce14a5bff1b3961b3f2f626a3c2268ab49c710c1f589aa0538736b7a'
MANIFEST = 'c08a06f5521c265d7873130fd2639ea065b1199424ea072d2452a5bc02226205'
PROTOCOL = '2f0c69c63d605bf5fd7710e33a592cf8618ccee725684f384ebc748cfa8feb96'
PROJECTION = '450750c031237d297d291d19478d8991b58ae36ec1882e55df46d117a696cce1'
REVISION = '36ca649ea54fe175e8b8c36fbed31fa9fb7c8954'
START = '303b04cddf281e0bc7061386bcd444d8ad9859b0b429ae331a394e8c42c45364'
SYNTHETIC = 'c28acfe0f8b31ecebf5c09a94152e6128a4d6f405b16eb6907d011f650823c1d'
LABELS = ('match', 'nonmatch', 'unknown')
F = fractions.Fraction


def check(value, description):
    if not value:
        raise ValueError(description)


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def unique(items):
    d = dict(items)
    check(len(items) == len(d), 'duplicate key')
    return d


def reject(value):
    raise ValueError('unexpected JSON numeric constant')


def read(path):
    return json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=unique, parse_constant=reject)


def load():
    check(digest(ROOT / 'development.manifest.json') == MANIFEST, 'manifest digest')
    check(digest(ROOT / 'PROTOCOL.md') == PROTOCOL, 'protocol digest')
    for name, expected in read(ROOT / 'development.manifest.json').items():
        check(digest(ROOT / name) == expected, 'panel member')
    check(digest(WORKER / 'worker.lock.json') == LOCK, 'worker digest')
    lock = read(WORKER / 'worker.lock.json')
    check(lock['revision'] == REVISION and lock['projection_sha256'] == PROJECTION, 'revision')
    check(lock['manifest_sha256'] == MANIFEST and lock['policies'] == ['membership-v11', 'paired-v22'], 'policy')
    check(lock['nice'] == 12 and lock['max_active_containers'] == 1 and lock['pairs_per_item'] == 8, 'limits')
    check(set(lock['readonly_mounts']) == {'adapter/entry.py','source','bundle'}, 'mount scope')
    for name, (size, expected) in lock['sha256_and_sizes'].items():
        if name.startswith(('source/', 'bundle/')):
            # A portable evidence release need not redistribute application files or models.
            continue
        f = WORKER / name
        check(f.stat().st_size == size and digest(f) == expected, 'runner member')
    check(len(list(WORKER.glob('receipts/trial-*'))) == 1, 'trial count')
    synthetic, = (WORKER / 'receipts').glob('synthetic-*')
    check(digest(synthetic / 'finish.json') == SYNTHETIC, 'synthetic receipt')
    for folder in (synthetic, TRIAL):
        finish = read(folder / 'finish.json')
        check(finish['accepted'] is True, 'invalid worker result')
        check(set(finish['files']) == {p.name for p in folder.iterdir() if p.name != 'finish.json'}, 'receipt members')
        for name, expected in finish['files'].items():
            check(digest(folder / name) == expected, 'receipt mismatch')
        start = read(folder / 'start.json')
        check(start['synthetic_only'] is (folder == synthetic), 'synthetic boundary')
        check(start['revision'] == REVISION and start['worker_sha256'] == LOCK, 'runtime')
        check(start['started_unix_ns'] < finish['finished_unix_ns'], 'receipt order')
        check(read(folder / 'runtime.json')['exit_code'] == 0, 'worker exit')
    check(read(synthetic / 'finish.json')['finished_unix_ns'] < read(TRIAL / 'start.json')['started_unix_ns'], 'ordering')
    check(digest(TRIAL / 'start.json') == START, 'start receipt')
    check(read(TRIAL / 'start.json')['input_sha256'] == PROJECTION, 'start projection')
    raw = read(TRIAL / 'stdout.json')
    report = read(TRIAL / 'report.json')
    check(report['manifest_sha256'] == MANIFEST and report['configuration_sha256'] == LOCK, 'grade inputs')
    check(report['revision'] == REVISION and report['panel'] == 'development', 'grade identity')
    check(report['projection_sha256'] == raw['input_sha256'] == PROJECTION, 'input identity')
    check(report['predictions_sha256'] == digest(TRIAL / 'predictions.json'), 'output identity')
    rows = read(ROOT / 'development.json')
    notes = read(ROOT / 'development.annotations.json')
    public = [{k: x[k] for k in ('id','operation','objective','subject','name','description','label','tags','requested_label') if k in x} for x in rows]
    payload = (json.dumps(public, ensure_ascii=False, indent=2) + '\n').encode()
    check(hashlib.sha256(payload).hexdigest() == PROJECTION, 'independent projection')
    results = raw['results']
    predictions = read(TRIAL / 'predictions.json')
    check(len(rows) == len(notes) == len(predictions) == len(results) == 510, 'length')
    check([r['id'] for r in rows] == [r['id'] for r in results] and len(set(notes)) == len(rows), 'identity')
    check({r['id'] for r in rows} == set(notes), 'assessment uniqueness')
    check(predictions == [{'id':r['id'],'prediction':r['prediction']} for r in results], 'unmodified verdicts')
    for row, answer in zip(rows, results, strict=True):
        check(answer['prediction'] in LABELS and row['truth'] in LABELS, 'verdict')
        check(set(answer) == {'id','prediction','method','evidence'}, 'output shape')
        check(isinstance(answer['evidence'], str) and isinstance(answer['method'], str), 'output fields')
        row.update(notes[row['id']])
        row.update(answer)
    expected_errors = [{k:x[k] for k in ('id','truth','prediction','stratum')} for x in rows if x['truth'] != x['prediction']]
    check(report['errors'] == expected_errors, 'error inventory')
    return rows, raw, report


def buckets(rows, key):
    result = collections.defaultdict(list)
    for r in rows:
        result[r[key]].append(r)
    return result


def ratio(x, n, report):
    check(report['successes'] == x and report['n'] == n, 'proportion counts')
    if not n:
        check(report['rate'] is None and report['wilson_95'] is None, 'undefined fraction')
        return None
    p = F(x, n)
    check(math.isclose(report['rate'], float(p), abs_tol=1e-14), 'fraction')
    z = statistics.NormalDist().inv_cdf(.975)
    center = (x + z*z/2) / (n+z*z)
    margin = z * math.sqrt(x*(n-x)/n + z*z/4) / (n + z*z)
    check(all(abs(a-b)<1e-12 for a,b in zip(report['wilson_95'], (center-margin,center+margin), strict=True)), 'Wilson interval')
    return p


def matrix(rows):
    counts = collections.Counter((r['truth'], r['prediction']) for r in rows)
    return {y:{p:counts[y,p] for p in LABELS} for y in LABELS}


def stats(rows, saved):
    mat = matrix(rows)
    check(saved['truth_by_prediction'] == mat, 'confusion')
    check(saved['distinct_records'] == len({r['name'] for r in rows}), 'record count')
    check(saved['assessments'] == len(rows) and saved['tasks'] == len(buckets(rows,'task')), 'task count')
    n = sum(r['truth'] != 'unknown' for r in rows)
    covered = sum(r['truth'] != 'unknown' and r['prediction'] != 'unknown' for r in rows)
    useful = sum(r['truth'] != 'unknown' and r['prediction'] == r['truth'] for r in rows)
    ratio(sum(r['truth'] == r['prediction'] for r in rows), len(rows), saved['correct'])
    coverage = ratio(covered,n,saved['covered'])
    utility = ratio(useful,n,saved['useful'])
    scores = {}
    for label in LABELS:
        values = saved['classes'][label]
        tp = mat[label][label]
        fp = sum(mat[y][label] for y in LABELS if y != label)
        fn = sum(mat[label][p] for p in LABELS if p != label)
        check((tp,fp,fn) == tuple(values[k] for k in ('tp','fp','fn')), 'class counts')
        precision = ratio(tp, tp+fp, values['precision'])
        recall = ratio(tp, tp+fn, values['recall'])
        f1 = F(2*tp,2*tp+fp+fn) if tp+fp+fn else None
        check(values['f1'] == (float(f1) if f1 is not None else None), 'class F1')
        scores[label] = (precision, recall, f1)
    pair = [scores[k][2] for k in LABELS[:2]]
    balanced = sum(pair)/2 if None not in pair else None
    check(saved['balanced_f1'] == (float(balanced) if balanced is not None else None), 'balanced F1')
    return balanced, scores, coverage, utility


def correct(rows, saved):
    return ratio(sum(r['truth']==r['prediction'] for r in rows), len(rows), saved)


def paired(rows, saved):
    groups = [g for g in buckets(rows,'name').values() if set(LABELS[:2]) <= {r['truth'] for r in g}]
    return ratio(sum(all(r['truth']==r['prediction'] for r in g) for g in groups),len(groups),saved)


def arithmetic(rows, report):
    s = report['summary']
    semantic = [r for r in rows if r['operation']=='semantic']
    exact = [r for r in rows if r['operation']!='semantic']
    task_groups = buckets(semantic,'task')
    check(len(semantic)==390 and len(exact)==120 and len(task_groups)==26, 'design')
    check(len(buckets(semantic,'catalog'))==13 and len(buckets(semantic,'name'))==195, 'inventory')
    _, pooled, coverage, utility = stats(semantic, s['semantic'])
    stats(exact, s['literal'])
    task_values = {}
    positive = {}
    for task, group in task_groups.items():
        value, classes, _, _ = stats(group,report['by_task'][task])
        task_values[task] = value
        positive[task] = classes['match'][2]
    for field, groups in (
          ('by_domain',buckets(semantic,'domain')), ('by_mode',buckets(rows,'mode')),
          ('by_stratum',buckets(rows,'stratum')),
          ('by_metadata',{k:[r for r in semantic if ('label' in r)==v] for k,v in [('present',True),('absent',False)]}),
          ('by_length',{k:[r for r in semantic if a<=len(r['description'])<=b] for k,a,b in [('140_199',140,199),('200_299',200,299),('300_430',300,430)]})):
        check(set(groups)==set(report[field]), 'subgroups')
        for name, group in groups.items():
            stats(group,report[field][name])
    macro = sum(task_values.values())/26
    check(s['primary_semantic_macro_f1'] == {'actual':float(macro),'minimum':.90,'passed':macro>=F(9,10)}, 'primary gate')
    check(s['positive_class_macro_f1'] == float(sum(positive.values())/26), 'positive macro')
    check(s['confidence'] is None,'unexpected confidence')
    paraphrases = [r for r in semantic if r['stratum']=='paraphrase']
    controls = [r for r in semantic if r['stratum']=='generic_control']
    corrections = [r for r in semantic if r['stratum'].startswith('corrected_')]
    paired(semantic, s['contrasts_semantic'])
    paired(rows, s['contrasts_all_modes'])
    correct(corrections,s['corrected_accuracy'])
    targets = {
        'weakest_task': (min(task_values.values()),60),
        'match_precision': (pooled['match'][0],95),
        'coverage': (coverage,90),
        'utility': (utility,90),
        'paraphrase_recall': (correct(paraphrases,s['paraphrase_recall']),80),
        'appropriate_abstention': (pooled['unknown'][1],75),
        'generic_negatives_not_matched': (ratio(sum(r['prediction']!='match' for r in controls),len(controls),s['negative_controls_not_matched']),100),
        'exact_operation_accuracy': (correct(exact,s['literal']['correct']),100),
    }
    check(set(targets)==set(s['reviewer_diagnostics']),'diagnostic set')
    for name,(actual,limit) in targets.items():
        expected = {'actual':float(actual) if actual is not None else None,'minimum':limit/100,
                    'passed':actual >= F(limit,100) if actual is not None else None}
        check(s['reviewer_diagnostics'][name]==expected, 'diagnostic threshold')
    # Every catalog contains two tasks. Draw the same catalog indices as the original grader.
    clusters = buckets(semantic,'catalog')
    grouped = [sum(task_values[t] for t in buckets(clusters[k],'task'))/2 for k in sorted(clusters)]
    rng = random.Random(8273601)
    sample = sorted(math.fsum(float(grouped[rng.randrange(13)]) for i in range(13))/13 for draw in range(10000))
    ci = s['catalog_resampling']
    check((ci['unit'],ci['draws'],ci['seed'],ci['n'])==('catalog',10000,8273601,13),'bootstrap configuration')
    check(all(abs(a-b)<1e-12 for a,b in zip(ci['percentile_95'],(sample[250],sample[9749]),strict=True)),'bootstrap interval')
    return {'exact_macro_fraction':str(macro), 'tasks_meeting_090':sum(f>=F(9,10) for f in task_values.values()),
            'tasks_below_060':sum(f<F(3,5) for f in task_values.values()),
            'macro_values_sorted': sorted(map(float,task_values.values()))}


def operational(rows, raw):
    info = raw['environment']
    check(info['limits']=={'AS':2147483648,'CPU':1190,'NPROC':64,'CORE':0}, 'guest limits')
    check(info['uid']==1000 and info['nice']==12 and info['capabilities']==0 and info['readonly'] and info['no_new_privileges'], 'boundary')
    check(info['network']==['lo'] and info['embedding']==info['provider']==info['fallback']=='disabled','offline')
    check('canary_probes' not in info and info['assets']=='membership-v1-f7a8bc7dd0922b01','cold worker')
    check((info['policy'],info['review'])==('membership-v11','paired-v22'), 'application revision')
    groups = raw['batches']
    check([g['rows'] for g in groups]==[64]*7+[62], 'batch shapes')
    check(all(g['asset']==info['assets'] and g['pairs']+g['cache_hits']<=8*g['rows'] for g in groups), 'batch budgets')
    seconds = [g['seconds'] for g in groups]
    estimates = {k:sum(g[k] for g in groups) for k in ('pairs','cache_hits','tokens','cpu_ms','elapsed_ms','unavailable')}
    check(sum(r['method']=='unavailable' for r in rows)==estimates['unavailable'],'unavailable results')
    def excerpt(r):
        if not r['evidence']:
            return False
        return any(r['evidence'] in value for value in [r['description'],r['name'],r.get('label',''),*r.get('tags',[])])
    definite = [r for r in rows if r['prediction']!='unknown']
    missing = [r for r in definite if not excerpt(r)]
    return {
        'assertions':len(definite), 'assertions_with_local_excerpt':len(definite)-len(missing),
        'assertions_without_local_excerpt':len(missing),
        'methods':dict(collections.Counter(r['method'] for r in rows)),
        'batch_sizes':[g['rows'] for g in groups], 'batch_seconds':seconds, 'batch_p95_seconds':max(seconds),
        'usage':estimates,'measurement_seconds':raw['seconds'], 'process_cpu_seconds':raw['process_cpu_seconds'],
        'peak_rss_kib':raw['peak_rss_kib'], 'wall_seconds':read(TRIAL/'runtime.json')['wall_seconds'],
        'stderr_bytes':(TRIAL/'stderr.log').stat().st_size,
    }


def audit():
    rows, raw, report = load()
    independent = arithmetic(rows, report)
    runtime = operational(rows, raw)
    result = {
        'verified':True, 'revision':REVISION,'worker_lock':LOCK, 'manifest':MANIFEST,'protocol':PROTOCOL,
        'input':PROJECTION,'start':START, 'trial_receipt':digest(TRIAL/'finish.json'),
        'raw':digest(TRIAL/'stdout.json'), 'predictions':digest(TRIAL/'predictions.json'),
        'grade':digest(TRIAL/'report.json'), 'independent':independent, 'runtime':runtime,
        'summary':report['summary'],
        'metadata_and_length':{k:report[k] for k in ('by_metadata','by_length')},
        'mode_accuracies':{k:g['correct'] for k,g in report['by_mode'].items()},
        'stratum_accuracies':{k:g['correct'] for k,g in report['by_stratum'].items()},
    }
    return (json.dumps(result, ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()


if __name__ == '__main__':
    print(audit().decode(),end='')
