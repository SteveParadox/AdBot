# Performance and resource limits

Linux x86-64, Intel Xeon Platinum 8573C, shared four-CPU quota. These are observational timings, not a randomized speed study. Tests, Docker workers, local inference and browsers sometimes ran concurrently. A faster trial does not prove a faster implementation.

## Default path

A runtime microbenchmark with distinct record names and the same repeated body measured the following. No model, cache or browser was involved. Peak RSS includes interpreter startup. The cold process includes imports. The [raw measurements](../../../scripts/adbot_gym4/semantic_experiment/deterministic_cost.jsonl) retain the backend revision and source digest.

| Workload | N | Outcomes | CPU s | Elapsed s | Median / p95 ms | Peak KiB |
| --- | ---: | --- | ---: | ---: | --- | ---: |
| Simple literal role | 1,000 | 1,000 matches | .095 | .125 | .068 / .195 | 31,460 |
| Three conditions including exclusion | 1,000 | 1,000 matches | .200 | .233 | .158 / .348 | 31,724 |
| Repeated role, 1,283 characters | 200 | 200 unknown | .028 | .028 | .128 / .213 | 31,600 |

The first repeated-role diagnostic took 2.874 seconds for 200 records. Bounding mention scans prevented repeated prefix evaluation. The new path limits batch size to 64, subject length to 160, objective length to 1,600, conditions to eight, alternatives to three per condition, record text to 1,400, passages to 48 and role mentions to 12. Ranker windows are literal 240-character substrings with overlap. The collector retains its configured record and byte budgets. The semantic logic is synchronous CPU work. Cumulative time still matters for very large single-threaded observations.

| Public Gym4 | Main median / p95 ms | Runtime median / p95 ms | Main CPU s / parent peak KiB | Runtime CPU s / parent peak KiB |
| --- | --- | --- | --- | --- |
| Development | .281 / 205.580 | .451 / 337.930 | 6.64 / 128468 | 9.22 / 128596 |
| Validation | .319 / 224.092 | .453 / 438.644 | 8.21 / 128948 | 10.10 / 128936 |

Candidate trial latency increased, especially in the mixed p95. This is a cost warning. Repeat with isolated and interleaved jobs before any throughput claim. Both versions recorded four browser actions, 31 reads, 34 observations and three simulated calls reporting 30 input and 15 output tokens in these splits. The controlled worker comparisons used zero model calls, zero generated tokens and no inference charges. See the separate worker report for task latency. No live provider or remote token estimate was measured.

## CPU research

| Bound single-example runs | Graph calls | Tokenizer tokens | Cold s | Warm s | CPU s | Peak KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| DeBERTa, three readings per record | 12186 | 573394 | 3.05 | 578.68 | 462.07 | 528992 |
| Relevance, one reading | 4062 | 181841 | 3.47 | 147.98 | 130.87 | 501520 |
| ModernBERT, reduced workload | 1941 | 90897 | 5.94 | 429.83 | 364.69 | 1232912 |

Source [resource report](results/cpu.json). Temperature fits yielded 1.33, 1.46 and 1.58 for full, reduced and contextual. Calibration negative log likelihood changed from .823 to .803, .864 to .828 and .859 to .805. Input-bound re-execution reproduced all three original parameter digests. Validation median / p95 call totals were 163.83 / 342.11 ms for pair and 397.68 / 781.24 ms for context. The latter adds measured durations across separate model runs. CPU encoder token counts are not billable generative tokens. All inference was local, with zero remote cost. CPU and storage are still required.

No application worker initializes a model or shares evidence. The experimental review queue loads one checked model at a time, outside the server, for at most 128 records with one thread per session. Its lexical mode works without model assets. Missing data, invalid integrity, missing libraries or a cooperative deadline switch eligible runs to a complete lexical order with a diagnostic. Invalid request shapes are rejected before scoring. Native session failures can terminate the experiment. Supervisors should bound wall time and memory. A new process reloads assets and starts from the supplied observations. No unattended retries, persistent cache, hidden downloads or remote fallback.
