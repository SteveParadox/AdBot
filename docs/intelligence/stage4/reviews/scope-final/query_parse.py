"""Show how the current application parses the published second-turn diagnostic texts."""
import json
from pathlib import Path
import subprocess
import sys


def inspect(checkout):
    sys.path[:0] = [str(checkout / "backend"), str(Path(__file__).resolve().parent)]
    from app.research.shopping_request import purchase_request
    from memory_probe import SUBSEQUENT
    from transfer_memory import FOLLOWUP

    parsed = {}
    for text in sorted(set([*SUBSEQUENT.values(), *FOLLOWUP.values()])):
        request = purchase_request(text)
        parsed[text] = {
            "unit": request.unit, "minimum": request.minimum, "subject": list(request.subject),
            "unresolved": request.unresolved, "saved_scope": request.inventory_scope(),
        }
    return {"revision": subprocess.check_output(["git", "-C", checkout, "rev-parse", "HEAD"], text=True).strip(),
            "parsed": parsed}


if __name__ == "__main__":
    print(json.dumps(inspect(Path(sys.argv[1]).resolve()), indent=2, sort_keys=True))
