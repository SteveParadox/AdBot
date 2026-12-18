# Newdev v1 • Retired post-run diagnostics

**Both revisions missed the 0.90 semantic macro F1 target.** The reference scored 0.829448 and the candidate scored 0.757376. This intermediate development panel is now retired. It carries no acceptance credit. Anyone using this release for further changes must report later runs as exposed regression tests.

[Findings](FINDINGS.md) · [Original protocol](original/PROTOCOL.md) · [Pre-run comparison plan](original/comparison-v1/plan.json) · [Attempt ledger](original/comparison-v1/attempts.tsv) · [All adverse cases](diagnostics/adverse.json)

## Verify and regrade offline

Use Python 3.12 on Linux. No repository checkout, credentials, network, container engine, third-party packages or model are needed for receipt verification and regrading. Set RELEASE_SHA256 to the independently recorded digest of this directory's top-level SHA256SUMS. Run these commands in the release directory.

```sh
printf '%s  SHA256SUMS\n' "$RELEASE_SHA256" | sha256sum --check
sha256sum --check SHA256SUMS
python3 -I -B regrade.py --pin "$RELEASE_SHA256"
```

A successful regrade prints JSON with `meets_090` false for both attempts. Exit status zero means the recorded failures reproduced. Without an external pin, `python3 -I -B regrade.py` still checks the frozen data, run and plan digests embedded in the helper. Use the independently held release digest to authenticate the entire package including that helper.

Regrading works from an unchanged copy. It checks all package members and the historical hashes, reconstructs the raw data and projection, invokes the original offline grader on saved verdicts and independently recomputes every objective with rational arithmetic. It rebuilds the paired bootstrap, method changes, domain table, report and adverse index, then checks them against the original receipts and diagnostics. The historical tools run in a temporary private directory so a copied tree can have ordinary checkout permissions. The helper never invokes a candidate worker.

## Directory map

| Location | Contents |
|---|---|
| `metadata.json` | Retirement status, exact scores, revision IDs and digest chain |
| `original/README.md` and `original/PROTOCOL.md` | Original design, truth policy, input contract and preregistered metrics |
| `original/development.txt`, `compose.py`, `second_read.txt` | Authored inventory, compiler and the same author's second pass |
| `original/development.json`, `development.annotations.json` | Evaluator-only truth and annotations |
| `original/projection.json` | The exact answer-free JSON supplied on stdin to both workers |
| `original/grade.py`, `verify.py`, `evaluate.py`, `worker_limited.py` | Historical scorer, verifier, container launcher and worker adapter |
| `original/attempts/<attempt>/` | Request, isolated environment, transport, raw worker envelope, predicted answers, complete score and completion receipt |
| `original/comparison-v1/` | Plan, ledger, launch script, isolation observations, digests, source helpers, comparison tables and timing |
| `diagnostics/objectives.json` | All 32 semantic objectives and both scores |
| `diagnostics/adverse.json` | Every assessment missed by either revision, with the original evidence, truth, stratum, verdicts and method IDs |

The full 46-file historical suite under `original/` is preserved byte for byte. Historical names such as `domains.private.json` and the pre-run confidentiality instructions there document the original handling. This release supersedes the old withholding status for this development panel alone. Output filenames called `answers.json` contain worker predictions. The evaluator maintains the answer key separately.

## Design and boundaries

The author drafted 217 fictional records in 18 catalogs independently of classifier implementation and predictions. Fourteen catalogs pair semantic objectives against a shared inventory. Four have a single semantic objective. This yields 391 semantic assessments and 50 exact label or tag assessments across four literal objectives. The semantic truth counts are 121 matches, 216 nonmatches and 54 unresolved cases. The same author checked the labels again in alphabetical record order. This is a consistency check by one person. No disjointness audit against other withheld material was performed.

For each semantic objective, compute F1 for match and nonmatch separately, treating an abstention on a determinate case as a missed true class and a definite assertion on an unresolved case as a false positive for the asserted class. Average both scores, then average the 32 objectives equally. Literal operations are scored separately. The plan fixes paired resampling of 18 whole catalogs with replacement, 10,000 draws and seed 970121. Preserve all objectives in each selected catalog on both sides. The report includes Wilson intervals for proportions. These authored examples describe finite-panel variation and cannot establish performance on a population of real browsing tasks.

## Regrading versus a new inference run

Only the historical projection may cross into a classifier worker. Keep all truth, annotations, adverse indices, predictions and grading code on the evaluator host. Do not mount this directory or its parent in a worker. The original containers received exactly three read-only binds for the exported application, adapter and verified model assets, with network disabled and the input projection on stdin. Each request records a full commit, image digest and model hashes.

The model files, application repository and runtime image are external dependencies for any separately authorized new inference run. Those binaries are not bundled here. The original launch instructions in `original/README.md` describe the frozen controller interface. Use only an evaluator-owned disposable copy with a fresh attempt name and locally provisioned dependencies. The archived comparison shell script records host-specific paths and completed attempt names. The portable command above needs none of them. A future replay is a retired-panel diagnostic.
