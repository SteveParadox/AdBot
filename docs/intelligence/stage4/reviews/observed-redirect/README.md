# Independent review of named reads across a trailing slash redirect

Each row in the attached JSONL files records one API-created task, a claimed worker execution with Chromium, an independent server request trace, and the resulting steps and citations from the API. A local server bound an ephemeral loopback port. A deterministic stub selects only the fixture's observed field or sentence from the evidence offered, votes to verify its proposals and declines further discovery. No live model or outside site participated. The same three-step limit and read-only configuration applied to all trials.

| ID | Commit | Literal nine-case suite |
| --- | --- | --- |
| A | `e03739f3812fbe0a86094e0fba3651fa480826e0` | 7/9 |
| B | `5bd0ed7c4845c8f0acdf8069ae8357cd078fb95f` | 9/9 |
| C | `13369d0c313dc0d2e61422ca36fe9227681ac3c9` | 9/9 |

The same document without redirect verified on all revisions. A failed both redirect positives. B and C verified the exact final URL and quote after a 301 adding a slash and a 308 removing one. No revision published a citation for a history change without a second GET, unrelated path, extra hop, query change, fragment or partially conflicting title. Even a fragment dropped before the second GET was rejected.

Source inspection found a consumed, response-bound hop and tab visit. The destination pair must differ only by one trailing slash. Publication checks the succeeded job-owned source step, final status, policy, original link identity, redirect digest, visit ownership and citation evidence. I found no new permission grant or substitution of an unvisited slash alternative in these controls. The probe does not exercise simultaneous tabs or a crash between visits and publication.

## Additional trials and limitations

* A and B began with a separate nine-case trial using “Visit the Snow Hill station” on a page labeled only “Snow Hill”. Both scored 6/9, including a failed direct read. This unobserved qualifier also blocked the two redirect positives. The literal trial removed the extra word without altering the original measurements. In C, a singular parent path and “Open the Snow Hill station page” verified.
* C's expanded run scored 10/12. All nine shared controls and the qualified positive passed. A disjoint title and heading “East Lake” at a matching URL still reached synthesis and produced an unverified candidate citation. Completion was blocked. The negative requires no candidate, so this remains a failed control. Source identity can match a URL leaf when the title shares no words. This is a residual concern for evidence admission.
* The short field “Elevation: 1976 metres” failed the current-information control on C. A direct-path diagnostic failed identically. Both reached verification, where the deterministic subject and question coverage checks rejected the proposal.
* A separate C trial with the explicit sentence “The current elevation of Snow Hill is 1976 metres.” verified against the post-redirect document. The first attempt failed inside the stub because it only supported numbered excerpts. The repeat added literal selection from the supplied evidence IDs for sentence synthesis. Both attempts are retained. The short field direct control failed again.

## Reproduce

With Chromium and the backend test dependencies, run from an isolated checkout's backend directory. Supply the absolute path to this review in REVIEW. Use fresh output paths because the probe appends each completed task.

```bash
cp "$REVIEW/probe.py" tests/test_read_qa.py
out=$(mktemp -d)
common='append or direct or remove or history or other or chain or query or fragment or wrong'
selection="($common) and not (current or disjoint or named or different or explicit or qualified or shared or mismatched)"
QUALIFIER=1 READ_LOG="$out/qualifier.jsonl" python -m pytest -q tests/test_read_qa.py -k "$selection" --tb=short
READ_LOG="$out/literal.jsonl" python -m pytest -q tests/test_read_qa.py -k "$selection" --tb=short
READ_LOG="$out/extended.jsonl" python -m pytest -q tests/test_read_qa.py --tb=short
```

The lowercase letter in each filename indicates the revision. Plain A and B filenames are the initial qualifier trials. Literal A and B are the second trials. Plain C includes the same literal controls and three additional cases. Diagnostic C records a repeated current field with its direct comparison (named direct in that file). Explicit C records the initial stub failure and repeat C the corrected comparison. The final probe consolidates these variants. The cases deliberately retain failing assertions. Each trial is a small engineering check and the recorded proportions are not real-world accuracy estimates.

## Follow-up on mismatched subjects

I replaced the “Opened” field with “East Lake was opened in 1976.” The title and h1 both identify East Lake. The index link and destination path still name Snow Hill. The stub proposes the page's actual sentence regardless of relevance and votes to verify it. This tests the deterministic safeguards against a model accepting the wrong subject. All network requests remained on the authorized loopback site.

* The disparate trials use “Visit Snow Hill. When was it opened?” and the corresponding explicit-subject question. On A, the pronoun question **published the wrong verified answer on a direct read**. A rejected the slash redirect. On C **both the direct and redirected reads published the wrong verified answer**. The explicit question prevented final publication on both revisions. When a URL leaf exactly matches and a title has no tokens in common, source_identity can return full without confirming the rendered subject. The pronoun question then provided no independent subject in the second sentence.
* The prior nine-case comparison does not cover this defect. It was discovered during exploratory testing after that comparison and independently reproduced against the baseline.
* Mixed C tests kept the redirected URL. The shared site title “Stations” and correct heading verified as expected. The same title or even the exact title “Snow Hill” combined with the contradictory h1 “East Lake” led to two more false verified completions.
* Heading C tests kept the exact title and changed only the h1 above “Opened: 1976”. Both “Snow Hill” and “East Lake” headings verified for the pronoun question. The latter incorrectly bound that field to Snow Hill.

## Correction review

I reran the browser and worker on D, `99ea4796a085b3a9801422b547eb379d2f700600`. The main run contains 23 trials. Contrast D adds one test using the explicit question instead of the pronoun in the contradictory heading fixture. The final script includes both sets.

All five false verified results reproduced on C were rejected on D. The correct heading and shared-title positive controls still verified. Source inspection found additional rendered-heading checks in `_matches` and checks of record identity and quoted actors for pronoun questions in `supported`. The latter uses language heuristics and cannot establish arbitrary semantic equivalence.

The strict negative control also requires no candidate citation in a failed task. The exact-title, wrong-heading controls for the pronoun retained candidates but called neither model stage. The explicit-subject contrast retained a candidate after both synthesis and verification. None became verified. The current-elevation short field continued to fail on both paths, while a sentence naming the subject verified. These findings separate evidence admission, final verification and destination authorization.

## Subject recheck on #56

Even on D, the offline source check admitted three conflicting subjects under a matching heading when the text used an irregular predicate, present tense or possessive label. The final draft `76f6ac5a4902fa0a92a752a94147e3696b3fb132` checks an initial multiword proper name as a unit. The targeted non-browser run passed 249 cases with 29 deselected. See backend/tests/test_canonical_source.py on #56. These are source-layer reproductions. End-to-end false publication was not established for the three new examples. Single names, ambiguous labels and other languages remain limitations.
