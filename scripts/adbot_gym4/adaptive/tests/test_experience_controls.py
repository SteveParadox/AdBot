"""Controls for the host replay, independent of application labels."""
import pytest

from scripts.adbot_gym4.adaptive.experience import prior


def test_a_bad_suggestion_stops_the_trial_without_losing_other_rows():
    order, actions, stopped = prior.monitor([3, 2, 0, 1], ["match", "nonmatch", "match", "unknown"])
    assert order == [3, 0, 1, 2] and actions == 1 and stopped


def test_keep_an_initial_direct_lead_and_limit_departures():
    order, actions, stopped = prior.monitor([0, 5, 4, 3, 2, 1], ["match"] * 6)
    assert order == [0, 5, 4, 3, 1, 2] and actions == 3 and not stopped


@pytest.mark.parametrize("order", [[1], [True, 0], [1, 1], [2, 0], [0.0, 1]])
def test_every_record_stays_present_once(order):
    with pytest.raises(ValueError):
        prior.monitor(order, ["match", "unknown"])


def test_reviewer_refuses_a_harmful_source_even_when_the_total_improves():
    labels = ["match", "nonmatch", "match", "nonmatch"] * 2
    favorable = [0, 2, 1, 3]
    costly = [1, 0, 2, 3]
    assert prior.useful(labels, [favorable, favorable])
    assert not prior.useful(labels, [costly, favorable])
    assert not prior.useful(labels, [None, favorable])
    assert not prior.useful(["match"] * 8, [favorable, favorable])
    with pytest.raises(ValueError):
        prior.useful(labels, [favorable, [0, 0, 1, 2]])
