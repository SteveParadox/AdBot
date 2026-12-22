# Public factual replay after the reliability changes

[Main](main/new-grades.json) at `037d7f37781b2b7fd56c224950f774dfc787840e` and [the combined changes](assembled/new-grades.json) at `e03739f3812fbe0a86094e0fba3651fa480826e0` each passed 6/8 attempts. The combined checkout contains #50, #52 and #55. Each arm passed four of five distinct objectives on every repeat. The two failures in each arm were repeats of a single link-following task. Every citation that was returned was supported, but the missing answers count as failures. Neither arm exhibited a false success in these eight attempts.

| Arm | Matched citations | Groq 200 / dispatches | Input / output tokens reported | Worker median / p95 seconds | Total worker seconds | Pacing seconds |
|---|---:|---:|---:|---:|---:|---:|
| Main | 8/8 | 14/18 | 23,003 / 2,403 | 33.05 / 80.68 | 295.21 | 137.51 |
| Combined | 8/8 | 16/19 | 27,417 / 3,060 | 29.11 / 73.72 | 305.72 | 126.18 |
| Redirect | 9/9 | 16/16 | 22,782 / 2,455 | 22.51 / 36.73 | 186.92 | 51.43 |

The [third arm](redirect/new-grades.json) at `99ea4796a085b3a9801422b547eb379d2f700600` passed all eight attempts across five distinct objectives, including both previously failed attempts. The 95% Wilson interval is 67.56% to 100% per attempt or 56.55% to 100% across five objectives. Zero observed false successes in eight attempts still admits an upper Wilson bound of 32.44%. This commit precedes the additional pronoun safeguards on #56. The unchanged grader confirmed nine supported citations. The different HTTP outcomes, shared CPU, pacing and small repeated sample prevent attributing the full timing or completion change to code alone. No model-tier comparison was performed.

These are sequential live Free-plan trials with GPT-OSS-20B on a shared host. The 95% Wilson interval for 6/8 is 40.9% to 92.9%, ignoring correlation between repeats. No billed amount was provided. GenAI tokens, browser activity and timings are in [the paired grade](results.json). Four main and three combined calls returned HTTP 400. Their error bodies were not retained. Attribution to provider tier is unsupported.

The main worker followed an authorized link and received a successful document at the same path with a trailing slash. It then rejected an observed excerpt because the source binding still referred to the requested path. The next recovery decision encountered a provider rejection and could not fit its fallback in the remaining token allowance. A URL spelling change alone is insufficient proof of an observed redirect.

The disabled-provider controls each completed nine extraction trials, totaling 198 rows and 786 fields. API and export row hashes matched the reference multisets. Total worker time was 87.69 seconds on main and 97.22 seconds on the combined checkout and 89.28 seconds on the redirect arm. The same records recur across trials. These results are unrelated to classification on novel categories.

## Snapshot changes and replay

The initial reference precheck stopped before inference when the Python documentation body differed from the earlier [public trial](../../external/README.md). An independent HTTPX and XPath read returned HTTP 200. All 20 canonical row hashes matched, including the identifier, display and description of the low-median function. The first attempt to launch a copied harness in a shallow folder stopped during argument parsing before any work. The corrected runs used the identical harness in a nested directory. Only the checked body hash changed in the temporary reference file. The original suite, previous snapshot, objectives and grading rules remain intact. Every completed arm rechecked all source hashes and records after execution.

Run `python -IB verify_pair.py | diff - results.json` here. To recreate the live setup, first use a full checkout with the combined study commit available. Fetch the `study-integrated-followups` branch if needed. Use a fresh private directory as OUTSIDE, with an absolute path outside the repository. From this folder run

```sh
mkdir -p "$OUTSIDE/study/evaluation"
cp -r ../../external "$OUTSIDE/study/evaluation/external"
python -B - "$OUTSIDE/study/evaluation/external" <<'PY'
import json, pathlib, sys
from verify_pair import reference
p = pathlib.Path(sys.argv[1]) / 'runs/main/extraction-grades.json'
p.write_text(json.dumps({'inputs': reference()}))
PY
```

Use the original [harness instructions](../../external/README.md), supplying the original repository with `--repository`, the full SHA, a new private output folder per arm and the copied replay.py. Check provider access and the Free plan before any live call. Stop and independently revalidate source changes. The raw browser trace, provider content and task stores stay private. Only the preflight and two graded files from each run are archived here.
