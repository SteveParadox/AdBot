# Independent follow-up on calendar constraints and plan state

A second repair reached 5/5 exact supported answers and withheld all seven unsupported cases on these disclosed controls. A separate parser probe found that placing a source and date together can still drop the date.

The first measurement change recovered a correctly dated claim. The application still rejected the answer because its separate inventory check mistook calendar years for a requested number of records. A named-month question also exposed a new false confirmation.

| Application | Exact on original two answerable qualifiers | Exact on two additional period positives | Exact on named month | Unsupported confirmations |
| --- | ---: | ---: | ---: | ---: |
| [Parent](8d0c8e8-qualifier.json) | 1/2 | [0/2](8d0c8e8-period.json) | [0/1](month/8d0c8e8-month.json) | 0/7 |
| [First measurement change](8d2bc0e-qualifier.json) | 1/2 | [0/2](8d2bc0e-period.json) | [0/1](month/8d2bc0e-month.json) | 1/7 |
| [Calendar repair](a7fafd6-qualifier.json) | 2/2 | [2/2](a7fafd6-period.json) | [1/1](month/a7fafd6-month.json) | 0/7 |

The denominator in the last column comprises two absent publications, two missing date ranges, a shorter range, a previous-day observation and a missing month. The total false-success count among all 12 attempts per revision was zero on the parent, one on the first measurement change and zero on the calendar repair. No incomplete answer earned credit for a positive. Each row covers the same six distinct objectives across twelve fixtures with three allowed steps and zero retries. The four qualifiers were reused from the earlier review. The [six additional variants](protocol.md) were frozen in `6cc5e938a32b0b7978c7ad68aebd7c147387fcb5`. The [month pair](month/protocol.md) followed a direct diagnostic and was frozen before running the worker in `ac29d8b8e9ae013815ea5238149e8fd7b54d0be4`. All are targeted synthetic regressions.

## What failed

- **Two interpretations of the same range.** On `8d2bc0e` the worker retained the correct 25-metre quotation when the date range came first and when the equivalent dates followed the measurement. Both remained partial. [Isolated checks](8d2bc0e-checks.json) show `coverage_gaps` accepted the exact dated statement and rejected the undated one. Independently, `quantity_request` generated an inventory minimum of 2,020 and maximum of 2,022. With zero requested or supplied records, `quantity_verdict` reports `record_count`. The runner requires both checks. The [parent](8d0c8e8-checks.json) already had that counting defect. The same error can obscure a real request to list 16 suppliers from that period.
- **Unstated month.** “In March 2020, what was the width of Keld Pier?” received a verified answer citing only “Keld Pier had a width of 25 metres.” The identical source with “In March 2020,” added remained unanswered. The split-off time phrase was lost before a facet could bind it. On the first measurement change, six of the ten exploratory leading date expressions lost their dates in the isolated checker. These include a named month, calendar quarter, older year, older range, spelled-out day and dash-separated range. Only the month pair was replayed in the browser for these six expressions.
- **Conflicting route grammars.** On the first measurement change, the direct checker distinguished the requested date from the previous day for “How deep was Sedge Lake on 2023-10-12?” The factual route recognized “What was the depth” while overlooking “How deep”. Both actual-worker date cases made three observation decisions without synthesis or verification. The previous day was safely withheld. Those traces give no evidence of date-aware verification on that route.

## Calendar repair and separate composition check

Revision `a7fafd6bc8f8ec29fb5ba4a9285ad884fbc664b2` fixed the original range, its equivalent trailing phrasing, the survey date and both month cases in the worker. The previous-day and absent-month probes reached synthesis and verification and were withheld. The [direct checks](a7fafd6-checks.json) also required the exact dates on all ten expressions, rejected the undated past-tense value and preserved the 16-supplier requirement along with the two explicit count ranges. The implementation team had received the examples before this rerun.

After reading the repair I combined two requirements previously tested apart. The [first measurement change](8d2bc0e-combined.json) and the [calendar repair](a7fafd6-combined.json) dropped a period when a named source and time expression preceded the same measurement question. On the calendar repair, “In 2022, according to the Bay Almanac, what was the width of Keld Pier?” qualified for the factual route and identified the publication. The separate coverage check then accepted an undated measurement and rejected the correctly dated one. The same behavior occurred with a range. Reversing the source and date still lost the period and did not qualify for that route. The clause splitter detached both prefixes as one phrase. The standalone time recognizer could not reattach that phrase.

