"""A complete named source and a partial edition label must agree."""

import pytest

from app.agent.discovery import requested_link, source_identity
from app.agent.source_scope import observe
from app.security import Policy


@pytest.mark.parametrize(("requested", "short", "valid"), [
    ("Birch Bulletin 2012", "2012", True),
    ("Birch Bulletin 2012", "2019", False),
    ("Birch Bulletin 2012", "Edition 2019", False),
    ("Moor Notice v3", "v3", True),
    ("Moor Notice v3", "v4", False),
    ("Moor Notice 7", "5", False),
    ("Tanner Reports 2011 2013", "2011 2013", True),
    ("Tanner Reports 2011 2013", "2013 2011", False),
    ("Hilltop Scheme 2031", "2031 Edition", True),
    ("Hilltop Scheme 2031", "Revision 2031", True),
    ("Hilltop Scheme 2031", "2032 Edition", False),
    ("Hilltop Scheme 2031", "2031 Draft", False),
])
@pytest.mark.parametrize("short_title", [False, True])
def test_edition_consistency_between_title_and_url(requested, short, valid, short_title):
    label, path = (short, requested) if short_title else (requested, short)
    url = "https://data.test/" + path.lower().replace(" ", "-")
    assert source_identity(requested, label, url) == ("full" if valid else "conflict")
    entry = {"ordinary_link": True, "role": "link", "name": label, "href": url,
             "visible": True, "actionable": True}
    index = {"url": "https://data.test/", "elements": [entry]}
    assert bool(requested_link(index, requested, Policy(["data.test"]), [])) == valid
    state = {"planning": {"specification": {"objective": f"Visit {requested}. What is the limit?"}}}
    assert observe(state, requested, {"url": url, "title": label}) == valid
