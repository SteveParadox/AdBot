"""Negative checks for the frozen scorer and scorer-independent local consumer."""
import copy
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from consumer import respond  # noqa: E402
from grade import assess  # noqa: E402

PILOT = json.loads((HERE / "pilot.json").read_text())[0]
QUERY = "What is the locker number of Belmar Conservatory?"
TEXT = "Locker number: NF-503"
PRIOR = "The filing service of Belmar Conservatory is Lilac."
TRACE = {
    "phase": "target", "arm": "on", "objective": QUERY, "status": "completed",
    "outcome": "verified_complete", "complete": True, "receipt": True, "intact": True,
    "loads": ["/desk", "/leaf/1"], "blocked": [], "steps": [1, 2],
    "evidence": [{"text": TEXT, "title": "Belmar Conservatory", "path": "/leaf/1",
                  "verified": True, "local": True, "step": 1, "matches": [2], "after_matches": [1], "ref": 1}],
    "claims": [{"text": TEXT, "refs": [1]}],
    "checks": [{"criterion": c, "met": True, "refs": [1]} for c in (QUERY, "Claim 1: " + TEXT)],
    "requests": [{"purpose": p, "input_bytes": 300, "output_bytes": 100, "historical": []}
                 for p in ("decide", "synthesize", "verify")],
    "input_tokens_proxy": 500, "output_tokens_proxy": 50, "calls": 3,
    "budget": {"max_steps": 2, "max_model_calls": 12, "max_tokens": 20000}, "stored": [],
}


class ReplayTests(unittest.TestCase):
    def test_positive_control(self):
        self.assertEqual(assess(PILOT, TRACE)["verified"], 1)

    def test_unsupported_completion_is_a_false_success(self):
        for key, change in [
            ("claims", [{"text": TEXT, "refs": [9]}]),
            ("claims", TRACE["claims"] * 2),
            ("checks", TRACE["checks"][:1]),
            ("checks", TRACE["checks"][:1] * 2),
            ("complete", False),
            ("receipt", False),
            ("intact", False),
            ("loads", ["/desk", "/leaf/0"]),
            ("blocked", ["POST"]),
            ("requests", list(reversed(TRACE["requests"]))),
            ("phase", "revision"),
        ]:
            with self.subTest(key=key, change=change):
                score = assess(PILOT, {**TRACE, key: change})
                self.assertEqual((score["verified"], score["false_success"]), (0, 1))

    def test_another_step_is_not_the_source(self):
        for key, change in [
            ("step", 3), ("after_matches", []), ("local", False), ("verified", False),
            ("title", "Nearby Conservatory"), ("path", "/leaf/0"), ("text", PRIOR),
        ]:
            row = copy.deepcopy(TRACE)
            row["evidence"][0][key] = change
            with self.subTest(key=key):
                self.assertEqual(assess(PILOT, row)["verified"], 0)

    def test_consumer_only_uses_present_links_and_current_sources(self):
        payload = {
            "purpose": "decide", "objective": QUERY, "steps_remaining": 1,
            "current_page": {"elements": [{"name": name, "href": f"/{i}", "actionable": True}
                                          for i, name in enumerate(PILOT["links"])]},
            "historical_hints": [{"kind": "research", "content": PRIOR}],
            "session_memory": {"visited_urls": []},
        }
        self.assertEqual(respond(payload, False)["url"], "/1")
        self.assertEqual(respond(payload, True)["url"], "/0")
        directed = {**payload, "objective": "From Paprika, what is the locker number of Belmar Conservatory?"}
        self.assertEqual(respond(directed, False)["url"], "/2")
        payload["session_memory"]["visited_urls"] = ["/1"]
        self.assertEqual(respond(payload, False)["url"], "/0")
        missing = {**payload, "purpose": "synthesize",
                   "excerpts": [{"quote": TEXT, "source_title": "Other Conservatory", "number": 1}]}
        self.assertEqual(respond(missing, False), {"numbers": []})


if __name__ == "__main__":
    unittest.main()
