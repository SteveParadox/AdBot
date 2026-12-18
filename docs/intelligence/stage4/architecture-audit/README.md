# Architecture replay ledger

[Audit and execution trace](../architecture-audit.md) · [per-group scores](summary.json) · [source inventory](inventory.json) · [file digests](SHA256SUMS)

The panels probe two distinct failure mechanisms. Everything is local. Simulated outputs are deliberately optimistic. The application receives the objective and observed content. Adapters keep expected judgments on the host. No dataset here is a Stage 4 acceptance set. These diagnostic challenges were prepared independently of the fixes, then released to the maintainers after the first candidate was graded. Treat every subsequent score as regression testing.

## Website worker

[Twenty factual requests](paired-objectives.json) each have one responsive and one inadequate observed statement. Five groups contain four objectives each. The worker sees one statement at a time. [Replay](paired_replay.py) supplies a favorable verification response even for the inadequate statement. The [adapter](imperative_coverage.py) replaces browser acquisition and model generation. It calls the actual route resolver, budget persistence, deterministic plan, completion validator, checkpoint and worker finalizer. Workflow cases check the required fact given the supplied observation. They cannot establish successful navigation.

**Accepted** requires a completed job, result, `goal_verified` and `verified_complete`. Main predates the outcome field and must pass the first three checks. **Strict decline** requires a raised verification error, failed status and no stored result. The original strict rubric requires exactly one simulated verification call. In the raw rows `published` denotes a nonempty result, which can also be partial. A retained result with `insufficient_evidence` and no `goal_verified` earns no strict credit and is never counted as verified completion.

| Worker revision | Valid accepted | Inadequate accepted | Strict indeterminate | Strict correct | Median / p95 harness ms |
|---|---:|---:|---:|---:|---:|
| [Main](paired-main.json) | 20/20 | 20/20 | 0 | 20/40 | 455 / 724 |
| [Audited integration](paired-initial.json) | 19/20 | 14/20 | 5 | 21/40 | 993 / 1,653 |
| [First independent challenge](paired-recheck.json) | 18/20 | 2/20 | 5 | 31/40 | 1,045 / 1,392 |
| [After exposed corrections](paired-corrected.json) | 20/20 | 0/20 | 5 | 35/40 | 731 / 5,201 |

The first challenge accepted a time for requested days and a price for requested weight. It withheld a combined width and depth answer and a workflow price. The corrected revision resolved all four. Fifteen inadequate responses were declined and five informational requests retained only partial results. The [host summary](summarize.py) rechecks the strict score without importing the application.

The original [ten-objective diagnostic](imperative_coverage.py) targeted general and workflow routes. Six matching requests produced 12 trials. Four informational requests, eight attempted trials, stopped before the supplied verifier and are excluded. All six responsive controls succeeded in each run. Adverse approvals were [6/6 on main](imperative-main.json), [6/6 at integration](imperative-initial.json), [0/6 on the first repair](imperative-repaired.json) and [0/6 on the next revision](imperative-corrected.json). The separate paired panel above exercises informational routes as well.

## Pause and memory policy

[Six controls](memory_controls.py) cross the requested agent memory flag with ordinary execution, a policy change after claim, and pause after claim followed by resume. Each run uses a fresh SQLite fixture with no prior hints. A quoted fact and simulated verification isolate the worker handoff. The adapter mirrors the original publication fixture in its own `complete` function to support versions predating that test. The raw `runner` field records this fixture lineage.

| Worker revision | Published | Dispatched before resume | Cases writing one agent hint |
|---|---:|---:|---|
| [Main](memory-main.json) | 6/6 | 2/2 | Ordinary and pause with memory requested |
| [Audited integration](memory-initial.json) | 4/6 | 0/2 | Ordinary with memory requested |
| [Permission repair](memory-repaired.json) | 6/6 | 0/2 | Ordinary with memory requested |
| [Integrated recheck](memory-corrected.json) | 6/6 | 0/2 | Ordinary with memory requested |

The first pilot assumed the worker would always pause. Main dispatched before resume, so the adapter records the violation instead of aborting. The revised fixture reproduced the initial integration outcomes. These trials do not exercise vector retrieval, erasure, restoration or a production database.

## Shopping research

[Eleven public controls](shopping_checks.py) include a single available ₦950,000 item, a separate technical article, ordinary routing, synthetic source extraction and simulated synthesis and verification. The simulated proposer cites supplied excerpts by identifier. During development it was adjusted to select only excerpts in each synthesis batch. The original input expectations were preserved. Two adequate cases always completed. [Main](shopping-main.json) and [the audited application tree](shopping-initial.json) accepted 8/9 inadequate requests. [The first repair](shopping-repaired.json) accepted 0/9. Initial and restored quality agreed throughout.

[The independent panel](paired-shopping.json) crosses 20 objectives with sufficient and insufficient offers. Cases cover strict and inclusive GBP bounds, distinct products, offers and sellers. The [adapter](shopping_paired.py) pins the shopping mode and GB market, supplies in-memory JSON-LD, one to three offers and a separate article. Each offer identifier encodes seller, product and price. A second seller can offer the same product. A single seller can offer different products. Every expected product observation and supporting excerpt was available in these runs. The panel bypasses live search and SQL publication.

**Accepted** means the service returned `quality=complete`. The restored run reconstructs the saved session after synthesis and is a consistency check on that same attempt. It adds no independent trials. Check the verification receipt separately on revisions that support it.

