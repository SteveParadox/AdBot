# Supervised transfer using an offline entailment model

## Hypothesis

A fixed natural-language-inference head and a linear readout from two frozen encoders did not resolve indirect offers, uncertainty and negative conditions in longer prose. Test whether a bounded, offline adaptation of the entailment model can better separate these. This is an isolated experiment with publicly released and independently authored **development** data. It does not train at application runtime. It changes no production weight, asset or deployment.

## Data separation

Use the same four public training panels as the [frozen encoder experiment](../representation-study/PROTOCOL.md) plus the original supplemental prose catalogs written by an independent contributor without implementation access. Keep the control, stress, challenge and retired long panels out of training. Reserve one fifth of the training catalogs by a fixed hash before reading predictions. Group every question for the same listing and its entire catalog in one partition. For a duplicate description across partitions withhold it from training. Report counts, run seed and asset digests. No current blind assessments or answers are available here.

## Design fixed before the adaptation trial

* Start from the same Apache-2.0 DeBERTa-v3-xsmall NLI checkpoint in all arms. Verify the published safe tensor weights, configuration and tokenizer separately. Use the CPU and float32 model for the study. Keep input embeddings fixed. Optimize only the selected transformer blocks and head using supervised cross-entropy with inverse square-root label-frequency weights, gradient clipping, a fixed step limit and seed. No online updates or generative calls.
* Compare role wording using only the subject with the complete request including constraints. Keep identical descriptions and full sentences. Use single pair classifications, at most 160 tokens per input, no text truncation, a single bounded batch at a time. Over-limit examples receive abstentions, remain in denominators and contribute no gradient. Track excluded counts. Score the untouched initial checkpoint before training.
* Train for at most four epochs. Select the earliest epoch maximizing balanced F1 on validation catalogs, breaking ties by fewer unsupported matches. No threshold tuning on reported diagnostic panels. Re-evaluate the same locked predictions and publish the validation history. No deployment on these figures alone.
* Evaluate the frozen selection on the previously released 390 judgments and separate adverse panels. Keep every error and all three labels. Compare F1, precision, coverage, utility, paraphrases, unknown recall, inappropriate positive decisions, CPU, peak RSS and representative latency. Preserve the earlier scoring definitions. These are unaided classification decisions, with no deterministic overrides.
* Consider further development only where the adaptation improves held-out-catalog validation over the identical initial checkpoint and improves longer-description transfer over score-only alternatives. Any deployable version must validate the eventual CPU implementation, supply a reproducible asset, preserve exclusions, literal semantics, installation policy and budgets, and pass separate fresh acceptance. The earlier public diagnostics cannot certify transfer to new tasks.
