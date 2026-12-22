# Additional prose and multiple objectives

Follow the original [study plan](PROTOCOL.md). Keep the same model revision, seed, optimizer, validation selection rule, maximum sequence length, inverse square-root weighting, four epochs and batches of 16. Increase the upper bound to 860 steps for the larger training set. Use one CPU thread and at most six hours per arm. This supplemental study changes no installed assets. It has no access to sealed targets.

## Fixed inputs and comparisons

* Compare the original full request arm with `augmented`, using exactly the same full request encoding. Then compare `augmented` with `joint`, which also includes the short subject gloss. Each pair still uses a single sequence pair and the full description. Neither the source name, the catalog, the stratum nor the target enters the input.
* Add [supplement 2](../relations-training2) to training only. Do not grade performance, fit thresholds or select epochs on these added rows. The original 567 validation, 390 released long and 232 control rows are unchanged. Check exact descriptions for overlap.
* A separate model reviewer recorded labels before comparing with the author. Retain the two mappings, [method](annotations/method.json) and [rationales](annotations/rationale.json). There were 1,914 agreements across 1,920 judgments. All six disagreements involved uncertainty. Exclude all three requests for each disputed description, retaining 1,902 training observations from 634 descriptions. Do not change the author's text or labels. Independent model review cannot establish human agreement.
* Report all metrics from the original plan, including unsupported decisions and compute. This is a comparison on development data, including previously examined panels. No live deployment or release decision follows from it.
