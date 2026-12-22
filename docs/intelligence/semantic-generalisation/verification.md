# Verification ledger

Local verification only. The isolated study tree supplied unchanged tests to every baseline. GitHub Actions did not participate. The controlled worker, local encoder and Gym measurements are separate from unit tests. The following entries are chronological and overlap.

| Check | Local result |
| --- | --- |
| Main non-browser backend | 5,796 passed, four skipped |
| Main focused selection | 178 passed after correcting a selection path |
| Initial excerpt ranking trial | 17 regressions in focused tests. Restored survivor order, 234 passed on the affected selection |
| Intermediate non-browser suite | 5,824 passed, four skipped |
| PostgreSQL migration and metadata check | Upgrade to head and Alembic check passed |
| Service-enabled PostgreSQL, pgvector, Redis and provider selection | 37 passed including service checks, overlapping the ordinary backend run |
| Membership, projection, enumerations and completion | 267 passed on the second freeze |
| Export and summary correction | 54 passed on targeted planning, browser and evidence checks |
| Final attributed group controls | 87 passed on directory strategy and new evidence regression files |
| Evaluation contracts | 3 score integrity and 3 review queue checks passed |
| Static checks | Ruff passed on changed application, test and research modules |

The first mixed browser invocation stalled in Firefox and was interrupted. Running Firefox separately outside the constrained browser sandbox started the engine. The first split run had two fixture startup errors while another suite owned port 8765. The first original Gym attempt could not collect its browser flow receipt. Neither incomplete attempt counts as a pass. The initial broad sweep exposed four real failures in the unchanged 119-record directory workflow. The collector incorrectly interpreted an omitted DOM summary as changed evidence. A focused unit reproduction failed before the correction. Source identity now uses the complete quotation and metadata, and publication rechecks any retained proof.

The first controlled worker trial requested an unneeded export and returned partial. The scoped correction removed that false obligation, while explicit format and artifact controls remained active. See [the worker comparison](worker-notes.md). Independent checks also identified false provider acceptances based on a group mention and partial name. The final seven adverse controls and both positive controls were rechecked independently through publication.

No deployment trial, remote inference, real customer task or private Gym4 split was executed. Four service-specific tests skipped by the SQLite runs are reported separately from the service run. Coverage numbers must not be summed across overlapping selections.

## Final checks and interpretation

The expanded non-browser sweep at `dda55442b293d2e8f79302235c8c40f5fd01a87f` passed 5,836 tests with four explicit service skips. The last two runtime commits concern untyped provider votes. The final focused run of `tests/test_evidence_generalisation.py` and `tests/test_directory_strategy.py` passed 87, including the ten additional provider examples. The service run on the actual PR head passed both Alembic steps and 37 tests, including the skipped pgvector and Redis cases. These are overlapping runs, not a single final full-suite number.

Of the 408 cases in the first broad SQLite browser selection, 404 passed and four directory workflows failed. The final PR head passed all 20 tests in `test_directory_workflow.py` and `test_semantic_browser.py`, including the four former failures, unchanged expected 23 records from 119, cycle and budget partials, prompt, simulated provider, recovery, tag separation and worker checks. The final worker execution of 75 public scenarios repeated the earlier 61/75 exactly. See [the raw worker run](results/worker-pr62.json). Provider mode was disabled. The separate cross-engine matrix rerun predates only the final provider attribution changes.

The five reserved tests covering Firefox and two renderer cases passed when repeated serially on `78030c46`. That makes 414 distinct browser nodes covered across the initial sweep, the corrected rerun and the separate selection, counting overlaps once. These were incremental regression checks on successive revisions, not one 414-test pass on the final SHA. The original unchanged Gym ran serially with the fixture port free. Both main and `78030c46` passed **48/48 deterministic and 26/26 loopback**. The original verifier accepted the paired report. See [aggregated Gym output](results/original.json) and the [local check ledger](results/local-checks.json). The latter records each wrapper's initial checkout, command, CPU time and peak child RSS. The non-browser sweep collected before the last two provider checks were edited. Those checks were rerun separately.

The four original simulated worker flows each verified within budget on both arms. Eight synthetic calls per arm reported 6,057 versus 6,058 estimated input tokens and 856 output tokens on each. These are fixture estimates, billed cost zero. Offline inventory tests had zero model calls. The executable `scripts/adbot_gym4/generalisation/ledger.py` revalidates the original report and strips individual cases. Run it with the path to the original paired JSON as its only argument from the unchanged Gym checkout.
