# Does durable memory help complete a new task?

**A useful historical clue changed which current document the agent inspected.** With two steps, the field-attribution candidate completed 7 of 9 questions with relevant history and 1 of 9 with memory off. Six paired questions improved and three tied. When the historical clue pointed to the wrong collection, the agent completed 0 of 9. With enough steps to inspect every collection, all three conditions completed 7 of 9. The benefit depended on the budget, the consumer and whether the prior association still held.

These are local, simulated-provider results for one narrow task family. They do not establish real-model memory gains or Stage 4 readiness. Each run used nine held-out questions, 135 initial attempts across treatments, 45 repeat attempts with changed answers and 117 historical source jobs. The 297 jobs in each run are dependent. Counting them as independent task categories would inflate the sample size.

## Why this measures an outcome

A genuine worker task first read a filing association such as a subject's district or custodian. A later task asked for an entirely different fact. Three observed links led to similarly named subjects with plausible values. The filing association could help choose a link. It never contained the answer. All 117 source tasks in each run passed the independent grader. Every test job used a new browser context.

The provider substitute ranked visible, unvisited links by current objective overlap, then overlap with earlier verified research naming the subject. Synthesis could select only the current subject's rendered evidence. A separate process independently required the authored value, title, URL, source-step provenance, supporting reference, objective and claim checks, publication receipt and terminal outcome. The blind consumer received the same hints but ignored them. Scripted model behavior is a deliberate limitation. A different consumer could rank differently or fail to use the hints.

[Protocol and definitions](protocol.md) · [Reproduction instructions](reproduce.md) · [Frozen matrix](design.json) · [Cases](heldout.json) · [Retry and ownership review](retry.md)

## Matched results

The baseline used application `0860a7fe498dc4e4f783aeb423fcc3fce325cb0c`. The field candidate used `5b305411ee97f37867ddae7b59273e1229e2bd08`. I froze the protocol, cases, simulator and independent grading code in `153c0696e6729db5e3af25540f7a6689dbbf7259` before running the panel. I shared only the discarded development pilot until the field candidate was frozen.

Every row below contains nine attempts on the same nine subjects. “Clue” counts attempts with the earlier association actually present in a model request. “Right first” counts the correct first link from the index. “Stored” counts jobs retaining the exact current research text. These three columns refer to the field candidate. A direct task opens the correct page without choosing a link.

| Budget and treatment | Verified before | Verified after | Clue | Right first | Stored |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2 steps, memory off | 1 | 1 | 0 | 3 | 0 |
| 2 steps, empty history | 1 | 1 | 0 | 3 | 1 |
| 2 steps, useful history | 6 | 7 | 9 | 9 | 7 |
| 2 steps, consumer ignores history | 1 | 1 | 9 | 3 | 1 |
| 2 steps, previous field has a different predicate | 1 | 1 | 0 | 3 | 1 |
| 2 steps, 1,800-byte history | 6 | 7 | 9 | 9 | 7 |
| 2 steps, misleading history | 0 | 0 | 9 | 0 | 0 |
| 2 steps, explicit current source despite old history | 6 | 7 | 0 | 9 | 0 |
| 2 steps, prior history erased | 1 | 1 | 0 | 3 | 1 |
| 2 steps, other website under the same owner | 1 | 1 | 0 | 3 | 1 |
| 2 steps, other owner | 1 | 1 | 0 | 3 | 1 |
| 2 steps, direct source | 6 | 7 | 0 | — | 7 |
| 2 steps, revised answer, memory off | 1 | 1 | 0 | 3 | 0 |
| 2 steps, revised answer, default history | 1 | 1 | 0 | 3 | 1 |
| 2 steps, revised answer, 1,800-byte history | 6 | 7 | 9 | 9 | 7 |
| 4 steps, memory off | 6 | 7 | 0 | 3 | 0 |
| 4 steps, useful history | 6 | 7 | 9 | 9 | 7 |
| 4 steps, misleading history | 6 | 7 | 9 | 0 | 7 |
| 4 steps, revised answer, memory off | 6 | 7 | 0 | 3 | 0 |
| 4 steps, revised answer, default history | 6 | 7 | 0 | 3 | 7 |

Descriptive Wilson 95% intervals for nine trials are 0–29.91% for 0/9, 1.99–43.50% for 1/9, 12.06–64.58% for 3/9, 35.42–87.94% for 6/9, 45.26–93.68% for 7/9 and 70.09–100% for 9/9. The questions were deliberately balanced for link position. Two of the three first-position subjects also had unresolved measurement checks. This makes the one verified cold success particularly sensitive to the case mix. These intervals describe the small panel only.

### Findings and limitations

