"""Precision diagnostic using the unchanged event adapter."""

import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import transfer  # noqa: E402

PIN = "684745765fc67857bf0c3a5dfef6d9025a7b0402e4a30aec5a28afcfe5e5603b"

if __name__ == "__main__":
    transfer.events.cases = lambda: transfer.cases("precision", PIN)
    report = transfer.events.run()
    report["panel"] = PIN
    print(json.dumps(report, indent=2))
