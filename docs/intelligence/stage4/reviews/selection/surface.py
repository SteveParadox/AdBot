"""Change punctuation and explicit ban wording only, retaining all twelve cross-check verdicts."""
from pathlib import Path
import sys

import crosschecks


def install(out):
    crosschecks.COL = [
        ("Output", "!"),
        ("Output", "! Do not send messages."),
        ("Report", "!"),
        ("Provide", "?"),
    ]
    crosschecks.field_cases(out)
    crosschecks.action_cases(out)
    cases = out / "test_link_scope.py"
    body = cases.read_text()
    assert body.count("Do not type text.") == 1 and body.count("Never submit any forms.") == 2
    body = body.replace("Do not type text.", "Do not enter a search query.")
    body = body.replace("Never submit any forms.", "Never send any search queries.")
    cases.write_text(body)


if __name__ == "__main__":
    install(Path(sys.argv[1]))
