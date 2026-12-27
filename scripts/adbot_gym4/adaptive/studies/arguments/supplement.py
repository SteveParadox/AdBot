"""Post hoc controls on exposed development inputs. See SUPPLEMENT.md."""

from collections import Counter
import json
import os
from pathlib import Path
from time import perf_counter, process_time
from resource import getrusage, RUSAGE_SELF
import runpy
import sys

HERE = Path(__file__).resolve().parent
base = runpy.run_path(str(HERE / "study.py"))
lemma = base["lemma"]


def sequence(items, *parts):
    stream = iter(items)
    return all(part in stream for part in parts)


def voice(doc, query):
    a, v, p, r = query
    words = list(map(lemma, doc))
    for t in doc:
        if lemma(t) != v:
            continue
        before, after = words[:t.i], words[t.i + 1:]
        if t.tag_ == "VBN" and "be" in before and "by" in after:
            if not r and sequence(before, p, "be") and sequence(after, "by", a):
                return True
            if r and sequence(before, r, "be") and sequence(after, p, "by", a):
                return True
            if r and sequence(before, p, "be") and (
                sequence(after, "to", r, "by", a) or sequence(after, "by", a, "to", r)
            ):
                return True
        elif a in before and (
            (not r and p in after) or (r and (sequence(after, r, p) or sequence(after, p, "to", r)))
        ):
            return True
    return False


def main():
    started = perf_counter()
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    for name in ("OMP", "MKL", "OPENBLAS", "NUMEXPR", "BLIS"):
        os.environ[name + "_NUM_THREADS"] = "1"
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    import spacy

    spacy.require_cpu()
    lexical, dep = (spacy.load(base["MODEL"], exclude=omit) for omit in (["ner", "parser"], ["ner"]))
    result = {}
    main_report = json.loads((HERE / "report.json").read_text())

    def compare(text, counts):
        unparsed, parsed = lexical(text), dep(text)
        counts["documents"] += 1
        for attribute in ("text", "lemma_", "pos_", "tag_"):
            if [getattr(t, attribute) for t in unparsed] != [getattr(t, attribute) for t in parsed]:
                counts[attribute.strip("_")] += 1
        return unparsed, parsed

    drift, failures = Counter(), {}
    voice_results, parsed_order = [], []
    def record(values):
        return ("neither", "foil_only", "target_only", "both")[2 * values[0] + values[1]]

    for i, row in enumerate(base["challenge"](), 1):
        query = tuple(row[k] for k in ("actor", "verb", "patient", "recipient"))
        eligible, ordered = [], []
        for side in ("target", "foil"):
            lex, doc = compare(row[side], drift)
            eligible.append(voice(lex, query))
            ordered.append(base["ordered"](list(map(lemma, doc)), query))
            if side == "target" and not any(f.matches(query) for f in base["frames"](doc, True)):
                failures[i] = [[t.text, lemma(t), t.tag_, t.dep_, t.head.i] for t in doc]
        voice_results.append(record(eligible))
        parsed_order.append(record(ordered))
    assert parsed_order == main_report["selection"]["arms"]["order"]["in_tsv_order"]
    actual = main_report["selection"]["arms"]["expanded"]["in_tsv_order"]
    delta = Counter((a == "target_only", b == "target_only") for a, b in zip(voice_results, actual, strict=True))
    result["probes"] = dict(drift=drift, failure_parses=failures, voice=Counter(voice_results),
                            parsed_order_identical=True, expanded_gains=delta[False, True],
                            expanded_losses=delta[True, False])
    paths = {p: Path(sys.argv[2]) / p / "inputs.jsonl" for p in ("phase2", "language")}
    if len(sys.argv) == 4:
        paths["transfer"] = Path(sys.argv[3])
    for name, path in paths.items():
        drift, deps, overlap = Counter(), Counter(), Counter()
        rows = list(base["inputs"](path))
        assert base["digest"](rows) == main_report["coverage"][name]["inputs_sha256"]
        for objective, entity, passages in rows:
            questions = compare(objective, drift)
            for _, text in passages:
                candidates = compare(text, drift)
                deps.update(s.root.dep_ for s in base["references"](candidates[1], entity))
                for key, q, c in zip(("lexical", "surface"), questions, candidates, strict=True):
                    verbs = {lemma(t) for t in q if t.pos_ == "VERB"}
                    if any(base["references"](c, entity)) and any(t.pos_ == "VERB" and lemma(t) in verbs for t in c):
                        overlap[key] += 1
        for key in ("lexical", "surface"):
            ref = main_report["coverage"][name][key + "_passages"]
            assert ref.get("mention_shared_verb", 0) == overlap[key]
        result[name] = dict(drift=drift, mention_head=deps, mentions=sum(deps.values()))
    out = Path(sys.argv[1])
    out.mkdir(exist_ok=True, parents=True)
    (out / "supplement.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(f"Wall {perf_counter()-started:.3f}s CPU {process_time():.3f}s peak {getrusage(RUSAGE_SELF).ru_maxrss} KiB")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run controls without -O")
    main()
