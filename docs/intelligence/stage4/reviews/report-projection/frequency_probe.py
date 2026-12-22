"""Post hoc syntax trace. Related placements have no independent benchmark weight."""
import json
import sys

import focus_probe

REPEATED = [
    "Each month, gather 2 invoices.",
    "Every month, gather 2 invoices.",
    "Per month, gather 2 invoices.",
    "Gather 2 invoices each month.",
    "Gather 2 invoices every month.",
    "Gather 2 invoices per month.",
    "Gather 2 invoices from the archive each month.",
    "Gather 2 invoices from the archive every month.",
    "Gather 2 invoices from the archive per month.",
    "Each fiscal period, collect 2 invoices.",
]
ATTACHMENT = [
    "Gather 2 invoices each with a signed receipt.",
    "Gather 2 invoices from the archive, each with a signed receipt.",
    "Gather 2 invoices from the archive. Show the due date for each invoice.",
]


def inspect_frequency(revision):
    extra = {f"repeat-{index}": text for index, text in enumerate(REPEATED)}
    extra.update({f"single-{index}": text for index, text in enumerate(ATTACHMENT)})
    original = focus_probe.ADDITIONAL
    try:
        focus_probe.ADDITIONAL = {**original, **extra}
        rows = focus_probe.trace(revision)
    finally:
        focus_probe.ADDITIONAL = original
    return {k: v for k, v in rows.items() if k in extra or k.startswith("z")}


if __name__ == "__main__":
    print(json.dumps({rev: inspect_frequency(rev) for rev in sys.argv[1:]}, sort_keys=True, separators=(",", ":")))
