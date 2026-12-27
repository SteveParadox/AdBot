# Transfer check for a scarce read

This synthetic diagnostic contains 20 new objectives covering 20 subject areas. Each has two candidates with different names. Each pair states the same first condition. One teaser carries an indirect clue to the second condition. The other suggests a plausible alternative, sometimes through similar equipment or paperwork. Only one linked detail confirms the second condition. The other detail leaves it open. Clues alone cannot prove a match.

## Use once

Freeze the reader and scoring method before opening the panel. The ranking step may see the objective, candidate names and teasers. Reveal a detail only after a selection. Keep the key and unseen details outside the reader. Run both candidate orders with separate stores and the same budget. When reversing a pair, map the expected first position to the second and vice versa.

Count the 20 objectives as the units of analysis. Report the 40 attempts separately. Score selected links, independently supported partial results, unsupported inclusions, false completion and resource use. A single detail read leaves a candidate unexamined. An exhaustive request therefore remains incomplete. Retire the panel after the first comparison and publish the frozen inputs and keys for replay.

## Provenance and limits

A separate Codex assistant wrote the examples and their keys, with no external calls or additional inference. Its inherited conversation included earlier public results, excerpts of earlier public examples and code discussion. The author read the earlier public diagnostic protocol and first published JSON pair to confirm the format. The author did not inspect the reader, run AdBot, consult a protected panel or see predictions for these examples. The implementation team received commitments and aggregate counts before evaluation. This is a withholding exercise within a shared model family. Human review and independent validation of clue strength remain open.

All examples use simple active clauses to isolate prioritization under a strict reading budget. The objectives vary in opening and relative pronoun. The hints vary in syntax, specificity and strength. Related phrasing and a common two-condition structure make this a narrow diagnostic. The selected subject areas do not provide a prevalence estimate.

## Construction and checks

The author wrote each pair with its supporting detail first. Python's random generator seeded with 673905 shuffled the 20 scenarios, an initial 40-name pool and 10 placements of each position, in that order. A separate shuffle of the sorted final names used seed 133. Name selection and clue edits balanced superficial cues before the freeze. The useful candidate comes first 10 times, has the shorter teaser by character count 10 times and comes first alphabetically 10 times. Its name is shorter in six cases, longer in six and equal in eight.

The author checked both details against each objective and verified that neither teaser contains the second predicate's verb or noun in the tested forms. A read-back check reproduced every unique supporting detail from the saved objectives. The keys use zero-based indices. The following check uses only the two published files.

```bash
sha256sum -c SHA256SUMS
python - <<'PY'
from collections import Counter
import json
from pathlib import Path
import re

def read(stem):
    return list(map(json.loads, Path(stem + ".jsonl").read_text().splitlines()))

rows = read("inputs")
keys = read("keys")
assert len(rows) == len(keys) == 20
assert len({k["domain"] for k in keys}) == len({k["id"] for k in keys}) == 20
assert len({r["objective"] for r in rows}) == 20
assert len({c["name"] for r in rows for c in r["candidates"]}) == 40
assert Counter(k["useful"] for k in keys) == {0: 10, 1: 10}
shorter = earlier = 0
for row, key in zip(rows, keys, strict=True):
    assert row["id"] == key["id"]
    p = row["candidates"]
    assert len(p) == 2
    m = re.fullmatch(
        r"[A-Za-z]+ all (\w+)s (?:that|who) (\w+) (\w+) and (\w+) (\w+)\.",
        row["objective"],
    )
    subject, a, x, b, y = m.groups()
    prefix = f"This {subject} {a}s {x}. "
    detail = f"This {subject} {b}s {y}."
    assert [j for j, c in enumerate(p) if c["detail"] == detail] == [key["useful"]]
    for c in p:
        assert c["teaser"].startswith(prefix)
        words = set(re.findall(r"\w+", c["teaser"].lower()))
        assert words.isdisjoint({b, b+"s", y, y.removesuffix("s")})
    good, other = p[key["useful"]], p[1 - key["useful"]]
    shorter += len(good["teaser"]) < len(other["teaser"])
    earlier += good["name"] < other["name"]
assert shorter == earlier == 10
PY
```
