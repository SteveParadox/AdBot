# Asset-free transfer diagnostic

This independent panel contains 15 synthetic catalogs, one objective per catalog, five records per objective. Each has a direct positive, a functional equivalent, an incompatible offering, an excluded or related offering and an underspecified listing. All 75 classifications are single runs. An exact positive requires the offered product or service itself to meet the request. A direct category label does not override a contradiction. Missing specifications do not establish a negative. A tool for a supplier and the requested service itself are distinct.

The evaluator authored the descriptions and reference labels before observing the baseline, using the public membership input shape. The evaluator had no access to the earlier private probes. This is single-author labeling, with no independent human agreement measurement. The digest of LOCK before candidate scoring was bc9c4b28d4bb81627b0f11429c9f3c99dbf963ee2e8d29e728594f3fa2815a3f. An initial application import required a local API setting. A disposable random value was supplied before the baseline ran. No inference credentials are used. The dataset remained unchanged throughout.

## Reproduction

Use clean application checkouts, the repository backend environment with Python 3.12, no installed semantic assets, and a pinned harness checkout at 548ae065ed0a9be1a24e8e4b38a046db2239014b. Set BASE and CANDIDATE to the absolute paths of these two checkouts. From this directory run the following commands.

```sh
sha256sum -c LOCK
python -IB evaluate.py "$BASE" "$BASE" > before.json
python -IB evaluate.py "$BASE" "$CANDIDATE" > after.json
diff baseline.json before.json
diff candidate.json after.json
```

Each application process receives only the shuffled record payloads. It runs from a fresh temporary directory with an isolated import path, provider settings disabled and a temporary database. The application receives no keys, labels of expected outcomes or grader objects. This is process separation on a shared filesystem, without a hostile-code isolation guarantee. The term label in the input is the observed catalog category.

The evaluator invokes the same pinned Gym adapter for both checkouts. It grades each prediction with grade.semantic including literal witness and method checks. metrics.semantics calculates three-class macro F1 from predictions, the confusion matrix, erroneous abstention on determinate records and correct abstention on unknowns. The interval for macro F1 resamples whole subjects. Exact pass counts can differ from the diagonal of the matrix if a witness or method is invalid. Once results are released, use this panel for regression only. This panel cannot measure improvement on the previously protected sample.
