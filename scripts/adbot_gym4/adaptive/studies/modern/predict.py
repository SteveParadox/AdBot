"""Isolated, read-only ModernBERT NLI intervention for pinned public development inputs."""

from __future__ import annotations

from argparse import ArgumentParser
from dataclasses import dataclass
from datetime import datetime, timezone
import importlib.util
import json
import os
from pathlib import Path
import platform
import resource
import sys
from time import process_time_ns, perf_counter_ns
import unicodedata

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from assets import EXPORT, EXPORT_AT, SOURCE, SOURCE_AT, SPECS, VARIANTS, digest, inputs  # noqa: E402

COMMIT = "9ca4a939db0e52b5004cf7460bd0c9fd066024b1"
PROTOCOL = "f814677512759eda46e7a76ae6883f017acbe949aa3ee32c47a5da4f2d418544"
COMPILER = {
    "__init__.py": "6f9eb87d879424df0223a558e66d29035c3b565843a0d40cab76190b2942ead6",
    "logic.py": "57505e1ff480cfb8198c5bd8db8087e6c1263e3ba93680ea98ab3c1c4b957eab",
    "language.py": "c86ac740f0abdefac92123c4fd2037f94b8f052dc441a520b726ae22a15da84e",
    "quantities.py": "3f84733919ca34cb7e287232f1541ab1ad069feae310f902157cc531cf7fd024",
    "requirements.py": "a0a05382a8806901f6ef002ad9edc041f94111c7002de80e84d61f172e41d74e",
    "parts.json": "1267415097fecddc1467627e7aec1de105c9f4ad0482cc9122020024fdd8c130",
}
SPLITS = {
    "phase2": (48, "340165b909c26ffd917bb3c747e19d982ead1f038da39f7afdc1fb9f83e18b32"),
    "language": (
        250,
        "ced49a77836d86b2483985de4743f707d0f4b0f16112dc805b6e2472c955a035",
    ),
}
METHODS = ("unfiltered", "first", "full", "scope", "atoms", "sources", "agreement")
LABELS = ("match", "unknown", "nonmatch")
CAP = 2_000_000_000


def guard():
    if sys.platform.startswith("linux"):
        events = Path("/sys/fs/cgroup/memory.events")
        if events.is_file():
            counts = dict(r.split() for r in events.read_text().splitlines())
            if int(counts.get("oom", 0)) > 0 or int(counts.get("oom_kill", 0)) > 0:
                raise SystemExit("Stop after memory exhaustion")
    if resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024 >= CAP:
        raise SystemExit("Process exceeded memory limit")


def setup():
    for key in (
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "OMP_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
        "VECLIB_MAXIMUM_THREADS",
        "RAYON_NUM_THREADS",
    ):
        os.environ[key] = "1"
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    if not sys.platform.startswith("linux"):
        raise SystemExit("The resource guard requires Linux")
    os.nice(19)
    old = resource.getrlimit(resource.RLIMIT_AS)[0]
    limit = CAP if old == resource.RLIM_INFINITY else min(old, CAP)
    resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    guard()


def time_pair():
    return (perf_counter_ns(), process_time_ns())


def elapsed(t):
    return {
        "wall_us": (perf_counter_ns() - t[0]) // 1000,
        "cpu_us": (process_time_ns() - t[1]) // 1000,
    }


def pin(root):
    if digest(HERE / "protocol.md") != PROTOCOL:
        raise ValueError("Unrecognized protocol")
    module = root / "backend/app/agent/adaptive"
    if any(digest(module / key) != value for key, value in COMPILER.items()):
        raise ValueError("Use the phase 1 worktree at " + COMMIT)
    if any(
        digest(panel_path(root, split)) != item[1] for split, item in SPLITS.items()
    ):
        raise ValueError("Changed public inputs")
    return {
        name: digest(HERE / name) for name in ("predict.py", "assets.py", "protocol.md")
    }


def panel_path(root, split):
    if split not in SPLITS:
        raise ValueError("Unregistered partition")
    return root / "scripts/adbot_gym4/adaptive/public" / split / "inputs.jsonl"


def compiler(root):
    module = root / "backend/app/agent/adaptive"
    spec = importlib.util.spec_from_file_location(
        "study_nli", module / "__init__.py", submodule_search_locations=[str(module)]
    )
    package = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = package
    spec.loader.exec_module(package)
    from study_nli import requirements, logic

    return requirements.compile_request, logic


def canonical(value):
    return unicodedata.normalize("NFC", " ".join(value.split()))


def render(item, indices):
    return "\n".join(item["passages"][i]["text"] for i in indices)


def attributed(item):
    name = canonical(item["entity"])
    return [
        i
        for i, p in enumerate(item["passages"])
        if name and canonical(p["subject"]) == name
    ]


class BudgetExceeded(Exception):
    pass


