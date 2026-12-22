"""Produce an application-only collector from the registered runner harness and extra inputs."""
from pathlib import Path
import sys

source = Path(__file__).with_name("probe.py").read_text()
changes = [
    ('SITE, TRIALS', 'SITE\nfrom review_extra import EXTRA as TRIALS'),
    ('"weak": link', '"searchlink": link("inventory", "Site search", CATALOG),\n        "weak": link'),
    ('if trial.disabled == "transient" and', 'if trial.disabled == "transient-catalog" and url == CATALOG '
     'and checks.count(url) == 1:\n            raise PolicyError("robots.txt unavailable")\n'
     '        if trial.disabled == "transient" and'),
    ('trial.model == "NAVIGATE"', 'trial.model in ("NAVIGATE", "OPEN_TAB")'),
]
for old, new in changes:
    if source.count(old) != 1:
        raise ValueError("Unexpected probe version")
    source = source.replace(old, new)
base = Path(sys.argv[1])
base.joinpath("test_extra.py").write_text(source)
extra = Path(__file__).with_name("supplement.py").read_text()
extra = extra.replace("from cases import Trial", "from review_selection_cases import Trial")
base.joinpath("review_extra.py").write_text(extra)
base.joinpath("review_selection_cases.py").write_bytes(Path(__file__).with_name("cases.py").read_bytes())
