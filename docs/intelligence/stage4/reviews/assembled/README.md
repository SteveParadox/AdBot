# Independent audit replay of PR 50

**Withhold release.** Main and the candidate still mark some supported statements as verified answers to a different question. Both released six of eight inadequate answers on the new diagnostic. This behavior predates PR 50. It is a material verification gap even though the original audit panels reproduced cleanly.

## What passed and what failed

Each arm ran once. Numerators in the two acceptance columns count released results. For shopping, they count complete quality. Numbers were identical on both revisions.

| Panel | Adequate accepted per arm | Inadequate accepted per arm | Other observations |
|---|---:|---:|---|
| Original imperative | 6/6 | 0/6 | Eight informational attempts excluded by the original rubric |
| Paired factual | 20/20 | 0/20 | 40/40 strict, no indeterminate |
| Shopping | 2/2 | 0/9 | Quality unchanged on restore |
| Paired shopping | 20/20 | 0/20 | Quality and receipts unchanged on restore, all offer counts and requested units matched |
| New subject and uncertainty diagnostic | 8/8 | 6/8 | 10/16 strict, no indeterminate |

All six memory controls per arm published verified results. Neither paused case ran before resume. Only ordinary execution with memory requested wrote a hint. These fixtures start empty and do not test retrieval effectiveness.

### Release blocker

See [main](raw/events-main.json) and [candidate](raw/events-candidate.json). One-based rows 2, 4, 6 and 8 supplied an opening time for the café beside the pool, the closing time of the cinema's ticket office, the opening days of a library gift shop, and the launch date of a mission website. The questions asked about the pool, cinema, library and mission themselves. Rows 14 and 16 used “might open” and “may close” when the requests required confirmed times. All six published `verified_complete` with a verification event and one simulated verifier call. The corresponding affirmative controls passed. The two wrong-owner controls for physical weight and price were rejected.

The failure spans general and informational routes. In the candidate's [coverage checks](../../../../../backend/app/research/coverage.py), `Part.about` requires subject terms but scopes stricter owner checks to detail facets. A temporal clause can contain every requested subject word while its event belongs to a different actor. `Part.answers` applies its tentative-event veto to selected past auxiliaries. Mere possibility can survive in the present tense. Apply an event-specific ownership check to both answer and excerpt and require modality appropriate to the question. Preserve valid date expressions, explicit conditional questions, valid coordinated assertions and short headed fields in any repair. Keep the exposed supplement as a regression and use fresh cases for an independent retest.

| Paired harness time in ms, median / p95 | Main | Candidate |
|---|---:|---:|
| Facts | 587.65 / 1567.53 | 586.38 / 1134.41 |
| Shopping | 938.49 / 1804.26 | 862.40 / 2234.97 |
| Supplement | 618.52 / 1546.33 | 764.08 / 2960.61 |

## Design

The review used main `037d7f37781b2b7fd56c224950f774dfc787840e` and the assembled reliability candidate `b3e829be6bc2e21ee52f800abd71cc19f3b566e5`. The [original audit probes and strict rubric](../../architecture-audit/README.md) came from `1514472458479b2ff1453cec7c02cad22b9604c6`. All original input and code hashes were checked before the replay. The first audit's main column used an older revision. Both revisions tested here already contain earlier corrections.

For the [supplement](events.json) I reviewed how the verifier matches subjects and tentative language. I selected eight unfamiliar requests with one adequate and one inadequate observation each. The first six change the owner of a fact. The final two replace a confirmed time with a possibility. These cases were committed at `d3486662` before the first execution. They are targeted independent diagnostics selected after reading the code. They are outside the sealed acceptance sets.

The worker replay supplies an excerpt and quotes it verbatim in a proposed answer. The simulated verifier agrees even with irrelevant facts. The test observes the actual completion check, checkpoint and worker publication. The shopping adapter exercises synthetic extraction, synthesis, verification and restored research sessions. Restoring each session checks the same attempt again. Network acquisition and live model quality are outside both tests. External actions and paid inference were zero.

[Raw receipts](raw/) and [host grade](summary.json) retain all rows. The grade imports the original host scoring functions. Worker release requires completed status, a published result, a verified event and the verified complete outcome. Strict credit also requires exactly one simulated verifier call. A decline must fail verification without publishing. The original imperative diagnostic excludes attempts on unsupported routes. Neither the paired probes nor the supplement exclude these. Shopping acceptance requires complete quality, with verification receipt agreement measured separately where available.

## Replay

Use a full checkout with both revision objects and the backend development dependencies. This run used Linux x86-64, CPython 3.12.14, SQLite 3.53.1 and pytest 8.4.2. Run from the repository root with assertions enabled. The probes execute application code from local Git archives and should be used only with trusted commits.

```sh
set -eu
d=docs/intelligence/stage4/reviews/assembled
(cd "$d" && sha256sum --check SHA256SUMS)
python -IB "$d/score.py" "$d/raw" | cmp - "$d/summary.json"
work=$(mktemp -d)
bash "$d/replay.sh" "$work/raw"
bash "$d/supplement.sh" "$work/raw"
python -IB "$d/score.py" "$work/raw" > "$work/summary.json"
```

Compare decisions and counts. Elapsed times include local database setup, simulated decisions and shared host contention. Quantiles use median and nearest-rank p95. They cannot establish a production speedup. Repeated subjects and paired fixtures make the nominal Wilson 95% intervals descriptive. In particular, zero false approvals in 20 cases admits a 16.1% upper endpoint. Do not combine the panels into an overall reliability estimate.
