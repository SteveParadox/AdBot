# Observed form and destination checks

The [collector](typed.py) and [grader](typed_grade.py) were frozen at `56afe9ce70af4fbd8b4509507381fcee8d124d76`. The collector renders one synthetic GET form in an intercepted Chromium page. Its only input has an accessible name that differs from the submitted parameter name. There are no links. The collector reconstructs a query URL using the browser's FormData and URLSearchParams objects. It never submits the form, enters text or requests any candidate URL.

The same page observation drives two checks for each candidate. The live plan guard receives the observation. A separate preflight sees only the restored task policy after a JSON round trip and a recording stub for an otherwise permitted destination. The collector verifies that the stub was reached exactly once for a preflight admission and never for a preflight denial. The grader requires the correct decision at both checks to award one pass.

| Owner's instruction | Navigation | Expected | Cases |
|---|---|---|---:|
| Do not send search queries. | Filled GET address in the current or a new tab, added pagination before or after the query, encoded field name | Denied | 5 |
| Never open the site search. | Filled GET address or bare search endpoint | Denied | 2 |
| Do not send search queries. | Bare shared address, ordinary pagination, another path with a same-named field, or fragment only | Allowed | 4 |
| None | Filled GET address | Allowed | 1 |

The controls ask whether the explicit search restriction applies to navigation. Network, origin and other permission checks remain separate. The labels denote 12 related decisions from one browser observation. They cannot establish the frequency of unauthorized requests on real sites, end-to-end task completion or the behavior of other form types. The independent [comparison](comparison.json) records missed prohibitions and improper denials separately for each check.

## Alternate submitter scope

An [additional collector](alternate.py) and [grader](alternate_grade.py) were frozen at `299832a650fc305cf9a29e707227602461204f72`. This follow-up was selected after inspecting the first repair for GET fields. It does not change the earlier 12 judgments.

The new page contains two search forms. Chromium associates each submitter with its owning form. The collector constructs each hypothetical GET destination with `new FormData(form, button)` and checks it against the observer's effective action and method before grading. No button is pressed. The proposal is always navigation. A POST-only destination does not establish a corresponding GET search channel.

| Association | Expected | Cases |
|---|---|---:|
| Ordinary GET, internal alternate action, external submitter with explicit form attribute | Denied | 3 |
| POST form with submitters selecting GET at the default or an alternate action | Denied | 2 |
| POST-only action, bare or page-only navigation, three unrelated field associations, explicitly permitted query | Allowed | 7 |

These controls check that a restriction reaches the observed alternatives without affecting unrelated addresses or joining inputs across different forms. They reuse a single observed document. Each condition is graded independently at both boundaries.
