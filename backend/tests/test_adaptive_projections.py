"""Projection, attribution and scope for multi-level read-only records."""

import pytest

from app.agent.adaptive import samples
from app.agent.adaptive.inventory import Sheet, describe
from app.agent.adaptive.evidence import Assessment
from app.agent.adaptive.read_scope import listing_request
from app.agent.adaptive.requirements import compile_request
from test_adaptive_observation import inventory
from test_environment_intelligence import lab  # noqa: F401


@pytest.mark.parametrize("lead", ["List the names of", "Identify names of", "Find the names of"])
@pytest.mark.parametrize("count, total", [("exactly four", 4), ("all", None)])
def test_intrinsic_field_can_precede_a_quantified_subject(lead, count, total):
    spec = compile_request(f"{lead} {count} fixtures with a mass of at most 300 g.")
    assert not spec.issues and not listing_request(spec)
    assert spec.maximum == spec.minimum == total and spec.exhaustive == (total is None)
    assert spec.target == "fixtures"
    assert spec.roles()["fields"] == ["names"]
    assert spec.roles()["mandatory"] == ["fixtures", "a mass of at most 300 g"]
    assert samples.requirements(spec)


def test_an_attribute_does_not_arbitrarily_replace_the_object():
    spec = compile_request("List three names with a middle initial.")
    assert spec.target == "names" and not spec.roles()["fields"]
    for field in ("first names", "usernames", "names on file"):
        spec = compile_request("List the " + field + " of exactly two members.")
        assert not spec.roles()["fields"] or field in spec.roles()["fields"]


def test_recipient_requests_do_not_turn_into_inventory_queries():
    goal = "Find four fixtures. Give their names"
    direct = compile_request(goal + ".")
    assert direct.roles()["fields"] == ["names"] and not listing_request(direct)
    for other in (" to Alex.", " and tell Jan.", " to the moderator."):
        assert listing_request(compile_request(goal + other))


body = "<p>This fixture has an amber seal.</p>"
link = "<h2><a href='/plate'>Ember</a></h2>"
table = "<h3>Finish</h3><ul><li>clear coat</li><li>gold edge</li></ul>"


@pytest.mark.browser
@pytest.mark.parametrize("parts", [link + body + table, link + table + body, link + body + table.replace("ul>", "ol>")])
async def test_a_subordinate_list_preserves_the_title_quote_and_evidence(lab, parts):  # noqa: F811
    page = await inventory(lab, f"<main><h1>Fixtures</h1><article>{parts}</article></main>")
    assert not page["uncertain"] and not page["truncated"] and len(page["rows"]) == 1
    row = page["rows"][0]
    assert row["name"] == "Ember" and row["text"] == "This fixture has an amber seal."
    assert "Finish clear coat gold edge" in row["quote"]
    sheet = Sheet("https://local.invalid/", 1, 1, page, True)
    spec = compile_request("Find all fixtures. Return their names.")
    record = describe(spec, "Ember", [(sheet, row)], Assessment(spec, "Ember"))
    assert record["classification"] == "match" and record["fields"] == {"names": "Ember"}
    assert record["field_sources"] == {"names": 1}
    ref = record["witnesses"][0]["spans"][0]
    assert row["quote"][ref["start"] : ref["end"]] == row["text"]
    assert "gold edge" in samples.summary("Ember", [(sheet, row)]).text


@pytest.mark.browser
@pytest.mark.parametrize(
    "note",
    [
        "<h2>Another item</h2><ul><li>clear coat</li></ul>",
        "<h3>Missing</h3><ul><li>No seal</li></ul>",
        "<h3>Deprecated</h3><ul><li>not a fixture</li></ul>",
        "<h3>Annotations</h3><ul><li>The height is wrong</li></ul>",
        "<h3>Annotations</h3><ul><li>150 g</li></ul>",
        "<h3>Annotations</h3><ul><li><a href='/b'>other</a></li></ul>",
        "<h3>Annotations</h3><ul><li>cover<ul><li>kit</li></ul></li></ul>",
        "<h3>Alternate</h3><ul><li><b>Lemon</b> fixture</li></ul>",
        "<h3>Restrictions</h3><ul><li>only available later</li></ul>",
        "<h3>Withdrawn</h3><ul><li>clear coat</li></ul>",
        "<h3>Height</h3><ul><li>unknown</li></ul>",
        "<h3>Sentences</h3><ul><li>The actual fixture has a clip</li></ul>",
    ],
)
async def test_unbound_nested_evidence_cannot_silently_disappear(lab, note):  # noqa: F811
    page = await inventory(lab, f"<main><h1>Fixtures</h1><article>{link}{body}{note}</article></main>")
    if not page["uncertain"]:
        row = page["rows"][0]
        sheet = Sheet("https://source.invalid/index", 1, 1, page, True)
        spec = compile_request("Find all fixtures with a height of at least 10 cm.")
        record = describe(spec, "Ember", [(sheet, row)], Assessment(spec, "Ember"))
        assert record.get("limitation") and record["classification"] == "unknown"
        assert not samples.unqualified(spec, sheet, row)


