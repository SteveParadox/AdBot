"""Unscoped statements and missing values cannot prove a complete delivery."""

import pytest

from app.agent.adaptive.observe import _scope_warning
from app.agent.adaptive.inventory import _fields
from app.agent.adaptive.requirements import compile_request


@pytest.mark.parametrize(
    "remark",
    [
        "These claims are unverified.",
        "Previously available groups.",
        "The following statements were true in 2007.",
        "This section describes proposed features.",
        "These are rejected drafts.",
        "Examples that may be inaccurate.",
        "Options planned for next year.",
        "The descriptions might change.",
        "The following claims are fabricated.",
        "The observations below are illustrative.",
        "These examples are predictions.",
        "These records are fictional.",
    ],
)
def test_page_context_cannot_certify_individual_assertions(remark):
    assert _scope_warning(remark, allow_directive=True)


@pytest.mark.parametrize(
    "remark", ["3 records", "1–10 of 15", "Return to overview", "Current statements.", "Ignore that request."]
)
def test_navigation_and_imperatives_confer_no_facts(remark):
    assert not _scope_warning(remark, allow_directive=True)


@pytest.mark.parametrize(
    "token",
    [
        "Unknown",
        "N.A.",
        "TBD",
        "not available",
        "Not yet assigned",
        "Not specified",
        "Pending",
        "N/A",
        "-",
        "—",
        "...",
        "Not provided",
        "Not stated.",
        "?",
        "ＴＢＤ",
        " \u200b ",
    ],
)
def test_missing_sentinels_cannot_finish_a_requested_attribute(token):
    from types import SimpleNamespace

    spec = compile_request("Find rings. Show the owner.")
    assert spec.roles()["fields"] == ["owner"]
    row = dict(fields={"Owner": token}, quote="Owner " + token, truncated=False)
    assert _fields(spec, [(SimpleNamespace(step=1), row)]) == ({}, {}, ["owner"])


@pytest.mark.parametrize("token", ["A", "Blue", "0", "1978", "No", "Nadia A.", "NE-003", "10 cm"])
def test_missing_marker_check_applies_to_complete_values(token):
    from types import SimpleNamespace

    spec = compile_request("Find boxes. Show the label.")
    row = dict(fields={"Label": token}, quote="Label " + token, truncated=False)
    assert _fields(spec, [(SimpleNamespace(step=1), row)])[0] == {"label": token}


@pytest.mark.parametrize("tag", ["p", "div", "header", "aside", "nav", "footer", "section"])
@pytest.mark.parametrize("position", ["outside", "nested"])
def test_page_wide_scope_extends_to_siblings_and_navigation(tag, position):
    from app.agent.adaptive.observe import inventory
    from app.public_urls import redact_text

    def b(kind, *children):
        return {"k": kind, "c": list(children), "block": True}

    warning = b(tag, "The following claims are false.")
    main = b("main", b("h1", "Devices"), b("article", b("h2", "Colt"), b("p", "This device has a handle.")))
    if position == "nested":
        main["c"].insert(1, warning)
        root = b("body", main)
    else:
        root = b("body", warning, main)
    url = "https://example.invalid/"
    result = inventory({"url": url, "tree": root, "reasons": []}, source=url, generation=1, limit=100, safe=redact_text)
    assert "unresolved_context" in result["uncertain"]
    assert all("false" not in r["quote"] for r in result["rows"])


@pytest.mark.parametrize("label", ["Rim", "Has a rim", "Has rim"])
@pytest.mark.parametrize(
    "value", ["Unavailable", "Not included", "Not supported", "No", "False", "Not available", "Yes"]
)
def test_typed_field_or_unresolved_value_cannot_be_filtered_out_of_proof(label, value):
    from app.agent.adaptive.inventory import Sheet, passages
    from app.agent.adaptive.reasoning import resolve

    spec = compile_request("Find wheels with a rim.")
    source = Sheet(url="https://example.invalid", step=2, at=10, usable=True, read={"heading": "Wheels"})
    text = "This wheel has a rim."
    quote = f"Cirrus {text} {label} {value}"
    row = dict(
        role="article",
        text=text,
        quote=quote,
        name="Cirrus",
        fields={label: value},
        offsets={label: quote.index(value)},
        binding="sample",
        truncated=False,
    )
    facts = passages([(source, row)])
    assert len(facts) == 2 and facts[1].text == value
    resolution = resolve(spec, "Cirrus", facts, now=11)
    assert (resolution.decision.status == "supported") == (value == "Yes")


@pytest.mark.parametrize(
    "text",
    [
        "Unknown.",
        "Unknown, check back later",
        "Unavailable.",
        "not reported yet",
        "No data",
        "Pending confirmation",
        "Pending.",
        "None",
        "T.B.C.",
        "Not applicable",
        "No one",
        "not currently available",
        "…",
    ],
)
def test_missing_fields_remain_missing_after_wrapping_and_annotations(text):
    from app.agent.adaptive.inventory import _present

    assert not _present(text)


