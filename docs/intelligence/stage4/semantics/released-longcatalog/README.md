# Long directory listings, retired development study

This release preserves a single component evaluation on fictional directory cards. The adjudicator created the study without reading the candidate implementation. The application was examined for interface compatibility only after labels, thresholds and scoring code had been committed. All grading inputs stayed outside the worker. It saw only the answer-free request array. This study and all its variants are retired for development use. Treat future use by exposed parties as regression evidence.

The study contains 195 distinct cards across 13 catalogs. Each card received two semantic judgments. Four catalogs also received two metadata judgments per card, for a total of 510 assessments. The primary score weights 26 semantic objectives equally. The eight exact-field objectives are reported separately. See [the protocol](PROTOCOL.md) and [the results](RESULTS.md) for definitions, limitations and metrics.

**The primary score of 0.4948 missed the 0.90 target.** The worker identified 36 of 150 true semantic matches. Exact metadata accuracy was 120/120. [The stage analysis](ATTRIBUTION.md) accounts for the score loss by the final recorded decision method and checks the excerpts accompanying definite answers. Some methods can arise at multiple stages, so the analysis keeps those cases separate.

## Verify without candidate inference

Use Python 3.11 or newer and the standard library. Verify the SHA-256 of RELEASE.sha256 against the externally recorded commitment before trusting the files. From this directory, the following commands check release integrity, reconstruct the panel, test the grader on synthetic examples, then recompute the original metrics independently from the saved worker evidence.

```
sha256sum --check --strict RELEASE.sha256
python3 -IB compose.py
python3 -IB exercise.py
python3 -IB audit-r11/audit.py | cmp - audit-r11/aggregate.json
python3 -IB audit-r11/attribution.py | cmp - ATTRIBUTION.md
```

The independent audit and stage analysis were added after the application launch. The audit checks the original decision and the correspondence among raw results, ids and saved predictions. It recomputes both classes of semantic F1 with rational arithmetic, verifies per-group metrics and binomial intervals, and resamples catalogs. Its check for a locally occurring evidence excerpt establishes that a string was observed. The excerpt alone cannot establish that an assertion was correct. No post-launch check changes the preregistered gate.

## Regrade the retained verdicts

The original grader can also reproduce the report directly from the retained verdicts, entirely offline. Use a fresh temporary directory for new outputs. None of these commands starts the application.

```sh
dest=$(mktemp -d)
pin=c08a06f5521c265d7873130fd2639ea065b1199424ea072d2452a5bc02226205
worker=4589fa57ce14a5bff1b3961b3f2f626a3c2268ab49c710c1f589aa0538736b7a
trial=worker-r11/receipts/trial-001
python3 -IB project.py "$pin" --out "$dest/blind.json"
python3 -IB grade.py score development "$pin" --candidate 36ca649ea54fe175e8b8c36fbed31fa9fb7c8954 \
    --predictions "$trial/predictions.json" --config-sha256 "$worker" --out "$dest/report.json"
cmp "$trial/report.json" "$dest/report.json"
```

## Evidence layout

* The top-level manifest, source, compiled records, annotations, projection code, grader and synthetic tests are the original, byte-preserved freeze.
* [Worker methods](worker-r11/METHODS.md) and [the worker lock](worker-r11/worker.lock.json) record the source tree, policy, model digests, software image, isolation, timings and limits. A distinct preflight receipt under worker-r11/receipts records the synthetic-only check on this exact revision. Development setup checks on earlier revisions used no panel inputs.
* [The sole trial](worker-r11/receipts/trial-001/) contains the start and finish commitments, runtime record, raw response, stderr, verdicts and private-at-execution grading report. The host passed only the opaque id and original verdict from each answer to the scorer. The complete projected request is reproducible from the frozen files with project.py.
* [The independent audit](audit-r11/audit.py) and [the aggregate report](audit-r11/aggregate.json) are supplemental. The complete original report retains breakdowns, error references and exact metadata checks.

## Optional reproduction on a separate copy

No model download, application checkout, container or credential is required to verify the retained results. The application and third-party model binaries are intentionally omitted. Re-execution calls for separately obtained copies of the pinned revision, installed local model bundle and local Docker image. No release command acquires these dependencies.

To prepare a disclosed regression run, make a fresh private copy of the study and worker sources, keeping the original evidence unchanged. Leave the copy of worker-r11/receipts empty. In that worker directory, use stage.py with the checkout and local bundle locations as described in the worker methods. It materializes only the application and required resources. Verify the original worker lock before any optional new run. A change in runtime, code or models requires its own configuration commitment. Keep new results separate from the original evidence.

For a separately authorized regression only, the following commands apply to the new copy of worker-r11. Set REPO to the local checkout at the recorded revision and MODELS to the installed membership-v1-f7a8bc7dd0922b01 directory. Leave both source and bundle absent before staging.

```sh
worker=4589fa57ce14a5bff1b3961b3f2f626a3c2268ab49c710c1f589aa0538736b7a
python3 -IB stage.py --repo "$REPO" --models "$MODELS"
python3 -IB run.py verify "$worker"
python3 -IB run.py canary "$worker"
python3 -IB run.py trial "$worker"
```

The last command starts a disclosed regression on the copied inputs. It requires a matching local runtime, a local Docker socket and a fresh receipts directory without a prior trial. The release audit checks the historical receipt commitments and is specific to the original evidence.