These four exploratory cases only call the parser, source resolver, route and coverage checks. They measure neither source publication policy nor actual worker completion. An unconfigured initial import failed before returning observations. The retained [replay](combined.py) uses the same isolated local settings as the worker diagnostics. No extra browser cases were added.

## Independent plan recheck

On `683cc241e42b4278bd37848d76a99dee34733415`, [the direct plan replay](683cc24-plans.json) now reopens only the branch whose evidence disappeared. It retains the supported sibling and defers verification. The same [unchanged assertions](../check_plans.py) report `live_after_loss` on the [archived earlier trace](../fixed.json) and no deviations on this replay. This checks in-memory reconciliation. No new interruption or concurrent-worker trial was performed here.

## Scope and resources

| Revision | Simulated admissions | Browser steps | Loopback requests | Median seconds | p95 seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| `8d0c8e8` | 35 | 34 | 24 | 6.07 | 6.78 |
| `8d2bc0e` | 34 | 32 | 24 | 4.19 | 11.07 |
| `a7fafd6` | 31 | 26 | 24 | 4.63 | 7.53 |

The 36 browser jobs used 100 simulated admissions. All browser jobs ran serially through the API, SQLite queue, worker and Chromium against an ephemeral loopback server. Each job requested only `/robots.txt` and `/` by GET. The [original simulator and scoring](../README.md) and [source harness](../transfer.py) were unchanged. There were no real inference calls, billed tokens or external requests. The measured API-to-result time uses nearest-rank p95, the slowest of twelve in this small sample. Shared CPU load and the single trial per fixture preclude speed conclusions. These correlated controls do not establish general accuracy or safety. Even zero false confirmations in seven unsupported trials gives an illustrative 95% Wilson upper bound of 35.4% under independent sampling.

[Resource data](resources.json) record elapsed and child CPU seconds plus the largest individual child RSS in KiB. `qualifier-time`, `period-worker` and `month-worker` refer to the three browser panels. `period-inspect` and `period-combined` run the direct diagnostics and `qualifier-plan` runs the plan trace. The earlier `period-direct` launcher expected a field absent on the parent and exited before saving results. The retained script labels that unavailable field explicitly. The direct exploratory checks in [diagnose.py](diagnose.py) show empty gap lists for accepted statements and have no independent assessment of end-to-end completion.

## Reproduction

Use the [same offline environment](../README.md) from the repository root. The recorded runs used nice priority 12 and a Linux subreaper around each process. Run the following serially. The first argument after the qualifier launcher is the application revision. In the two additional panels, separate grader invocations check the raw harness input digests and exact expected quotations. JSON whitespace in the stored worker and plan traces was compacted after checking value equality.

```bash
set -e
d=docs/intelligence/stage4/reviews/adaptation
s=$d/period-review
(cd "$d" && sha256sum --check SHA256SUMS)
(cd "$s" && sha256sum --check SHA256SUMS)
out=$(mktemp -d)
for revision in 8d0c8e823e6bf17b2a163b05aee38a0b827f1aaf 8d2bc0efa72f09ad2c69fd92261e6ce6a73dcc85 a7fafd6bc8f8ec29fb5ba4a9285ad884fbc664b2
do
    nice -n 12 python -IB "$d/qualifier.py" "$revision" "$out/$revision-qualifier.json"
    nice -n 12 python -IB "$s/diagnose.py" "$revision" "$out/$revision-checks.json"
    if [ "$revision" != 8d0c8e823e6bf17b2a163b05aee38a0b827f1aaf ]; then
        nice -n 12 python -IB "$s/combined.py" "$revision" "$out/$revision-combined.json"
    fi
    for panel in period month
    do
        fixtures=$s
        if [ "$panel" = month ]; then fixtures=$s/month; fi
        scratch=$(mktemp -d)
        cp "$d"/{web.json,math.json,collect.py,plans.py,transfer.py,grade.py,grade_transfer.py} \
            "$fixtures"/{transfer-inputs.json,expected-transfer.json} "$scratch/"
        nice -n 12 python -IB "$scratch/transfer.py" "$revision" "$out/$revision-$panel.json"
        python -IB "$scratch/grade_transfer.py" "$out/$revision-$panel.json"
    done
done
nice -n 12 python -IB "$d/collect.py" 683cc241e42b4278bd37848d76a99dee34733415 "$out/plans.json" plans
python -IB "$d/check_plans.py" "$d/fixed.json" "$out/plans.json"
```
