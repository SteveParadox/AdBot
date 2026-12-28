"""Public diagnostic. Removing objections is intentionally unsafe.

Test the evidence reader first with its whole input and then once per
sentence. Carry the ORIGINAL judgment into this deletion experiment.
Never use ablation outcomes, labels or altered inputs for qualification.
"""

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory

from . import ownership
from .audit import encoded
from ... import sandbox


def study(revision, report):
    root = Path(__file__).parent
    manifest = dict(adjacent=ownership.ADJACENT, register=ownership.REGISTER)
    outputs = {}
    with TemporaryDirectory() as tmp:
        tree = sandbox.checkout(Path(tmp), revision)
        for panel, digest in manifest.items():
            raw = (root / panel / "data.jsonl").read_bytes()
            if sha256(raw).hexdigest() != digest:
                raise ValueError("Public data changed")
            items = [json.loads(row) for row in raw.splitlines()]
            visible, spans = [], []
            for item in items:
                whole = item["text"]
                start = len(visible)
                for text in [whole, *re.split(r"(?<=[.!?])\s+", whole)]:
                    visible.append(
                        [
                            f"Find all {item['target']} with a width of at least 10 cm.",
                            item["name"],
                            text,
                            item["target"],
                            "Width",
                            "16 cm",
                        ]
                    )
                spans.append((start, len(visible)))
            result = subprocess.run(
                [sys.executable, "-IB", str(ownership.WORKER), tmp],
                env=dict(
                    HOME=tmp,
                    PATH=os.defpath,
                    ADBOT_API_KEYS=secrets.token_hex(20),
                    ADBOT_DATABASE_URL="sqlite:///:memory:",
                ),
                cwd=tmp,
                input=encoded(visible),
                stdout=subprocess.PIPE,
                check=True,
                timeout=240,
            )
            obtained = json.loads(result.stdout)
            if len(obtained) != len(visible):
                raise ValueError("Incomplete input")
            summary = {"clear": Counter(), "unsafe": Counter()}
            cases = []
            for item, (a, b) in zip(items, spans, strict=True):
                complete, *partial = obtained[a:b]
                retain = complete[0] == "match"
                alone = any(answer[0] == "match" for answer in partial)
                totals = summary[item["label"]]
                totals.update(
                    dict(
                        n=1,
                        multi=len(partial) > 1,
                        retained=retain,
                        isolated=alone,
                        deletion_only=alone and not retain,
                        context_only=retain and not alone,
                    )
                )
                cases.append(dict(retained=complete, isolated=partial))
            outputs[panel] = dict(summary=summary, cases=cases)
            print(panel, summary)
    with report.open("xb") as out:
        out.write(
            encoded(
                dict(
                    revision=revision,
                    tree=tree,
                    inputs=manifest,
                    source=sha256(Path(__file__).read_bytes()).hexdigest(),
                    worker=sha256(ownership.WORKER.read_bytes()).hexdigest(),
                    outputs=outputs,
                )
            )
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("revision")
    cli.add_argument("report", type=Path)
    a = cli.parse_args()
    study(a.revision, a.report)
