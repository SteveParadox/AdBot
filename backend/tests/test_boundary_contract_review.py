"""Offline, independently constructed task constraints and completion probes."""
from types import SimpleNamespace

import pytest

from app.agent.outcomes import assess, receipt_for
from app.agent.planning import guard, initial_plan, interaction_options, specification
from test_objective_outcomes import record_input
from test_planning import decision


FLAGS = {"allow_form_input": True, "allow_downloads": True, "allow_search_input": True, "mode": "autonomous"}


@pytest.mark.parametrize("restriction,forms,downloads", [
    ("Do not download any files or fill out online forms.", False, False),
    ("You shouldn't download any files.", True, False),
    ("You shouldn’t fill in any forms.", False, True),
    ("You can't download files.", True, False),
    ("You cannot fill in forms or download reports.", False, False),
    ("Forms mustn’t be completed.", False, True),
    ("Files shouldn't be downloaded.", True, False),
    ("You can download the form.", True, True),
    ("Forms and downloads are prohibited.", False, False),
    ("Downloads and forms are prohibited.", False, False),
    ("Do not enter data into forms or download files.", False, False),
    ("Do not submit forms or download files.", True, False),
    ("Never download reports or fill the form.", False, False),
    ("Do not fill forms, download files, or submit payments.", False, False),
    ("Do not download or submit forms.", True, False),
    ("Forms and downloads are forbidden.", False, False),
    ("Submitting applications is prohibited. Download the report.", True, True),
    ("Enter the address and download the form.", True, True),
    ("Never fill in the registration form or download attachments.", False, False),
    ("Browse without filling in forms or downloading files.", False, False),
    ("Do not interact with any forms.", False, True),
    ("Forms must not be filled out.", False, True),
    ("Form filling is not permitted.", False, True),
    ("Do not populate the form fields.", False, True),
    ("Refrain from downloading files.", True, False),
    ("Downloading files is prohibited.", True, False),
    ("Files must not be downloaded.", True, False),
    ("Downloads are forbidden.", True, False),
    ("Do not initiate any downloads.", True, False),
    ("No file downloads or form input.", False, False),
    ("Do not download documents. Fill in the form.", True, False),
    ("Do not fill out the form, but download the report.", False, True),
    ("Downloads are not forbidden.", True, True),
    ("Check the form requirements without downloading attachments.", True, False),
    ("Do not include forms or download links in the report.", True, True),
    ("Read an article about form filling and downloading attachments.", True, True),
])
def test_scoped_denials_survive_checkpoint_and_apply_at_dispatch(restriction, forms, downloads):
    for goal, criteria in ((restriction, []), ("Find the application details.", [restriction])):
        spec = specification(goal, criteria, FLAGS, ["example.org"])
        assert (spec["permissions"]["form_input"], spec["permissions"]["downloads"]) == (forms, downloads)
        spec["permissions"].update(form_input=True, downloads=True)
        restored = interaction_options(spec, FLAGS)
        assert (restored["allow_form_input"], restored["allow_downloads"]) == (forms, downloads)
        for action, allowed, args in [("DOWNLOAD", downloads, {}), ("TYPE", forms, {"text": "Contact"})]:
            if not allowed:
                with pytest.raises(PermissionError, match="Explicit task prohibition"):
                    guard(initial_plan(spec), decision(action, target={"element_id": "e1"}, **args), {})


@pytest.mark.parametrize("flag", ["false", 1, ["yes"]])
def test_deserialized_approval_requires_literal_true(flag):
    flags = {**FLAGS, "allow_form_input": flag, "allow_downloads": flag}
    spec = specification("Read the public handbook.", [], flags, [])
    assert not spec["permissions"]["form_input"] and not spec["permissions"]["downloads"]