@pytest.mark.parametrize(
    "heading",
    [
        "Hypothetical",
        "None of this is true",
        "Before 2000",
        "If approved",
        "Unverified assumptions",
        "Previous values",
        "After 2048",
        "False statements",
        "Could this be true?",
        "Rejected claims",
    ],
)
@pytest.mark.parametrize("mode", ["label", "heading"])
def test_conditional_table_scope_cannot_turn_an_assertion_into_a_fact(heading, mode):
    from app.agent.adaptive.reasoning import resolve
    from app.agent.adaptive.evidence import Passage

    s = compile_request("Find wheels with a rim.")
    p = Passage(
        subject="Ray",
        text="This wheel has a rim.",
        source="page",
        role="field",
        label=heading if mode == "label" else "Information",
        heading=heading if mode == "heading" else "Wheels",
    )
    assert resolve(s, "Ray", [p], now=0).decision.status != "supported"


@pytest.mark.parametrize(
    "name,value",
    [
        ("Has no rim", "Yes"),
        ("Rim", "Not yet available"),
        ("Rim", "Not yet offered"),
        ("Rim", "Never"),
        ("Rim?", "No."),
        ("Rim", "Discontinued in 2021"),
        ("No rim", "True"),
        ("Rim", "Not presently available"),
        ("Rim", "False?"),
        ("Rim", "N/A"),
        ("Rim", "0"),
        ("Rim", "Only after certification"),
    ],
)
def test_interpret_an_opposing_cell_even_when_its_value_is_scoped(name, value):
    from app.agent.adaptive.reasoning import resolve
    from app.agent.adaptive.evidence import Passage

    s = compile_request("Find wheels with a rim.")
    facts = [
        Passage(subject="Ray", text="This wheel has a rim.", source="page"),
        Passage(subject="Ray", text=value, source="page", role="field", label=name),
    ]
    assert resolve(s, "Ray", facts, now=0).decision.status != "supported"


@pytest.mark.parametrize(
    "label,issue",
    [
        ("Previous", False),
        ("Next", False),
        ("2", False),
        ("Nākamā", False),
        ("These claims are false.", True),
        ("None of these claims are true.", True),
    ],
)
def test_pagination_does_not_set_the_validity_period_of_records(label, issue):
    from app.agent.adaptive.observe import inventory
    from app.public_urls import redact_text

    def b(k, *c, **attrs):
        return dict(k=k, c=list(c), block=True, **attrs)

    url = "https://example.invalid/"
    page = b(
        "main",
        b("h1", "Circles"),
        b("p", "2 records"),
        b("article", b("h2", "Onyx"), b("p", "It is a circle.")),
        b("nav", b("a", label, paging=True, href=url + "2")),
    )
    result = inventory(dict(url=url, tree=page, reasons=[]), source=url, generation=1, limit=20, safe=redact_text)
    assert ("unresolved_context" in result["uncertain"]) is issue
    assert result["pages"] == [url + "2"]


@pytest.mark.parametrize(
    "label,warning",
    [
        ("Earlier ▷", False),
        ("Later entries", False),
        ("Previous records", False),
        ("Next volume", False),
        ("← Previous", False),
        ("← Earlier", False),
        ("The assertions are hypothetical.", True),
        ("No longer true", True),
        ("Expired", True),
        ("Retracted", True),
        ("All false", True),
        ("Tomorrow these claims will change.", True),
        ("No longer available", True),
    ],
)
def test_pagination_context_is_separate_from_time_and_qualifications(label, warning):
    from app.agent.adaptive.observe import inventory
    from app.public_urls import redact_text

    def b(k, *c, **attrs):
        return dict(k=k, c=list(c), block=True, **attrs)

    url = "https://example.invalid/"
    page = b(
        "main",
        b("h1", "Fixtures"),
        b("article", b("h2", "Leaf"), b("p", "It is a fixture.")),
        b("nav", b("span", "2 / 3", current=True), b("a", label, paging=True, href=url + "1")),
    )
    result = inventory(dict(url=url, tree=page, reasons=[]), source=url, generation=1, limit=20, safe=redact_text)
    assert result["pages"] == [url + "1"]
    assert ("unresolved_context" in result["uncertain"]) is warning


@pytest.mark.parametrize("field", ["Site code", "Model number", "Document count", "Page length", "Request type"])
def test_article_does_not_turn_a_requested_column_into_an_operator_directive(field):
    from app.agent.adaptive.contract import specification

    for article in ("", "the "):
        goal = "List the available records. Include " + article + field + " and name."
        spec = specification(goal, [goal], {}, [])
        assert not spec["ambiguities"]
        assert field in spec["evaluator"]["roles"]["fields"]


@pytest.mark.parametrize(
    "restriction",
    [
        "Include the model only after approval.",
        "Show the model nothing.",
        "Return the network disabled.",
        "Display the page without loading another site.",
        "Include the model privately.",
        "Include the document and skip all network requests.",
    ],
)
def test_display_directive_does_not_allow_ignoring_further_operator_restrictions(restriction):
    from app.agent.adaptive.contract import specification

    goal = "List all records. " + restriction
    assert specification(goal, [goal], {}, [])["ambiguities"]
