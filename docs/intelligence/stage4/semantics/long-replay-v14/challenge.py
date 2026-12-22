"""Public post-hoc controls on disputed claims and irrelevant descriptions."""
import json
import os
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
SERVICE = "electric motor repairs"
LESSONS = "needlework classes"
SELLERS = ("We sell thread.", "Thread for sale.", "We stock thread.")
CONTROL = "Our weekly lessons teach embroidery and hand stitching to beginners."
TOPICS = {
    "same": (
        "whether we actually do so",
        "whether this is true",
        "whether these are currently available",
        "whether we provide them",
        "whether we actually carry out the work",
        "whether it is available",
        "whether such work is available",
    ),
    "different": (
        "staff parking",
        "electric vehicle parking",
        "the price of electric vehicle parking",
        "electric lighting in our parking lot",
        "whether we offer refreshments at reception",
    ),
}
SCHEDULE = "Our shop opens daily including every Sunday during the school holidays."
CASES = (
    (0, SCHEDULE),
    (0, "Our opening hours include every Sunday during the school holidays."),
    (0, "Our local newsletter includes a greeting from the mayor each week."),
    (0, "The council offers free parking at its nearby municipal lot during the festival."),
    (0, "A directory editor checked it for accuracy on the first day of autumn."),
    (1, SCHEDULE),
    (2, SCHEDULE),
    (0, "The town council publishes this notice each week in the summer."),
    (0, "A notice from the town council includes this business among local shops."),
)


def row(label, subject, description):
    return {"id": label, "name": "Two Arches", "subject": subject,
            "objective": f"Find {subject}.", "description": description}


def topics():
    for relation, subjects in TOPICS.items():
        for i, subject in enumerate(subjects):
            for key, template in (
                ("after", "The current reports remain inconsistent about {}."),
                ("before", "Regarding {}, the current reports remain inconsistent."),
            ):
                text = "We offer electric motor repairs. " + template.format(subject)
                yield row(f"{relation}_{i}_{key}", SERVICE, text)


def inputs():
    yield from topics()
    for i, seller in enumerate(SELLERS):
        yield row(f"seller_{i}", LESSONS, seller)
    for i, (seller, note) in enumerate(CASES):
        yield row(f"post_{i}", LESSONS, SELLERS[seller] + " " + note)
        yield row(f"pre_{i}", LESSONS, note + " " + SELLERS[seller])
    yield row("taught", LESSONS, CONTROL)
    for i, note in enumerate(dict.fromkeys(note for _, note in CASES)):
        yield row(f"taught_{i}", LESSONS, CONTROL + " " + note)
    yield row("taught_first", LESSONS, SCHEDULE + " " + CONTROL)


def probe(backend):
    os.environ.update(ADBOT_AI_PROVIDER="disabled", ADBOT_AI_FALLBACK_PROVIDER="disabled",
                      ADBOT_OFFLINE_SEMANTICS="disabled", ADBOT_MEMORY_EMBEDDING_PROVIDER="disabled")
    sys.path.insert(0, str(backend.resolve()))
    from app.agent import membership

    if Path(membership.__file__).resolve().parents[2] != backend.resolve():
        raise ValueError("unexpected backend")
    prior = runpy.run_path(str(HERE / "prepare.py"))["previous"]()
    observe = runpy.run_path(str(prior["PRIOR"] / "actor_probe.py"))["observe"]
    actors = {}
    profiles = None
    for i, (seller, note) in enumerate(CASES):
        # Change the two input strings in a private copy of the *test*, never application code.
        observe.__globals__.update(BASE=SELLERS[seller], VOTE=note)
        records = observe(backend)["sensitivity"]
        grid = [record["args"] for record in records]
        if len(grid) != 80 or (profiles and grid != profiles):
            raise ValueError("unmatched score profiles")
        profiles = grid
        for output, key in (
            (f"seller_{seller}", "unmodified"), (f"post_{i}", "padded"), (f"pre_{i}", "inverted")
        ):
            batch = [[r[key]["prediction"], r[key]["method"], len(r[key]["calls"])] for r in records]
            if actors.setdefault(output, batch) != batch:
                raise ValueError("unstable repeated baseline")
    return {"policy": membership.POLICY_VERSION, "deterministic": membership.evaluate(list(topics()), use_installed=False),
            "profiles": profiles, "simulated": actors}


if __name__ == "__main__":
    print(json.dumps(probe(Path(sys.argv[1])), separators=(",", ":"), sort_keys=True, allow_nan=False))
