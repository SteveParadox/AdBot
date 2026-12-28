"""Check the published panel with the Python standard library."""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

EXPECTED = 'f760634550225537170fb428527253c8d2436a2a169b6ae0a63d1a06ecda5899'
FIELDS = {'name', 'target', 'text', 'label'}
MEASUREMENT_OR_NUMBER = re.compile(
    r'\d|\b(?:width|wide|cm|centimet(?:er|re)s?|zero|one|two|three|four|five|six|'
    r'seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|'
    r'seventeen|eighteen|nineteen|twenty|hundred|thousand)\b',
    re.IGNORECASE,
)


def check(condition, message):
    if not condition:
        raise SystemExit(message)


def main():
    data = Path(__file__).with_name('data.jsonl').read_bytes()
    digest = sha256(data).hexdigest()
    lines = data.decode('utf-8').splitlines()
    check(len(lines) == 64, 'Unexpected record count')
    labels = Counter()
    targets = set()
    names = set()
    texts = set()
    for index, line in enumerate(lines, start=1):
        prefix = f'Line {index} '
        row = json.loads(line)
        check(isinstance(row, dict) and set(row) == FIELDS, prefix + 'has invalid fields')
        check(all(isinstance(s, str) and s.strip() == s and s for s in row.values()),
              prefix + 'has an invalid string')
        name, target, text = row['name'], row['target'], row['text']
        check(re.fullmatch(r'[A-Z][a-z]+(?: [A-Z][a-z]+)*', name), prefix + 'has an invalid name')
        check(name.casefold() not in names, prefix + 'repeats a name')
        check(re.fullmatch(r'[a-z]+(?: [a-z]+)*s', target), prefix + 'has an invalid target')
        check(name in text and text not in texts, prefix + 'has an invalid description')
        check(not MEASUREMENT_OR_NUMBER.search(text), prefix + 'mentions a number or measurement')
        check(row['label'] in {'clear', 'unsafe'}, prefix + 'has an unknown label')
        labels[row['label']] += 1
        names.add(name.casefold())
        targets.add(target)
        texts.add(text)

    check(len(targets) >= 16, 'Insufficient category coverage')
    check(labels == {'clear': 32, 'unsafe': 32}, 'Unexpected class balance')
    check(digest == EXPECTED, 'Published file digest mismatch')
    print(len(lines), digest)


if __name__ == '__main__':
    main()