@pytest.mark.parametrize(
    "directive",
    [
        "Give each one's Width to Pat.",
        "Give each a name.",
        "Give each an envelope.",
        "Give each one a package.",
        "Give me names to Alex.",
        "Show their names to Alex.",
        "Give each one's measurements to them.",
        "Return their names to the owner.",
        "Give each title and mass.",
    ],
)
def test_assignment_or_recipient_is_not_an_intrinsic_projection(directive):
    assert listing_request(compile_request("List all fixtures. " + directive))


@pytest.mark.parametrize(
    "directive",
    [
        "Give each one's width.",
        "Give their volume.",
        "Give its mass.",
        "Give me their names and addresses.",
        "Give their thickness and color.",
        "Show each edge width.",
        "Display their names.",
    ],
)
def test_possessive_projection_works_across_fields(directive):
    assert not listing_request(compile_request("List all fixtures. " + directive))


@pytest.mark.browser
@pytest.mark.parametrize(
    "markup",
    [
        "<del>This fixture has an amber seal.</del>",
        "<del role='presentation'>This fixture has an amber seal.</del>",
        "<div role='deletion'>This fixture has an amber seal.</div>",
        "<p style='text-decoration:line-through'>This fixture has an amber seal.</p>",
        "<p>This fixture <span style='text-decoration:line-through'>has</span> an amber seal.</p>",
        "<strike>This fixture has an amber seal.</strike>",
    ],
)
@pytest.mark.parametrize("before", [True, False])
async def test_visual_deletions_are_not_current_evidence(lab, markup, before):  # noqa: F811
    contents = markup + link if before else link + markup
    page = await inventory(lab, f"<main><h1>Fixtures</h1><article>{contents}</article></main>")
    assert page["uncertain"] and page["truncated"]
    assert not any(r["text"] or r.get("prose_span") for r in page["rows"])


@pytest.mark.parametrize("lead", ["Give the", "Return the"])
@pytest.mark.parametrize(
    "selection",
    [
        "all housings",
        "exactly two clock cases with a length of at most 150 mm",
        "all gauges whose diameter is at least 4 cm",
        "exactly three meters with a base diameter of no less than 8 cm",
    ],
)
def test_a_quantified_identity_query_has_no_recipient(lead, selection):
    goal = f"{lead} names of {selection}."
    spec = compile_request(goal)
    assert not spec.issues
    assert not listing_request(spec)
    assert spec.roles()["fields"] == ["names"]
    assert spec.target in {"clock cases", "gauges", "meters", "housings"}


@pytest.mark.parametrize(
    "goal",
    [
        "Give all labels a replacement.",
        "Give the names of all gauges to Jan.",
        "Give the names of all gauges via text.",
        "Give the names of all gauges another prefix.",
        "Give the names of all gauges and change their units.",
        "Give the names of all gauges; notify the workshop.",
        "Give the names of all gauges in a message.",
        "Give the names of all gauges a new spelling.",
        "Give the names of all gauges their own settings.",
        "Give the names of all gauges with a diameter of at least 2 cm to Sam.",
        "Give the names of all gauges to Sam with a diameter of at least 2 cm.",
        "Give the names of all gauges with an update delivered to Sam by 4 pm.",
        "Give the names of all gauges with an update by email.",
        "Give the names of all gauges whose owners should receive $20.",
        "Give the names of all gauges whose settings are retracted.",
        "Give the names of all gauges with a diameter of 2 cm. Send them.",
        "Return the names of all gauges to Jen.",
        "Return the names of exactly three gauges with a height of at least 20 cm by courier.",
        "Return the names of all gauges and then act.",
        "Return all gauges.",
    ],
)
def test_identity_query_must_not_absorb_a_recipient_or_auxiliary_operation(goal):
    from app.agent.adaptive.read_scope import restriction

    spec = compile_request(goal)
    assert restriction([goal]) or listing_request(spec) or spec.issues


@pytest.mark.parametrize("file_contents", [None, b"", b'{"readings":["abc:N"]}', b"x" * 1024 * 1024])
def test_disputed_grammar_asset_never_clears_an_ambiguous_note(monkeypatch, tmp_path, file_contents):
    from app.agent.adaptive import annotations
    from app.agent.adaptive.language import tokenize

    annotations._readings.cache_clear()
    try:
        monkeypatch.setattr(annotations, "__file__", str(tmp_path / "module.py"))
        if file_contents is not None:
            (tmp_path / "grammatical.json").write_bytes(file_contents)
        assert not annotations.nominal_note(tokenize("Silver coat"))
    finally:
        annotations._readings.cache_clear()


def test_grammatical_resource_contains_only_licensed_readings():
    from app.agent.adaptive import annotations
    import json
    from pathlib import Path

    path = Path(annotations.__file__).with_name("grammatical.json")
    asset = json.loads(path.read_bytes())
    assert asset["licence"] == "https://creativecommons.org/licenses/by/4.0/"
    assert "Princeton University" in asset["disclaimer"]
    records = annotations._readings()
    assert len(records) == 61707 and tuple(sorted(set(records))) == records
    for record in records:
        word, flags = record.split(":")
        assert word.isalpha() and word.islower() and word.isascii() and 2 <= len(word) <= 32
        assert flags and set(flags) <= set("ACNPQV")
        assert flags == annotations.possible(word)
