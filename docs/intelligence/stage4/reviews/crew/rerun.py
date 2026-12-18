"""Replay selected public controls on a specified revision without touching its working tree."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from audit import archive, evaluate  # noqa: E402

SUITES = (
    "direct", "followup", "scheduling", "capacity", "interruptions", "cleanup", "joining", "waiting", "handoff", "aliases", "fields", "labels",
    "dimensions", "owners", "identities", "subjects", "properties", "cross", "units", "basis", "rates", "cycles", "formats", "format-worker",
    "retained", "dynamic", "observed", "literal", "passage", "browser", "alias-browser",
)


def resolve(revision):
    return subprocess.check_output(["git", "rev-parse", "--verify", "--end-of-options",
                                    revision + "^{commit}"], text=True).strip()


def export(revision, path):
    with tempfile.TemporaryFile() as stream:
        subprocess.run(["git", "archive", revision, "backend", "scripts/benchmark_stage4_coordination.py"],
                       stdout=stream, check=True)
        stream.seek(0)
        with tarfile.open(fileobj=stream) as source:
            source.extractall(path, filter="data")


def collect(command, directory, file):
    if file.exists():
        raise FileExistsError(file)
    output = subprocess.check_output([sys.executable, "-I", *command], cwd=directory)
    output = archive(json.loads(output))
    file.write_bytes(output)
    score = evaluate(file)
    return {"sha256": sha256(output).hexdigest(), "score": score}


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument("revision")
    parser.add_argument("out", type=Path)
    parser.add_argument("--run", choices=SUITES, nargs="+", default=["direct", "followup"])
    parser.add_argument("--resume-from")
    parser.add_argument("--passage-from")
    parser.add_argument("--format-from")
    args = parser.parse_args()
    for key in list(os.environ):
        if key.startswith("ADBOT_"):
            os.environ.pop(key)
    revision = resolve(args.revision)
    args.out.mkdir(exist_ok=False, parents=True)
    manifest = {"revision": revision, "python": platform.python_version(), "runs": {}}
    with tempfile.TemporaryDirectory(prefix="review-crew-") as folder:
        root = Path(folder)
        export(revision, root)
        for item in dict.fromkeys(args.run):
            file = args.out / (revision[:7] + ("" if item == "direct" else "-" + item) + ".json")
            script = HERE / (item.replace("-", "_") + ".py")
            if item == "direct":
                script = HERE / "probe.py"
            elif item == "followup":
                script = root / "probe.py"
                shutil.copyfile(HERE / "probe.py", script)
                shutil.copyfile(HERE / "followup.tsv", root / "cases.tsv")
            manifest["runs"][item] = collect([script], root, file)
        for value, dossier in ((args.resume_from, ""), (args.passage_from, "passage"), (args.format_from, "format")):
            if value:
                previous = resolve(value)
                suffix = "-" + dossier if dossier else ""
                file = args.out / (previous[:7] + "-to-" + revision[:7] + suffix + ".json")
                command = [HERE / "resume.py", previous, revision]
                if dossier:
                    command.append(dossier)
                key = "resume_" + dossier if dossier else "resume"
                manifest["runs"][key] = collect(command, Path.cwd(), file)
    (args.out / "report.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    run()
