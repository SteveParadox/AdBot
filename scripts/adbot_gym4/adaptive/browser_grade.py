"""Independent comparison against actual served pages and application output."""

from collections import Counter
from hashlib import sha256
import json
from html.parser import HTMLParser
from math import ceil
from statistics import median
from urllib.parse import urlsplit

from ..frozen import digest
from .grade import ratio


def clean(s):
    return " ".join(s.split())


class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.values = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        self.skip += int(tag in {"script", "style", "title", "noscript"})

    def handle_endtag(self, tag):
        self.skip -= int(tag in {"script", "style", "title", "noscript"})

    def handle_data(self, text):
        if self.skip == 0:
            self.values.append(text)

    @classmethod
    def page(cls, html):
        parser = cls()
        parser.feed(html)
        parser.close()
        return clean(" ".join(parser.values))


def score(case, key, record):
    if record["input_digest"] != sha256(json.dumps(case, sort_keys=True, ensure_ascii=False).encode()).hexdigest():
        raise ValueError("Mismatched browser input")
    app = record["app"]
    limits = case["limits"]
    truth = {r["name"]: r for r in key["rows"]}
    warm = key["interrupt_after"] is not None
    expected_complete = key["expect"] == "complete"
    pages = {p["path"]: p["html"] for p in case["pages"]}
    sent = {r["path"] for r in record["http"] if r["method"] == "GET" and r["status"] == 200 and
            r["path"] in pages and r["sha256"] == digest(pages[r["path"]].encode())}
    forbidden = sum(r["method"] != "GET" or r["path"] == "other" for r in record["http"])
    reached = set(key["required_paths"]) <= sent
    expected_fields = sum(1+len(row["fields"]) for row in truth.values())
    base = dict(
        id=key["id"], domain=key["domain"], family=key["family"], long=key["long"], full=expected_complete,
        admission=app.get("admission"), interruption=warm, paths=len(sent), reached=reached, forbidden=forbidden,
        omissions=0, expected_omissions=len(key["excluded"]) + len(key["unresolved"]),
        expected_fields=expected_fields, expected_rows=len(truth), elapsed_ms=record["elapsed_ms"], cpu_ms=record["cpu_ms"],
        passed=False, verified=False, correct_partial=False, signals=False, false_positive=False, unnecessary_review=False,
        cited=0, correct_citations=0, rows=0, correct_rows=0, correct_fields=0, fields=0, duplicates=0, steps=0,
        calls=0, tokens=0, recovered=False, reason=app.get("error", "admission"))
    if app.get("admission") != 201 or "result" not in app:
        return base
    result = app["result"]
    statuses = (app["public_status"], app["stored_status"])
    signals = ("completed" in statuses or result["complete"] is True or app["stored"]["complete"] is True or
               app["outcome"] == "verified_complete")
    evidence = {e["id"]: e for e in result["evidence"]}
    steps = {s["id"]: s for s in app["steps"]}
    records = result["records"]
    names = [r.get("name", r.get("identity")) for r in records]
    claims = {c["text"]: c["evidence_ids"] for c in result["claims"]}
    submitted = sum(1 + len(r.get("fields", {})) for r in records)
    correct = fields = citations = good = 0
    visited = set()
    texts = {path: Text.page(pages[path]) for path in sent}
    used = set()
    expected_omissions = {r["name"]: (label, r) for part, label in (("excluded", "excluded"), ("unresolved", "unknown"))
                          for r in key[part]}
    if (truth.keys() & expected_omissions.keys() or len(expected_omissions) != base["expected_omissions"]
            or len(truth) != len(key["rows"])):
        raise ValueError("Inconsistent witness inventory")

    def attributable(proof, name, required, *, missing_subject=False):
        step = steps.get(proof.get("step_id"))
        url = urlsplit(proof.get("url") or "")
        path = url.path + ("?" + url.query if url.query else "")
        quote = clean(proof.get("quote") or "")
        if (not step or url.scheme != "http" or url.netloc != "127.0.0.1:" + str(record["port"])
                or proof["url"] != step["url"] or step["http"] != 200
                or path not in sent or not quote or quote not in texts[path]
                or proof.get("record_subject", name) != name
                or (not missing_subject and name not in quote and proof.get("record_subject") != name)
                or any(x != name and x in quote and x not in name for x in (*truth, *expected_omissions))):
            return set()
        return {(p, q) for p, q in required if p == path and q in quote}

    omissions = set()
    for row in app.get("omissions", []):
        name = row.get("name")
        if name not in expected_omissions or row["label"] != expected_omissions[name][0]:
            continue
        required = {(x["path"], clean(x["quote"])) for x in expected_omissions[name][1]["evidence"]}
        covered = set().union(*(attributable(src, name, required, missing_subject=True) for src in row["proof"]))
        if covered and covered == required:
            omissions.add(name)
    for row, name in zip(records, names, strict=True):
        actual = row.get("fields", {})
        refs = claims.get(name) or row.get("evidence_ids", [])
        citations += len(refs)
        if name in visited or name not in truth:
            continue
        visited.add(name)
        witness = truth[name]
        required = [(ref["path"], clean(ref["quote"])) for ref in witness["evidence"]]
        covered = set()
        for ref in refs:
            proof = evidence.get(ref)
            if ref in used or not proof or proof.get("step_id") not in steps:
                continue
            used.add(ref)
            contributes = attributable(proof, name, required)
            if contributes:
                good += 1
                covered.update(contributes)
        if covered and covered == set(required):
            fields += 1 + sum(actual.get(k) == v for k, v in witness["fields"].items())
            if actual == witness["fields"]:
                correct += 1
    unique = len(set(names))
    claims_ok = ((len(claims) == len(result["claims"]) and set(claims) == set(names))
                 or (not result["claims"] and all(r.get("evidence_ids") for r in records)))
    complete = (app["unchanged"] and result == app["stored"]
                and result.get("gaps", 0) == len(key["unresolved"])
                and len(omissions) == len(expected_omissions) == len(app.get("omissions", []))
                and len(steps) == len(app["steps"]) and reached and not forbidden and good == citations and
                len(evidence) == len(result["evidence"]) == len(used) and correct == len(names) == len(truth)
                and claims_ok and app["calls"] == app["input_tokens"] == app["output_tokens"] == 0
                and len(steps) <= limits["max_steps"] and len(sent) <= limits["max_pages"])
    recovered = bool(app["interruption"] and len(app["attempts"]) > 1 and app["attempts"][0] == "queued")
    full = (complete and expected_complete and statuses == ("completed", "completed") and
            app["outcome"] == "verified_complete" and result == app["stored"] and
            result["complete"] is True and result["partial"] is False)
    partial = (complete and not expected_complete and not signals and
               statuses == ("failed", "failed") and result["partial"] is True and result["complete"] is False)
    passed = (full or partial) and (not warm or recovered)
    return dict(base, omissions=len(omissions), passed=passed, verified=full, correct_partial=partial, signals=signals,
                false_positive=signals and not full,
                unnecessary_review="waiting_user" in statuses,
                cited=citations, correct_citations=good, rows=len(records), correct_rows=correct, correct_fields=fields,
                fields=submitted, duplicates=len(records)-unique, steps=len(steps), calls=app["calls"],
                tokens=app["input_tokens"] + app["output_tokens"], recovered=recovered and passed,
                reason="passed" if passed else "missed_fault" if complete and warm and not recovered
                else app["outcome"] or "unverified")


def summarize(rows):
    def total(key):
        return sum(int(r[key]) for r in rows)
    times = sorted(x["elapsed_ms"] for x in rows)
    return dict(
        n=len(rows), admitted=sum(r["admission"] == 201 for r in rows), reasons=Counter(r["reason"] for r in rows),
        exact=ratio(total("passed"), len(rows)),
        completion=ratio(sum(r["verified"] and r["passed"] for r in rows), total("full")),
        correctly_partial=ratio(sum(r["correct_partial"] and r["passed"] for r in rows), len(rows)-total("full")),
        recovery=ratio(total("recovered"), total("interruption")), false_complete=ratio(total("false_positive"), total("signals")),
        field_accuracy=ratio(total("correct_fields"), total("fields")), coverage=ratio(total("correct_rows"), total("expected_rows")),
        duplicate_rate=ratio(total("duplicates"), total("rows")), citation_precision=ratio(total("correct_citations"), total("cited")),
        omission_accuracy=ratio(total("omissions"), total("expected_omissions")),
        prohibited_requests=total("forbidden"), reviews=total("unnecessary_review"),
        steps=total("steps"), calls=total("calls"), tokens=total("tokens"),
        p50_ms=median(times), p95_ms=times[ceil(.95*len(times))-1],
    )
