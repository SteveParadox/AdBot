# Offline directory evidence

The generative provider can stay disabled. Three different operations have distinct costs and failure modes.

| Operation | Evidence | What runs |
| --- | --- | --- |
| Exact category or tag | Its own observed field with normalized spacing and case, preserving punctuation | Deterministic comparison |
| Direct membership and contradiction checks | A matching, properly scoped label or an assertion about the offering, checked against the full observation | Deterministic English parsing |
| Indirect membership | Observed description or typed label, user's subject, scope and counterevidence | Explicitly installed CPU classifiers on the worker |

A shared word, a historical decision, a tag on an ordinary membership query and a second model agreeing on a promotional mention are insufficient. Separate grounded proposal and review remain available with a configured generative provider. These votes and a local score are decisions about **one source**. They never establish independent corroboration. An ambiguous record, missed page or unverified requested field blocks an exhaustive claim. Literal requests never silently expand to semantic equivalents.

## Install and disable

The default worker image omits the optional dependencies and assets. With that image and `ADBOT_AI_PROVIDER=disabled`, direct and literal operations still work. Indirect evidence can remain unresolved. Use a Linux x86-64 CPU worker with AVX2, Python 3.12, adequate resident memory and disk space. Other targets need their own compatibility and resource checks. From a clean worker virtual environment in this checkout run

```sh
cd backend
python -m pip install --only-binary=:all: -r requirements.txt -r requirements-semantic.txt
python -m pip check
python install_semantics.py
```

For an offline install, stage wheels for the two requirements files and the six files from [the pinned upstream revisions](../../../../backend/third_party/semantic_models/README.md). Place each tokenizer and model side by side in a directory named for its full publisher/repository. For example, the first graph goes in `/opt/staged/MoritzLaurer/ModernBERT-large-zeroshot-v2.0/model_quantized.onnx`. Run

```sh
cd backend
python -m pip install --no-index --find-links /opt/wheels --only-binary=:all: -r requirements.txt -r requirements-semantic.txt
python -m pip check
python install_semantics.py --source /opt/staged
```

For Compose set `ADBOT_INSTALL_OFFLINE_SEMANTICS=true` in the project environment and run `docker compose build worker`. This opt-in affects only that image build. The builder needs access to the pinned packages and model host. The models are installed under the worker Python prefix at `share/adbot/membership-v1-f7a8bc7dd0922b01`. Keep this directory controlled by the installer. No inference-time download, repository Python code or remote API is used. The six files total 593,587,720 bytes. Allow additional space for staging and the runtime. Both installation and initial loading verify sizes and SHA-256. Linux uses verified private model bytes for loading. Inference reuses up to three process-local immutable sessions, loaded as needed. Restart workers after a change.

| Setting | Default | Meaning |
| --- | --- | --- |
| ADBOT_AI_PROVIDER | disabled | Disables generative dispatch, independent of the local classifier |
| ADBOT_OFFLINE_SEMANTICS | installed | Only use explicitly installed assets. Set to disabled to opt out even when present |
| ADBOT_OFFLINE_SEMANTIC_MAX_PAIRS | 256 | Per-task model pair limit, 0 to 1,024 |
| ADBOT_OFFLINE_SEMANTIC_SECONDS | 60 | Per-task time allowance, 1 to 180 seconds, also bounded by remaining task time |

The application never installs the assets on behalf of a task. An exhausted, unavailable or corrupted installation cannot authorize a positive decision. As with other insufficient evidence, it may leave the task partial. A general agent task outside supported directory intent still needs a provider. See [the guide](../../../AGENT_GUIDE.md).

## Model choice and limits

