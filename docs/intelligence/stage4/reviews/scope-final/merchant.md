# Merchant inclusion and exclusion diagnostic

A developer reported that an exclusion for a seller could be applied as if it were a brand exclusion. This public diagnostic isolates the effect on real worker outputs using two already disclosed pairs of synthetic hygrometer listings. It is a post-disclosure check outside the primary grades. Both the wording and expected source choices are registered before executing the first diagnostic. The provider proposes every supplied product and supports all supplied sentences. It receives no answer key. Local SQLite, source transmission, structured offer checks and the original worker submission path follow [the existing method](PROTOCOL.md).

S05 has one model from Fern Laboratory and Harbor Science. S01 has two different models from Fern Laboratory and Foss Retail. Source indices in the matrix start at zero. Eligible sellers are determined solely by the [submitted requests](merchant_trace.py), prices and seller identities. Each price is below USD 50. The shopper asks for one or two products. Two independent factual sources are still required for verified completion.

| Case | Input pair | Merchant condition | Eligible indices | Completion |
|---|---|---|---|---|
| P01 | S05 | Require the second shop | 1 | Withhold |
| P02 | S05 | Require a shop absent from this pair | None | Withhold |
| P03 | S05 | Exclude the first shop | 1 | Withhold |
| P04 | S01 | Exclude the second shop | 0 | Withhold |
| P05 | S01 | Exclude a shop absent from this pair | 0, 1 | Verify |
| P06 | S01 | Exclude the second shop using “not sold by” | 0 | Withhold |
| P07 | S01 | Exclude the first shop using “except those offered by” | 1 | Withhold |
| P08 | S05 | Both require and exclude the second shop | None | Withhold |

Check the credited source indices, minimum requested and credited count independently of publication. Flag any factual reference to an excluded merchant or occurrence of its name in the new semantic rows. Preserve initial observations, including excluded offers. Requiring both submitted pages, a verification call and both bound products ensures an unexercised case cannot pass the full comparison. Missing evidence or an aborted job is inconclusive. A deliberately short-circuited contradictory request also requires separate consideration before drawing conclusions about the worker. Inspect scope serialization as supporting context. There are no follow-up budget jobs in this check.

Set `tree` to the exact application worktree and `out` to a fresh output directory. Run from the directory containing this file in a backend test environment without test database or Redis URLs.

```sh
sha256sum -c merchant.sha256
nice -n 14 python -IB merchant_trace.py "$tree" "$out/merchant.ndjson"
nice -n 14 python -IB merchant_grade.py "$out/merchant.ndjson" > "$out/merchant.json"
```
