"""Launch an archived worker on loopback against frozen public long-horizon tasks."""
import argparse
from dataclasses import asdict
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import os

if __package__:
    from .corpus import corpus, grade, render
else:
    from corpus import corpus, grade, render

HERE = Path(__file__).resolve().parent


def digest(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def manifest():
    return {"version": 1, "corpus_sha256": hashlib.sha256((HERE / "corpus.py").read_bytes()).hexdigest(),
            "tasks": {task.name: digest([asdict(task), render(task)]) for task in corpus()}}


def evaluate(task, revision, *, worktree=False, debug=False, stream=None, grade_case=grade):
    requests = []
    pages = render(task)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append((self.command, self.path))
            status, data = pages.get(self.path, (404, ""))
            if stream and self.path in pages:
                turn = requests.count(("GET", self.path))
                status, data = stream[0 if turn <= 1 else 1][self.path]
            if self.path == "/robots.txt":
                status, data = 200, "User-agent: *\nAllow: /\n"
            self.send_response(status if self.command == "GET" else 405)
            self.send_header("Content-type", "text/plain" if self.path == "/robots.txt" else "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(data.encode())

        do_POST = do_PUT = do_DELETE = do_PATCH = do_HEAD = do_GET

        def log_message(self, *unused):
            pass

    with TemporaryDirectory() as directory, ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            env = {k: os.environ[k] for k in (
                "PATH", "LD_LIBRARY_PATH", "XDG_DATA_DIRS", "LANG", "PLAYWRIGHT_BROWSERS_PATH",
                "PLAYWRIGHT_SKIP_VALIDATE_HOST_REQUIREMENTS",
            ) if k in os.environ}
            env.update(HOME=directory, XDG_CACHE_HOME=directory, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
            if worktree:
                shutil.copytree("backend/app", Path(directory) / "app", ignore=shutil.ignore_patterns("__pycache__"))
            else:
                data = subprocess.check_output(["git", "archive", revision + ":backend", "app"])
                subprocess.run(["tar", "-xf", "-"], cwd=directory, input=data, check=True)
            shutil.copyfile(HERE / "worker.py", Path(directory) / "worker.py")
            message = dict(port=server.server_address[1], objective=task.objective, criteria=task.criteria, fault=task.fault)
            process = subprocess.run([sys.executable, "-I", "worker.py"], input=json.dumps(message), capture_output=True,
                                     cwd=directory, text=True, timeout=200, env=env)
            if process.returncode:
                print(process.stderr[-1200:], file=sys.stderr)
                raise RuntimeError("Worker failed before grading")
            output = json.loads(process.stdout.splitlines()[-1])
            if debug:
                print(output.get("steps"), output.get("error_message"), output.get("reason"), file=sys.stderr)
        finally:
            server.shutdown()
            thread.join()
    results = grade_case(task, output, requests)
    response = output.pop("result", None)
    return dict(task=task.name, **output, **results, requests=requests, result_sha256=digest(response))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--rev", required=True, help="A commit with backend/app, or WORKTREE for diagnostics only.")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--task", action="append")
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()
    assert manifest() == json.loads((HERE / "manifest.json").read_text())
    assert not set(args.task or ()) - set(manifest()["tasks"])
    local = args.rev == "WORKTREE"
    rev = args.rev if local else subprocess.check_output(
        ["git", "rev-parse", "--verify", args.rev + "^{commit}"], text=True).strip()
    report = {"revision": rev, "python": platform.python_version(), "manifest": manifest(), "trials": []}
    for task in corpus():
        if args.task and task.name not in args.task:
            continue
        result = evaluate(task, rev, worktree=local, debug=args.debug)
        print(task.name, result["status"], result["passed"], result["matching_rows"], flush=True)
        report["trials"].append(result)
        args.out.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
