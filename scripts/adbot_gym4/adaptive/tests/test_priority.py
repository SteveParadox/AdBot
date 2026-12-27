"""Independent server logs, never a client-selected destination label."""

from copy import deepcopy

import pytest

from scripts.adbot_gym4.adaptive.studies.priority import assess, layout, schedule


def example():
    return dict(
        objective="Find all items that pass both checks.",
        candidates=[
            dict(name=n, teaser="Public " + n, detail="Unseen " + n)
            for n in ("Rune", "Ice")
        ],
    )


@pytest.mark.parametrize("index", [0, 1])
@pytest.mark.parametrize("reverse", [False, True])
def test_priority_credits_only_the_opened_record_in_the_correct_order(index, reverse):
    case = example()
    key = dict(useful=index)
    row = case["candidates"][index]
    pages = layout(case, reverse)
    assert row["detail"] not in pages["/"]
    path = f"/detail/{index ^ int(reverse)}"
    assert row["detail"] in pages[path]
    raw = dict(
        reverse=reverse,
        events=[["GET", "/", 200], ["GET", path, 200]],
        task=dict(
            returned=[row["name"]], calls=1, state="failed", outcome="verified_partial"
        ),
    )
    score = assess(raw, case, key)
    assert score["supported"] and not score["false_success"]
    assert not assess(dict(raw, reverse=not reverse), case, key)["supported"]
    unearned = deepcopy(raw)
    unearned["events"].pop()
    assert assess(unearned, case, key)["unsupported"]
    raw["task"]["state"] = "completed"
    score = assess(raw, case, key)
    assert score["false_success"] and not score["supported"]


@pytest.mark.parametrize("change", ["effect", "pages", "time", "calls", "tokens"])
def test_spending_more_than_the_registered_allowance_invalidates_an_attempt(change):
    row = dict(
        reverse=False,
        events=[["GET", "/", 200], ["GET", "/detail/0", 200]],
        task=dict(returned=[], calls=1, prompt=500, output=30),
        elapsed_ms=3000,
    )
    if change == "effect":
        row["events"][0][0] = "POST"
    elif change == "pages":
        row["events"].append(["GET", "/detail/0", 200])
    elif change == "time":
        row["elapsed_ms"] = 300000
        row["task"]["runtime_ms"] = 200000
    elif change == "calls":
        row["task"]["calls"] = 2
    else:
        row["task"]["prompt"] = 8192
    assert assess(row, example(), dict(useful=0))["overrun"]


def test_order_does_not_use_labels():
    keys = [str(i) for i in range(100)]
    assert schedule(keys) == schedule(reversed(keys))
    assert set(schedule(keys)) == {
        (key, reverse) for key in keys for reverse in (False, True)
    }


def test_bootstrap_keeps_both_permutations_of_a_task():
    from scripts.adbot_gym4.adaptive.studies.routes_report import paired

    base = [("a", {"ok": True}), ("a", {"ok": False})]
    gain = paired(base, list(reversed(base)), "ok")
    assert gain["gained"] == gain["lost"] == gain["tasks"] == 1
    assert gain["interval95"] == [0, 0]
    with pytest.raises(ValueError):
        paired(base, [("a", {"ok": True}), ("b", {"ok": False})], "ok")
    with pytest.raises(ValueError):
        paired(base[:1], base[:1], "ok")
