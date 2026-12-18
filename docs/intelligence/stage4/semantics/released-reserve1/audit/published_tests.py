"""Exercise the original grader tests on the retired catalog in isolation."""
from __future__ import annotations

import compose
from first_audit import PIN
import grade
import test_grade


class PublishedIntegrity(test_grade.Integrity):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.labels = grade.open_panel("reserve", PIN)
        cls.outputs = [{"id": x["id"], "prediction": x["truth"]} for x in cls.rows]

    def test_source_round_trip(self):
        self.assertEqual(compose.read("reserve"), (self.rows, self.labels))