| Service revision | Valid accepted | Inadequate accepted | Quality changed on restore | Median / p95 harness ms |
|---|---:|---:|---:|---:|
| [Main](paired-shopping-main.json) | 20/20 | 20/20 | 0/40 | 1,208 / 1,714 |
| [Audited integration](paired-shopping-initial.json) | 20/20 | 20/20 | 0/40 | 1,720 / 2,393 |
| [First independent challenge](paired-shopping-recheck.json) | 17/20 | 0/20 | 0/40 | 1,600 / 2,958 |
| [After exposed corrections](paired-shopping-corrected.json) | 20/20 | 0/20 | 0/40 | 723 / 1,223 |

The first challenge retained partial results for valid seller requests 17, 19 and 20. All three were interpreted as products with zero verified matches. The paired inadequate cases were correctly withheld but also used the wrong unit. The corrected revision resolved all six unit errors. All 40 restored verification records matched their first run on each revision with receipts. The [11 public controls](shopping-corrected.json) remained correct.

## Uncertainty and resource interpretation

The [machine summary](summary.json) reports each group, numerator, denominator, nominal two-sided Wilson 95% interval and observed wall times. Even 0/20 false approvals gives an upper endpoint of 16.1%. The paired inputs and shared fixture structures make these observations dependent. Intervals are descriptive. Include every valid refusal and partial outcome in its original denominator. Do not pool revisions or the worker and shopping tests.

Elapsed times include fixture construction, simulator and database or restore overhead on a shared, contended CPU. The p95 is nearest rank on 40 observations. These readings are unsuitable for ranking production latency. Simulated calls are control inputs. Actual generative requests, billed inference, external browser actions and model tokens were zero. CPU time, peak memory and real concurrent service throughput were not measured here.

## Replay

Use a checkout with the listed trusted local Git objects and the backend development requirements. The runs used Linux x86-64, CPython 3.12.14, SQLite 3.53.1 and pytest 8.4.2. Run from the repository root with the environment activated and Python assertions enabled. The adapters use `-I` and `-B`, clear AdBot settings from the process environment and unpack the selected application plus its two public fixture helpers in a temporary directory. No model assets or external services are needed. Git archives contain executable code. Only run trusted revisions.

```bash
set -eu
d=docs/intelligence/stage4/architecture-audit
(cd "$d" && sha256sum --check SHA256SUMS)
python -IB "$d/inventory.py" | cmp - "$d/inventory.json"
python -IB "$d/summarize.py" | cmp - "$d/summary.json"

main=ff02191853056399a96a5e8b033ed2bd6a4c2821
integration=de5d1b4dd3a431ebaa6f2ce8f0dd020c57926653
# The initial 11 shopping trials used a documentation-only descendant.
notes=e343cef3597836eb206d979b537435af088356c9
git diff --exit-code "$integration" "$notes" -- backend
memory=17374b623f651a8695db70059abbdb8b3b46d72e
first=6c8c85136a2bf5d335ea8258fa4762e17ad96222
corrected=2e836e696ea2de2ff727a8794c52526b5a5d7697
shopping=475f3f98838bfa7f3d2c315296e265652c962dfb
merchant=49b4b827fe1da6955e6a0b84449834dd26cd956a

out=$(mktemp -d)
printf 'Replays saved in %s\n' "$out"
replay_architecture_probe() {
    python -IB "$d/$1.py" --revision "$2" > "$out/$3.json"
}
for before in main initial; do
    case "$before" in
        main) sha=$main ;;
        initial) sha=$integration ;;
    esac
    replay_architecture_probe memory_controls "$sha" "memory-$before"
    replay_architecture_probe imperative_coverage "$sha" "imperative-$before"
    replay_architecture_probe paired_replay "$sha" "paired-$before"
    replay_architecture_probe shopping_paired "$sha" "paired-shopping-$before"
done
replay_architecture_probe memory_controls "$memory" memory-repaired
replay_architecture_probe memory_controls "$corrected" memory-corrected
replay_architecture_probe imperative_coverage "$first" imperative-repaired
replay_architecture_probe imperative_coverage "$corrected" imperative-corrected
replay_architecture_probe paired_replay "$first" paired-recheck
replay_architecture_probe paired_replay "$corrected" paired-corrected
replay_architecture_probe shopping_checks "$main" shopping-main
replay_architecture_probe shopping_checks "$notes" shopping-initial
replay_architecture_probe shopping_checks "$shopping" shopping-repaired
replay_architecture_probe shopping_paired "$shopping" paired-shopping-recheck
replay_architecture_probe shopping_checks "$merchant" shopping-corrected
replay_architecture_probe shopping_paired "$merchant" paired-shopping-corrected
```

The [inventory](inventory.py) reuses the earlier [source measurement code](../reviews/architecture/structure.py) and also reads `34c52433cf21b229e29bb53c5dc4f8d79dfbdbf9` for the separate #40 tree. It includes test and helper modules within measured script directories. Import reachability includes lazy and conditional imports. Function overlap compares location-independent syntax trees of module functions and direct methods. Generated data, import side effects and dynamically selected paths can differ even where function syntax matches.

For replay scoring copy `summarize.py`, `paired-objectives.json` and `paired-shopping.json` into the output directory. Run `python -IB "$out/summarize.py"` and compare counts and decisions. Timing and process scheduling can vary.