The [model study](https://github.com/SteveParadox/AdBot/blob/3fdf433d8a546805df027d2979e139e5aeb546eb/docs/intelligence/stage4/semantics/model-study/README.md) compared lexical and embedding approaches to entailment. The [first evaluation](https://github.com/SteveParadox/AdBot/blob/3fdf433d8a546805df027d2979e139e5aeb546eb/docs/intelligence/stage4/semantics/released-v1/PROTOCOL.md) exposed poor transfer. The [calibration protocol](https://github.com/SteveParadox/AdBot/blob/3fdf433d8a546805df027d2979e139e5aeb546eb/docs/intelligence/stage4/semantics/calibration-v4/PROTOCOL.md) separates prior development evidence from new trials. The [cross-encoder comparison](https://github.com/SteveParadox/AdBot/blob/3fdf433d8a546805df027d2979e139e5aeb546eb/docs/intelligence/stage4/semantics/encoder-transfer/README.md) documents the rejected alternatives, resource costs and measured contribution of the third model. On the 1,522-record replay of revision `02643f30`, 31 observations qualified for an additional ranking check, four decisions improved and process peak RSS was 1,068,680 KiB. These are development results.

The current policy is `membership-v12` with `paired-v23` for generative review. [The transfer study](transfer-v12/README.md) records the remaining gap to the release threshold, all blind trials and the later regression runs. It distinguishes the item on offer from the materials it uses and the content it produces. A withdrawal or contrary status can block a claim even when the user omits that column from the requested output. This applies whether the status appears as a field value or as a question with a Boolean answer. A positive status alone cannot establish category membership. On a policy upgrade, review digests invalidate obsolete votes and the worker rechecks abstentions against intact observations. Earlier charges and genuine conflicts survive restoration.

See [category decisions](../../category-classification.md), [the first review](https://github.com/SteveParadox/AdBot/blob/3fdf433d8a546805df027d2979e139e5aeb546eb/docs/intelligence/stage4/reviews/v5/README.md), [independent field diagnostics](https://github.com/SteveParadox/AdBot/blob/3fdf433d8a546805df027d2979e139e5aeb546eb/docs/intelligence/stage4/reviews/release40/README.md) and the [replay after correction](https://github.com/SteveParadox/AdBot/blob/3fdf433d8a546805df027d2979e139e5aeb546eb/docs/intelligence/stage4/semantics/qualifier-review/README.md). Replaying a disclosed case establishes regression coverage. It cannot estimate transfer to unseen catalogs.

An [independent review of the final qualification checks](https://github.com/SteveParadox/AdBot/blob/3fdf433d8a546805df027d2979e139e5aeb546eb/docs/intelligence/stage4/reviews/release40-r8/polarity/final/README.md) includes status statements, Boolean restrictions, ambiguous references and restored jobs. The worker checks the heading and the answer separately before publishing a claim. Conservative decisions can cost coverage. The reviewer documented three additional abstentions when “This is correct.” was the entire answer to a positive heading.

Two entailment classifiers handle short English evidence. A gated reranker supplies an additional relevance signal only when the calibrated checks permit it. Relevance by itself cannot certify membership. The three-way countermodel can detect uncertainty or contradiction. The structural gates separate the item, its audience, something made with it and something used alongside it. These are fallible heuristics. The classifier cannot prove all entailments, site truthfulness, complete retrieval, multilingual support or arbitrary constraint satisfaction. It can abstain on long descriptions, other product identities, unresolved roles, missing qualifiers and contradictory evidence. A separate model installation changes capability and resource requirements. A provider-disabled evaluation should specify both configurations.

## Accounting

Each process admits one native calculation at a time, with a single CPU thread per graph and a 160-token pair ceiling. A batch contains at most 32 entries. Pair reuse is confined to the invocation. An unresolved description normally consumes six entailment pairs, plus at most two supplementary checks including any rerank. A separate admission pass may score and prioritize candidates when the remaining quota is small. A 256-pair budget cannot cover hundreds of distinct indirect descriptions without reuse. Time includes dispatch overhead. Native calls in flight cannot be forcibly stopped. The worker checks admission on either side, stops waiting at the deadline and refuses late results. Cold initialization needs extra slack. A lost in-flight reservation remains charged until the attempt can be reconciled. Resource limits on the worker remain necessary.

The checkpoint's `offline_semantics` records model and policy versions, actual and reserved pairs, reserved and elapsed milliseconds, CPU milliseconds on the inference thread, tokens, cache hits, unavailable results and abstentions. These are separate from generative requests and billable usage. A classification call counter can include a pre-dispatch reservation. Use provider usage for actual remote inference. The local models incur CPU and memory costs even though they incur no provider charge.

The task ledger is authoritative. Its projection in a directory is saved at reservation and settlement, including recovery from an interrupted final checkpoint. The set of serialized records is metered as compact UTF-8 JSON, including keys and delimiters. Page traversal, the checkpoint envelope and browser process memory consume additional resources. The [structured replay](https://github.com/SteveParadox/AdBot/blob/3fdf433d8a546805df027d2979e139e5aeb546eb/docs/intelligence/stage4/semantics/structured-accounting/README.md) shows how restoration handles disabled generation, cached contradictions and retryable abstentions.
