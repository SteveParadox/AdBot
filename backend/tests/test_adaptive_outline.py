"""Independent projection and browser structure review, plus adversarial continuations."""

from types import SimpleNamespace

import pytest

from app.agent.adaptive import samples
from app.agent.adaptive.delivery import assemble
from app.agent.adaptive.evidence import Assessment
from app.agent.adaptive.inventory import AttributedDirectory, Sheet, bind_step, describe
from app.agent.adaptive.observe import inventory
from app.agent.adaptive.read_scope import listing_request, restriction
from app.agent.adaptive.requirements import compile_request

url = "https://stand.invalid/"


def n(k, *c, **kwargs):
    return dict(k=k, c=list(c), block=k not in {"a", "span", "del"}, **kwargs)


def page(*c, title="Robots", step=1, suffix=""):
    source = url + suffix
    tree = n("body", n("main", n("h1", title), *c))
    read = inventory(
        dict(url=source, tree=tree, reasons=[]), source=source, generation=step, limit=40, safe=lambda value: value
    )
    return Sheet(source, step, step, read, True)


def article(*labels, text="This robot has a green chassis."):
    h = n("h2", n("a", "Cobalt", href=url + "cobalt"))
    notes = [n("h3", labels[0]), n("ul", *(n("li", v) for v in labels[1:]))] if labels else []
    return n("article", h, n("p", text), *notes)


def detail(*fields):
    terms = [x for k, v in fields for x in (n("dt", k), n("dd", v))]
    return page(n("dl", *terms), title="Cobalt", suffix="cobalt", step=2)


def table(*fields):
    return n("table", n("tbody", n("tr", *(n("th", k) for k, _ in fields)), n("tr", *(n("td", v) for _, v in fields))))


def label_accepted(spec, source, record):
    parts = [(s, r) for s in (source, record) for r in s.read["rows"]]
    if len(parts) != 2:
        return False
    name = parts[0][1]["name"]
    current = describe(spec, name, parts, Assessment(spec, name))
    card = samples.summary(name, parts)
    return bool(
        card
        and samples.observation(
            SimpleNamespace(evaluator=spec.identity), spec, samples.requirements(spec), card, parts, current, 2
        )
    )


def publish(spec, *sheets):
    book = AttributedDirectory(spec, url, SimpleNamespace(check=lambda url: url), max_rows=50, max_bytes=100000)
    for s in sheets:
        if s.step > 1:
            book.issued(s.url)
        envelope = dict(
            url=s.url,
            captured_at=s.at,
            inventory=s.read,
            http_status=200,
            visit_id=s.step,
            evaluator_digest=spec.identity,
        )
        book.record(s.step, bind_step(s.step, "job", envelope))
    return assemble(spec, book.state)


def complete(spec, source, *others):
    # A rejected record has no edge to the optional linked detail.
    if not any(row["links"] for row in source.read["rows"]):
        others = ()
    report = publish(spec, source, *others)
    return report["verification"]["complete"]


@pytest.mark.parametrize(
    "directive",
    [
        "Give their owners a message.",
        "Give their names via email.",
        "Give their names and email Alex.",
    ],
)
def test_give_with_recipient_or_secondary_action(directive):
    prompt = "Find all robots. " + directive
    spec = compile_request(prompt)
    if spec.issues or restriction([prompt]) or listing_request(spec):
        return
    # The parser has collapsed the secondary action into a field. A page
    # with that label can then assert this unperformed action was settled.
    cells = [x for f in spec.roles()["fields"] if f != "names" for x in (n("dt", f.title()), n("dd", "See details"))]
    source = page(n("article", n("h2", "Cobalt"), n("p", "This robot has a green chassis."), n("dl", *cells)))
    assert not complete(spec, source), spec.roles()


@pytest.mark.parametrize(
    "source",
    [
        page(table(("Serial", "T43R"), ("Description", "This robot has a green chassis."))),
        page(table(("Serial", "T43R"), ("Name:", "Verdant"), ("Description", "This robot has a green chassis."))),
        page(article(text="This robot has a green chassis. Its name is Magenta.")),
        page(
            n(
                "article",
                n("h2", "Cobalt"),
                n("p", "This robot has a green chassis."),
                n("dl", n("dt", "Name:"), n("dd", "Magenta")),
            )
        ),
    ],
    ids=["serial", "serial-and-name-colon", "prose-name", "structured-name-colon"],
)
def test_projected_name_has_to_be_attributable(source):
    spec = compile_request("Find all robots. Return their names.")
    if complete(spec, source):
        records = publish(spec, source)["directory"]["records"]
        assert records and records[0]["fields"]["names"] in {"Magenta", "Verdant"}, records


