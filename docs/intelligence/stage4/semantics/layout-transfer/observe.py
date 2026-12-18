"""No provider access. Run a frozen semantic policy on previously released development inputs."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "calibration-v4"))
import transfer  # noqa: E402

STYLES = (
    ("Our editors added {name} to the index in November. The entry has since been reviewed twice.", ""),
    ("", "Our editorial team updates these pages every week. The entry for {name} was last reviewed on Monday."),
    ("Our readers suggested {name} for this edition.", "We publish updates on the first day of each month."),
    ("An entry from the spring edition of the directory.", "The editors will update the profile of {name} next month."),
    ("Meet {name}. This listing appears in the latest collection.", "An expanded profile is planned for next year."),
    ("", "The editors first featured {name} in the summer. This page belongs to their annual review."),
)


def transform(row):
    name, description = row["name"], row["description"]
    key = sha256((name + "\x00" + description).encode()).digest()
    number = int.from_bytes(key[:4], "big") % len(STYLES)
    before, after = (s.format(name=name) for s in STYLES[number])
    if after and not description.rstrip().endswith((".", "!", "?")):
        description += "."
    return number, dict(row, description=" ".join(filter(None, (before, description, after))))


def inputs():
    for panel in transfer.ALL:
        for row, _ in transfer.cases(panel, transfer.NEWDEV):
            if row["operation"] == "semantic":
                assert "truth" not in row
                style, item = transform(row)
                yield panel, style, item


def run(backend, output):
    sys.path.insert(0, str(backend.resolve()))
    from app.agent import membership, offline_nli

    assert Path(membership.__file__).resolve().parents[2] == backend.resolve()
    assert os.environ["ADBOT_AI_PROVIDER"] == os.environ["ADBOT_AI_FALLBACK_PROVIDER"] == "disabled"
    assert os.environ["ADBOT_OFFLINE_SEMANTICS"] == "installed" and offline_nli.installed()
    with output.open("x", encoding="utf-8") as fp:
        for index, (panel, style, row) in enumerate(inputs()):
            if not index % 32:
                model = offline_nli.LocalInference(256, 180)
                print(panel, index, flush=True)
            signal, usage = transfer.replay.assess(membership, row, model)
            receipt = {
                "panel": panel, "style": style, "signal": signal, "usage": usage,
                "policy": membership.POLICY_VERSION, "asset": offline_nli.REVISION,
            }
            print(json.dumps(receipt, ensure_ascii=False, separators=(",", ":"), allow_nan=False), file=fp, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("backend", type=Path)
    parser.add_argument("output", type=Path)
    options = parser.parse_args()
    run(options.backend, options.output)
