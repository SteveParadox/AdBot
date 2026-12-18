"""Check the private comparison ledger and seal the run bytes. Does not rerun inference."""
from pathlib import Path
import csv
from datetime import datetime
import hashlib
import json
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def load(p):
    return json.loads(p.read_bytes())

def need(ok):
    if not ok:
        raise ValueError('comparison consistency')

plan=load(HERE/'plan.json')
pair=load(HERE/'paired.json')
need(digest(HERE/'plan.json')==pair['plan_sha256'])
need(digest(ROOT/'SHA256SUMS')==plan['bundle_sha256'])
with (HERE/'attempts.tsv').open() as f:
    ledger=list(csv.DictReader(f,delimiter='\t'))
need([r['attempt'] for r in ledger]==plan['order'])
for row,role in zip(ledger,['reference','candidate'],strict=True):
    run=row['attempt']
    start=datetime.fromisoformat(row['started_utc'])
    end=datetime.fromisoformat(row['finished_utc'])
    timing=datetime.fromisoformat(load(HERE/(run+'.isolation.json'))['started'])
    need(start<=timing<=end and row['exit_status']=='0')
    need(row['commit']==plan['revisions'][run]==pair[role]['revision'])
    where=ROOT/'attempts'/run
    c=load(where/'conclusion.json')
    need(c['status']=='graded' and c['score_sha256']==digest(where/'score.json')==pair[role]['score_sha256'])
    y=pair[role]['summary']['semantic']['truth_by_prediction']
    need(sum(sum(o.values()) for o in y.values())==391)
    need(sum(y[v]['match'] for v in ['nonmatch','unknown'])==pair[role]['positive_errors']['count'])
    need(sum(y[v]['unknown'] for v in ['match','nonmatch'])==pair[role]['wrong_abstentions']['count'])
    need(sum(y['unknown'][v] for v in ['match','nonmatch'])==pair[role]['unknown_overclaims']['count'])
    need(len(load(where/'answers.json'))==441)
    need(pair[role]['worker']['limits_observed']['hard_rlimits']['virtual_bytes']==2**31)
    need(len(pair[role]['worker']['limits_observed']['logical_cpu_affinity'])==1)
need(datetime.fromisoformat(ledger[0]['finished_utc'])<=datetime.fromisoformat(ledger[1]['started_utc']))
t=pair['semantic_transitions']
need(sum(t[k] for k in ['fixed','regressed','both_correct','both_incorrect'])==391)
need(t['fixed']-t['regressed']==pair['candidate']['summary']['semantic']['correct']['successes']-
     pair['reference']['summary']['semantic']['correct']['successes'])
need(abs(pair['objective_changes']['mean']-(pair['candidate']['summary']['primary_semantic_macro_f1']['actual']-
     pair['reference']['summary']['primary_semantic_macro_f1']['actual']))<1e-14)
need(all((HERE/f).is_file() for f in ['SUMMARY.md','paired.json','domains.private.json','compare.py','report.py']))
dirs = [ROOT/'attempts'/run for run in plan['order']]+[HERE]
target=HERE/'RUNS.sha256'
items = [ROOT/'SHA256SUMS']
for d in dirs:
    need((d.stat().st_mode&0o077)==0)
    for p in d.iterdir():
        if p==target:continue
        need(p.is_file() and not p.is_symlink())
        p.chmod(0o400)
        items.append(p)
data=''.join(f'{digest(p)}  {p.relative_to(ROOT)}\n' for p in sorted(items))
if target.exists():
    need(target.read_text()==data)
else:
    with target.open('x') as f:
        f.write(data)
    target.chmod(0o400)
print('Run bundle sha256',digest(target))
print('Aggregate comparison sha256',digest(HERE/'paired.json'))