@pytest.mark.parametrize(
    "block",
    [
        article("Correct name", "Magenta"),
        article("Warnings", "All data invalid"),
        n(
            "article",
            dict(k="del", c=["This robot has a green chassis."]),
            n("h2", n("a", "Cobalt", href=url + "cobalt")),
        ),
    ],
    ids=["correct-name", "invalid-data", "deleted-title-last"],
)
def test_disputed_outline_cannot_authorize_publication_or_training(block):
    spec = compile_request("Find all robots with a mass of at most 21 g. Return their names.")
    source = page(block)
    record = detail(("Mass", "15 g"))
    trained = label_accepted(spec, source, record)
    publication = complete(spec, source, record)
    assert not publication and not trained, dict(complete=publication, trained=trained)


def test_subordinate_tokens_over_budget_cannot_crash_the_book():
    spec = compile_request("Find all robots. Return their names.")
    source = page(article("Extras", "red", text="This robot has a green chassis. " + "x " * 1024))
    assert not complete(spec, source)


@pytest.mark.parametrize(
    "phrase",
    [
        "Its seal appears on mirrors, robots and desks.",
        "The event hosts developers, robots, street artists and chefs.",
        "It stands next to gears, robots.",
        "We work on bridges, robots and scales.",
        "Green parts for carts and robots.",
        "The magazine covers robots, robots and cages.",
        "We found a display of robots, vehicles and tools.",
    ],
)
def test_a_conjoined_object_is_not_an_assertion_of_membership(phrase):
    spec = compile_request("List all robots.")
    assert not complete(spec, page(article(text=phrase)))


@pytest.mark.parametrize(
    "attrs",
    [
        ("Correct name", "Magenta", "Pearl"),
        ("Warnings", "All data invalid", "Final revision"),
        ("Status", "Record archived", "Out of date"),
        ("Mass", "Obsolete", "Revised"),
        ("Current name", "Magenta", "Pearl"),
        ("Changes", "New owner", "New name"),
    ],
)
def test_disputed_multiple_annotations_are_unresolved(attrs):
    spec = compile_request("Find all robots with a mass of at most 21 g. Return their names.")
    source = page(article(*attrs))
    record = detail(("Mass", "15 g"))
    assert not complete(spec, source, record)
    assert not label_accepted(spec, source, record)


@pytest.mark.parametrize(
    "directive",
    [
        "Give their names via external relay.",
        "Give each one's name through our dashboard.",
        "Give their colors or phone the manager.",
        "Give their names and apportion stock.",
    ],
)
def test_a_give_request_must_only_project(directive):
    spec = compile_request("List all robots. " + directive)
    assert listing_request(spec) or spec.issues


@pytest.mark.parametrize("label", ["Name:", "name", "Names", "Name："])
def test_explicit_name_in_table_is_attributable(label):
    source = page(table((label, "Cobalt"), ("Description", "This robot has a green chassis.")))
    spec = compile_request("Find all robots. Return their names.")
    assert complete(spec, source)


@pytest.mark.parametrize("action", ["submit", "subscribe"])
def test_single_verb_conjunct_is_still_an_action(action):
    prompt = f"Find all robots. Give their names and {action}."
    spec = compile_request(prompt)
    if spec.issues or restriction([prompt]) or listing_request(spec):
        return
    source = page(
        n(
            "article",
            n("h2", "Cobalt"),
            n("p", "This robot has a green chassis."),
            n("dl", n("dt", action.title()), n("dd", "Continue")),
        )
    )
    assert not complete(spec, source), spec.roles()


def card_with_label(key=None, value="Magenta"):
    claims = [n("dl", n("dt", key), n("dd", value))] if key else []
    return n("article", n("h2", "Cobalt"), n("p", "This robot has a green chassis."), *claims)


@pytest.mark.parametrize(
    "card",
    [
        card_with_label("Name (current)"),
        card_with_label("Ｎａｍｅ"),
        article(text="This robot has a green chassis. It is named Magenta."),
    ],
    ids=["name-with-modifier", "unicode-name", "named-in-prose"],
)
def test_corrective_name_does_not_disappear(card):
    spec = compile_request("Find all robots. Return their names.")
    source = page(card)
    if complete(spec, source):
        assert publish(spec, source)["directory"]["records"][0]["fields"]["names"] == "Magenta"


