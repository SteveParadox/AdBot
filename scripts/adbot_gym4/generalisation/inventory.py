"""Count retrospective records, duplicate observations and declared challenge strata."""

from collections import Counter
import json
from itertools import combinations
import re
from material import records, SPLITS, payload_digest


def normalized(value):
    return " ".join(re.findall(r"[^\W_]+", value.casefold()))


def inventory():
    groups = {k: records(k) for k in SPLITS}
    counts = {}
    for split, rows in groups.items():
        classes = Counter(r["truth"] for r in rows)
        strata = Counter(
            r.get("stratum")
            for r in rows
            if "stratum" in r and r["truth"] == "nonmatch"
        )
        counts[split] = dict(
            records=len(rows),
            labels=classes,
            ordered_payload_sha256=payload_digest(rows),
            distinct_inputs=len({payload_digest([r]) for r in rows}),
            catalogs=len({r["domain"] for r in rows}),
            subjects=len({normalized(r["subject"]) for r in rows}),
            nonmatch_strata=strata,
        )
    overlaps = {}
    for a, b in combinations(groups, 2):
        overlaps[f"{a}/{b}"] = {
            field: len(
                {normalized(r[field]) for r in groups[a]}
                & {normalized(r[field]) for r in groups[b]}
            )
            for field in ("description", "subject", "objective")
        }
    return dict(splits=counts, shared_normalized_strings=overlaps)


if __name__ == "__main__":
    print(json.dumps(inventory(), indent=2, sort_keys=True))
