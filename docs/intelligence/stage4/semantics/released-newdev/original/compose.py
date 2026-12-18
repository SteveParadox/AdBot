"""Compile the private, manually annotated source. No candidate or model access."""
from __future__ import annotations

import hashlib
import hmac
import json
from pathlib import Path
import re
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))

from grade import require, names, digest, project

ROOT = Path(__file__).resolve().parent
PANEL = 'development'
KEY = bytes.fromhex('ca27553615391c46771312954e67e52c49f44f445d641d91ce53de2f3285a446')
LABELS = {
    'D': ('match', 'direct'), 'P': ('match', 'paraphrase'),
    'N': ('nonmatch', 'different_offering'), 'S': ('nonmatch', 'different_scope'),
    'A': ('nonmatch', 'accessory'), 'I': ('nonmatch', 'integration'),
    'K': ('nonmatch', 'builder_input'), 'T': ('nonmatch', 'tutorial'),
    'H': ('nonmatch', 'retired'), 'F': ('nonmatch', 'future'),
    'X': ('nonmatch', 'explicit_exclusion'), 'Q': ('nonmatch', 'comparison_or_reference'),
    'R': ('nonmatch', 'recruitment'), 'W': ('nonmatch', 'record_type'),
    'G': ('nonmatch', 'generic_control'),
    'U': ('unknown', 'insufficient'), 'M': ('unknown', 'missing_constraint'),
    'C': ('unknown', 'contradiction'),
}

def encoded(data, *, pretty=True):
    return (json.dumps(data, ensure_ascii=False, allow_nan=False, sort_keys=True,
                       indent=2 if pretty else None, separators=None if pretty else (',', ':'))
            + ('\n' if pretty else '')).encode()

def parse_objective(line):
    parts = line[1:].split('|')
    mode = parts.pop(0) if line.startswith('!') else 'semantic'
    require(mode in {'semantic', 'exact_label', 'exact_tag'} and len(parts) in {1, 2}, 'bad intent')
    before, subject, after = re.fullmatch(r'([^\[\]]*)\[([^\[\]]+)\]([^\[\]]*)', parts[0]).groups()
    row = dict(operation=mode, objective=before + subject + after, subject=subject)
    if mode != 'semantic':
        require(len(parts) == 1, 'literal operation only')
        row['requested_label'] = subject
    if len(parts) == 2:
        row['target_type'] = parts[1]
    return row

def load():
    catalog = domain = None
    cases, private, tasks = [], {}, []
    catalogs, inventory, seen = set(), set(), set()
    for lineno, line in enumerate((ROOT / (PANEL + '.txt')).read_text().splitlines(), 1):
        if not line or line.startswith('#'):
            continue
        require(line == line.strip(), f'whitespace line {lineno}')
        if line.startswith('@'):
            catalog, domain = line[1:].split('|')
            require(catalog not in catalogs, 'duplicate catalog')
            catalogs.add(catalog)
            tasks = []
            continue
        require(catalog, 'missing catalog')
        if line[0] in '?!':
            prompt = parse_objective(line)
            require(prompt['objective'] not in seen, 'duplicate objective')
            seen.add(prompt['objective'])
            tasks.append(prompt)
            continue
        codes, name, desc, *meta = line.split('|')
        semantic = [t for t in tasks if t['operation'] == 'semantic']
        require(len(codes) == len(semantic) and 0 < len(codes) <= 2 and len(meta) in {0, 2, 3},
                f'misaligned record line {lineno}')
        require(name not in inventory, 'duplicate name')
        inventory.add(name)
        record = dict(name=name, description=desc, domain=domain)
        if meta:
            record.update(label=meta[0], tags=meta[1].split(','))
            if len(meta) == 3:
                record['record_type'] = meta[2]
        for index, prompt in enumerate(tasks, 1):
            require(('target_type' in prompt) == ('record_type' in record), 'unpaired types')
            mode = prompt['operation']
            if mode == 'semantic':
                code = codes[semantic.index(prompt)]
                truth, stratum = LABELS[code]
                require((record.get('record_type') != prompt.get('target_type')) == (code == 'W'),
                        'type exclusion mismatch')
            else:
                key = prompt['requested_label']
                matched = key == record['label'] if mode == 'exact_label' else key in record['tags']
                truth = 'match' if matched else 'nonmatch'
                stratum = mode
            token = hmac.new(KEY, encoded([catalog, name, prompt]), hashlib.sha256).hexdigest()[:24]
            require(token not in private, 'id collision')
            cases.append(dict(id=token, **prompt, **record, truth=truth))
            private[token] = dict(catalog=catalog, task=f'{catalog}.{index}', stratum=stratum, mode=mode)
    cases.sort(key=lambda x: x['id'])
    require(len(cases) < 1000, 'worker limit')
    return cases, private

def derive():
    cases, private = load()
    return {
        PANEL + '.json': encoded(cases),
        PANEL + '.annotations.json': encoded(private),
        'projection.json': encoded(project(cases), pretty=False),
    }

def panel_manifest():
    return encoded({file: digest((ROOT / file).read_bytes()) for file in names(PANEL)})

def write(file, data):
    with (ROOT / file).open('xb') as f:
        f.write(data)

if __name__ == '__main__':
    for name, data in derive().items():
        write(name, data)
    write(PANEL + '.manifest.json', panel_manifest())
