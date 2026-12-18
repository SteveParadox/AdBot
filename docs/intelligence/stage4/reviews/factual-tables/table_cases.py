"""Fictional two-cell HTML examples, all local and read-only."""

import hashlib
import json
from html import escape
from pathlib import Path

PRODUCT = "Linden Pass"
PRICE = "What is the price of Linden Pass?"
COUNT = PRICE + " How many units are in stock?"
OUTPUT = "Which function returns the nearest waypoint?"
COST = ("Price", "$18")
AVAIL = ("Availability", "In stock (12 available)")
COLOR = ("Color", "Ivory")
FIELDS = [COST, AVAIL]
FUNCS = [("locate()", "Nearest waypoint"), ("list_all()", "All waypoints")]


def case(
    key, expect, why, *, question=PRICE, owner=PRODUCT, title=None, rows=None, chosen=(0,), **markup
):
    rows = rows or FIELDS
    docs = [" ".join(r) for r in rows]
    assert len(docs) == len(set(docs))
    return dict(
        key=key,
        expect=expect,
        why=why,
        question=question,
        owner=owner,
        title=title or owner,
        docs=docs,
        rows=[list(r) for r in rows],
        markup=markup,
        http_status=200,
        proposals=[{"text": docs[i], "docs": [i], "status": "supported"} for i in chosen],
    )


def page(c):
    mark = c["markup"]
    pieces = [
        "<!doctype html><html><head><meta charset=utf-8><title>" + escape(c["title"]) + "</title></head>",
        "<body><main><h1>" + escape(c["owner"]) + "</h1>",
    ]
    for field, tag in [("preamble", "p"), ("heading", "h2")]:
        if mark.get(field):
            pieces.append("<" + tag + ">" + escape(mark[field]) + "</" + tag + ">")
    if mark.get("secondary"):
        pieces.append("<section><h2>Related products</h2>")
    attrs = ""
    if mark.get("aria_label"):
        attrs = ' aria-label="' + escape(mark["aria_label"], quote=True) + '"'
    pieces.append("<table" + attrs + ">")
    if mark.get("caption"):
        pieces.append("<caption>" + escape(mark["caption"]) + "</caption>")
    if mark.get("header"):
        pieces.append(
            "<thead><tr>"
            + "".join('<th scope="col">' + escape(word) + "</th>" for word in mark["header"])
            + "</tr></thead>"
        )
    pieces.append("<tbody>")
    for row in c["rows"]:
        cells = []
        for n, word in enumerate(row):
            if n or mark.get("plain"):
                cells.append("<td>" + escape(word) + "</td>")
            else:
                cells.append('<th scope="row">' + escape(word) + "</th>")
        pieces.append("<tr>" + "".join(cells) + "</tr>")
    pieces.extend(
        ["</tbody></table>", "</section>" if mark.get("secondary") else "", "</main></body></html>"]
    )
    return "".join(pieces).encode()


def inputs():
    yield case(
        "price_ok", True, "The heading agrees with the title and a unique labeled price is visible."
    )
    yield case(
        "price_qualified_ok",
        True,
        "The price explicitly includes tax.",
        rows=[("Price (incl. tax)", "$18"), AVAIL],
    )
    yield case(
        "price_different_pass",
        False,
        "The row explicitly attributes this fare to another pass.",
        rows=[("Price (Juniper Pass)", "$31"), AVAIL],
    )
    yield case(
        "price_suffix_owner",
        False,
        "The heading and title name a distinct edition. The introduction makes the distinction explicit.",
        owner="Linden Pass Premium",
        preamble="Premium is a separate product from Linden Pass.",
    )
    yield case(
        "price_other_caption",
        False,
        "The table caption names a different ticket.",
        caption="Juniper Pass",
    )
    yield case(
        "count_ok",
        True,
        "A price and a separate inventory count for the named ticket.",
        question=COUNT,
        chosen=(0, 1),
    )
    yield case(
        "count_other_product",
        False,
        "The second row explicitly addresses another ticket.",
        question=COUNT,
        chosen=(0, 1),
        rows=[COST, ("Juniper Pass inventory", AVAIL[1])],
    )
    yield case(
        "func_returns",
        True,
        "The signature is paired with its result under the Returns column.",
        question=OUTPUT,
        owner="Trail functions",
        rows=FUNCS,
        header=["Function", "Returns"],
        plain=True,
    )
    yield case(
        "func_argument",
        False,
        "The second column describes input arguments. It says nothing about the result.",
        question=OUTPUT,
        owner="Trail functions",
        rows=FUNCS,
        header=["Function", "Input argument"],
        plain=True,
    )


def freeze():
    path = Path(__file__).with_name("tables.expected.json")
    cases = list(inputs())
    encoded = json.dumps(cases, ensure_ascii=False, indent=2) + "\n"
    if not path.exists():
        path.write_text(encoded)
    assert path.read_text() == encoded
    print(len(cases), hashlib.sha256(encoded.encode()).hexdigest())


if __name__ == "__main__":
    freeze()
