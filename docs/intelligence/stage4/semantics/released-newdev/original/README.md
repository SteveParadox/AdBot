# Newdev v1 • Private interim validation

This authored panel is for development feedback. It contributes no acceptance evidence and has no bearing on the independence of either separately withheld acceptance panel. Do not publish it or show names, categories, inputs, labels or individual errors to implementers before explicit release. Preserve every run. A candidate changed in response to a result is a repeat on this panel.

The author wrote the inventory, objectives and assessments from scratch using the public protocol and evaluation interfaces. No candidate source, classifier outputs, named fixtures, private panels or prior acceptance records were consulted. Product and organization names are fictional. No overlap check against withheld material was performed. Similarities to real entities or existing examples are possible. There was one author. The second pass is a consistency check by the same author, so it provides no inter-rater reliability estimate.

## Inputs

`development.txt` is the manually written source. Each @ line begins a catalog and domain. A ? line defines a semantic objective with brackets around its exact subject. An optional final field defines a requested record type. A ! line defines a literal operation and the desired field value. An inventory line contains semantic assessment codes in objective order, name and description, followed where present by label, comma-separated tags and record type. Every objective in a catalog is applied to every record there. There is no neighboring context required to read an individual assessment. Exact answers are derived only from equality in the requested field.

`compose.py` defines all codes and creates the labeled JSON, private ID-to-stratum annotations, a blind input projection, and the public grader's six-file manifest. Opaque IDs use a fixed HMAC key over the catalog, name and prompt. Sorting by these IDs gives a reproducible order independent of truth labels. The key is only a shuffle seed. The grader never passes it to the worker.

The second reading recorded match, nonmatch and unresolved decisions in inventory-name order and semantic task order in `second_read.txt`. The review considered positive function, neighboring roles, scope including every requested condition, exclusion, current availability, conflict and missing evidence. A bounded listing for a different service is a negative. Vague offerings and missing required details in plausible offerings are unresolved. A case can meet more than one objective. Each code describes only the primary phenomenon. The clinical content is fictional catalog material.

`verify.py` regenerates the inputs in memory, verifies the second read and literal fields independently, checks the projection and class coverage, and exercises the public grade contract on synthetic examples. It never loads an application or model. As a descriptive subset only, it counts paraphrase positives with no shared casefolded alphanumeric content token between the subject and any observed record text. The fixed function-word list is in the verifier. This is a literal token check without stemming.

## Frozen grading

`PROTOCOL.md` controls truth and scoring. `grade.py` and `worker_limited.py` are unchanged copies of the released public evaluator and limited worker. The launcher uses the public replay's installed-mode container and resource controls with a private freeze, a minimal host environment, and per-attempt records. The split name `development` is local to the grader file format.

Average the F1 of match and nonmatch per semantic objective including errors involving unknown, then average equally over objectives. Report each public diagnostic separately and retain raw errors for private review. Literal label and tag operations have no weight in semantic scores. Report Wilson 95% intervals and percentile bounds from 10,000 whole-catalog bootstrap draws with seed 970121. The shared inventory and authored selection limit extrapolation. Treat all gate indicators in the public scorer as descriptive diagnostics only.

## Verification and authorized execution

Work on the evaluator host with Python 3.12. Keep this directory mode 0700. Before executing local code, compare the first command's digest to the previously recorded, independently held bundle digest. Set FREEZE to that trusted digest. The second digest, over `development.manifest.json`, binds the public protocol and raw panel. The bundle additionally binds the projection, second reading, evaluation harness, instructions and verifier.

```sh
sha256sum SHA256SUMS
sha256sum --check SHA256SUMS
python3 -I -B verify.py "$FREEZE"
```

Do not execute a candidate until the coordinator authorizes a full frozen commit and installed model. Record the image digest, installed asset fingerprint and attempt ID in advance. The image default and asset hashes are frozen in the launcher. Use a new lowercase attempt ID on every invocation. The following command is only for that later authorized phase.

```sh
python3 -I -B evaluate.py "$FREEZE" "$REVISION" "$ATTEMPT" --repo "$REPO" --image "$IMAGE" --asset-dir "$ASSETS"
```

The launcher exports only the committed application subtree via local Git. The worker receives the projection on stdin, a read-only application, the public adapter and a hash-verified local asset. It runs as UID 1000 without a network route or inherited account settings. Its provider is disabled. It enforces CPU affinity, hard resource limits, a read-only root and batches of up to 64. Docker pulls are disabled. Invalid assets, isolation failures and malformed predictions fail the evaluation. Do not substitute a live provider, host execution or reduced isolation.

The fresh `attempts/$ATTEMPT` directory stores the request, available timing and environment receipts, successful raw worker envelope, projected verdicts and score. Failed runs keep the attempt and available nonsecret metadata. A missing successful conclusion is not a valid result. The public worker passes verdicts without confidence and retains method and evidence separately in its envelope. Recompute a valid run independently by passing only `answers.json` to the public scorer and comparing its summary.

```sh
python3 -B grade.py score development "$PANEL_SHA256" --candidate "$REVISION" --predictions "attempts/$ATTEMPT/answers.json" --out "attempts/$ATTEMPT/regrade.json"
```

Keep any results private until release. Share aggregate measurements and failure counts first. Never count repeated assessments as independent objectives, optimize thresholds against this panel and report them as unseen, or infer deployment readiness from this score alone.
