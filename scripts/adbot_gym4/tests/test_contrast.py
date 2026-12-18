from scripts.adbot_gym4.contrast import contrast

import pytest


def test_public_contrast_only_changes_objective_and_subject():
    rows = contrast("camping stoves", "kitchen ovens")
    assert len(rows) == 10
    for before, after in zip(rows[:5], rows[5:], strict=True):
        assert before.keys() == after.keys()
        assert {key for key in before if before[key] != after[key]} == {"objective", "subject"}
        assert before["subject"] in before["objective"] and after["subject"] in after["objective"]
        assert set(before) == {"objective", "subject", "name", "description", "operation"}


@pytest.mark.parametrize(
    "subject,other",
    [("absent", "camping stoves"), ("camping stoves", "Camping Stoves"), ("camping stoves", "empty\ncontrol")],
)
def test_contrast_rejects_unpublished_or_duplicate_subjects(subject, other):
    with pytest.raises(ValueError):
        contrast(subject, other)
