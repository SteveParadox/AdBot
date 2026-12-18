# Offline catalog trial record

## Scope

These experiments isolate the judgment a classifier makes about one observed catalog entry under one user objective. They do not test how the subject span was obtained, browser recovery, collection coverage, user-facing citation quality or overall autonomous completion. The comparison includes the exact same projected input within each panel. The public control category was kept separate from the previously unseen panel. Development was available to the implementation team before candidate selection.

The comparison records four configurations. Each configuration has one trial on each of three panels. The 612 row assessments per configuration cover 427 distinct fictional records and 41 objectives. This gives 2,448 predictions across four configurations. It does not supply 2,448 independent examples. The same catalog intentionally tests different requests against identical evidence. Exact normalized record names, descriptions, objectives, subject phrases and opaque IDs have no cross-panel duplicates. This detects literal overlap only. Semantic overlap and shared authoring style remain possible.

| Arm | Git revision | Operation |
| --- | --- | --- |
| Main | `ff02191853056399a96a5e8b033ed2bd6a4c2821` | Original classifier |
| Original PR 40 | `e11e8fc4a064bcb6bb59eb1e77e997b00daf2f95` | Original classifier |
| Deterministic candidate | `e708812abf6cf1393eac58b0d316d991ead17bce` | Local semantic assets disabled |
| Installed candidate | `e708812abf6cf1393eac58b0d316d991ead17bce` | Two integrity-checked local models |

The candidate application tree is `92e4fcb86fbccf6a33bf46ae4cd4aa17f8cb4461`. All arms use the same interpreter image and provider-disabled configuration. Legacy routers have different support for explicit type and exact metadata operations. See the reproduction guide for the mappings and compatibility caveats. Compare candidate arms to isolate the contribution of the installed model bundle under the same classifier interface.

## Baseline interface limitations

The original main router did not recognize the supplied short semantic subject request on any of the 390 unseen semantic rows. It required the generic entity fallback on 84 of 96 development semantic rows and 24 of 72 known-category rows. The original PR router returned an entity on every semantic row. Both older routers required fallback on all 54 explicit metadata checks across development and unseen panels. Neither prior classifier could consume an explicit target type, which was present on 11 development and 26 unseen assessments. These conditions are recorded in `legacy_scope.json`. They limit attribution of baseline changes to abstract reasoning alone. The direct installed-versus-disabled candidate comparison controls for that interface change. All rows remain in their registered denominators.

## Reproduction and integrity

The run metadata records the original pinned panel and runner hashes. The evaluator lock was frozen before using acceptance inputs. The SHA-256 digest of `runner.sha256` is `9589891bce357615ac0956d66f3b4f73a2d8d7797c9a7f4fc00e0d5750e3cef0`. The original batch command file is `run_e708812a.sh`. Its SHA-256 digest is `41c37df6072312fb6e91879c518e9809ee4a7453aff5f0d5cc60053b407c3b9c`. It uses the original workspace paths and creates fresh output directories, so it cannot overwrite the retained trials. For another workspace, follow `REPRODUCTION.md`, passing explicit repository, image, model and unused output paths.

The trust boundary is between the host grader and a restricted worker. The guest receives only the committed application, an adapter, permitted projected observations and any explicit installed asset. The host verifies source and model checksums, removes grading fields from the projection, and never mounts its working directory into the guest. Read-only mounts, isolated networking, the empty initial environment, no external service keys, dropped capabilities and explicit Linux resource limits constrain the candidate. The grader keeps only decisions, method identifiers, exact source excerpts and bounded operational metrics. No private reasoning is requested or retained. Independent checks cover allowed input keys, input fingerprints, answer identifiers, batch cardinality, scores, receipt schemas, excerpt origins and common credential patterns. This is evidence about these controlled runs. It is not a proof of general isolation or freedom from every possible covert channel.

The supplemental disagreement report groups semantic errors and changes between arms without altering any preregistered score. The detached grader first checks manifests, joins every answer once and recomputes the original grades. A secondary script, added for audit after the trial protocol was locked, recomputes all primary F1 scores with exact fractions and checks Wilson interval arithmetic without importing the application or original grader. It also checks each supplied excerpt as a literal substring of the corresponding source field or a known joined quote. An excerpt's presence alone does not prove its relevance, a real-world fact or a valid citation to an external source.

