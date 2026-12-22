# Local export efficiency protocol

## Primary question

Can the exporter retire an exhausted reader without another round of data reads, while preserving every admission and publication requirement? The baseline is `2649b5c2aee6506b517ee066173e5b4e7f41775c`. Prior [statement attribution](../throughput/STATEMENTS.md) observed 98 direct SQL cursor calls on a different combined revision. Those calls include checks of the assignment, website and transaction deadlines. Keep both checks in the selection transaction and all progress checkpoints, including the last positive commit before publication.

## Direct measurements

Run [the original direct experiment](../throughput/statements.py) on one 100-row stored CSV export. Independently execute the following cases in order on fresh archived application code and disposable SQLite. Exclude setup and readback from counters. Track every cursor call between claim and execution return plus the subset called in the export thread inside the exporter. Track process CPU, peak RSS and elapsed execution duration under the trace hook. Include both background watcher and scheduler calls in the outer count if present. No live provider, browser or external service is required.

* Whole JSON inventories of 0, 1, 99, 100, 101, 200, 201 and 2,000 records.
* One 100-row CSV and a CSV with 501 rows.
* Price-independent descending string order with an explicit limit of 100 from 201 input rows, and a filter with no selected rows.
* Five rows with two ordered revisions each.

Each row uses a deterministic synthetic identity. Require the exact ordered values, no duplicates, correct row count, receipt, byte size, owner download, denial for a second workspace, released slots and no extra files. Sum SQL by matching cases. Do not add the 100-row attribution case to the direct matrix. The first baseline provides diagnostics. Compare subsequent before/after runs with two rounds in opposite orders. Report all measurements including regressions, with separate process costs and duration quantiles. These are repeated trials, not independent data collections.

## Queue and fault controls

Use the original [load protocol](../throughput/PROTOCOL.md), queue workers and grader on all four 16-delivery burst settings and the four recovery profiles. Use two rounds and reverse revision order in the second. Keep full traces and all failed checks. Independently compare one process-loss run per revision at each of the claim, progress and receipt commits using the original [process](../throughput/PROCESS.md) and [scratch](../throughput/SCRATCH.md) probes. Report observed natural lease recovery and cleanup separately from manually expired claims.

Exercise pause before final publication, cancellation, changed ownership, assignment loss, scope and dataset changes, quota and deadline exhaustion, grants withdrawn between pages and incomplete or corrupt byte receipts through the backend tests. A completed artifact after an unresolved authorization failure, changed version or active pause disqualifies a candidate. A new duplicate, cross-workspace delivery, missing progress receipt, omitted tail or reordering also disqualifies it. Preserve the old release tests and their criteria.

The primary efficiency outcome is the change in direct SQL calls inside the exporter. Timing, RSS and queue effects on this shared host are descriptive secondary measurements. This study makes no claim about production latency, PostgreSQL scheduling or recovery outside these conditions.