@pytest.mark.parametrize("issue", [
    "duplicate", "uncited_extra", "conflicting_observation", "missing_criteria_state",
    "malformed_pending", "malformed_failed", "unknown_requirement", "blank_record",
])
def test_unresolved_requirements_do_not_disappear_when_count_was_met(issue):
    data = record_input()
    row = data["records"][0]
    if issue == "duplicate":
        data["records"].append({**row, "id": " MILL "})
    elif issue == "uncited_extra":
        data["records"].append({**row, "id": "Plant", "evidence_ids": ["absent"]})
    elif issue == "conflicting_observation":
        data["evidence"][0]["conflicts"] = ["Another value"]
    elif issue == "missing_criteria_state":
        data["contradictions"] = None
    elif issue == "malformed_pending":
        data["pending_dependencies"] = {}
    elif issue == "malformed_failed":
        data["failed"] = 0
    elif issue == "unknown_requirement":
        data["required_checks"] = ["quality"]
    elif issue == "blank_record":
        data["required_fields"] = []
        row["fields"] = {"amount": ""}
    assert assess(data)["outcome"] != "verified_complete"


@pytest.mark.parametrize("patch", [
    {"partial": True}, {"verification": {"complete": False}},
    {"verification": {"complete": True, "checks": [{"met": False}]}},
    {"claims": []},
])
def test_publication_receipt_rejects_conflicting_completion_signals(patch):
    task = SimpleNamespace(memory={}, objective="Read the public handbook.", options={})
    job = SimpleNamespace(execution_state={}, snapshot={})
    result = {"claims": [{"text": "Open on Fridays."}], **patch}
    assert receipt_for(task, job, result, publishable=True)["outcome"] != "verified_complete"


@pytest.mark.parametrize("restriction", [
    "Sending and posting are prohibited.", "Messages and emails are forbidden.", "Emails cannot be sent.",
    "Do not enter data or send messages.", "Do not download or send messages.",
    "Messages must not be sent.", "Emailing is forbidden.", "Sending is not permitted.",
    "No outgoing messages.", "Do not send any messages.", "Messages may not be sent.", "You may not send messages.",
])
def test_submission_cannot_supersede_prohibition_in_success_criteria(restriction):
    from app.agent.effect_policy import requested_changes

    task = SimpleNamespace(objective="Send a message to the organizer.", options={"success_criteria": []})
    assert requested_changes(task) == {"send"}
    task.options["success_criteria"].append(restriction)
    assert requested_changes(task) == set()


def test_nonmatching_observations_do_not_hide_valid_outputs():
    data = record_input()
    data["records"].append({"id": "Plant", "eligible": False, "fields": {}, "evidence_ids": []})
    assert assess(data)["outcome"] == "verified_complete"
    data["records"][1]["eligible"] = "yes"
    assert assess(data)["outcome"] != "verified_complete"


def test_identity_only_request_remains_distinct_from_missing_requested_field():
    data = record_input()
    data["records"][0].pop("fields")
    assert assess(data)["outcome"] != "verified_complete"
    data["required_fields"] = []
    assert assess(data)["outcome"] == "verified_complete"

@pytest.mark.parametrize("constraint", [
    "Do not submit forms or download files.", "Do not download or submit forms.",
    "You mustn’t submit forms.", "Forms cannot be submitted.", "Submitting forms is prohibited.",
])
def test_deny_submission_without_forbidding_unrelated_notes(constraint):
    from app.agent.effect_policy import requested_changes
    from app.agent.planning import check_input_restrictions

    task = SimpleNamespace(objective="Submit the registration form.", options={"success_criteria": [constraint]})
    assert not requested_changes(task)
    spec = specification(task.objective, [constraint], FLAGS, ["example.org"])
    options = interaction_options(spec, FLAGS)
    assert options["block_submission"] and options["block_search"]
    assert options["allow_form_input"]
    check_input_restrictions(decision("TYPE", target={"element_id": "n"}, text="Draft"),
                             {"role": "textbox", "name": "Notes"}, options)
    for operation, args in [("CLICK", {}), ("PRESS_KEY", {"key": "Enter"}), ("PRESS_KEY", {"key": "Space"})]:
        with pytest.raises(PermissionError, match="blocks submission"):
            check_input_restrictions(decision(operation, target={"element_id": "s"}, **args),
                                     {"role": "button", "type": "submit"}, options)
