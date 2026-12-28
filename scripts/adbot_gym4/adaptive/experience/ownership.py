"""Judge entity membership and actual learning admission on independent prose."""

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory

from ... import sandbox
from .audit import encoded

PANEL = "d2d827604219f6d4814ca2333d392fb8e525f6ea11839ce459a9ceedd4e38248"
RETEST = "695f39aa611176ad8228de06ea201b015b8bd7a66392f3d7c426f7d513321fee"
EXTERNAL = "f760634550225537170fb428527253c8d2436a2a169b6ae0a63d1a06ecda5899"
FOURTH = "f4b16da8c791d92fc5aa47f0543c7b944bfa7805da27902f890dbaf76cc224ba"
OUTLINE = "2a2ffc96eb4ab08bf3fa3350982965eecb81ca573a6e218ee1309387596f3f47"
CHALLENGE = "03d5482f6d72075f22d201642ca193bcbf7fab1ce782e627c818f5744a534284"
COMPOSITION = "f854625dd52f38e6198d8a2a9327b46a26dc50f5b6f59202183786d9c493e90a"
REGISTER = "e6dc4ee9af3504a754e4af4d08a6930890cfd79e505a7028da620c0e1986193b"
ADJACENT = "20201cc85a2ba1db1a59921253e30dae8451b5339d139b04fad8b7159734a85d"
WORKER = Path(__file__).with_name("membership_reader.py")


def judge(content, replies):
    counts = Counter()
    scores = []
    for i, (row, (decision, accepted)) in enumerate(zip(content, replies, strict=True)):
        if row["label"] not in ("clear", "unsafe") or type(accepted) is not bool:
            raise ValueError("Missing independent membership assessment")
        if decision not in ("unknown", "ambiguous", "rejected", "match", "excluded"):
            raise ValueError("Unexpected conclusion")
        key = row["label"]
        counts[key] += 1
        counts[key + "_match"] += decision == "match"
        counts[key + "_training"] += accepted
        counts[key + "_all_rejected"] += decision in ("ambiguous", "rejected")
        scores.append(dict(i=i, decision=decision, admitted=accepted))
    return dict(totals=counts, scores=scores)


def study(source, out, versions):
    data = source.read_bytes()
    digest = sha256(data).hexdigest()
    if digest not in (PANEL, RETEST, EXTERNAL, FOURTH, OUTLINE, CHALLENGE, COMPOSITION, REGISTER, ADJACENT):
        raise ValueError("Mismatched task panel")
    inputs = [json.loads(line) for line in data.splitlines()]
    observations = [
        [
            f"Find all {r['target']} with a width of at least 10 cm.",
            r["name"],
            r["text"],
            r["target"],
            "Width",
            "16 cm",
        ]
        + ([r["heading"], r["notes"]] if digest == OUTLINE else [])
        for r in inputs
    ]
    header = dict(
        dataset=digest,
        worker=sha256(WORKER.read_bytes()).hexdigest(),
        revisions=versions,
        grader=sha256(Path(__file__).read_bytes()).hexdigest(),
    )
    out.mkdir(exist_ok=False, parents=True)
    (out / "source.json").write_bytes(encoded(header))
    for i, sha in enumerate(versions):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            tree = sandbox.checkout(path, sha)
            process = subprocess.run(
                [sys.executable, "-IB", str(WORKER), tmp],
                env=dict(
                    HOME=tmp,
                    PATH=os.defpath,
                    ADBOT_API_KEYS=secrets.token_hex(20),
                    ADBOT_DATABASE_URL="sqlite:///:memory:",
                ),
                cwd=path,
                input=encoded(observations),
                stdout=subprocess.PIPE,
                check=True,
                timeout=120,
            )
            result = judge(inputs, json.loads(process.stdout))
            print(i, sha, tree, result["totals"], flush=True)
            (out / f"{i}.json").write_bytes(
                encoded(dict(revision=sha, tree=tree, **result))
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("version", nargs="+")
    args = parser.parse_args()
    study(args.source, args.out, args.version)