class Batch:
    def __init__(self, folder, variant):
        files = inputs(folder, variant)
        import numpy as np
        import onnxruntime as ort
        import tokenizers

        self.versions = {
            "numpy": np.__version__,
            "onnxruntime": ort.__version__,
            "tokenizers": tokenizers.__version__,
        }
        self.np = np
        self.tokenizer = tokenizers.Tokenizer.from_file(str(files["tokenizer"]))
        self.tokenizer.no_padding()
        self.tokenizer.no_truncation()
        self.pad = self.tokenizer.token_to_id("[PAD]")
        if type(self.pad) is not int:
            raise ValueError("Missing padding")
        cfg = ort.SessionOptions()
        cfg.intra_op_num_threads = cfg.inter_op_num_threads = 1
        cfg.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        cfg.enable_cpu_mem_arena = False
        cfg.enable_mem_pattern = False
        cfg.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self.session = ort.InferenceSession(
            str(files[variant]), cfg, providers=["CPUExecutionProvider"]
        )
        self.names = [node.name for node in self.session.get_inputs()]
        if (
            not {"input_ids", "attention_mask"}
            <= set(self.names)
            <= {"input_ids", "attention_mask", "token_type_ids"}
        ):
            raise ValueError("Unexpected graph inputs")
        if (
            self.session.get_providers() != ["CPUExecutionProvider"]
            or len(self.session.get_outputs()) != 1
        ):
            raise ValueError("Unexpected execution configuration")
        guard()

    def run(self, premise, hypotheses, available):
        guard()
        if (
            not 1 <= len(hypotheses) <= 32
            or not premise.strip()
            or not all(h.strip() for h in hypotheses)
        ):
            raise BudgetExceeded("Pair limit")
        np = self.np
        features = self.tokenizer.encode_batch([(premise, h) for h in hypotheses])
        size = max(len(f.ids) for f in features)
        padded = size * len(features)
        if size > 512 or padded > available:
            raise BudgetExceeded("Token limit")
        tokens = sum(len(f.ids) for f in features)

        def batch(key, pad):
            return np.asarray(
                [getattr(f, key) + [pad] * (size - len(f.ids)) for f in features],
                dtype=np.int64,
            )

        d = {
            "input_ids": batch("ids", self.pad),
            "attention_mask": batch("attention_mask", 0),
        }
        if "token_type_ids" in self.names:
            d["token_type_ids"] = batch("type_ids", 0)
        logits = self.session.run(None, d)[0]
        guard()
        if logits.shape != (len(features), 3) or not np.isfinite(logits).all():
            raise ValueError("Invalid output")
        return logits.tolist(), tokens, padded


@dataclass(frozen=True)
class Policy:
    method: str
    compile_request: object
    logic: object

    def judge(self, item, engine):
        if self.method == "agreement":
            raise ValueError("Agreement combines two saved predictions")
        begin = time_pair()
        fields = {"calls": 0, "pairs": 0, "tokens": 0, "padded": 0, "outputs": []}
        item_idx = list(range(len(item["passages"])))
        refs = item_idx if self.method == "unfiltered" else attributed(item)
        if self.method == "first":
            refs = refs[:1]

        def finalize(label, indices, *, reason, adverse=False):
            if (perf_counter_ns() - begin[0]) > 180_000_000_000:
                label, indices, adverse, reason = "error", [], False, "time"
            return dict(
                fields,
                **elapsed(begin),
                label=label,
                contradiction=adverse,
                evidence=sorted(set(indices)),
                reason=reason,
            )

        def pairs(indices, spans):
            if fields["calls"] >= 4 or perf_counter_ns() - begin[0] > 180_000_000_000:
                raise BudgetExceeded("Call or time limit")
            premise = render(item, indices)
            hypotheses = [item["objective"][a:b] for a, b in spans]
            logits, used, padded = engine.run(
                premise, hypotheses, 16384 - fields["padded"]
            )
            fields["calls"] += 1
            fields["pairs"] += len(hypotheses)
            fields["tokens"] += used
            fields["padded"] += padded
            fields["outputs"].append(dict(passages=indices, spans=spans, logits=logits))
            return [LABELS[max(range(3), key=logit.__getitem__)] for logit in logits]

        logic = self.logic
        status = logic.Status
        labels = {
            status.SUPPORTED: "match",
            status.CONTRADICTED: "nonmatch",
            status.UNKNOWN: "unknown",
            status.CONFLICT: "unknown",
        }
        try:
            objective = item["objective"]
            if self.method in ("scope", "atoms", "sources"):
                try:
                    spec = self.compile_request(objective)
                except ValueError:
                    return finalize("error", [], reason="compiler")
                fields["evaluator"] = spec.identity
                if spec.clarification:
                    return finalize("unknown", [], reason="clarify")
            if not refs:
                return finalize("unknown", [], reason="attribution")
            if self.method in ("unfiltered", "first", "full", "scope"):
                if self.method == "scope":
                    nodes = [node for node in spec.nodes if node.role == "mandatory"]
                    spans = [(min(n.start for n in nodes), max(n.end for n in nodes))]
                else:
                    spans = [(0, len(objective))]
                label = pairs(refs, spans)[0]
                return finalize(label, refs, reason="pair", adverse=label == "nonmatch")
            groups = [refs] if self.method == "atoms" else [[r] for r in refs]
            spans = [(spec.nodes[i].start, spec.nodes[i].end) for i in spec.atoms]
            votes = {i: set() for i in spec.atoms}
            cited = set()
            for indices in groups:
                labels_here = pairs(indices, spans)
                for i, label in zip(spec.atoms, labels_here, strict=True):
                    if label != "unknown":
                        votes[i].add(label)
                        cited.update(indices)

            def aggregate(parts):
                if len(parts) == 2:
                    return status.CONFLICT
                if "match" in parts:
                    return status.SUPPORTED
                return status.CONTRADICTED if "nonmatch" in parts else status.UNKNOWN

            values = {i: aggregate(parts) for i, parts in votes.items()}
            fields["states"] = {str(i): v.value for i, v in values.items()}
            label = logic.resolve(spec, values)
            return finalize(
                labels[label],
                refs if self.method == "atoms" else sorted(cited),
                reason="tree",
                adverse=label in (status.CONFLICT, status.CONTRADICTED),
            )
        except BudgetExceeded:
            return finalize("error", [], reason="budget")


