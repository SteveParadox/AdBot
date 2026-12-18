"""Run isolated diagnostic probes against a trusted AdBot backend containing app/."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from grade import grade, PANELS


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backend", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--panels", choices=PANELS, nargs="+")
    args = parser.parse_args()
    root = args.backend.resolve()
    if not (root / "app" / "worker.py").is_file():
        parser.error("Provide the backend directory")
    selected = args.panels or [p for p in PANELS if p != "handoff" or (root / "app/agent/effects.py").is_file()]
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    env = {k: v for k, v in os.environ.items() if k in {
        "HOME", "PATH", "PLAYWRIGHT_BROWSERS_PATH", "PLAYWRIGHT_SKIP_VALIDATE_HOST_REQUIREMENTS",
        "LD_LIBRARY_PATH", "LANG", "LC_ALL", "TZ", "XDG_DATA_DIRS", "XDG_RUNTIME_DIR",
    }}
    env.update(ADBOT_AI_PROVIDER="disabled", ADBOT_OFFLINE_SEMANTICS="disabled")
    for name in selected:
        script = Path(__file__).with_name(name + ".py")
        result = subprocess.run([sys.executable, "-IB", str(script), str(root)], env=env, timeout=300,
                                capture_output=True, text=True)
        if result.returncode:
            raise RuntimeError(f"{name} did not finish cleanly (exit {result.returncode})")
        (out / (name + ".jsonl")).write_text(result.stdout)
        if name == "actor":
            inbound = []
            for line in result.stderr.splitlines():
                if line.startswith('{"case":') and '"submitted_actor_matched":' in line:
                    entry = json.loads(line)
                    inbound.append(json.dumps({k: entry[k] for k in ("case", "submitted_actor_matched")}))
            (out / "inbound.jsonl").write_text("".join(line + "\n" for line in inbound))
        record = grade(out)[name]
        print(f"{name} {record['passed']}/{record['tested']}", flush=True)
    (out / "grades.json").write_text(json.dumps(grade(out), indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    run()

