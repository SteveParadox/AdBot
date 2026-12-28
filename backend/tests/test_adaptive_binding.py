"""Only scoped measurements under an attributable statement can contribute a lesson."""

from types import SimpleNamespace

import pytest

from app.agent.adaptive import samples
from app.agent.adaptive.evidence import Passage
from app.agent.adaptive.logic import Status
from app.agent.adaptive.quantities import bounds, compare
from app.agent.adaptive.reasoning import resolve
from app.agent.adaptive.requirements import compile_request
from test_adaptive_observation import inventory
from test_environment_intelligence import lab  # noqa: F401


@pytest.mark.browser
@pytest.mark.parametrize("table", [False, True])
async def test_prose_before_subject_bound_by_position(lab, table):  # noqa: F811
    from app.agent.adaptive import inventory as book

    parts = []
    for name, prose in (("Rain", "Rain is a drum."), ("Fog", "It is not a drum.")):
        item = f'<article><div><p>{prose}</p></div><div><h3><a href="/{name}">{name}</a></h3></div></article>'
        parts.append(f"<tr><td>{item}</td></tr>" if table else item)
    records = "".join(parts)
    if table:
        records = f"<table>{records}</table>"
    result = await inventory(lab, f"<main><h1>Drums</h1>{records}</main>")
    assert not result["truncated"] and not result["uncertain"]
    sheet = SimpleNamespace(read=result, step=1, url="https://source.invalid/index", at=123)
    first, other = result["rows"]
    assert first["text"] == "Rain is a drum." and other["text"] == "It is not a drum."
    for row in (first, other):
        assert row["role"] == "article"
        assert row["links"] == [sheet.url.replace("index", row["name"])]
        assert row["quote"] == row["text"] + " " + row["name"]
        items = [(sheet, row)]
        [source] = book._witnesses(items, book.passages(items))
        [proof] = source["spans"]
        assert proof["start"] == 0 and proof["end"] == len(row["text"])


@pytest.mark.browser
@pytest.mark.parametrize("outer", [
    "<table><tr><th>Prior state</th></tr><tr><td>{0}</td></tr></table>",
    "<table><tr><td>{0}</td><td>No longer true</td></tr></table>",
    "<table><tr><td>Wrong{0}</td></tr></table>",
    "<table><tr><td>{0}{0}</td></tr></table>",
    "<table><caption>Withdrawn</caption><tr><td>{0}</td></tr></table>",
    "<article><p>The sea.</p><h2>Sea</h2><p>Withdrawn</p></article>"
])
async def test_ambiguous_record_scope(lab, outer):  # noqa: F811
    item = "<article><h2>Sea</h2><p>It is a drum.</p></article>"
    result = await inventory(lab, f"<main><h1>Drums</h1>{outer.format(item)}</main>")
    assert result["uncertain"] and not result["rows"]


@pytest.mark.parametrize("prose, allowed", [
    ("Mist is a bell with a handle.", True),
    ("Mist is a bell that has a wide mouth.", True),
    ("Mist is a bell which carries silver bands.", True),
    ("Mist is a bell which does ring.", False),
    ("Mist is a bell that was never made.", False),
    ("Mist is a bell that requires assembly if opened.", False),
    ("Mist is a bell carrying a sticker.", True),
    ("Mist is a bell.", True),
    ("Mist is a bell case.", False),
    ("Mist is a bell if assembled.", False),
    ("Mist is a bell with no weight.", False),
    ("Mist is a bell with a weight of two grams.", False),
    ("Mist was a bell with a handle.", False),
    ("Mist is a bell in the plans.", False),
    ("Mist might be a bell.", False),
    ("Mist is not a bell.", False),
    ("Mist is a bell. It is no longer a bell.", False),
    ("Mist recommends a bell.", False),
    ("Morning Mist is a bell.", False),
    ("Lake is a bell with a handle.", False),
])
def test_overt_self_attribution(prose, allowed):
    spec = compile_request("Find bells with a weight of at least 2 g.")
    sheet = SimpleNamespace(read={"heading": "Bells"})
    assert samples.unqualified(spec, sheet, {"name": "Mist", "text": prose, "fields": {}}) is allowed


@pytest.mark.parametrize("key, label, decision", [
    ("speed", "Speed", Status.SUPPORTED),
    ("speed", "Recorded speed", Status.UNKNOWN),
    ("folded length", "Folded length", Status.SUPPORTED),
    ("length", "Folded length", Status.UNKNOWN),
    ("length", "Expected length", Status.UNKNOWN),
    ("length", "Not length", Status.UNKNOWN),
])
def test_exact_nominal_label_is_not_a_past_tense_claim(key, label, decision):
    unit = "m/s" if key == "speed" else "cm"
    spec = compile_request(f"Find all rods with a {key} of at least 23 {unit}.")
    source = Passage(subject="Plum", source="https://local.invalid/", heading="Rods",
                     step=1, observed_at=1, text="Plum is a rod with a handle.")
    detail = Passage(subject="Plum", source="https://local.invalid/a", heading="Plum",
                     step=2, observed_at=1, text=f"25 {unit}", label=label, role="field")
    assert resolve(spec, "Plum", [source, detail], now=2).decision.status == decision