def agreement(scope, atoms):
    same = scope["label"] == atoms["label"]
    result = {
        key: scope[key] + atoms[key]
        for key in ("calls", "pairs", "tokens", "padded", "wall_us", "cpu_us")
    }
    if (
        "error" in (scope["label"], atoms["label"])
        or result["padded"] > 16384
        or result["calls"] > 4
        or result["wall_us"] > 180_000_000
    ):
        return dict(
            result, label="error", contradiction=False, evidence=[], reason="upstream"
        )
    return dict(
        result,
        label=scope["label"] if same else "unknown",
        contradiction=same and scope["label"] == "nonmatch",
        evidence=scope["evidence"],
        reason="agree" if same else "disagree",
    )


def run(args):
    setup()
    root = args.root.resolve()
    pins = pin(root)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    t = time_pair()
    c = compiler(root)
    compilation = elapsed(t)
    t = time_pair()
    engine = Batch(args.assets, args.variant)
    cold = elapsed(t)
    print(args.variant, "cold", cold, flush=True)
    methods = {key: Policy(key, *c) for key in METHODS[:-1]}
    results = {}
    for split, (count, _) in SPLITS.items():
        path = out / (split + ".jsonl")
        cases = [
            json.loads(line)
            for line in panel_path(root, split).read_bytes().splitlines()
        ]
        if len(cases) != count or len({c["id"] for c in cases}) != count:
            raise ValueError("Input mismatch")
        t = time_pair()
        with path.open("x") as stream:
            for index, record in enumerate(cases, 1):
                guard()
                item = {k: record[k] for k in ("entity", "objective")}
                item["passages"] = [
                    {k: p[k] for k in ("text", "subject")} for p in record["passages"]
                ]
                forecasts = {
                    key: policy.judge(item, engine) for key, policy in methods.items()
                }
                forecasts["agreement"] = agreement(
                    forecasts["scope"], forecasts["atoms"]
                )
                stream.write(
                    json.dumps(
                        {"id": record["id"], "results": forecasts},
                        allow_nan=False,
                        separators=(",", ":"),
                    )
                    + "\n"
                )
                if index % 40 == 0 or index == count:
                    print(
                        args.variant,
                        split,
                        index,
                        elapsed(t),
                        resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                        flush=True,
                    )
        results[split] = dict(sha256=digest(path), count=len(cases), **elapsed(t))
    if pins != pin(root):
        raise ValueError("Code or input changed")
    inputs(args.assets, args.variant)
    guard()
    spec = {
        "compiler": COMMIT,
        "modules": COMPILER,
        "scripts": pins,
        "protocol": PROTOCOL,
        "inputs": SPLITS,
        "variant": args.variant,
        "model": EXPORT,
        "revision": EXPORT_AT,
        "source": SOURCE,
        "source_revision_inspected": SOURCE_AT,
        "assets": {k: SPECS[k] for k in (args.variant, "config", "tokenizer")},
        "results": results,
        "threads": 1,
        "provider": "CPUExecutionProvider",
        "calls_to_generators": 0,
        "generated_tokens": 0,
        "paid_inference": 0,
        "runtime": engine.versions,
        "system": platform.system(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "compile_load": compilation,
        "model_load": cold,
        "max_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "time": datetime.now(timezone.utc).isoformat(),
    }
    manifest = out / "freeze.json"
    manifest.write_text(json.dumps(spec, sort_keys=True, indent=2) + "\n")
    print(args.variant, "freeze", digest(manifest), flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("variant", choices=VARIANTS)
    parser.add_argument("assets", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--root", type=Path, required=True)
    run(parser.parse_args())
