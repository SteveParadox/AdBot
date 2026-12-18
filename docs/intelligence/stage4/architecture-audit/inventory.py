"""Compare pinned tracked Python sources. No application imports or model calls."""

import ast
from collections import deque
import hashlib
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
import tarfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "reviews" / "architecture"))
from structure import FILES, SCOPES, measure  # noqa: E402

VERSIONS = {
    "main": "ff02191853056399a96a5e8b033ed2bd6a4c2821",
    "integration": "de5d1b4dd3a431ebaa6f2ce8f0dd020c57926653",
    "pr40": "34c52433cf21b229e29bb53c5dc4f8d79dfbdbf9",
}
ROOT = "backend/app/"
INSPECT = (*FILES, "agent/interaction.py", "agent/effects.py", "agent/publication.py", "agent/deliverables.py",
           "agent/answer_scope.py", "agent/navigation.py", "agent/reports.py", "agent/outcomes.py",
           "cognition/skills/registry.py", "cognition/memory/service.py", "agent/membership_signals.py",
           "agent/offline_collection.py", "agent/offline_nli.py", "research/integrity.py", "research/coverage.py",
           "research/requirements.py", "provider_quota.py")
FUNCTION = (ast.FunctionDef, ast.AsyncFunctionDef)


class Blob(bytes):
    """Reuse the initial independent source metrics on bytes from each Git tree."""

    def read_bytes(self):
        return self


def git(*args):
    return subprocess.check_output(["git", *args])


def sources(rev):
    roots = [ROOT, "scripts/adbot_gym/"]
    if git("ls-tree", rev, "scripts/adbot_gym4"):
        roots.append("scripts/adbot_gym4/")
    with tarfile.open(fileobj=BytesIO(git("archive", "--format=tar", rev, *roots))) as archive:
        return {e.name: Blob(archive.extractfile(e).read()) for e in archive
                if e.isfile() and e.name.endswith(".py")}


def members(tree):
    def fingerprint(fn):
        return hashlib.sha256(ast.dump(fn, include_attributes=False).encode()).hexdigest()

    result = {}
    for node in tree.body:
        if isinstance(node, FUNCTION):
            result[node.name] = fingerprint(node)
        if isinstance(node, ast.ClassDef):
            for child in node.body:
                if isinstance(child, FUNCTION):
                    result[node.name + "." + child.name] = fingerprint(child)
    return result


def imports(path, tree, paths):
    """Possible import edges only. Includes lazy and conditional imports."""
    package = path.removesuffix(".py").split("/")[1:-1]
    edges = set()
    for node in ast.walk(tree):
        names = set()
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level > len(package):
                continue
            parts = package[:len(package) + 1 - node.level] if node.level else []
            if node.module:
                parts.extend(node.module.split("."))
            names.add(".".join(parts))
            names.update(".".join([*parts, alias.name]) for alias in node.names)
        for name in names:
            candidate = "backend/" + name.replace(".", "/")
            edges.update(key for key in (candidate + ".py", candidate + "/__init__.py")
                         if key in paths and key != path)
    return sorted(edges)


def reachable(graph):
    stack = deque([ROOT + "main.py", ROOT + "worker.py"])
    seen = set(stack)
    while stack:
        for child in graph[stack.popleft()]:
            if child not in seen:
                seen.add(child)
                stack.append(child)
    return seen


def version(revision):
    blobs = sources(revision)
    graph, signatures = {}, {}
    for key, data in blobs.items():
        if not key.startswith(ROOT):
            continue
        tree = ast.parse(data.decode("utf-8-sig"))
        graph[key] = imports(key, tree, blobs.keys())
        signatures[key] = members(tree)
    measured = {key: measure(data) for key, data in blobs.items()}
    files, groups = {}, {}
    for group in SCOPES:
        scoped = [m for name, m in measured.items() if name.startswith(group + "/")]
        groups[group] = {
            "files": len(scoped), "lines": sum(m["physical_lines"] for m in scoped),
            "functions": sum(m["functions"] for m in scoped),
            "functions_ge_200": sum(f["span"] >= 200 for m in scoped for f in m["largest"]),
        }
    for name in INSPECT:
        item = measured.get(ROOT + name)
        if item:
            files[name] = {"lines": item["physical_lines"], "functions": item["functions"],
                           "memory_keys": len(item["memory_keys"]),
                           "max_function": next(iter(item["largest"]), None)}
    section = {
        "revision": revision,
        "app_tree": git("rev-parse", revision + ":backend/app").decode().strip(),
        "groups": groups,
        "selected": files,
        "changed_outside_app": git("diff", "--name-only", VERSIONS["main"], revision, "--",
                                   "backend/alembic", "backend/migrations", "backend/requirements*.txt",
                                   "docker", "docker-compose.yml").decode().splitlines(),
    }
    return section, measured, signatures, reachable(graph)


def inspect():
    sections, hashes, functions, connected = {}, {}, {}, {}
    for alias, revision in VERSIONS.items():
        section, measures, signatures, active = version(revision)
        sections[alias] = section
        hashes[alias] = {k: d["sha256"] for k, d in measures.items() if k.startswith(ROOT)}
        functions[alias] = signatures
        connected[alias] = active
    edits = {}
    for alias in ("integration", "pr40"):
        added = set(hashes[alias]).difference(hashes["main"])
        changed = {path for path in hashes[alias] if hashes[alias][path] != hashes["main"].get(path)}
        edits[alias] = changed
        sections[alias]["new_runtime_sources"] = len(added)
        sections[alias]["new_without_static_import_path"] = sorted(added - connected[alias])
    overlap = {}
    for path in sorted(edits["integration"] & edits["pr40"]):
        base, new, proposed = [functions[v].get(path, {}) for v in VERSIONS]
        shared = set(base) | set(new) | set(proposed)
        overlap[path] = sorted(key for key in shared
                               if (base.get(key) != new.get(key) and base.get(key) != proposed.get(key)
                                   and new.get(key) != proposed.get(key)))
    return {"revisions": sections, "changed_in_both_with_divergent_function_bodies": overlap}


if __name__ == "__main__":
    print(json.dumps(inspect(), indent=2, sort_keys=True))
