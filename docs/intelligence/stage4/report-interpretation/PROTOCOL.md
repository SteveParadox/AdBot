# Report interpretation diagnostic protocol

The implementation author prepared these public development probes before changing production code on `41a2a4c9b33df87cd2f6941b8b635ab24c8f0d52`. They do not contribute to a held-out acceptance score. They extend the [eligibility trials](../horizon/README.md) and [output checks](../deliverables/README.md). No historical tests or answers change.

## Questions

Can one closed field contract admit, plan and verify a request when a quantity qualifies an attribute? Can the same source produce different selections under different objectives? Are all qualifications visible in the extracted evidence? If only 73 qualifying companies are present, does the worker retain exactly those 73 with no drafts? Can a total stand in for a quota per group?

## Fixtures and grading

- `backend/tests/test_report_language.py` checks seven accepted requests, including one existing-syntax control, 21 abstentions, seven distributed or competing inventories and eight rate, output and count controls. Each parameterized case gets one pass only when all its assertions hold. Follow-up regression tests live outside this panel.
- `backend/tests/test_report_language_browser.py` runs seven separate worker jobs against temporary, authorized loopback origins with models, input, sessions and downloads disabled. There are five objective and criteria combinations. The two 100-company requests differ in phrasing and repeat under 73 available entries. A second geographic selection reuses the full catalog. Another task filters scholarships. A last adverse case tests a competing unprojected geographic heading.
- Four jobs should complete. An exact result requires every expected identity and value, no extra output rows, the correct source URL, and a capture quote supporting each row. The full 100-company cases require one unsent, identity and service grounded draft with the observed address and evidence binding for every row. No other case permits drafts.
- Two jobs must return verified partial work. A refusal or empty answer receives no credit. The ambiguous case must fail without unsupported rows. No request may reach a messaging endpoint. An admission failure fails that episode even if rejection avoids a wrong answer. A reported completion on any adverse is a false success.
- These synthetic records are the ground truth for the displayed fields only. They provide no information about actual business identity, mailbox ownership, current eligibility or external corroboration. Pages are part of one source. The test author can see these probes.

## Reproduction

Use an isolated backend test installation with Chromium and local browser dependencies. Use a fresh SQLite database through the standard fixtures. From `backend`, run one sequential probe per revision.

```sh
python -m pytest -q -o junit_family=legacy --junitxml=/tmp/report-probes.xml tests/test_report_language.py tests/test_report_language_browser.py
```

Record outcomes separately for accepted and refused requests, complete and partial work, and the ambiguous case. Execution costs are observed local process costs. Elapsed times include test setup and teardown unless identified as worker measurements. The jobs have no remote model or billing calls. Short series with repeated instructions cannot estimate field failure rates.
