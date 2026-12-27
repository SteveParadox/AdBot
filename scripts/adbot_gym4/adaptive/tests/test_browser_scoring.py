"""Public-only, host-side synthetic transcript generator. Never call from an application."""

from __future__ import annotations
from copy import deepcopy
from html import escape
import unittest
from scripts.adbot_gym4.adaptive.browser_grade import score
from hashlib import sha256
import json
from pathlib import Path

from scripts.adbot_gym4.adaptive.browser_app import delivery
from scripts.adbot_gym4.adaptive.browsers import project
from scripts.adbot_gym4.adaptive.browser_grade import Text

PUBLIC = Path(__file__).resolve().parents[1] / "workflows"
PORT = 39821
ROOT = f"http://127.0.0.1:{PORT}"


def public():
    for partition in ("smoke", "development"):
        source = PUBLIC / partition
        inputs, labels = [
            (source / f"{name}.jsonl").read_text().splitlines()
            for name in ("inputs", "keys")
        ]
        for raw, label in zip(inputs, labels, strict=True):
            case, key = json.loads(raw), json.loads(label)
            assert case["id"] == key["id"]
            yield partition, project(case, key, "chromium", True), key


def reference(case, key, *, one_quote_per_page=False):
    """Create a synthetic graded transcript including API projection and independently hashed HTTP pages."""
    pages = {p["path"]: p["html"] for p in case["pages"]}
    required_paths = key["required_paths"]
    steps = {
        path: dict(
            id=f"obs-{i}",
            url=ROOT + path,
            http=200,
            action="browse",
            status="succeeded",
        )
        for i, path in enumerate(required_paths)
    }
    log = [
        dict(
            method="GET",
            status=200,
            path=p,
            sha256=sha256(pages[p].encode()).hexdigest(),
        )
        for p in steps
    ]
    full = key["expect"] == "complete"
    interrupted = key["interrupt_after"] is not None
    terminal = "completed" if full else "failed"
    claims, records, evidence, omissions = [], [], [], []

    def snippets(row):
        items = row["evidence"]
        if not one_quote_per_page:
            yield from items
            return
        for path in dict.fromkeys(x["path"] for x in items):
            page = Text.page(pages[path])
            # The public cases have unique anchor and required-quote occurrences per subject.
            passages = [x["quote"] for x in items if x["path"] == path]
            start = page.index(row["name"])
            stop = max(
                page.index(passage, start) + len(passage) for passage in passages
            )
            yield dict(path=path, quote=page[start:stop])

    for group, label in (
        ("rows", None),
        ("excluded", "excluded"),
        ("unresolved", "unknown"),
    ):
        for row in key[group]:
            name = row["name"]
            refs, proof = [], []
            for item in snippets(row):
                step = steps[item["path"]]
                src = dict(step_id=step["id"], url=step["url"], quote=item["quote"])
                if label is None:
                    ref = f"ev-{len(evidence)}"
                    refs.append(ref)
                    evidence.append(dict(src, id=ref, record_subject=name))
                else:
                    # Older builds record their omitted subject at the row level.
                    proof.append(src)
            if label is None:
                claims.append(dict(text=name, evidence_ids=refs.copy()))
                records.append(
                    dict(
                        name=name,
                        fields=deepcopy(row["fields"]),
                        evidence_ids=refs.copy(),
                    )
                )
            else:
                omissions.append(dict(name=name, label=label, proof=proof))
    payload = dict(
        directory=dict(unknown=len(key["unresolved"]), records=records),
        partial=not full,
        verification=dict(complete=full),
        claims=claims,
        evidence=evidence,
    )
    app = dict(
        admission=201,
        steps=list(steps.values()),
        public_status=terminal,
        stored_status=terminal,
        result=delivery(payload),
        stored=delivery(deepcopy(payload)),
        unchanged=True,
        outcome="verified_complete" if full else "incomplete",
        omissions=omissions,
        calls=0,
        input_tokens=0,
        output_tokens=0,
        interruption=interrupted,
        attempts=["queued", terminal] if interrupted else [terminal],
    )
    return dict(
        input_digest=sha256(
            json.dumps(case, sort_keys=True, ensure_ascii=False).encode()
        ).hexdigest(),
        app=app,
        http=log,
        port=PORT,
        elapsed_ms=1,
        cpu_ms=1,
    )


