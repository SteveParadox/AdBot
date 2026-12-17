"""Independent postflight on the public static tables, outside the isolated application."""

from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

import pytest

from scripts.adbot_gym4 import frozen, jobs


class PublicTable(HTMLParser):
    """The published controls have plain HTML cells. Reject unexpected content in a row."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = Counter()
        self.current = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.current = []
        elif tag == "td":
            if self.current is None or attrs:
                raise ValueError("Unexpected cell")
            self.cell = ""
        elif self.cell is not None:
            raise ValueError("Unexpected nested markup in a static source")

    def handle_data(self, data):
        if self.cell is not None:
            self.cell += data

    def handle_endtag(self, tag):
        if tag == "tr":
            if self.current:
                self.rows[tuple(self.current)] += 1
            self.current = None
        if tag == "td":
            self.current.append(" ".join(self.cell.split()))
            self.cell = None


def witnessed(case, receipt):
    available = {}
    for path, body in case.input["pages"].items():
        table = PublicTable()
        table.feed(body)
        table.close()
        available[f"http://127.0.0.1:{receipt['port']}" + path] = table.rows
    for _, cells, _, url in receipt["records"]:
        if url not in available or not available[url][tuple(cells)]:
            return False
        available[url][tuple(cells)] -= 1
    return True


def test_spurious_in_scope_citation_is_rejected():
    case = next(c for c in jobs.catalog("development") if len(c.input["pages"]) > 1)
    item = ["row", case.answer["rows"][0], 1, "http://127.0.0.1:34567/items"]
    receipt = {"records": [item], "port": 34567}
    assert witnessed(case, receipt)
    item[3] += "?page=2"
    assert not witnessed(case, receipt)


def test_each_reported_table_row_has_a_corresponding_source_cell():
    directory = Path(__file__).resolve().parents[3] / "docs/intelligence/stage4/evaluation-results"
    receipts = list(directory.glob("job-*.json"))
    assert receipts
    for path in receipts:
        data = frozen.parse(path.read_bytes())
        assert data["manifest"] == frozen.MANIFEST
        cases = jobs.catalog(data["split"])
        for case, row in zip(cases, data["result"]["rows"], strict=True):
            assert row["id"] == case.id
            receipt = row["receipt"]
            assert row["passed"] is jobs.accepted(case, receipt)
            if row["passed"] or receipt.get("records"):
                assert witnessed(case, receipt), path.name


def test_unexpected_inline_elements_are_not_used_as_visible_evidence():
    table = PublicTable()
    with pytest.raises(ValueError):
        table.feed("<tr><td><script>invisible</script></td></tr>")
