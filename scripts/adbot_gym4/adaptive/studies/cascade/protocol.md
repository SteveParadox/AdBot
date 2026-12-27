# Public Phase 4 diagnostic | selective entailment

Registered before inference on public calibration and before scoring any retired diagnostics. This component has no application authority. Report failures, preserve adverse results and never promote on public data.

## Design

On the same attributed premises, does disagreement between a cheap encoder and a larger one justify more computation? Test whether escalation recovers true matches without discarding correct abstentions. Strong apparent confidence on the wrong entity, an incomplete conjunction or a proposal is a risk. NLI neutral probabilities need not be calibrated to missing evidence.

Use the pinned CPU-only xsmall and base bundles from the context study. No training, other models, demonstrations or retrieval across cases. Models see only current question-derived text and complete passages attributed by exact subject. Source identifiers, names of panels, domains, flags, labels, time and earlier predictions stay out of model inputs. No guessed alias. A mismatch can explain an abstention but cannot support a match or rejection. Interventions are readings of the same source, never new supporting facts.

Charge each ONNX pair separately, unbatched. Use one physical trace per case, at most four distinct pairs and 16,384 physical tokens in all including controls. No repeats, clipping, retries, warm-ups or cross-row reuse. Same 256 token limit per pair, 32 passages, 16,000 text characters and 180 s per case. Failures count. One CPU, sequential. Record actual physical cost including calibration, controls and cold load. Also report the prefix each policy consumes separately, without charging unused control-only suffixes to the policy or claiming physical savings from replay.

1. Shallow controls use the same full direct context and reversible statement projection for xsmall then base, one pair each. Compare raw decisions and dedicated calibration. Test the calibrated two-model pool without further review.
2. If there are two direct passages, use the last two pairs for separate single-passage probes of the full requirement. A minority witness cannot override the full context. Preserve explicit opposition as uncertainty. If there are more, probe complementary groups in source order. With a single direct passage use a second bounded reading of the requirement and both encoders when distinct. Where the reading is the same reuse the original pair. No positive from a subclause alone.
3. Compare fixed deep using all available views, a selective prefix starting from xsmall and a selective prefix starting from base. Use the public calibration split only to investigate temperature, logit offsets, pooling and deferral. Preserve polarity disagreement as an ablation. Lock the policies, attribution and any transformations before test input inference. Do not revise using evaluation outcomes.

## Measurement

Fit and investigate using only the dedicated 160 calibration examples across four domains. These are development data. Freeze source and calibration before reading test inputs. Use only retired phase2 (48), phase4 (64), language (250), catalog (120), challenges (324) and renewal (120) projected examples. Run the existing strict host grader after freezing prediction bytes. No pooled release grade, external inference or blind claims.

Primary joint diagnostic is exact-evidence positive recall and justified abstentions among gold unknowns, compared to each direct control. Report unsupported acceptances, mistaken abstention, macro F1, strict and label-only accuracy, class confusion, strict pair results, by-domain statistics, domain bootstrap using the registered seed and draws, paired gains and losses, escalation frequency, errors, CPU and elapsed time, memory, calls and tokens. Record the protocol and asset hashes. The existing gates apply in full. This limited public study cannot establish generalization, independent attribution or cost savings against main.
