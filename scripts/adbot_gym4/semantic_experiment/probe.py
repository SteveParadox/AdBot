"""Isolated public AdBotGym4 diagnostic. Local CPU models only. See ablation-study.md."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
import random
import re
import resource
import secrets
import statistics
import subprocess
import sys
import tempfile
from time import monotonic, process_time
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
LABELS = ("match", "nonmatch", "unknown")
BASE = "f59cdf3ba6bd71792080c83c6219ed299bcbaf94"
DIGEST = "260a01156083c4ab37e2a62de4149d93fda345fd6ab79f74783c210eac1635db"


def panel():
    raw = (HERE / "diagnostic.tsv").read_bytes()
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError("Panel digest mismatch")
    rng = random.Random(8192)
    deck = []
    for n, line in enumerate(raw.decode().splitlines()):
        split, subject, claim, *examples = line.split("\t")
        for sample, answer in zip(examples, ("match", "match", "nonmatch", "nonmatch", "unknown"), strict=True):
            name = "Vendor " + str(rng.randrange(1000000))
            # A profile table can list the vendor and a linked business.
            # The linked business is a retrieval distractor with explicit provenance.
            parts = [
                ("owner", sample),
                ("owner", "Check the office address before visiting."),
                ("other", f"This listing {claim}."),
            ]
            rng.shuffle(parts)
            item = {
                "description": " ".join(("Other vendor: " if who == "other" else "") + text for who, text in parts),
                "subject": subject,
                "name": name,
                "operation": "semantic",
                "objective": f"List all {subject}.",
            }
            deck.append(
                SimpleNamespace(
                    answer=answer,
                    task="membership",
                    input=item,
                    parts=parts,
                    split=split,
                    query=f"This listing {claim}.",
                    gold=parts.index(("owner", sample)),
                    domain=subject,
                )
            )
    rng.shuffle(deck)
    return deck


def profile(model, batch_size):
    start = monotonic()
    cpu = process_time()
    import numpy as np

    sys.path.insert(0, str(HERE))
    from semantic_onnx import LocalPairs

    root = Path(sys.argv[4])
    scorer = LocalPairs(root, model, batch_size=batch_size)
    rows = json.load(sys.stdin)
    cold = monotonic() - start
    duration, answers = [], []
    for row in rows:
        t = monotonic()
        query = row["query"]
        sentences = row["sentences"]
        if model == "minilm":
            vectors = scorer.encode([query, *sentences])
            value = (vectors[1:] @ vectors[0]).tolist()
        elif model == "reranker":
            value = scorer.score([(query, text) for text in sentences])
        else:
            value = scorer.score([(text, query) for text in sentences])
        duration.append(monotonic() - t)
        answers.append(value)
    elapsed = monotonic() - start
    warm = duration[1:]
    stats = dict(
        rows=scorer.rows,
        invocations=scorer.calls,
        tokens=scorer.tokens,
        cold_seconds=cold,
        first_record_ms=duration[0] * 1000,
        warm_p50_ms=statistics.median(warm) * 1000,
        warm_p95_ms=float(np.percentile(warm, 95)) * 1000,
        warm_records_s=len(warm) / sum(warm),
        elapsed_seconds=elapsed,
        cpu_seconds=process_time() - cpu,
        peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )
    print(json.dumps(dict(stats=stats, values=answers)))


def legacy():
    checkout = Path(sys.argv[2])
    sys.path.insert(0, str(checkout))
    sys.path.insert(0, str(checkout / "backend"))
    from scripts.adbot_gym4.components import membership

    inputs = json.load(sys.stdin)
    t = monotonic()
    answers = [membership([item])[0] for item in inputs]
    print(json.dumps(dict(seconds=monotonic() - t, values=answers)))


def invoke(args, payload):
    with tempfile.TemporaryDirectory() as d:
        env = dict(
            HOME=d,
            PATH=os.environ["PATH"],
            OMP_NUM_THREADS="1",
            OPENBLAS_NUM_THREADS="1",
            TOKENIZERS_PARALLELISM="false",
            ADBOT_AI_PROVIDER="disabled",
            ADBOT_AI_FALLBACK_PROVIDER="disabled",
            ADBOT_API_KEYS=secrets.token_hex(32),
            ADBOT_DATABASE_URL=f"sqlite:///{d}/temp.db",
        )
        proc = subprocess.run(
            args, cwd=d, check=True, env=env, capture_output=True, text=True, input=json.dumps(payload), timeout=600
        )
        return json.loads(proc.stdout)


def lexical(query, passage):
    def terms(text):
        return {
            term.rstrip("s")
            for term in re.findall("[a-z]+", text.lower())
            if term not in {"a", "an", "this", "is", "the", "listing", "i", "of"}
        }

    return len(terms(query) & terms(passage))


def run(args):
    import numpy as np

    base = args.base.resolve()
    sha = subprocess.check_output(["git", "-C", str(base), "rev-parse", "HEAD"], text=True).strip()
    if sha != BASE:
        raise ValueError("Run against the pinned base checkout")
    sys.path.insert(0, str(base))
    from scripts.adbot_gym4.grade import semantic

    deck = panel()
    raw = dict(legacy=invoke([args.app_python, "-IB", __file__, "legacy", base], [c.input for c in deck]))
    payload = [dict(query=c.query, sentences=[text for _, text in c.parts]) for c in deck]
    for model in ("minilm", "reranker", "deberta", "modernbert"):
        print("Scoring", model, flush=True)
        assets = args.encoder if model == "minilm" else args.assets
        raw[model] = invoke(
            [sys.executable, "-IB", __file__, "profile", model, str(args.batch_size), assets.resolve()], payload
        )
    predictions, features = [], []
    indices = defaultdict(list)
    for i, case in enumerate(deck):
        indices[case.split].append(i)
        passages = [text for _, text in case.parts]
        scores = {m: values["values"][i] for m, values in raw.items()}
        own = [j for j, (scope, _) in enumerate(case.parts) if scope == "owner"]
        lex = [lexical(case.query, text) for text in passages]
        dense = scores["minilm"]
        rerank = scores["reranker"]
        top = sorted(range(3), key=dense.__getitem__, reverse=True)[:2]
        best = max(own, key=rerank.__getitem__)
        ranks = dict(
            lexical=max(range(3), key=lex.__getitem__),
            dense=max(range(3), key=dense.__getitem__),
            rerank=max(top, key=rerank.__getitem__),
            attributed=best,
            scoped_lexical=max(own, key=lex.__getitem__),
            scoped_dense=max(own, key=dense.__getitem__),
        )
        row = dict(
            domain=case.domain,
            split=case.split,
            gold=case.gold,
            truth=case.answer,
            ranks=ranks,
            verdicts={"A": scores["legacy"]},
        )

        def record(key, j, label):
            row["verdicts"][key] = {
                "method": key,
                "prediction": label,
                "evidence": "" if label == "unknown" else passages[j],
            }

        for key, ranking in (("B", "scoped_lexical"), ("C", "scoped_dense"), ("D", "attributed")):
            j = ranks[ranking]
            message = passages[j].casefold()
            term = case.input["subject"].rstrip("s")
            if re.search(r"\b(?:no|never|not|without|stopped|disbanded|refuse)\b", message):
                label = "nonmatch"
            elif re.search(rf"^(?:an? (?:\w+ )?|we offer ){re.escape(term)}s?\b", message):
                label = "match"
            else:
                label = "unknown"
            record(key, j, label)
        ent, neutral, contra = scores["deberta"][best]
        record("E", best, (LABELS[0], LABELS[2], LABELS[1])[int(np.argmax([ent, neutral, contra]))])
        binary = scores["modernbert"][best][0]
        record("E2", best, "match" if binary >= 0.5 else "unknown")
        # F uses source filtering plus a regularized multiclass fit on two distinct
        # NLI distributions. No access to names, domains, templates or rank scores.
        features.append([1.0, ent, neutral, contra, binary, binary * contra])
        predictions.append(row)
    x = np.array(features)
    train = indices["calibration"]
    y = np.eye(3)[[LABELS.index(deck[i].answer) for i in train]]
    ridge = np.diag([0, 1, 1, 1, 1, 1])
    w = np.linalg.solve(x[train].T @ x[train] + ridge, x[train].T @ y)
    for case, row, logits in zip(deck, predictions, x @ w, strict=True):
        label = LABELS[int(np.argmax(logits))]
        j = row["ranks"]["attributed"]
        row["verdicts"]["F"] = {
            "method": "F",
            "prediction": label,
            "evidence": "" if label == "unknown" else case.parts[j][1],
        }
        row["exact"] = {key: semantic(case, [value]) for key, value in row["verdicts"].items()}
    raw.update(
        base=sha,
        panel_sha256=DIGEST,
        batch_size=args.batch_size,
        coefficients=w.tolist(),
        predictions=predictions,
        metrics=metrics(predictions),
    )
    with args.output.open("x") as out:
        json.dump(raw, out, sort_keys=True, allow_nan=False, separators=(",", ":"))
        print(file=out)


def metrics(rows):
    result = {}
    for split in ("calibration", "evaluation"):
        subset = [row for row in rows if row["split"] == split]
        verdicts = {}
        result[split] = dict(
            top1={key: sum(v["ranks"][key] == v["gold"] for v in subset) for key in subset[0]["ranks"]},
            verdicts=verdicts,
        )
        for name in subset[0]["exact"]:
            matrix = Counter((row["truth"], row["verdicts"][name]["prediction"]) for row in subset)
            f1 = {}
            for label in LABELS:
                total = sum(matrix[label, other] + matrix[other, label] for other in LABELS)
                f1[label] = 2 * matrix[label, label] / total if total else 0
            verdicts[name] = dict(
                exact=sum(row["exact"][name] for row in subset),
                n=len(subset),
                per_class_f1=f1,
                macro_f1=sum(f1.values()) / 3,
                matrix=[[matrix[a, b] for b in LABELS] for a in LABELS],
                accepted=sum(matrix[a, "match"] for a in LABELS),
                true_accepted=matrix["match", "match"],
                erroneous_abstentions=matrix["match", "unknown"] + matrix["nonmatch", "unknown"],
            )
    return result


if __name__ == "__main__":
    if sys.argv[1:2] == ["legacy"]:
        legacy()
    elif sys.argv[1:2] == ["profile"]:
        profile(sys.argv[2], int(sys.argv[3]))
    else:
        parser = argparse.ArgumentParser()
        parser.add_argument("--base", type=Path, required=True)
        parser.add_argument("--app-python", type=Path, required=True)
        parser.add_argument("--assets", type=Path, required=True)
        parser.add_argument("--encoder", type=Path, required=True)
        parser.add_argument("--output", type=Path, required=True)
        parser.add_argument("--batch-size", type=int, choices=(1, 4), default=1)
        run(parser.parse_args())
