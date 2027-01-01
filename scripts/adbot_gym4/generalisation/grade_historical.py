"""Aggregate the original frozen independent panel from supplied records.

Run in the Gym checkout with the evaluation modules on PYTHONPATH.
Usage: python grade_historical.py PANELS RAW PARAMETERS PROTOCOL_MD OUT_JSON

PANELS must contain heldout.jsonl, transfer.jsonl and directions.jsonl.
RAW holds their concatenation as all.jsonl, features-input.json, feature
arrays, base.json, app.json and the three stack.py probe predictions.
PARAMETERS holds the learned parameters, small and stack JSON files.
PAIR_ASSETS points to the three pinned model directories. Inputs must
match the original protocol, including the historical backend trees.
"""

import json
import sys
import os
import hashlib
from types import SimpleNamespace
from pathlib import Path
from collections import defaultdict
import material
from material import records, payload, payload_digest, binding, MODEL_REVISIONS
from report import metrics, semantic, proportion


def aggregate(Q, F, parameters, protocol, destination):
    if not __debug__:
        raise ValueError("Validation requires assertions to be enabled")
    evaluator = Path(material.__file__).resolve().parent

    def sha(f):
        with f.open("rb") as fp:
            return hashlib.file_digest(fp, "sha256").hexdigest()

    def load(f):
        return json.loads(f.read_text())

    source = F / "all.jsonl"
    assert (
        source.read_bytes()
        == (Q / "heldout.jsonl").read_bytes() + (Q / "transfer.jsonl").read_bytes()
    )
    inputs = {
        f.stem: sha(f)
        for f in [
            Q / "heldout.jsonl",
            Q / "transfer.jsonl",
            Q / "directions.jsonl",
            source,
        ]
    }
    assert (
        inputs["heldout"]
        == "6bd5c4608db50283dd98dcb5ae8adceeedacd85e5499118a84b1580e2dc553df"
    )
    assert (
        inputs["transfer"]
        == "acd42fd96be35e329155d9f68bf294a1750d13c62c4540cde05726ccd7b5fc6d"
    )
    assert (
        inputs["directions"]
        == "26ee43439862a2875a41e2656e8f0582fb1a2d3323d133fd9cffee0fed6f1ae8"
    )
    items = records(source)
    assert len(items) == 350 and load(F / "features-input.json") == [
        payload(i) for i in items
    ]
    parts = {
        "primary": slice(0, 200),
        "supplement": slice(200, 350),
        "combined": slice(None),
    }
    directions = [
        json.loads(x) for x in (Q / "directions.jsonl").read_text().splitlines()
    ]
    assert len(directions) == 50
    keys = {x["id"]: i for i, x in enumerate(items)}
    assert sorted(keys[v] for d in directions for v in d.values()) == list(
        range(200, 350)
    )
    assert all(items[keys[v]]["truth"] == k for d in directions for k, v in d.items())
    uids = {
        dom: f"C{i:02}"
        for i, dom in enumerate(dict.fromkeys(x["domain"] for x in items), 1)
    }
    assert len(uids) == 50
    models = {}
    results = {}
    for arm in ["base", "app", "parameters", "small", "stack"]:
        if arm in ["base", "app"]:
            raw = load(F / (arm + ".json"))
            results[arm] = raw.pop("rows")
            assert (
                raw["ordered_payload_sha256"] == payload_digest(items)
                and not raw["backend_dirty"]
            )
            assert (
                raw["backend_tree"]
                == {
                    "base": "5eb119080589d58d6e9cd3a7cc790e4a79666311",
                    "app": "bd4fb27fe27e96a5e907f765260c2b6618007530",
                }[arm]
            )
            models[arm] = {
                k: raw[k]
                for k in [
                    "revision",
                    "backend_tree",
                    "backend_dirty",
                    "peak_kib",
                    "ordered_payload_sha256",
                ]
            }
        else:
            results[arm] = load(F / f"probe-{arm}.json")["rows"]
            models[arm] = {"parameters_sha256": sha(parameters / f"{arm}.json")}
    assets = {}
    for model, rev in MODEL_REVISIONS.items():
        f = Path(os.environ["PAIR_ASSETS"]) / rev
        data = (
            json.loads((F / "contextual.log").read_text().splitlines()[-1])
            if model == "modernbert"
            else load(F / f"{model}.json")
        )
        assert data["binding"] == binding(items, model)
        assets[model] = dict(
            binding=data["binding"],
            sha256={x.name: sha(x) for x in f.iterdir() if x.is_file()},
            resources={
                k: data[k]
                for k in ["cold_s", "warm_s", "cpu_s", "peak_kib", "calls", "tokens"]
            },
        )
    scores = {}
    statuses = {}
    for a, rows in results.items():
        ok = []
        for x, r in zip(items, rows, strict=True):
            case = SimpleNamespace(
                input=payload(x), answer=x["truth"], task="membership"
            )
            ok.append(
                semantic(
                    case, [{k: r[k] for k in ("prediction", "method", "evidence")}]
                )
            )
        statuses[a] = ok

    def prop(seq):
        seq = list(seq)
        return proportion(sum(seq), len(seq))

    def subgroup(x, y, z, ph):
        ix = [i for i, r in enumerate(x) if r["phenomenon"] == ph]
        true = sum(x[i]["truth"] == "nonmatch" for i in ix)
        proposed = sum(y[i]["prediction"] == "nonmatch" for i in ix)
        hits = sum(x[i]["truth"] == y[i]["prediction"] == "nonmatch" for i in ix)
        return dict(
            gym=prop(z[i] for i in ix),
            marked_nonmatch_gym=prop(z[i] for i in ix if x[i]["truth"] == "nonmatch"),
            nonmatch_recall=proportion(hits, true),
            nonmatch_precision=proportion(hits, proposed),
            nonmatch_f1=2 * hits / (true + proposed) if true else None,
        )

    def direct(rows, ok):
        obj = {}
        for a, b in [
            ("match", "nonmatch"),
            ("match", "unknown"),
            ("nonmatch", "unknown"),
        ]:
            pairs = [(keys[d[a]], keys[d[b]]) for d in directions]
            obj[a + "_to_" + b] = dict(
                changed=prop(
                    rows[i]["prediction"] != rows[j]["prediction"] for i, j in pairs
                ),
                correct_labels=prop(
                    rows[i]["prediction"] == a and rows[j]["prediction"] == b
                    for i, j in pairs
                ),
                correct_gym=prop(ok[i] and ok[j] for i, j in pairs),
            )
        obj["all_three_gym"] = prop(
            all(ok[keys[v]] for v in d.values()) for d in directions
        )
        return obj

    for part, s in parts.items():
        scores[part] = {}
        x = items[s]
        for arm, rows in results.items():
            y = rows[s]
            z = statuses[arm][s]
            out = metrics(x, y)
            assert out["gym"]["successes"] == sum(z)
            out["by_domain"] = {uids[k]: v for k, v in out["by_domain"].items()}
            out["annotated"] = {
                ph: subgroup(x, y, z, ph) for ph in ["attribution", "negation"]
            }
            out["label_accuracy"] = prop(
                r["prediction"] == q["truth"] for q, r in zip(x, y)
            )
            if part == "supplement":
                out["directional"] = direct(rows, statuses[arm])
            scores[part][arm] = out

    def compare(left, right, s):
        before = statuses[left][s]
        r = statuses[right][s]
        grouper = defaultdict(int)
        for x, a, b in zip(items[s], before, r):
            grouper[x["domain"]] += int(b) - int(a)
        return dict(
            gym_gains=sum(not a and b for a, b in zip(before, r)),
            gym_losses=sum(a and not b for a, b in zip(before, r)),
            domain_gains=sum(v > 0 for v in grouper.values()),
            domain_losses=sum(v < 0 for v in grouper.values()),
            domain_ties=sum(v == 0 for v in grouper.values()),
            label_changes=sum(
                a["prediction"] != b["prediction"]
                for a, b in zip(results[left][s], results[right][s])
            ),
        )

    paired = {
        part: {
            a + "_to_" + b: compare(a, b, s)
            for a, b in [("base", "app"), ("app", "parameters"), ("small", "stack")]
        }
        for part, s in parts.items()
    }
    manifest = dict(
        panel_sha256=inputs,
        ordered_payload_sha256={k: payload_digest(items[s]) for k, s in parts.items()},
        models=models,
        assets=assets,
        code_sha256={
            f.name: sha(f)
            for f in [
                *(
                    evaluator / f"{name}.py"
                    for name in [
                        "material",
                        "infer",
                        "prepare",
                        "signals",
                        "contextual",
                        "decision",
                        "stack",
                        "report",
                    ]
                ),
                protocol,
                Path("scripts/adbot_gym4/metrics.py"),
                Path("scripts/adbot_gym4/grade.py"),
            ]
        },
    )
    d = dict(manifest=manifest, paired=paired, **scores)
    encoded = json.dumps(
        d, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False
    )
    assert not any(
        x[k] in encoded
        for x in items
        for k in [
            "domain",
            "subject",
            "description",
            "id",
            "group",
            "name",
            "objective",
        ]
    )
    destination.write_text(encoded + "\n")


if __name__ == "__main__":
    aggregate(*map(Path, sys.argv[1:]))