def test_symbol_for_inches_is_terminal_and_case_sensitive():
    inch = bounds("1 in")[0]
    assert inch.unit == "in" and bounds("1 in.")[0].unit == "in"
    assert compare(bounds("at least 25.4 mm")[0], inch) == Status.SUPPORTED
    assert compare(bounds("over 2.54 cm")[0], inch) == Status.CONTRADICTED
    assert bounds("1 in June")[0].unit == ""
    assert bounds("1 in 2026")[0].unit == ""
    assert bounds("1 IN")[0].unit == ""

@pytest.mark.parametrize("modifier", [
    "cleaning service", "riding school", "finishing tool", "washing kit", "manufacturing line",
    "printing business", "measuring cup", "repairing specialist", "dispensing machine",
])
def test_compound_head_invalidates_identity_and_experience(modifier):
    spec = compile_request("List all bicycles with a price under 100.")
    text = f"Birch is a bicycle {modifier}."
    sheet = SimpleNamespace(read={"heading": "Bicycles"})
    from_index = samples.unqualified(spec, sheet, {"name": "Birch", "text": text, "fields": {}})
    card = Passage(subject="Birch", source="https://local.invalid/", heading="Bicycles",
                   step=1, observed_at=1, text=text)
    detail = Passage(subject="Birch", source="https://local.invalid/a", heading="Birch",
                     step=2, observed_at=1, text="40", label="Price", role="field")
    answer = resolve(spec, "Birch", [card, detail], now=2)
    assert (answer.decision.status, from_index) == (Status.UNKNOWN, False)

@pytest.mark.browser
@pytest.mark.parametrize("label", ["", "Retired"])
async def test_single_article_under_list_wrapper_keeps_its_boundary(lab, label):  # noqa: F811
    result = await inventory(lab, f"""
    <main><h1>Collection</h1>
    <ul><li>{label}<article><p>Ash is a rod.</p><h2><a href="/ash">Ash</a></h2></article></li></ul>
    </main>""")
    if label:
        assert result["uncertain"] and not result["rows"]
    else:
        assert not result["uncertain"]
        [row] = result["rows"]
        assert row["quote"] == "Ash is a rod. Ash" and row["text"] == "Ash is a rod."

def test_choose_detail_that_can_resolve_all_remaining_conditions():
    from app.agent.adaptive.inventory import AttributedDirectory
    from app.security import Policy
    from test_adaptive_inventory import envelope, record
    from app.agent.adaptive.observe import _seal

    spec = compile_request("Find one rod with a length of at least 5 m.")
    book = AttributedDirectory(spec, "https://sample.invalid/", Policy(["sample.invalid"]),
                               max_rows=10, max_bytes=20000)
    rows = []
    for name, text in (("Left", "A bag for the rod."), ("Right", "This rod has a handle.")):
        rows.append(record(name=name, text=text, quote=f"{name} {text}", links=[book.base + name]))
    read = dict(rows=[dict(r, offsets={}) for r in rows], heading="Rods", total=2, pages=[],
                version=1, generation=1, truncated=False, uncertain=[])
    book.record(1, envelope(book, _seal(read, book.base)))
    assert all(r["classification"] == "unknown" for r in book.state["records"].values())
    assert len(book.available({})) == 2
    assert book.propose({}).url == book.base + "Right"


@pytest.mark.parametrize("goal, total", [
    ("Find rods with a hook or a clip.", 2),
    ("Find rods with a hook and a clip.", 3),
    ("Find rods with a hook and either a clip or a handle.", 3),
])
def test_proof_distance_counts_logical_requirements(goal, total):
    from app.agent.adaptive.logic import gaps_to_support

    spec = compile_request(goal)
    assert not spec.issues
    assert gaps_to_support(spec, {}) == total
    target, *rest = spec.atoms
    assert gaps_to_support(spec, {target: Status.SUPPORTED}) == total - 1
    assert gaps_to_support(spec, {target: Status.CONTRADICTED}) is None
    if total == 2 and len(rest) > 1:
        assert gaps_to_support(spec, {target: Status.SUPPORTED, rest[0]: Status.SUPPORTED}) == 0

@pytest.mark.parametrize("text, clear", [
    ("The rod joins a right angle to a hinge.", True),
    ("The rod pairs a hollow shaft with a cover.", True),
    ("The rod sits on a metal panel.", True),
    ("The rod carries a ring at each end.", True),
    ("The rod carrying case holds a tool.", False),
    ("The rod caps of the rack have hinges.", False),
    ("The rod joins are on a different rack.", False),
    ("The rod fits for the other item are elsewhere.", False),
    ("A powder coats the top of this rod.", False),
    ("A coating is applied to the rod.", False),
    ("A service for this rod is advertised.", False),
    ("A bearing fits the rod.", False),
    ("This rod cleaning cloth covers a plate.", False),
])
def test_grammatical_subject_not_just_presence_of_a_type(text, clear):
    spec = compile_request("List all rods with a thickness of at most 20 mm.")
    sheet = SimpleNamespace(read={"heading": "Rods"})
    candidate = samples.unqualified(spec, sheet, {"name":"Plum","text": text, "fields": {}})
    a = Passage(subject="Plum", source="https://local.invalid/", heading="Rods",
                step=1, observed_at=1, text=text)
    b = Passage(subject="Plum", source="https://local.invalid/p", heading="Plum",
                step=2, observed_at=1, text="16 mm", label="Thickness", role="field")
    decision = resolve(spec, "Plum", [a,b], now=2).decision
    assert (decision.status == Status.SUPPORTED, candidate) == (clear, clear)
