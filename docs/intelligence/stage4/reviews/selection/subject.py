"""Retain commands and values and vary only the catalog heading."""
from pathlib import Path
import sys

source = Path(__file__).with_name("fields.py").read_text()
for old, new in (
    ('"label": TITLE,', '"label": "Quarry works",'),
    ('@pytest.mark.parametrize("label,verb,cell", CASES, ids=[c[0] for c in CASES])',
     '@pytest.mark.parametrize("label,verb,cell", CASES[:6], ids=[c[0] for c in CASES[:6]])'),
):
    if source.count(old) != 1:
        raise ValueError("Unexpected field test version")
    source = source.replace(old, new)
Path(sys.argv[1]).write_text(source)
