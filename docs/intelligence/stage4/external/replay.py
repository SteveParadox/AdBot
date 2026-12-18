"""Recreate the public run with a reviewed local commit. Extraction is the default."""

import io
import json
import os
import subprocess
import sys
import tarfile
import time
from argparse import ArgumentParser
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def prepare(repository, revision, folder):
    """Do not inherit either the development database or the checkout's .env."""
    git = ["git", "-C", str(repository)]
    sha = subprocess.check_output(
        [*git, "rev-parse", "--verify", "--end-of-options", revision + "^{commit}"],
        text=True,
    ).strip()
    if revision != sha:
        raise SystemExit("Supply the full reviewed commit SHA")
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    snapshot = subprocess.check_output([*git, "archive", sha, "backend/app"])
    with tarfile.open(fileobj=io.BytesIO(snapshot)) as archive:
        if any(not (entry.isfile() or entry.isdir()) for entry in archive):
            raise SystemExit("Unexpected link in snapshot")
        archive.extractall(folder, filter="data")
    (folder / "revision").write_text(sha + "\n")
    tasks = [
        {k: task[k] for k in ("case", "objective", "batch", "urls")}
        for task in read(HERE / "protocol.json")
    ]
    (folder / "requests.json").write_text(json.dumps(tasks))


def run(folder, file, *args, free=False):
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith("ADBOT_")
        or k in {"ADBOT_OUTBOUND_PROXY_CONFIG_PATH", "ADBOT_OUTBOUND_PROXY_ENABLED"}
    }
    if free:
        env["ADBOT_GROQ_API_KEY"] = os.environ["ADBOT_GROQ_API_KEY"]
    env["BENCHMARK_ACCESS"] = "confirmed-free" if free else "public"
    # Only status codes and final grades are public, including on failure.
    command = [sys.executable, "-I", str(HERE / "harness" / file), *args]
    result = subprocess.run(
        command,
        cwd=folder,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if result.returncode:
        raise SystemExit(
            f"{file} returned {result.returncode}. Keep the incomplete run private."
        )


def controls(folder, trial):
    run(folder, "source.py", trial)
    run(folder, "docs_source.py", trial)
    originals = read(HERE / "runs" / "main" / "extraction-grades.json")["inputs"]
    pages = read(folder / f"source{trial}.json")
    pages["docs"] = read(folder / f"docs{trial}.json")
    if pages.keys() != originals.keys():
        raise SystemExit("The reference set changed")
    urls = {}
    for label, source in pages.items():

        def signature(row):
            return [
                (e["url"], e["status"], e["sha256"]) for e in row.get("pages", [row])
            ]

        if signature(source) != signature(originals[label]):
            raise SystemExit(
                f"New source snapshot for {label}. Revalidate separately before comparing."
            )
        if "pages" in source:
            urls[label] = {"pages": [{"url": page["url"]} for page in source["pages"]]}
    (folder / "urls.json").write_text(json.dumps(urls))


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--repository", type=Path, default=HERE.parents[3])
    parser.add_argument("--revision", required=True)
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="New private working directory outside the repository",
    )
    parser.add_argument("--allow-public-sites", action="store_true", required=True)
    parser.add_argument(
        "--free-plan-confirmed",
        action="store_true",
        help="Also run the four Groq batches",
    )
    args = parser.parse_args()
    os.umask(0o077)
    folder = args.output.resolve()
    if not __debug__ or folder.is_relative_to(args.repository.resolve()):
        raise SystemExit(
            "Use a private external directory and keep Python assertions enabled"
        )
    if args.free_plan_confirmed and not os.getenv("ADBOT_GROQ_API_KEY"):
        raise SystemExit("Missing confirmed Free plan credential")
    prepare(args.repository, args.revision, folder)
    if args.free_plan_confirmed:
        run(folder, "verify_groq.py", free=True)
    controls(folder, "1")
    if args.free_plan_confirmed:
        for batch in range(1, 5):
            if batch == 4:
                time.sleep(64)
            run(folder, "verify_groq.py", free=True)
            run(folder, "worker.py", "answer", str(batch), free=True)
            trace = read(folder / f"agent{batch}.json")
            if any(case["stop"] for case in trace) or not any(
                case["calls"] for case in trace
            ):
                raise SystemExit(
                    "Batch stopped early. Retain incomplete results separately."
                )
            print("Finished batch", batch, flush=True)
    for collection in ("1", "docs"):
        run(folder, "worker.py", "extract", collection)
    controls(folder, "2")
    # Supply expected answers only after all agent processes have exited.
    (folder / "protocol.json").write_bytes((HERE / "protocol.json").read_bytes())
    run(folder, "grade.py")
    print(read(folder / "extraction-grades.json")["summary"]["all"])
    if args.free_plan_confirmed:
        print(read(folder / "new-grades.json")["groq_summary"])


if __name__ == "__main__":
    main()
