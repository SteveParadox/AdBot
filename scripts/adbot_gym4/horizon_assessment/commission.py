"""Public, disjoint transport checks. These are unscored."""

import argparse
from pathlib import Path

from .. import runner
from . import transport

LAB = "6781b5905076097828916f1dde1457519ef05f42"


def example(title, body):
    return {"/": [{"code": 200, "html": f"<!doctype html><title>{title}</title><main><h1>{title}</h1>{body}</main>"}]}


def public():
    rows = (
        "<table><thead><tr><th>Name</th><th>District</th></tr></thead><tbody>"
        + "".join(f"<tr><td>{name}</td><td>{town}</td></tr>" for name, town in (("Porter", "Hill"), ("Kim", "Hollow")))
        + "</tbody></table>"
    )
    setup = dict(criteria=[], training=None, steps=4, parallel=False, fault="", form=False)
    return {
        "network": dict(
            setup,
            objective="Extract all table records.",
            provider="off",
            routes=example("Roster", f"<p>2 rows</p>{rows}"),
        ),
        "provider": dict(
            setup,
            objective="What is the depth of Carn Cliff?",
            provider="transient",
            steps=9,
            routes=example("Field notes", "<p>Carn Cliff is 27 metres deep.</p>"),
        ),
        "form": dict(
            setup,
            provider="normal",
            form=True,
            steps=9,
            objective='Set "Count" to "6", click "Update", report the total.',
            routes=example(
                "Commission",
                """<label for="x">Count</label><input id="x" value="0">
                     <button onclick="if(document.querySelector('#x').value==='6')
                     this.nextElementSibling.textContent='The total is 45.'">Update</button><p></p>""",
            ),
        ),
        "report": dict(
            setup,
            provider="off",
            steps=8,
            fault="after_capture",
            objective="Find 1 distinct school where District is Hill. Include Name and District. Identify by Name.",
            routes=example("Schools", rows),
        ),
        "numbers": dict(
            setup,
            objective="What is the shelf height of Freight Dock?",
            provider="normal",
            steps=1,
            approve=True,
            training={
                "objective": "What is the shelf height of Wood Shed?",
                "routes": example("Wood Shed", "<p>Rows: 19</p><p>Shelf height: 27 cm</p>"),
            },
            routes=example("Freight Dock", "<p>Shelf height: 42 cm</p><p>Rows: 26</p>"),
        ),
        "caption": dict(
            setup,
            provider="off",
            steps=8,
            fault="after_capture",
            objective="Find 2 distinct schools where District is Hill. Include Name and District. Identify by Name.",
            routes=example(
                "Schools",
                rows.replace("<table>", "<table><caption>Schools</caption>").replace(
                    "</tbody>", "<tr><td>Birch</td><td>Hill</td></tr></tbody>"
                ),
            ),
        ),
        "stored": dict(
            setup,
            objective="What is the storage code of Cargo House?",
            provider="normal",
            steps=1,
            approve=True,
            training={
                "objective": "What is the storage code of Hove Station?",
                "routes": example("Hove Station", "<p>Zone: South</p><p>Storage code: MN-205</p>"),
            },
            routes=example("Cargo House", "<p>Storage code: BA-319</p><p>Zone: West</p>"),
        ),
        "interrupted": dict(
            setup,
            objective="How deep is Gala Pit? How tall is Vera Tree?",
            provider="normal",
            steps=9,
            fault="after_branch",
            parallel=True,
            criteria=["How deep is Gala Pit?", "How tall is Vera Tree?"],
            routes=example("Scale", "<p>Gala Pit is 6 m deep.</p><p>Vera Tree is 13 m tall.</p>"),
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", choices=(transport.MAIN, LAB), required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("profiles", nargs="+", choices=list(public()))
    args = parser.parse_args()
    report = transport.smoke(args.revision, {p: public()[p] for p in args.profiles})
    print("Diagnostic digest", runner.save(args.out, report))
    for name, diagnostic in report["diagnostics"].items():
        envelope = diagnostic["reply"]["worker"]
        task = envelope.get("app", {}).get("task", {})
        print(
            name,
            task.get("status", "unavailable"),
            "simulated calls",
            len(envelope.get("model", [])),
            "problem",
            envelope.get("error")
            or envelope.get("app", {}).get("error")
            or task.get("error")
            or envelope.get("environment_errors"),
        )


if __name__ == "__main__":
    main()
