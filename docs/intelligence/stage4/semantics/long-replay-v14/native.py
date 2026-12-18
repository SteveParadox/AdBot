"""Run the archived installed-model diagnostic, or a public follow-up with identical limits."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
P = runpy.run_path(str(HERE / "prepare.py"))
TARGETS = {v["POLICY"][0]: v["REVISION"] for v in (P["previous"](), P)}
PRIOR = P["PRIOR"]
ORIGINAL = "cfc8fd9b95b1981d4dbbf297c2d28e066a54e25e39263139a608bd2a15521282"
CHALLENGE = "480d73ddbd574cfc72eb1baae40b285000307f9acbef901e62d7259bc63ffff6"


def source(challenge):
    script = HERE / "challenge.py" if challenge else PRIOR / "native_probe.py"
    cases = runpy.run_path(str(script))["inputs"]
    items = list(cases())
    digest = sha256(json.dumps(items, sort_keys=True).encode()).hexdigest()
    if digest != (CHALLENGE if challenge else ORIGINAL):
        raise ValueError("inputs changed")
    return cases


def invoke(backend, challenge):
    probe = runpy.run_path(str(PRIOR / "native_probe.py"))["invoke"]
    # The historical diagnostic enforces revision, Git cleanliness and resource caps.
    # Supply the pinned application revisions and the selected immutable inputs.
    probe.__globals__.update(BASELINES=TARGETS, inputs=source(challenge))
    results = probe(backend)
    if results["input_sha256"] != (CHALLENGE if challenge else ORIGINAL):
        raise ValueError("wrong diagnostic")
    return results


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("backend", type=Path)
    parser.add_argument("--challenge", action="store_true")
    args = parser.parse_args()
    print(json.dumps(invoke(args.backend, args.challenge), separators=(",", ":"), allow_nan=False))
