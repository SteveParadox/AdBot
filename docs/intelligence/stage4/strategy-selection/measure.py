"""Reapply the architecture audit's syntax measures to two tracked revisions."""

import ast
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "reviews" / "architecture"))
from structure import measure  # noqa: E402

DIRECTORY = "backend/app/agent/"
FILES = ("runner.py", "read_proposals.py")
BEFORE = "4db47968f1772f3a88b1e572b2851cfc3a4a8531"
AFTER = "b2a88babe65ae283d718b0840b9ca7179d1104b6"


class Source(bytes):
    def read_bytes(self):
        return self


def git(*args):
    return subprocess.check_output(["git", *args])


def inventory(revision):
    present = set(git("ls-tree", "--name-only", revision + ":" + DIRECTORY.rstrip("/")).decode().splitlines())
    sources = {key: Source(git("show", f"{revision}:{DIRECTORY}{key}")) for key in FILES if key in present}
    metrics = {key: measure(value) for key, value in sources.items()}
    trees = {key: ast.parse(value) for key, value in sources.items()}
    method = "execute_routed_steps"
    runner = next(n for n in ast.walk(trees["runner.py"]) if isinstance(n, ast.AsyncFunctionDef) and n.name == method)
    sites = sorted(
        (n for n in ast.walk(runner) if isinstance(n, ast.Await)
         or isinstance(n, ast.Call) and getattr(n.func, "id", None) == "transaction"),
        key=lambda n: (n.lineno, n.col_offset),
    )
    return {
        "revision": revision,
        "files": {key: {k: data[k] for k in ("sha256", "physical_lines", "functions")}
                  for key, data in metrics.items()},
        "runner_method": next(row for row in metrics["runner.py"]["largest"] if row["name"] == method),
        "query_call_sites": {key: sum(isinstance(n, ast.Call) and getattr(n.func, "id", None) == "search_candidate"
                                      for n in ast.walk(tree)) for key, tree in trees.items()},
        "site_count": len(sites),
        "ordered_site_sha256": sha256(repr([ast.dump(n) for n in sites]).encode()).hexdigest(),
    }


if __name__ == "__main__":
    before, after = inventory(BEFORE), inventory(AFTER)
    assert before["ordered_site_sha256"] == after["ordered_site_sha256"]
    print(json.dumps({"python": sys.version.split()[0], "before": before, "after": after}, indent=2))
