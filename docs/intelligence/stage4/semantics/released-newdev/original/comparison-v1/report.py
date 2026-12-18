"""Render aggregate figures exclusively. Private record content stays outside this report."""
from pathlib import Path
import json

base = Path(__file__).resolve().parent
pair = json.loads((base / 'paired.json').read_text())
ref, can = [pair[k] for k in ('reference','candidate')]

def prec(x):
    if x is None: return 'undefined'
    return f'{x:.4f}'

def span(x):
    if not x: return ''
    return f'[{prec(x[0])}, {prec(x[1])}]'

def val(x):
    return f"{x['successes']}/{x['n']} {prec(x['rate'])} {span(x['wilson_95'])}"

def cm(m):
    by_class = m['summary']['semantic']['truth_by_prediction']
    order=['match','nonmatch','unknown']
    return ' / '.join(', '.join(str(by_class[a][p]) for p in order) for a in order)

def macro(m):
    return prec(m['summary']['primary_semantic_macro_f1']['actual'])+' '+span(m['summary']['catalog_resampling']['percentile_95'])

def distribution(d):
    return ' / '.join(prec(d[k]) for k in ('minimum','median','maximum')) + f", ≥0.90 in {d['at_least_090']}"

def timing(m):
    w=m['worker']
    return f"{m['wall_seconds']:.1f} s / {w['batch_seconds']:.1f} s / {w['user_seconds']+w['system_seconds']:.1f} s"

table = [
 ('Primary semantic macro F1',macro),
 ('Objective mean positive F1',lambda m:prec(m['summary']['positive_class_macro_f1'])),
 ('Per-objective min / median / max',lambda m:distribution(m['objective_distribution'])),
 ('Per-domain min / median / max',lambda m:distribution(m['domain_distribution'])),
 ('Domain mean of objective means',lambda m:prec(m['domain_distribution']['mean'])),
 ('Semantic accuracy',lambda m:val(m['summary']['semantic']['correct'])),
 ('Predicted matches correct',lambda m:val(m['summary']['semantic']['classes']['match']['precision'])),
 ('Positive recall',lambda m:val(m['summary']['semantic']['classes']['match']['recall'])),
 ('Nonmatch precision',lambda m:val(m['summary']['semantic']['classes']['nonmatch']['precision'])),
 ('Nonmatch recall',lambda m:val(m['summary']['semantic']['classes']['nonmatch']['recall'])),
 ('Decidable coverage',lambda m:val(m['summary']['semantic']['covered'])),
 ('Decidable utility',lambda m:val(m['summary']['semantic']['useful'])),
 ('Unresolved correctly abstained',lambda m:val(m['summary']['semantic']['classes']['unknown']['recall'])),
 ('Paraphrase recall',lambda m:val(m['summary']['paraphrase_recall'])),
 ('No shared content token paraphrase recall',lambda m:val(m['no_shared_content_token_paraphrases'])),
 ('Matched clear generic negatives',lambda m:str(m['generic_controls'].get('match',0))+'/32'),
 ('Contrasting pairs both correct',lambda m:val(m['summary']['contrasts_semantic'])),
 ('Overlapping positives both correct',lambda m:val(m['all_overlap_positive'])),
 ('Exact category labels',lambda m:val(m['literal_ops']['exact_label'])),
 ('Exact tags',lambda m:val(m['literal_ops']['exact_tag'])),
 ('Actual by predicted counts',cm),
 ('Container / inference / process CPU',timing),
 ('Peak process memory MiB',lambda m:f"{m['worker']['peak_rss_kib']/1024:.1f}"),
]
lines = ['# Private intermediate validation','',
'The panel comprises 391 semantic decisions over 32 objectives in 18 authored catalogs and 50 exact decisions over four literal objectives. There are 217 distinct records. The authorship was independent of candidate implementation. Overlap with separately withheld material has not been checked. This is development evidence only.','',
f"Reference commit `{ref['revision']}`  ",f"Candidate commit `{can['revision']}`",'',
'| Measurement | Reference | Candidate |','|---|---|---|']
lines += [f'| {label} | {fn(ref)} | {fn(can)} |' for label,fn in table]
o=pair['objective_changes']
d=pair['domain_changes']
t=pair['semantic_transitions']
lines += ['',
f"The change in macro F1 is {prec(o['mean'])} with paired 95% interval {span(o['paired_catalog_percentile_95'])}. "
f"Across objectives {o['improved']} improved, {o['regressed']} fell and {o['tied']} tied. "
f"Across domains {d['improved']} improved, {d['regressed']} fell and {d['tied']} tied. "
f"On semantic decisions the candidate corrected {t['fixed']} errors and introduced {t['regressed']}. "
f"Both revisions were correct on {t['both_correct']} and incorrect on {t['both_incorrect']}.",'',
'Both confusion matrix axes use match, nonmatch, unknown in that order. Each slash separates one truth row. Objective F1 averages the match and nonmatch scores and gives every objective equal weight. A domain score averages the objectives in that catalog. Whole-catalog resampling keeps paired cases together, with 10,000 draws and seed 970121. The intervals for proportions use the Wilson method. These authored and dependent cases do not estimate population performance or real-world error rates.','',
'The two observed containers had no network route. Three read-only binds exposed only the frozen application export, worker and verified local semantic assets. No external inference was authorized. CPU affinity and hard process limits are recorded in the worker receipts. Docker resource requests alone do not establish effective nested cgroup enforcement.']
with (base/'SUMMARY.md').open('x') as f: f.write('\n'.join(lines)+'\n')
print('\n'.join(lines))
