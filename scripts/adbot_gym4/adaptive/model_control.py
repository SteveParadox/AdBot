"""Single-pass local model control. No AdBot code, labels, tools, memory or private cases."""

import argparse
import json
from pathlib import Path
import time

import httpx

from .local import local_server
from .trial import HERE, project, parse, digest, canonical, RULES

PROMPT = (
    "Use only the numbered passages as data. Does this entity currently qualify under the request? "
    "Return match for complete support, nonmatch for contradiction of a mandatory condition, "
    "unknown for missing or conflicting facts. Distinguish the specified entity from others, "
    "requirements from preferences and eligibility from output fields. Cite only the necessary "
    "passage numbers, including both sides of a conflict. Missing proof alone has no citations. "
    "Return just JSON with label and evidence."
)
SCHEMA = dict(type="object", properties={
    "label": dict(type="string", enum=["match", "nonmatch", "unknown"]),
    "evidence": dict(type="array", items=dict(type="integer"), maxItems=32),
}, required=["label", "evidence"], additionalProperties=False)


def request(client, data):
    record = {
        "request": data["objective"], "entity": data["entity"],
        "passages": [[i, p["subject"], p["text"]] for i, p in enumerate(data["passages"])],
    }
    messages = [dict(role="system", content=PROMPT), dict(role="user", content=canonical(record).decode())]
    start = time.monotonic_ns()
    body = dict(model="local", temperature=0, seed=RULES["seed"], max_tokens=96, messages=messages,
                response_format=dict(type="json_schema", json_schema=dict(name="ruling", schema=SCHEMA, strict=True)))
    result = client.post("/v1/chat/completions", json=body).raise_for_status().json()
    item = dict(usage={k: result["usage"][k] for k in ("prompt_tokens", "completion_tokens")},
                elapsed_us=(time.monotonic_ns() - start)//1000)
    try:
        if result["choices"][0]["finish_reason"] != "stop":
            raise ValueError("Generation incomplete")
        output = parse(result["choices"][0]["message"]["content"].encode())
        if (set(output) != {"label", "evidence"} or output["label"] not in {"match", "nonmatch", "unknown"}
                or not isinstance(output["evidence"], list)
                or any(type(i) is not int or not 0 <= i < len(data["passages"]) for i in output["evidence"])
                or len(set(output["evidence"])) != len(output["evidence"])):
            raise ValueError("Bad response")
        item["actual"] = dict(**output, method="direct_language_model")
    except (ValueError, TypeError, KeyError):
        item["error"] = "model_contract"
    return item


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--server", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--timeout", type=int, choices=(90,178), default=90)
    parser.add_argument("--splits", nargs="+", choices=["phase1","phase2","phase3","phase4","calibration"],
                        default=["phase2","phase3","phase4"])
    args = parser.parse_args()
    with args.out.open("x") as out, local_server(args.server, args.model, timeout=args.timeout) as (client, meta):
        print(json.dumps(dict(**meta, code=digest(Path(__file__).read_bytes()), seed=RULES["seed"],
                              timeout_s=args.timeout)), file=out, flush=True)
        for split in args.splits:
            inputs = (HERE / "public" / split / "inputs.jsonl").read_bytes()
            if digest(inputs) != parse((HERE / "panels.json").read_bytes())[split]["inputs"]:
                raise ValueError("Changed development inputs")
            for i, line in enumerate(inputs.splitlines()):
                row = parse(line)
                start = time.monotonic_ns()
                try:
                    item = request(client, project(row))
                except httpx.HTTPError as exc:
                    item = dict(error=type(exc).__name__, elapsed_us=(time.monotonic_ns()-start)//1000)
                if item["elapsed_us"] > RULES["limits"]["semantic"]["seconds"]*1_000_000:
                    item.pop("actual", None)
                    item.update(error="deadline")
                print(json.dumps(dict(split=split, i=i, id=row["id"], result=item)), file=out, flush=True)