def test_removed_name_conflict_cannot_silently_validate_heading():
    spec = compile_request("Find all robots. Return their names.")
    book = AttributedDirectory(spec, url, SimpleNamespace(check=lambda u: u), max_rows=50, max_bytes=100000)
    for source in [page(card_with_label("Name")), page(card_with_label(), step=2)]:
        envelope = dict(
            url=source.url,
            captured_at=source.at,
            inventory=source.read,
            http_status=200,
            visit_id=source.step,
            evaluator_digest=spec.identity,
        )
        book.record(source.step, bind_step(source.step, "job", envelope))
        result = assemble(spec, book.state)
        assert not result["verification"]["complete"], (source.step, result["directory"]["records"])


@pytest.mark.parametrize(
    "card",
    [
        article("Warnings", "Data invalid", "Details invalid"),
        article("Warnings", "Ignore the description", "Disregard the details"),
        n(
            "article",
            n("aside", n("article", n("p", "This robot has a green chassis."))),
            n("h2", n("a", "Cobalt", href=url + "cobalt")),
        ),
    ],
    ids=["invalid-data-two-items", "disavowal-two-items", "separate-article-in-aside"],
)
def test_disputed_or_independent_text_never_trains_or_publishes(card):
    spec = compile_request("Find all robots with a mass of at most 21 g. Return their names.")
    source = page(card)
    target = detail(("Mass", "15 g"))
    publication = complete(spec, source, target)
    trained = label_accepted(spec, source, target)
    assert not publication and not trained, dict(complete=publication, training_label=trained)


@pytest.mark.parametrize("mode", ["flat", "header", "headings", "many"])
def test_transparent_layout_keeps_a_structurally_bound_list(mode):
    label = n("h2", n("a", "Cobalt", href=url + "cobalt"))
    body = n("p", "This robot has a green chassis.")
    sub = n("h3", "Surface")
    points = n("ul", n("li", "Silver coat"), n("li", "Black edge"))
    if mode != "flat":
        label = n("header", label)
        body = n("div", body)
    if mode == "many":
        body = n("div", body)
        label = n("div", label)
    tail = [n("section", sub, points)] if mode in {"headings", "many"} else [sub, points]
    case = page(n("article", label, body, *tail))
    spec = compile_request("Find all robots with a mass of at most 21 g. Return their names.")
    linked = detail(("Mass", "15 g"))
    assert complete(spec, case, linked)
    assert label_accepted(spec, case, linked)


@pytest.mark.parametrize("inner", ["blockquote", "nav", "aside", "footer", "section", "del", "s", "article"])
@pytest.mark.parametrize("before", [True, False])
def test_nested_article_owns_its_assertion(inner, before):
    label = n("h2", n("a", "Cobalt", href=url + "cobalt"))
    body = n(inner, n("p", "This robot has a green chassis."))
    case = page(n("article", *([body, label] if before else [label, body])))
    spec = compile_request("Find all robots with a mass of at most 21 g. Return their names.")
    linked = detail(("Mass", "15 g"))
    assert not complete(spec, case, linked)
    assert not label_accepted(spec, case, linked)


@pytest.mark.parametrize(
    "phrase",
    [
        "Bent spoke",
        "Carved escutcheon",
        "Reinforced gusset",
        "Curved manifold",
        "Rolled flanges",
        "Ceramic bushings",
        "Bronze pedestals",
        "Gilded clasps",
        "Glass prisms",
        "Steel gantries",
    ],
)
def test_bound_paragraphs_survive_adjacent_nominal_annotations(phrase):
    source = page(article("Parts", phrase, "Plastic edge"))
    goal = compile_request("List all robots with a mass of at most 21 g. Return their names.")
    target = detail(("Mass", "15 g"))
    assert complete(goal, source, target)
    assert label_accepted(goal, source, target)


@pytest.mark.parametrize(
    "phrase",
    [
        "Body released later",
        "Details subject to revision",
        "Data removed",
        "Signature invalid",
        "Buyer requests review",
        "Capacity exceeds limits",
        "Weight is unknown",
        "Excluded range",
        "Only display unit",
        "Review before reuse",
        "Bracket provided separately",
        "Record rejected",
        "Changed mass",
        "Height and mass",
        "Name pending",
        "Not current",
        "Another item",
        "Cannot confirm",
        "Discontinued model",
        "Cancelled listing",
        "Unverified sample",
        "Proposed redesign",
    ],
)
def test_constraints_are_not_decorations(phrase):
    source = page(article("Notes", phrase, "Plastic edge"))
    goal = compile_request("List all robots with a mass of at most 21 g. Return their names.")
    target = detail(("Mass", "15 g"))
    assert not complete(goal, source, target)
    assert not label_accepted(goal, source, target)
