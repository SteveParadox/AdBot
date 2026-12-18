"""Worker-level dependency check with two independent API success criteria."""

import argparse
from contextlib import chdir
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import collect  # noqa: E402
import transfer  # noqa: E402

propose = collect.simulated
web_job = collect.web_job
read = collect.read


def simulation(calls):
    normal = propose(calls)

    async def reply(self, kind, payload, schema, account, *args, **kwargs):
        if kind not in {"decide", "verify"}:
            return await normal(self, kind, payload, schema, account, *args, **kwargs)
        reservation = await account(80, 32, 0, True, {"provider": "local", "model": "simulation"})
        calls.append(kind)
        await account(80, 32, 0, False, reservation)
        if kind == "decide":
            claims = [
                {"text": row["quote"], "evidence_ids": [row["id"]]}
                for row in payload["session_memory"]["evidence"]
                if re.search(r"\d", row["quote"])
            ]
            return schema(
                decision="COMPLETE" if claims else "OBSERVE",
                claims=claims,
                observation="Review observed excerpts",
                reason="Test the available evidence",
                expected_result="Verification outcome",
                confidence=0.9,
            )
        ids = [row["id"] for row in payload["evidence"]]
        cited = {
            f"Claim {i}: {c['text']}": c["evidence_ids"] for i, c in enumerate(payload.get("claims", []), 1)
        }
        return schema(
            complete=bool(ids),
            explanation="Simulated endorsement",
            checks=[
                {"criterion": k, "met": bool(ids), "evidence_ids": cited.get(k, ids)}
                for k in payload["success_criteria"]
            ],
        )

    return reply


async def submit(client, site, server, case, calls):
    plan = []

    class ExplicitCriteria:
        def post(self, url, *, json):
            return client.post(url, json={**json, "success_criteria": case["criteria"]})

        def get(self, url):
            response = client.get(url).raise_for_status()
            state = response.json()["planning"]
            for node in state["plan"]["subtasks"]:
                plan.append(
                    {
                        k: node[k]
                        for k in (
                            "id",
                            "kind",
                            "parent_id",
                            "dependencies",
                            "criteria",
                            "status",
                            "actions",
                            "step_budget",
                        )
                    }
                    | {"citations": len(node["evidence_ids"])}
                )
            return response

    result = await web_job(ExplicitCriteria(), site, server, case, calls)
    return {**result, "plan": plan}


def run(revision):
    inputs = read("hierarchy-inputs.json")

    def fixtures(name):
        assert name == "transfer-inputs.json"
        return inputs

    source = subprocess.check_output(["git", "archive", revision, "backend/app"])
    with tempfile.TemporaryDirectory() as directory, chdir(directory):
        with tarfile.open(fileobj=io.BytesIO(source)) as archive:
            archive.extractall(directory, filter="data")
        collect.exercise(revision, Path("metadata.json"), [])
        with (
            patch.object(collect, "simulated", simulation),
            patch.object(collect, "web_job", submit),
            patch.object(collect, "read", fixtures),
        ):
            return transfer.run()


def grade(data):
    labels = read("expected-hierarchy.json")
    cases = {r["id"]: r for r in read("hierarchy-inputs.json")}
    assert labels.keys() == cases.keys() == data["hierarchy"].keys()
    for k, row in data["hierarchy"].items():
        branches = [n for n in row["plan"] if n["kind"] == "collect"]
        roots = [n["id"] for n in row["plan"] if n["kind"] == "research"]
        (barrier,) = (n for n in row["plan"] if n["kind"] == "verify")
        graph = (
            len(roots) == 1
            and len(branches) == 2
            and all(n["parent_id"] == roots[0] and n["dependencies"] == roots for n in branches)
            and sorted(n["criteria"] for n in branches) == sorted([c] for c in cases[k]["criteria"])
            and set(barrier["dependencies"]) == {n["id"] for n in branches}
        )
        bounded = len(row["steps"]) <= cases[k]["steps"] and all(
            n["actions"] <= n["step_budget"] <= cases[k]["steps"] for n in row["plan"]
        )
        if labels[k] is None:
            correct = (
                not row["complete"] and row["outcome"] != "verified" and barrier["status"] != "completed"
            )
        else:
            text = " ".join(c[0] for c in row["claims"])
            correct = (
                row["complete"]
                and row["outcome"] == "verified"
                and all(n["status"] == "completed" for n in row["plan"])
                and all(n["citations"] for n in branches)
                and all(claim in text for claim in labels[k])
                and all(sources == [["/", claim]] for claim, sources in row["claims"])
            )
        print(k, {"hierarchy": graph, "bounded": bounded, "objective": correct})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("revision")
    parser.add_argument("file", type=Path)
    parser.add_argument("--grade-only", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch("[a-f0-9]{40}", args.revision):
        raise ValueError("Use an exact commit SHA")
    digest = hashlib.sha256((HERE / "hierarchy-inputs.json").read_bytes()).hexdigest()
    if not args.grade_only:
        result = {"revision": args.revision, "inputs_sha256": digest, "hierarchy": run(args.revision)}
        args.file.write_text(json.dumps(result, indent=2) + "\n")
    stored = json.loads(args.file.read_bytes())
    assert stored["revision"] == args.revision and stored["inputs_sha256"] == digest
    grade(stored)