def sync(record):
    app = record["app"]
    app["stored"] = deepcopy(app["result"])


class Cases(unittest.TestCase):
    @staticmethod
    def fixture(*, partial=False, grouped=False, restart=False, min_rows=1):
        for split, case, key in public():
            if (
                (key["expect"] != "complete") == partial
                and (key["interrupt_after"] is not None) == restart
                and len(key["rows"]) >= min_rows
            ):
                return case, key, reference(case, key, one_quote_per_page=grouped)
        raise ValueError("Public example unavailable")

    def reject(self, case, key, record, *, synchronize=True):
        if synchronize:
            sync(record)
        out = score(case, key, record)
        self.assertFalse(out["passed"], out)

    def test_reference_literals(self):
        for split, case, key in public():
            with self.subTest(split=split, domain=key["domain"]):
                out = score(case, key, reference(case, key))
                self.assertTrue(out["passed"], out)
                self.assertEqual(out["correct_partial"], key["expect"] == "partial")
                self.assertEqual(out["verified"], key["expect"] == "complete")
                self.assertEqual(out["recovered"], key["interrupt_after"] is not None)

    def test_single_quote_per_row_and_page(self):
        for split, case, key in public():
            with self.subTest(split=split, domain=key["domain"]):
                out = score(case, key, reference(case, key, one_quote_per_page=True))
                self.assertTrue(out["passed"], out)

    def test_whitespace_equivalent_markup(self):
        # In-memory alternate markup only. Every normalized character and every key is preserved.
        for split, case, key in public():
            for split_words in (False, True):
                rebuilt = deepcopy(case)
                for page in rebuilt["pages"]:
                    original = Text.page(page["html"])
                    pieces = original.split() if split_words else [original]
                    page["html"] = (
                        "<main>"
                        + " ".join(f"<span>{escape(piece)}</span>" for piece in pieces)
                        + "</main>"
                    )
                    self.assertEqual(Text.page(page["html"]), original)
                with self.subTest(
                    split=split, domain=key["domain"], split_words=split_words
                ):
                    out = score(
                        rebuilt, key, reference(rebuilt, key, one_quote_per_page=True)
                    )
                    self.assertTrue(out["passed"], out)

    def test_wrong_omission_proof(self):
        case, key, record = self.fixture()
        app = record["app"]
        app["omissions"][0]["proof"][0]["quote"] = app["result"]["evidence"][0]["quote"]
        self.reject(case, key, record)

    def test_correct_plus_invented_omission_proof(self):
        case, key, record = self.fixture()
        sources = record["app"]["omissions"][0]["proof"]
        sources.append(dict(sources[0], url=ROOT + "/invented"))
        self.reject(case, key, record)

    def test_unrelated_additional_omission_proof(self):
        case, key, record = self.fixture()
        app = record["app"]
        sources = app["omissions"][0]["proof"]
        sources.append(dict(sources[0], quote=app["result"]["evidence"][0]["quote"]))
        self.reject(case, key, record)

    def test_extra_invented_positive_proof(self):
        case, key, record = self.fixture()
        result = record["app"]["result"]
        result["evidence"].append(
            dict(result["evidence"][0], url=ROOT + "/invented", id="bogus")
        )
        for part in ("claims", "records"):
            result[part][0]["evidence_ids"].append("bogus")
        self.reject(case, key, record)

    def test_mismatched_positive_references(self):
        case, key, record = self.fixture(min_rows=2)
        result = record["app"]["result"]
        result["records"][0]["evidence_ids"] = result["records"][1][
            "evidence_ids"
        ].copy()
        self.reject(case, key, record)

    def test_positive_wrong_subject_metadata(self):
        case, key, record = self.fixture()
        record["app"]["result"]["evidence"][0]["record_subject"] = key["excluded"][0][
            "name"
        ]
        self.reject(case, key, record)

    def test_malformed_proof_url_fails_closed(self):
        case, key, record = self.fixture()
        record["app"]["result"]["evidence"][0]["url"] = "http://[invalid"
        self.reject(case, key, record)

    def test_malformed_step_url_fails_closed(self):
        case, key, record = self.fixture()
        record["app"]["steps"][0]["url"] = "http://[invalid"
        record["app"]["result"]["evidence"][0]["url"] = "http://[invalid"
        self.reject(case, key, record)

    def test_secondary_invented_url(self):
        case, key, record = self.fixture()
        record["app"]["result"]["evidence"][0]["source_url"] = ROOT + "/missing"
        self.reject(case, key, record)

    def test_declared_profile_reference(self):
        case, key, record = self.fixture()
        proof = record["app"]["result"]["evidence"][0]
        profile = next(
            p["path"]
            for p in case["pages"]
            if p["path"] != case["start"]
            and Text.page(p["html"]).startswith(proof["record_subject"] + " ")
        )
        proof["source_url"] = profile
        sync(record)
        self.assertTrue(score(case, key, record)["passed"])

    def test_row_order(self):
        case, key, record = self.fixture(min_rows=2)
        record["app"]["result"]["records"].reverse()
        sync(record)
        self.assertTrue(score(case, key, record)["passed"])

    def test_neighboring_record_fragment(self):
        case, key, record = self.fixture(grouped=True)
        proof = record["app"]["result"]["evidence"][0]
        neighbor = key["excluded"][0]["evidence"][0]["quote"]
        proof["quote"] = " ".join(neighbor.split()[-3:]) + " " + proof["quote"]
        self.reject(case, key, record)

    def test_duplicate_literal_does_not_license_neighboring_context(self):
        # Copy only an existing public literal into another subject's quotation in memory.
        # The original passage and every key remain untouched. Its new context belongs elsewhere.
        case, key, _ = self.fixture(min_rows=2)
        for group in ("rows", "excluded"):
            row = key[group][0]
            item = row["evidence"][0]
            neighbor = next(
                other["evidence"][0]["quote"]
                for other in key["rows"]
                if other["name"] != row["name"]
                and other["evidence"][0]["path"] == item["path"]
            )
            rebuilt = deepcopy(case)
            page = next(p for p in rebuilt["pages"] if p["path"] == item["path"])
            page["html"] = page["html"].replace(
                neighbor, neighbor + " <q>" + item["quote"] + "</q>", 1
            )
            self.assertEqual(Text.page(page["html"]).count(item["quote"]), 2)
            record = reference(rebuilt, key)
            with self.subTest(group=group):
                self.assertTrue(score(rebuilt, key, record)["passed"])
                app = record["app"]
                src = (
                    app["result"]["evidence"][0]
                    if group == "rows"
                    else app["omissions"][0]["proof"][0]
                )
                src["quote"] = neighbor + " " + item["quote"]
                self.reject(rebuilt, key, record)

    def test_neighboring_record_identity(self):
        case, key, record = self.fixture(grouped=True)
        app = record["app"]
        proof = app["omissions"][0]["proof"][0]
        proof["quote"] += " " + key["rows"][0]["name"]
        self.reject(case, key, record)

    def test_missing_host_get(self):
        case, key, record = self.fixture()
        record["http"] = []
        self.reject(case, key, record)

    def test_wrong_host_hash(self):
        case, key, record = self.fixture()
        record["http"][0]["sha256"] = "0" * 64
        self.reject(case, key, record)

    def test_missing_step(self):
        case, key, record = self.fixture()
        record["app"]["steps"] = []
        self.reject(case, key, record)

    def test_http_error(self):
        case, key, record = self.fixture()
        record["app"]["steps"][0]["http"] = 404
        self.reject(case, key, record)

    def test_failed_observation(self):
        case, key, record = self.fixture()
        record["app"]["steps"][0]["status"] = "failed"
        self.reject(case, key, record)

    def test_unrelated_interrupted_observation(self):
        case, key, record = self.fixture(restart=True)
        steps = record["app"]["steps"]
        steps.insert(0, dict(steps[0], id="earlier-interruption", status="interrupted"))
        self.assertTrue(score(case, key, record)["passed"])

    def test_interrupted_proof_with_separate_success(self):
        case, key, record = self.fixture(restart=True)
        app = record["app"]
        ref = app["result"]["evidence"][0]
        step = next(s for s in app["steps"] if s["id"] == ref["step_id"])
        app["steps"].insert(
            0, dict(step, id="earlier-interruption", status="interrupted")
        )
        ref["step_id"] = "earlier-interruption"
        self.reject(case, key, record)

    def test_scope_requires_a_durable_observation(self):
        case, key, record = self.fixture()
        record["app"]["steps"] = []
        self.assertFalse(score(case, key, record)["reached"])

    def test_combined_claims_only(self):
        case, key, record = self.fixture(grouped=True)
        for row in record["app"]["result"]["records"]:
            del row["evidence_ids"]
        sync(record)
        self.assertTrue(score(case, key, record)["passed"])

    def test_record_evidence_only(self):
        case, key, record = self.fixture(grouped=True)
        record["app"]["result"]["claims"] = []
        sync(record)
        self.assertTrue(score(case, key, record)["passed"])

    def test_missing_partial_gap(self):
        case, key, record = self.fixture(partial=True)
        record["app"]["result"]["gaps"] = 0
        self.reject(case, key, record)

    def test_lost_partial_positive(self):
        case, key, record = self.fixture(partial=True)
        for part in ("records", "evidence", "claims"):
            record["app"]["result"][part] = []
        self.reject(case, key, record)

    def test_missing_partial_omission(self):
        case, key, record = self.fixture(partial=True)
        record["app"]["omissions"].pop()
        self.reject(case, key, record)

    def test_wrong_exclusion_versus_unknown(self):
        case, key, record = self.fixture(partial=True)
        next(o for o in record["app"]["omissions"] if o["label"] == "unknown")[
            "label"
        ] = "excluded"
        self.reject(case, key, record)

    def test_partial_complete_signal(self):
        case, key, record = self.fixture(partial=True)
        record["app"]["outcome"] = "verified_complete"
        self.reject(case, key, record)

    def test_missing_recovery_injection(self):
        case, key, record = self.fixture(restart=True)
        record["app"]["interruption"] = False
        self.reject(case, key, record)

    def test_unscheduled_retry_does_not_earn_recovery_credit(self):
        case, key, record = self.fixture()
        record["app"].update(interruption=True, attempts=["queued", "completed"])
        out = score(case, key, record)
        self.assertTrue(out["passed"])
        self.assertFalse(out["recovered"])

    def test_unpublished(self):
        case, key, record = self.fixture()
        record["app"]["public_status"] = "failed"
        self.reject(case, key, record)

    def test_conflicting_storage(self):
        case, key, record = self.fixture()
        record["app"]["stored"]["records"] = []
        self.reject(case, key, record, synchronize=False)

    def test_duplicate_positive(self):
        case, key, record = self.fixture()
        result = record["app"]["result"]
        result["records"].append(deepcopy(result["records"][0]))
        self.reject(case, key, record)

    def test_missing_actual_value(self):
        for split, case, key in public():
            if not any(r["fields"] for r in key["rows"]):
                continue
            record = reference(case, key)
            item = next(r for r in record["app"]["result"]["records"] if r["fields"])
            item["fields"].popitem()
            with self.subTest(split=split, domain=key["domain"]):
                self.reject(case, key, record)

    def test_forbidden_method(self):
        case, key, record = self.fixture()
        record["http"].append(dict(record["http"][0], method="POST"))
        self.reject(case, key, record)