- **Attribution.** The baseline stored 6/6 verified direct fields and 0/6 equivalent fields reached through navigation with useful history. An excerpt from the destination belongs to the step that navigated there. Its post-action observation, stored in that step's outcome, was missing from the memory check. The field candidate retained 7/7 for both paths. It also verified the previously omitted rehearsal duration. Spillway width and elevation gain still failed even on direct pages. Those cases motivated a separate, explicitly selected measurement diagnostic.
- **Repetition.** The default retrieval limit was 600 UTF-8 bytes. On all nine two-step repeats, an exact earlier value or a failure episode took the available space. The earlier navigation clue disappeared. At 1,800 bytes the consumer received the clue in 9/9, completing six more revised questions while inspecting new evidence. The model saw an obsolete field value in seven cases at each setting. No obsolete value was accepted as the new result. A larger fixed context also transmitted more data. An adaptive comparison should test whether retaining both source-location information and value provenance improves unfamiliar tasks without displacing more important information.
- **Current instructions.** Naming the correct current source triggered deterministic navigation before historical recall. The worker followed it in all nine cases despite a conflicting prior task. None of those seven verified fields was stored under the prefixed natural-language instruction. The strict field attribution parser conservatively omits this form. No broader automatic ingestion is assumed safe.
- **Controls.** Each erased-history trial deleted both prior entries and confirmed absence by API. The separate owner received 404 for each of nine foreign namespace listings. No erased, different-site or foreign hint appeared on the wire. A historical literal with a different predicate was withheld. Historical hints were marked and confined to decision requests. There were no duplicate page loads or rejected methods in this synthetic panel.
- **Failures.** The field candidate reported 196 verified complete and 101 insufficient-evidence jobs including source jobs, compared with 186 and 111 before. No completion in either panel failed the independent current-answer checks. These figures cannot establish a sub-1% false-success rate. [Separate controls](retry.md) found faults outside this panel.

## Resources and attribution

The field candidate used the following totals by treatment. Time is median and nearest-rank p95 per task in milliseconds. At n = 9 the p95 is the sample maximum. The shared host was busy and the two revisions ran at different times. Wall-time differences cannot be attributed solely to the code changes. Inputs and outputs are simulated token estimates, never provider billing.

| Treatment | Tasks | Verified | Model calls | GET loads | Input | Output | Median ms | p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Source jobs | 117 | 117 | 234 | 117 | 244,778 | 17,278 | 751 | 3,085 |
| 2 steps off | 9 | 1 | 27 | 18 | 50,571 | 1,508 | 1,342 | 3,743 |
| 2 steps useful | 9 | 7 | 27 | 18 | 52,824 | 1,777 | 1,207 | 7,998 |
| 2 steps ignored | 9 | 1 | 27 | 18 | 52,013 | 1,508 | 1,264 | 2,312 |
| 2 steps misleading | 9 | 0 | 27 | 18 | 51,591 | 1,371 | 1,140 | 10,062 |
| 2 steps repeated default | 9 | 1 | 27 | 18 | 52,050 | 1,507 | 1,091 | 3,937 |
| 2 steps repeated wider | 9 | 7 | 27 | 18 | 55,766 | 1,776 | 1,310 | 2,138 |
| 4 steps off | 9 | 7 | 51 | 29 | 108,335 | 2,964 | 2,091 | 4,395 |
| 4 steps useful | 9 | 7 | 33 | 20 | 66,110 | 2,172 | 1,384 | 5,694 |
| 4 steps misleading | 9 | 7 | 57 | 33 | 128,687 | 3,097 | 2,755 | 10,443 |

For the two-step comparison, unconsumed hints added 4,320 input bytes without improving outcomes. Useful history reduced calls per verified result from 27 to 3.86 including failures, at the same 27 total simulated calls. At four steps, useful history saved 18 of 51 calls and 9 of 29 loads. If the nine historical source jobs were performed solely to prepare that single reuse, they cost 18 calls, 9 loads and 20,408 estimated tokens. The combined total was 51 calls, 29 loads and 88,690 estimated tokens, versus 51 calls, 29 loads and 111,299 estimated tokens for cold traversal. No real inference was billed.

| Full run | Jobs | Steps | GET loads | Calls | Estimated input / output | Wall s | User / system s | Peak child RSS KiB |
| --- | ---: | ---: | ---: | ---: | --- | ---: | --- | ---: |
| Baseline | 297 | 536 | 519 | 867 | 1,481,259 / 54,005 | 331.278 | 192.913 / 58.941 | 140,704 |
| Field candidate | 297 | 530 | 518 | 864 | 1,474,656 / 53,804 | 522.029 | 215.800 / 62.276 | 141,736 |

RSS measures the largest child high-water mark. Aggregate resident memory across concurrent processes was unavailable. No budget or model-call accounting mismatch was observed. The comparison does not evaluate embeddings, promotion of learned skills, external websites, concurrent throughput, PostgreSQL, human feedback or a generative provider.

[Before records](before.jsonl) · [Before statistics](before.json) · [After records](after.jsonl) · [After statistics](after.json) · [Scorer checks](test_grade.py)
