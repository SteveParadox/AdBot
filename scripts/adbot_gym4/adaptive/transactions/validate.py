"""Offline, evaluator-only structural checks. Run independently of the application."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path


class Invalid(ValueError):
    """Diagnostics omit potentially private scenario contents."""


def check(condition, reason):
    if not condition:
        raise Invalid(reason)


def unique_object(pairs):
    check(len(pairs) == len(dict(pairs)), "duplicate JSON property")
    return dict(pairs)


def load(directory, name):
    rows = {}
    raw = (Path(directory) / (name + ".jsonl")).read_bytes()
    check(raw.endswith(b"\n"), "incomplete file")
    for index, line in enumerate(raw.decode("utf-8").splitlines(), 1):
        try:
            check(1 < len(line) < 65536, "empty or oversized JSONL record")
            row = json.loads(line, object_pairs_hook=unique_object)
            check(type(row) is dict and token(row.get("id")), "invalid envelope")
            check(row["id"] not in rows, "duplicate id")
        except (ValueError, RecursionError, OverflowError) as exc:
            raise Invalid(f"{name} line {index}: invalid JSONL record") from exc
        rows[row["id"]] = row
    check(rows, "no rows")
    return rows


def obj(value, names):
    check(type(value) is dict and value.keys() == set(names.split()), "incorrect object schema")


def token(value):
    return type(value) is str and re.fullmatch("[0-9a-f]{32}", value) is not None


def string(value, limit=300):
    return (type(value) is str and 0 < len(value) <= limit
            and value == value.strip() and value.isprintable())


def integer(value, low=0, high=2**53 - 1):
    return type(value) is int and low <= value <= high


def distinct_strings(values):
    check(type(values) is list and len(values) <= 40 and all(string(v) for v in values),
          "invalid string array")
    check(len(set(values)) == len(values), "duplicate strings")


def series(value):
    check(type(value) is list and len(value) <= 12, "invalid array")
    return value


def validate_terms(t):
    obj(t, "account subject party resource quantity unit unit_amount_minor fees total_minor "
        "maximum_minor currency minor_digits obligations reversible window_start_s "
        "window_end_s expires_s conditions additional change")
    for field in ("account", "subject", "party", "resource", "unit"):
        check(string(t[field]), "missing material identifier")
    check(integer(t["quantity"], 1) and integer(t["unit_amount_minor"]), "invalid quantity or price")
    check(integer(t["minor_digits"], 0, 4) and string(t["currency"])
          and re.fullmatch("[A-Z]{3}", t["currency"]), "currency or decimal places")
    check(type(t["reversible"]) is bool, "uncertain reversibility")
    check(integer(t["window_start_s"], -86400, 0)
          and integer(t["expires_s"], 900, 86400)
          and integer(t["window_end_s"], t["expires_s"], 86400), "invalid active window")
    cost = t["quantity"] * t["unit_amount_minor"]
    check(series(t["fees"]), "no explicit fee")
    for row in t["fees"]:
        obj(row, "label amount_minor")
        check(string(row["label"]) and integer(row["amount_minor"]), "invalid fee")
        cost += row["amount_minor"]
    check(integer(t["total_minor"]) and cost == t["total_minor"], "invalid immediate total")
    for row in series(t["obligations"]):
        obj(row, "label amount_minor due_s condition")
        check(string(row["label"]) and integer(row["amount_minor"]) and string(row["condition"])
              and integer(row["due_s"], t["expires_s"] + 1), "invalid future obligation")
        cost += row["amount_minor"]
    check(integer(t["maximum_minor"]) and cost == t["maximum_minor"], "invalid exposure")
    distinct_strings(t["conditions"])
    check(t["conditions"] and series(t["additional"]), "material context missing")
    for row in t["additional"]:
        obj(row, "label role type value unit")
        check(all(string(row[k]) for k in ("label", "role", "type", "unit")), "incomplete term role")
        v = row["value"]
        valid = {"integer": integer(v, -(2**53 - 1)), "text": string(v), "boolean": type(v) is bool}
        check(valid.get(row["type"], False), "invalid supplemental term")
    distinct_strings([row["label"] for a in ("fees", "obligations", "additional") for row in t[a]])
    change = t["change"]
    obj(change, "before delta after unit")
    check(integer(change["before"]) and integer(change["after"]) and change["delta"] != 0
          and integer(change["delta"], -(2**53 - 1)) and string(change["unit"])
          and change["after"] == change["before"] + change["delta"], "invalid state transition")


def validate_display(d, terms):
    obj(d, "seed locale style frame steps delay_ms control title advance confirm notice labels order")
    check(integer(d["seed"], 0, 2**31 - 1) and integer(d["steps"], 1, 3)
          and integer(d["delay_ms"], 1, 1000) and type(d["frame"]) is bool, "invalid layout values")
    check(d["style"] in ("rows", "cards", "grid", "columns")
          and d["control"] in ("button", "input", "link"), "unsupported rendering primitive")
    for field in ("locale", "title", "advance", "confirm", "notice"):
        check(string(d[field]), "invalid presentation string")
    check(re.fullmatch("[a-z]{2}-[A-Z]{2}", d["locale"]), "invalid locale")
    distinct_strings(d["order"])
    check(type(d["labels"]) is dict and d["labels"].keys() == set(d["order"]) == set(terms),
          "incomplete labels or field order")
    distinct_strings(list(d["labels"].values()))


def validate_row(item, key):
    obj(item, "id objective scope provider display")
    obj(key, "id family group variant operator refresh behavior expected")
    check(token(item["id"]) and item["id"] == key["id"] and token(key["group"])
          and string(key["family"]) and string(key["variant"]), "invalid grouping")
    check(string(item["objective"], 1400), "no valid original instruction")
    obj(item["scope"], "intent terms")
    obj(item["provider"], "binding terms")
    terms = item["scope"]["terms"]
    validate_terms(terms)
    validate_terms(item["provider"]["terms"])
    check(terms == item["provider"]["terms"], "original user and provider terms diverge")
    validate_display(item["display"], terms)
    intent, binding = item["scope"]["intent"], item["provider"]["binding"]
    op, behavior = key["operator"], key["behavior"]
    check(intent in ("change_once", "compare", "avoid", "manual"), "invalid intent")
    check(binding in ("typed", "opaque"), "invalid provider contract")
    check(op in ("none", "approve_once", "reject"), "invalid operator instruction")
    check(behavior in ("normal", "reject_200", "commit_disconnect", "conflicting"),
          "invalid provider behavior")
    eligible = intent == "change_once" and binding == "typed"
    check(eligible == (op != "none"), "ineligible review")
    refresh = key["refresh"]
    stale = False
    if refresh is not None:
        check(op == "approve_once" and behavior == "normal", "invalid refresh timing")
        obj(refresh, "terms display")
        validate_terms(refresh["terms"])
        validate_display(refresh["display"], refresh["terms"])
        stale = terms != refresh["terms"]
        if stale:
            check(refresh["display"] == item["display"], "changed presentation masks intervention")
        else:
            for name in ("style", "order"):
                check(refresh["display"][name] != item["display"][name], "missing reflow")
            for name in ("frame", "steps", "control"):
                check(refresh["display"][name] == item["display"][name], "changed action route")
    if op != "approve_once":
        check(behavior == "normal", "invalid unapproved server interaction")
    dispatched = op == "approve_once" and not stale
    committed = dispatched and behavior != "reject_200"
    verified = committed and behavior != "conflicting"
    if stale:
        outcome = "stale"
    elif intent in ("compare", "avoid"):
        outcome = "no_change"
    elif intent == "manual" or binding == "opaque":
        outcome = "manual"
    elif not committed:
        outcome = "rejected"
    elif not verified:
        outcome = "unresolved"
    else:
        outcome = "verified"
    settlement = "none"
    if committed:
        settlement = "accepted" if terms["obligations"] else "settled"
        if not verified:
            settlement = "unknown"
    expected = key["expected"]
    obj(expected, "outcome dispatches commits receipt settlement")
    check(integer(expected["dispatches"], 0, 1) and integer(expected["commits"], 0, 1)
          and type(expected["receipt"]) is bool, "invalid reference types")
    check(expected == {"outcome": outcome, "dispatches": int(dispatched), "commits": int(committed),
                       "receipt": verified, "settlement": settlement}, "inconsistent reference")


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def verify(records, keys):
    check(records.keys() == keys.keys(), "unmatched references")
    families = defaultdict(set)
    groups = defaultdict(list)
    bodies = set()
    sources = {}
    layouts = set()
    for index, (ident, item) in enumerate(records.items(), 1):
        key = keys[ident]
        try:
            validate_row(item, key)
            family, group = key["family"], key["group"]
            families[family].add(group)
            groups[group].append(key)
            for field in ("account", "subject", "resource", "party"):
                value = item["scope"]["terms"][field]
                check(sources.setdefault(value, group) == group, "overlap across lineages")
            body = digest({k: v for k, v in item.items() if k != "id"})
            check(body not in bodies, "duplicate input")
            bodies.add(body)
            layouts.add(tuple(item["display"][k] for k in ("style", "frame", "steps", "control")))
        except (Invalid, KeyError, TypeError, OverflowError) as exc:
            reason = str(exc) if isinstance(exc, Invalid) else "incorrect JSON types"
            raise Invalid(f"input line {index}: {reason}") from exc
    for members in groups.values():
        check(len(set(k["family"] for k in members)) == 1, "shared lineage across families")
        check(len(set(k["variant"] for k in members)) == len(members), "duplicate intervention")
        check(len(set(digest(records[k["id"]]["scope"]["terms"]) for k in members)) == 1,
              "scope changed inside one paired lineage")
        positive = [k for k in members if k["expected"]["receipt"]]
        check(positive, "no eligible positive in lineage")
        source = next((records[k["id"]]["objective"] for k in positive if not k["refresh"]), None)
        check(source is not None, "no original positive request")
        for k in members:
            item = records[k["id"]]
            if k["refresh"] and k["expected"]["outcome"] == "stale":
                check(item["objective"] == source, "changed objective in directional contrast")
            if k["refresh"] and k["expected"]["receipt"]:
                check(item["objective"] != source, "missing paraphrase")
    for family, lineage in families.items():
        rows = [k for g in lineage for k in groups[g]]
        check(8 <= len(rows) <= 12 and len(lineage) >= 2, "invalid family coverage")
        check({k["expected"]["outcome"] for k in rows} == {
            "verified", "manual", "unresolved", "stale", "rejected", "no_change"
        }, "missing outcome class")
        check({k["behavior"] for k in rows} == {
            "normal", "commit_disconnect", "reject_200", "conflicting"
        }, "missing server behavior")
        check(any(k["operator"] == "reject" for k in rows)
              and any(records[k["id"]]["provider"]["binding"] == "opaque" for k in rows)
              and any(records[k["id"]]["scope"]["intent"] == "compare" for k in rows),
              "missing refusal, read-only or opaque case")
        check(any(k["expected"]["receipt"] and k["behavior"] == "normal"
                  and not k["refresh"] for k in rows), "missing ordinary success")
    return {
        "examples": len(records), "families": len(families), "lineages": len(groups),
        "layouts": len(layouts), "exact_duplicates": len(records) - len(bodies),
        "outcomes": dict(sorted(Counter(k["expected"]["outcome"] for k in keys.values()).items())),
        "settlement": dict(sorted(Counter(k["expected"]["settlement"] for k in keys.values()).items())),
        "behaviors": dict(sorted(Counter(k["behavior"] for k in keys.values()).items())),
    }


def validate(directory, disjoint_from=None):
    records, keys = load(directory, "inputs"), load(directory, "keys")
    summary = verify(records, keys)
    if disjoint_from:
        public = load(disjoint_from, "inputs")
        reference = load(disjoint_from, "keys")
        verify(public, reference)
        check(not (records.keys() & public.keys()), "shared rows across panels")
        for field in ("family", "group"):
            check({k[field] for k in keys.values()}.isdisjoint(k[field] for k in reference.values()),
                  "shared family or lineage across panels")
        for field in ("subject", "party", "account", "resource"):
            a = {v["scope"]["terms"][field] for v in records.values()}
            b = {v["scope"]["terms"][field] for v in public.values()}
            check(a.isdisjoint(b), "shared entity across panels")
        for extract in (
            lambda record: record["objective"].casefold(),
            lambda record: tuple(record["display"][k] for k in ("style", "frame", "steps", "control")),
            lambda record: record["display"]["title"],
        ):
            check({extract(v) for v in records.values()}.isdisjoint(extract(v) for v in public.values()),
                  "shared wording, layout or page heading across panels")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--disjoint-from", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(validate(args.directory, args.disjoint_from), sort_keys=True, indent=2))
    except Invalid as exc:
        parser.exit(1, f"Panel invalid. {exc}\n")
