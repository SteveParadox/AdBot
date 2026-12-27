"""Offline phase 2 proposal diagnostics. This process never opens answer keys."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import resource
import signal
import sys
from time import perf_counter, process_time
from unicodedata import normalize

REVISION = "a150876415327c80daeff35ca6f68f5ed8cf5c24"
BUNDLE = "membership-v1-596d35055680d64f"
MODEL = "cross-encoder/nli-deberta-v3-xsmall"
PHASE1 = "9ca4a939db0e52b5004cf7460bd0c9fd066024b1"
COMPILER = {
    "__init__.py": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "agent/__init__.py": "410b0ebca13b2123abd3b0ef724108008a3ae5baf470ad5d6ce4a5244d338960",
    "agent/adaptive/__init__.py": "6f9eb87d879424df0223a558e66d29035c3b565843a0d40cab76190b2942ead6",
    "agent/adaptive/logic.py": "57505e1ff480cfb8198c5bd8db8087e6c1263e3ba93680ea98ab3c1c4b957eab",
    "agent/adaptive/language.py": "c86ac740f0abdefac92123c4fd2037f94b8f052dc441a520b726ae22a15da84e",
    "agent/adaptive/quantities.py": "3f84733919ca34cb7e287232f1541ab1ad069feae310f902157cc531cf7fd024",
    "agent/adaptive/requirements.py": "a0a05382a8806901f6ef002ad9edc041f94111c7002de80e84d61f172e41d74e",
    "agent/adaptive/parts.json": "1267415097fecddc1467627e7aec1de105c9f4ad0482cc9122020024fdd8c130",
}
PANELS = {
    "phase2": "340165b909c26ffd917bb3c747e19d982ead1f038da39f7afdc1fb9f83e18b32",
    "language": "ced49a77836d86b2483985de4743f707d0f4b0f16112dc805b6e2472c955a035",
}
ASSETS = {
    "tokenizer.json": "5124ef2ead1a10a717703bc436de7f353da76d6340e4587719b42b1693707964",
    "model_quint8_avx2.onnx": "21b14751a95520953bfcc607ceeb617de7cbeaeb6d60f4c8966716c743985337",
}
ARMS = (
    "request",
    "scoped",
    "direct_only",
    "linked",
    "first",
    "clauses",
    "observations",
)
GUARDS = {"linked", "clauses", "observations"}
LINKED = GUARDS | {"first"}
LABELS = ("nonmatch", "match", "unknown")  # id2label in the pinned config.json
BOOT = perf_counter()


def digest(path):
    with path.open("rb") as file:
        state = sha256()
        while block := file.read(1 << 20):
            state.update(block)
        return state.hexdigest()


def verify(path, expected):
    if path.is_symlink() or not path.is_file() or digest(path) != expected:
        raise ValueError(f"Unpinned artifact {path.name}")


def output(row):
    return (
        json.dumps(row, separators=(",", ":"), sort_keys=True, allow_nan=False) + "\n"
    )


def folded(name):
    return " ".join(normalize("NFC", name).split()).casefold()


def attribution(row, passage):
    name = folded(row["entity"])
    if not name:
        return "unlinked"
    if folded(passage["subject"]) == name:
        return "direct"
    if re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", folded(passage["text"])):
        return "named"
    return "unlinked"


def retrieve(row, arm):
    passages = row["passages"][:1] if arm == "first" else row["passages"]
    if arm == "direct_only":
        return [p for p in passages if attribution(row, p) == "direct"]
    if arm in LINKED:
        return [p for p in passages if attribution(row, p) != "unlinked"]
    return passages


def span(graph):
    required = [n for n in graph.nodes if n.role == "mandatory"]
    return min(n.start for n in required), max(n.end for n in required)


def plan(row, graph, arm, selected):
    if not selected or (arm != "request" and graph is None):
        return []
    if arm == "request":
        targets = [(None, row["objective"])]
    else:
        entity = row["entity"]
        first, last = span(graph)
        if arm in ("clauses", "observations"):
            targets = [(i, f"{entity}: {graph.nodes[i].text}") for i in graph.atoms]
        else:
            targets = [(None, f"{entity}: {row['objective'][first:last]}")]
    contexts = [[p] for p in selected] if arm == "observations" else [selected]
    pairs = []
    for part in contexts:
        premise = "\n".join(f"{p['subject']}: {p['text']}" for p in part)
        for index, hypothesis in targets:
            pairs.append((index, [p["id"] for p in part], premise, hypothesis))
    return pairs


class CrossEncoder:
    def __init__(self, assets):
        import numpy as np
        import onnxruntime as ort
        import tokenizers

        self.np = np
        self.tokenizer = tokenizers.Tokenizer.from_file(str(assets / "tokenizer.json"))
        if self.tokenizer.truncation or self.tokenizer.padding:
            raise ValueError("Unexpected tokenizer behavior")
        self.tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        options.enable_cpu_mem_arena = False
        self.session = ort.InferenceSession(
            str(assets / "model_quint8_avx2.onnx"),
            options,
            providers=["CPUExecutionProvider"],
        )
        if self.session.get_providers() != ["CPUExecutionProvider"]:
            raise ValueError("Unexpected inference provider")
        self.versions = {
            "numpy": np.__version__,
            "onnxruntime": ort.__version__,
            "tokenizers": tokenizers.__version__,
        }

    def run(self, pairs):
        np = self.np
        if len(pairs) > 32:
            raise ValueError("Pair limit")
        chunks = []
        tokens = padded = 0
        for i in range(0, len(pairs), 8):
            encoded = self.tokenizer.encode_batch(
                [(p, h) for _, _, p, h in pairs[i : i + 8]]
            )
            ids = np.asarray([e.ids for e in encoded], dtype=np.int64)
            mask = np.asarray([e.attention_mask for e in encoded], dtype=np.int64)
            tokens += int(mask.sum())
            padded += int(ids.size)
            if ids.shape[1] > 256 or padded > 16384:
                raise ValueError("Token limit")
            chunks.append({"input_ids": ids, "attention_mask": mask})
        scores = []
        for chunk in chunks:
            values = self.session.run(["logits"], chunk)[0].astype(np.float64)
            if (
                values.shape != (len(chunk["input_ids"]), 3)
                or not np.isfinite(values).all()
            ):
                raise ValueError("Malformed classification output")
            stable = np.exp(values - values.max(axis=1, keepdims=True))
            scores.extend((stable / stable.sum(axis=1, keepdims=True)).tolist())
        results = [
            {"atom": i, "refs": refs, "prob": [round(v, 8) for v in prob]}
            for (i, refs, _, _), prob in zip(pairs, scores, strict=True)
        ]
        use = {
            "calls": len(chunks),
            "pairs": len(pairs),
            "tokens": tokens,
            "padded_tokens": padded,
        }
        return results, use


def decide(graph, arm, predictions, floor):
    from app.agent.adaptive.logic import Status, resolve

    if not predictions:
        return {"proposal": "unknown", "decision": "unknown", "refs": []}
    status = (Status.CONTRADICTED, Status.SUPPORTED, Status.UNKNOWN)
    references = set()
    votes = {}
    for item in predictions:
        scores = item["prob"]
        vote = (
            status[scores.index(max(scores))]
            if max(scores) >= floor
            else Status.UNKNOWN
        )
        votes.setdefault(item["atom"], set())
        if vote != Status.UNKNOWN:
            references.update(item["refs"])
            votes[item["atom"]].add(vote)
    values = {
        atom: (
            Status.CONFLICT
            if len(possible) > 1
            else next(iter(possible), Status.UNKNOWN)
        )
        for atom, possible in votes.items()
    }
    if None in values:
        raw = values[None]
    else:
        raw = resolve(graph, values, check_scope=False)
    checked = Status.UNKNOWN if arm != "request" and graph.clarification else raw
    name = {Status.CONTRADICTED: "nonmatch", Status.SUPPORTED: "match"}
    return {
        "proposal": name.get(raw, "unknown"),
        "decision": name.get(checked, "unknown"),
        "conflicts": [i for i, vote in values.items() if vote == Status.CONFLICT],
        "refs": sorted(references),
    }


def execute(row, model):
    from app.agent.adaptive.requirements import compile_request

    signal.alarm(180)
    tic = perf_counter()
    try:
        graph = compile_request(row["objective"])
    except ValueError:
        graph = None
    elapsed = perf_counter() - tic
    result = {
        "id": row["id"],
        "input_sha256": sha256(output(row).encode()).hexdigest(),
        "compiler_s": elapsed,
        "scope": None if graph is None else graph.identity,
        "clarification": None if graph is None else bool(graph.clarification),
        "mandatory_interval": None if graph is None else span(graph),
        "atoms": {}
        if graph is None
        else {str(i): graph.nodes[i].identifier for i in graph.atoms},
        "attribution": {p["id"]: attribution(row, p) for p in row["passages"]},
        "arms": {},
    }
    for arm in ARMS:
        start, cpu = perf_counter(), process_time()
        selected = retrieve(row, arm)
        pairs = plan(row, graph, arm, selected)
        scores, usage = model.run(pairs)
        decision = decide(graph, arm, scores, 0)
        if arm in GUARDS:
            decision["guarded"] = decide(graph, arm, scores, 0.8)
        result["arms"][arm] = {
            **decision,
            "read": [p["id"] for p in selected],
            "scores": scores,
            "usage": {
                **usage,
                "cpu_s": process_time() - cpu,
                "wall_s": perf_counter() - start,
            },
        }
    signal.alarm(0)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--prefix", type=Path, default=Path(sys.prefix))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    for name in (
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
    ):
        os.environ[name] = "1"
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    os.sched_setaffinity(0, {max(os.sched_getaffinity(0))})
    resource.setrlimit(resource.RLIMIT_AS, (1_500_000_000, 1_500_000_000))
    args.out.mkdir(parents=True, exist_ok=False)
    assets = args.prefix / "share" / "adbot" / BUNDLE / REVISION
    verify(assets.parent / "installed", sha256(b"").hexdigest())
    checks = {assets / k: v for k, v in ASSETS.items()}
    checks.update({args.root / "backend" / "app" / k: v for k, v in COMPILER.items()})
    public = args.root / "scripts/adbot_gym4/adaptive/public"
    checks.update({public / k / "inputs.jsonl": v for k, v in PANELS.items()})
    source = Path(__file__)
    protocol = source.with_name("protocol.md")
    checks.update({path: digest(path) for path in (source, protocol)})
    for path, expected in checks.items():
        verify(path, expected)
    sys.path.insert(0, str(args.root / "backend"))
    import pydantic
    from app.agent.adaptive import requirements

    if not Path(requirements.__file__).samefile(
        args.root / "backend/app/agent/adaptive/requirements.py"
    ):
        raise ValueError("Mismatched phase 1 import")
    load = perf_counter()
    model = CrossEncoder(assets)
    ready = perf_counter()
    meta = {
        "compiler_revision": PHASE1,
        "compiler_sha256": COMPILER,
        "inputs_sha256": PANELS,
        "prediction_script_sha256": checks[source],
        "protocol_sha256": checks[protocol],
        "asset_sha256": ASSETS,
        "model": MODEL,
        "revision": REVISION,
        "bundle": BUNDLE,
        "label_order": LABELS,
        "guard_floor": 0.8,
        "version": {
            **model.versions,
            "python": sys.version,
            "pydantic": pydantic.__version__,
        },
        "cpu_affinity": sorted(os.sched_getaffinity(0)),
        "cpu_model": next(
            line.split(":", 1)[1].strip()
            for line in Path("/proc/cpuinfo").read_text().splitlines()
            if line.startswith("model name")
        ),
        "load_s": ready - load,
        "setup_including_load_s": ready - BOOT,
        "prediction_sha256": {},
    }
    for panel in PANELS:
        target = args.out / f"{panel}.jsonl"
        with (
            target.open("x") as handle,
            (public / panel / "inputs.jsonl").open() as rows,
        ):
            for n, line in enumerate(rows, 1):
                handle.write(output(execute(json.loads(line), model)))
                handle.flush()
                if n % 25 == 0:
                    print(panel, n, round(perf_counter() - ready, 2), flush=True)
        meta["prediction_sha256"][panel] = digest(target)
    for path, expected in checks.items():
        verify(path, expected)
    meta["elapsed_s"] = perf_counter() - BOOT
    meta["cpu_s"] = process_time()
    meta["peak_rss_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    (args.out / "frozen.json").write_text(output(meta))
    print(meta["elapsed_s"], meta["peak_rss_kib"])


if __name__ == "__main__":
    main()
