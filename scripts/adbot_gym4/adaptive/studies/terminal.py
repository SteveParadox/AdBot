"""Explicit terminal-answer control for pinned, local GPT-OSS. No deliberation requested."""

import argparse
import json
from pathlib import Path
import time

import httpx

from ..control_report import control_report
from ..local import local_server
from ..model_control import PROMPT
from ..trial import HERE, project, canonical, parse, digest, RULES

HEADER = (
    "<|start|>system<|message|>You are ChatGPT, a large language model trained by OpenAI.\n"
    "Return only the final structured decision. No tools or external knowledge.\n"
    "<|end|><|start|>developer<|message|>"
)
FINAL = "<|end|><|start|>assistant<|channel|>final<|message|>"
GRAMMAR = r"""root ::= "{\"label\":\"" ("match" | "nonmatch" | "unknown") "\",\"evidence\":[" (number ("," number)*)? "]}"
number ::= "0" | [1-9] [0-9]?"""


def assess(client, case):
    observed = canonical(
        {
            "request": case["objective"],
            "entity": case["entity"],
            "passages": [
                [i, p["subject"], p["text"]] for i, p in enumerate(case["passages"])
            ],
        }
    ).decode()
    text = (
        HEADER
        + PROMPT
        + "<|end|><|start|>user<|message|>"
        + observed.replace("<", r"\u003c")
        + FINAL
    )
    started = time.monotonic_ns()
    item = {}
    try:
        response = (
            client.post(
                "/completion",
                json=dict(
                    prompt=text,
                    n_predict=96,
                    temperature=0,
                    seed=RULES["seed"],
                    cache_prompt=True,
                    grammar=GRAMMAR,
                    return_tokens=False,
                ),
            )
            .raise_for_status()
            .json()
        )
        item["usage"] = dict(
            prompt_tokens=response["tokens_evaluated"],
            completion_tokens=response["tokens_predicted"],
        )
        if response.get("stopped_limit") or response.get("truncated"):
            raise ValueError
        verdict = parse(response["content"].encode())
        cites = verdict["evidence"]
        if (
            set(verdict) != {"label", "evidence"}
            or verdict["label"] not in ("match", "nonmatch", "unknown")
            or not isinstance(cites, list)
            or len(set(cites)) != len(cites)
            or any(
                type(n) is not int or not 0 <= n < len(case["passages"]) for n in cites
            )
        ):
            raise ValueError
        item["actual"] = dict(**verdict, method="terminal_language_model")
    except (httpx.HTTPError, TypeError, ValueError, KeyError) as exc:
        item["error"] = type(exc).__name__
    item["elapsed_us"] = (time.monotonic_ns() - started) // 1000
    if item["elapsed_us"] > RULES["limits"]["semantic"]["seconds"] * 1_000_000:
        item.pop("actual", None)
        item["error"] = "deadline"
    return item


def main():
    from ..trace import OBJECTIVE, BACKGROUND

    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("server", "model", "out"):
        parser.add_argument("--" + flag, type=Path, required=True)
    args = parser.parse_args()
    splits = ("phase2", "phase3", "phase4")
    args.out.mkdir(exist_ok=False)
    log = args.out / "direct.jsonl"
    manifest = parse((HERE / "panels.json").read_bytes())
    with (
        local_server(args.server, args.model, threads=2, timeout=178) as (client, meta),
        log.open("x") as file,
    ):
        if meta["model"] != "ggml-org/gpt-oss-20b-GGUF":
            raise ValueError("Invalid model for this serialization")

        def emit(item):
            print(json.dumps(item), file=file, flush=True)

        emit(
            dict(
                **meta,
                seed=RULES["seed"],
                timeout_s=178,
                source=digest(Path(__file__).read_bytes()),
            )
        )
        context = []
        for full in (False, True):
            for claim in (
                "Aster is a thermal tool for controlled measurement.",
                "Aster is not a thermal tool. That function is discontinued.",
            ):
                text = BACKGROUND + claim if full else BACKGROUND[:240]
                result = assess(
                    client,
                    dict(
                        objective=OBJECTIVE,
                        entity="Aster",
                        passages=[dict(subject="Aster", text=text)],
                    ),
                )
                context.append(dict(full=full, chars=len(text), result=result))
                print(
                    "Context",
                    full,
                    len(text),
                    result.get("error") or result["actual"]["label"],
                    flush=True,
                )
        (args.out / "context.json").write_bytes(canonical(context))
        if all("error" in r["result"] for r in context):
            raise ValueError("No usable decisions in context check")
        for split in splits:
            source = (HERE / "public" / split / "inputs.jsonl").read_bytes()
            if digest(source) != manifest[split]["inputs"]:
                raise ValueError("Changed inputs")
            for i, line in enumerate(source.splitlines()):
                row = parse(line)
                emit(
                    dict(
                        split=split,
                        i=i,
                        id=row["id"],
                        result=assess(client, project(row)),
                    )
                )
    result = control_report(log, splits)
    (args.out / "summary.json").write_bytes(canonical(result))
    print(result["overall"]["correct"], result["overall"]["macro_f1"])


if __name__ == "__main__":
    main()
