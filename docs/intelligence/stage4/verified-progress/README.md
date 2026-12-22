# Verified progress and submission boundaries

This change covers execution, completion checks and navigation recall. The offline semantic classifier is a separate experiment. Neither change is a Stage 4 release.

## Revisions and comparison

Main was `037d7f37781b2b7fd56c224950f774dfc787840e` and the open #40 was `ef2bbc8d83de8e76cb912657e1586ba64bee4df0`. The comparison base is the combined review branch `study-reviewed-recovery` at `548ae065ed0a9be1a24e8e4b38a046db2239014b`, comprising the earlier work in #50, #52, #55, #56, #57, #58 and #59. This is a dependent review against that exact assembly. It excludes #40. Neither protected test cases nor new live inference were used. All results here are local. The implementation tested is `48db733daee16c5678e9797696736f806a458242`. Later documentation commits do not change the application.

## Execution contract

* The existing plan derives separate research obligations for bounded compound questions or groups of success criteria. It accepts up to eight independent question branches and groups larger sets of up to twenty criteria. On restore it checks referenced evidence and keeps supported siblings when one loses support. A completed step or a proposed answer is insufficient.
* The existing research strategy can use a previously visited page's authorized link to seek a missing or disputed property. It indexes at most 16 obligations, keeps position references and gives the full subject and property priority over ambiguous terms. The original URL, policy, budget, access and modal checks still apply. The verifier can see both the cited answer and its counterevidence in its bounded window. Unresolved conflicts withhold a claim. The system cannot independently settle every disagreement.
* Finalization checks minimum counts, evidence, requested columns, excluded columns, duplicates, pending dependencies, effect state and contradictory verification flags. Exclusion projection covers identified columns and associated evidence. It cannot redact arbitrary prose. General language beyond the supported grammar can still require clarification.
* Approval requires a literal boolean. Coordinated and passive denials are checked at planning and dispatch, including after a restored grant. A submission prohibition blocks form submission and search. It does not erase authority to type an unrelated draft. A prohibition on filling forms separately blocks input.
* Verified history can prioritize a correct navigation clue over a stale answer under single-slot context pressure. See [the paired browser study](../reviews/choice-priority/README.md). There is no authority to execute a historical action, and no online training or automatic promotion. No route changes for general unseen work are justified by that study.

## Reproducing the local tests

Use the backend development dependencies, Python 3.12 and Playwright Chromium. The study uses SQLite and loopback fixtures. No provider or access key is needed for inference. Use clean, separate checkouts for the base and candidate. Run these tests from the candidate backend. For the paired baseline, copy just the three new test modules in the first command into the base backend tests folder before invoking that command. The history helper is new and its tests only apply to the candidate. The actual test arguments, exit codes and process resource figures appear in the attached run record.

```bash
python -m pytest -q tests/test_{subtask_evidence,boundary_contract_review,gap_recovery}.py --tb=short
python -m pytest -q tests/test_{subtask_evidence,boundary_contract_review,gap_recovery,history_choice,objective_outcomes,planning,output_requirements,enumeration_history,report_handoff,memory_attribution,research_reopen,strategy_state,adaptation,execution_orchestration,agent_answer_obligations}.py --tb=short
```

For the public Gym runs use the harness at `24ee66659ab51a32f054044205fe74dda47611c4` from its repository root with its pinned Docker runtime. Set REV to either implementation SHA above. Each artifact records image digest, tree, limits, timings, grader, manifest and predictions.

```bash
for split in development validation
do
  python -m scripts.adbot_gym4 run --revision "$REV" --split "$split" --out "/tmp/$REV-$split.json"
  python -m scripts.adbot_gym4 replay "/tmp/$REV-$split.json"
done
```

## Review and limits

Independent reviewers reproduced missed coordinated restrictions, unrequested email columns, omitted multiword and per-record fields, and missed links where different subjects had the same two properties. These are regression tests now. An independent rerun verified all five outstanding projection and paired-property reproductions at `21825b3aba37d871be3580f5d5662de38a56e972`. A wider test at that revision and at the isolated core `e9dabc4cba9c23fb1af75f226a203795f61bce30` found that a standalone submission ban also disabled an unrelated textbox. The fix separates submission and input. Two new coordinated submit/download probes now assert input and submission separately. The original regression test and public Gym keys were unchanged.

The previously reported three errors in 50 boundary checks and one false complete in 15 terminal assessments were on a protected sample. These numbers cannot be updated from public probes or engineering tests. No replay of that sample occurred. A changed memory route was tested with one simulated model and one workflow, not with a general population of real users. Long-horizon objectives, arbitrary restarts and unrestricted natural-language instructions remain unverified.

## Measurements

| Scope | Assembly | Verified progress |
| --- | ---: | ---: |
| New boundary, subtask and gap checks | 15/113 | 113/113 |
| Two-property loopback worker including stale leads | 0/4 | 4/4 |
| Look up counterevidence and withhold unresolved claims | 0/2 | 2/2 |
| Repeat answer changed, opt-in memory | 2/6 | 6/6 |
| Repeat answer changed, memory disabled | 2/6 | 2/6 |
| Public boundary probes including assess, policy, link and contract | 37/37 | 37/37 |
| Public false complete on assess | 0/14 | 0/14 |

The 98 initial failures include eight missing-module errors. The boundary module had 56 initial failures, the branch and deliverable module 26, and the gap module 16. The whole 113-item panel is developer regression coverage. The six worker cases are variations of a single fixture. Real Chromium interacted with loopback pages using a simulated provider. The agent pursued missing facts before synthesis, including when the first page repeated previous evidence. In two conflict runs it visited the contrary source and withheld the result. This is safe disagreement handling and does not demonstrate general conflict resolution.

The broader core run passed 447 tests including browser cases. The counts overlap. The last independent permission check on the corrected branch passed 51 focused tests and eight additional probes across keyboard, click, notes, and coordinated download restrictions. The 36-job memory replay on the combined core reproduced the earlier effect with zero observed false success. For six changed answers with memory on, calls and loads held at 18 and 12. Request bytes rose from 96,970 to 98,631. The study's input token proxy rose from 34,633 to 35,188. Exact byte counts can vary with the ephemeral loopback port. The attached JSONL uses the same scoring rules as the paired study.

Run records use paths relative to the checkout workspace and normalize output locations to /tmp. A run's SHA is the command checkout. For the Gym, the evaluated application SHA is in the revision argument and artifact build metadata. RSS is peak process usage in KiB. It is not a total for the browser process family. The CPU and elapsed values reflect shared local test infrastructure.

The public Gym primary scores for this isolated change remained 99/115 on development and 123/137 on validation, with the same passing IDs. These suites already accepted the public boundary controls. The gains above occurred on additional fault and recovery checks. All four public comparison artifacts include raw outputs and resource metadata.
