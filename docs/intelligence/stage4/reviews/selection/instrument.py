"""Copy the browser capture with additional output metadata, leaving the actions unchanged."""
from pathlib import Path
import sys


source = Path(__file__).with_name("browser.py").read_text()
before = 'result = {"label": trial.label, "first_decision": step.decision["decision"],'
after = '''result = {"first_step": step.status, "first_error": (step.outcome or {}).get("failure_classification"),
                          "first_cause": (step.outcome or {}).get("cause"),
                          "label": trial.label, "first_decision": step.decision["decision"],'''
if source.count(before) != 1:
    raise ValueError("Unexpected browser capture version")
Path(sys.argv[1]).write_text(source.replace(before, after))