To check the full release locally, first verify `SHA256SUMS` against its independently published digest. Then run the following commands from the full release directory. The summary-only bundle excludes private records and can be verified for file integrity, but it cannot independently regrade individual responses.

```sh
sha256sum --check --quiet SHA256SUMS
python3 -B -m unittest -v test_grade test_runner test_crosscheck
base=runs/e708812a-v1
tmp=$(mktemp -d)
python3 -B legacy_scope.py "$base" --out "$tmp/legacy_scope.json"
cmp "$tmp/legacy_scope.json" "$base/legacy_scope.json"
for panel in development controls blind
do
  p="$base/$panel"
  python3 -B audit_results.py "$p/main" "$p/original-pr40" "$p/disabled" "$p/installed" \
    --out "$tmp/$panel-comparison.json"
  cmp "$tmp/$panel-comparison.json" "$p/comparison.json"
  python3 -B crosscheck.py "$panel" "$p" --candidate e708812abf6cf1393eac58b0d316d991ead17bce \
    --out "$tmp/$panel-crosscheck.json"
  cmp "$tmp/$panel-crosscheck.json" "$p/crosscheck.json"
  python3 -B error_audit.py "$p" --out "$tmp/$panel-disagreements.json"
  cmp "$tmp/$panel-disagreements.json" "$p/disagreements.json"
done
python3 -B report_comparison.py "$base/development" "$base/controls" "$base/blind" --out "$tmp/summary.md"
cmp "$tmp/summary.md" COMPARISON.md
```

## How to read the examples

One independent evaluator authored and annotated the panels before observing a candidate. The labels have no second-human adjudication. Fictional offerings make labels controllable, but cannot capture every ambiguity of real websites. The nominal 95% intervals describe the finite authoring process. The catalog bootstrap cannot establish prevalence in open-web traffic. The single known-category catalog has no meaningful between-catalog interval. A reported zero should always be read with its denominator and uncertainty.

Generic negatives avoiding a match is a false-positive safety check. An abstention on a decidable negative remains an error and reduces coverage, utility and its class F1. Exact checks use a different operation and contribute no credit to the semantic score. The contrasts column requires a correct decision under every issued objective for a record whose labels include both match and nonmatch. It includes exact operations. Per-arm JSON provides the corresponding semantic-only contrasts.

The evaluator measures elapsed batch time, process CPU and peak resident memory separately. A Linux process-level address-space cap and one-logical-CPU affinity were verified in every constrained trial. This environment does not enforce container-level cgroup quotas. Container startup, temporary copies by the Docker VFS driver, page cache and contention from unrelated work affect wall-clock numbers. A single timed run on a shared host does not establish stable throughput or a production latency distribution. The machine-readable files keep batch counts and timings so a final shorter batch can be distinguished from a full one.

## Prior trials

An earlier development calibration run used `1e8b4c6d9a283f236d9624f0aa785881d5c85fed`. Its four constrained arms have separate raw records and are excluded from this comparison. Pilot work first used a larger cached browser image, then switched to a compact pinned runtime. A missing environment bootstrap utility in the first image required creating the virtual environment without pip and installing from hash-checked local wheels using the parent interpreter. Pilot timings relying solely on advisory Docker flags were discarded as constrained measurements after the nested daemon's missing cgroup driver was identified. The explicit process limits used here were verified before accepting a constrained run. No prior result on these held-out examples informed selection of this candidate.

## Interrupted launcher

The environment reconnected during this experiment. The original launcher stopped between completed trials after both known-category baselines, at 21:32:38 UTC. There was no started but incomplete arm. The first 13 lines of `attempts.tsv`, including its header, had SHA-256 `3aacf8143b823e8546f4e344d1d78fc96fc2255d2765b87d8ed03e6d355dc265`. After validating those six outputs and checking for an active runner, a guarded continuation started at 21:33:53 UTC. It used the original code paths and locks, checked the exact ledger prefix, refused existing output paths and appended only the six unstarted arms. The continuation script digest is `b30d1c59669a65b9dac52357a9f9250b6855677024762ae4160eabe84c6339b0`. This administrative interruption is a launcher event, not evidence of application recovery. No assessed item was replayed because of it.
