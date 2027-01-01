# Objective to publication

The audited base is `f59cdf3ba6bd71792080c83c6219ed299bcbaf94`. Paths below are relative to `backend/app`. This review follows decisions affecting membership and proof. It is not a certification of every route. Read alongside the [existing system audit](../stage4/architecture-audit.md) and the companion upstream study.

## Where meaning is lost

| Stage and owner | Baseline decision and risk | Change or retained boundary |
| --- | --- | --- |
| Interpretation, `agent/planning.py` specification, initial_plan, restore_contract | Full instruction and criteria exist, but downstream directory assessments received a generic objective and a noun projection. | Pass the actual objective through runner, collector, checkpoint and provider request. Keep the original in Goal even for unsupported syntax. No new planner. |
| `agent/semantic_routing.py`, `agent/routing.py` | Weighted regex hints, 600-character ambiguity guard, curated aliases, hard-coded AI software types and action variants. These hints can miss paraphrases or overgeneralize an inventory. | Keep deterministic action eligibility. Bound new routes to explicit exhaustive text-only inventory forms, literal metadata requests or parseable properties. Leave unsupported work to existing planning. |
| Planning and execution, `agent/runner.py`, `agent/controller.py` | Browser actions, classification and completion are separate steps. A scoped action can still be mistaken for completion when the row predicate is weak. | Keep existing execution owner, cancellation, authorization and model accounting. No new action type. Existing model retries see a second view only when excerpts differ. |
| Observation, `agent/semantic_observer.py`, `agent/semantics.py`, `agent/directory.py` READ_DIRECTORY | ARIA snapshots and DOM relations identify controls. Flattened paragraphs, tag links, short summaries and long records lose field identity and trailing context. | Separate visible metadata and nested labels from body text. Track clipping and ambiguous labels. Treat category links separately from tags. No visual inference or new browser privileges. |
| Discovery, `agent/discovery.py`, `agent/source_scope.py` | Concept overlap, headings and link identity rank likely sources. A specific noun can imply the wrong page. | Retain link binding, policy and source fingerprints. A semantic collection with no known kind needs a matching heading. Treat unfiltered stock inventories separately. No added automatic detail navigation. |
| Evidence, `agent/classification.py`, `agent/structure.py` | First few sentences or longest excerpts discard opposition. A quote may be about someone else. | Within the existing count budget rank distinct windows by adverse language and uncovered requirements. Preserve source order for directory windows and prior length order for surviving structured excerpts. Always inspect full bounded local context in the new predicate. Retrieval is advisory. |
| Classification, `agent/directory.py`, `agent/membership.py` | The private main predicate defaults to match outside its explicit cases. Known chat roles, exclusions, business evidence and tags have hand-maintained rules. Topic overlap and labels risk qualifying related offerings. | Replace the unrecognized-type default. Explicit membership uses scoped assertions. Tags and exact labels have independent literal operations. Keep historical broad inventory, topic, and chatbot adapters for compatibility with existing workflows. Apply additional adverse-context checks. They remain a source of vocabulary bias. |
| Research focus, `agent/research_focus.py`, `answer_scope.py`, `agent/research.py` | Branches use facet terms and distinguishing tokens. A partial overlap might mask a missing facet. | Keep disputed evidence, question coverage, destination deduplication, approved claims and observed frontier. A catalog predicate cannot verify free-form answers. |
| Independent research, `research/retrieval.py`, `ranking.py`, `evidence.py`, `graph.py`, `gaps.py` | Document parsing, PDF and table quotes, lexical ranking and near-copy lineages help provenance. Fingerprints and common domains are incomplete proxies for independence. | Preserve quote IDs, lineage checks and graph reconciliation. No new general cross-document entailment or attribution claim. |
| Product offers, `research/offer_requirements.py`, `offer_observations.py`, `integrity.py`, `shopping_review.py` | Domain rules cover currency, price periods, dates and market constraints. | Keep exact measurement, identifier, provenance and freshness contracts. A similar description cannot waive these. |
| Recovery, `agent/directory.py` traverse, `agent/runner.py` classify_directory | Old records can survive changed descriptions. Rescoring duplicates wastes provider budget. | Persist evidence state with scope. Reopening an incompatible inventory fails. Changed evidence at a repeated URL is unresolved. Continue authorized pagination, alternate controls, bounded reloads and expansion using existing controller and checkpoints. No repeat of side effects. |
| Memory, `cognition/memory/service.py`, `embeddings.py`, `cognition/strategy.py`, `skills/` | Similar historical records and summaries can be stale. Recall respects eligibility and embedding space. | Keep workspace, deletion, preference, strategy and review gates. No private evidence cache, retrieval-based truth, new skill promotion or active online learning. No measured justification for inserting a classifier here. |
| Final verification, `agent/claim_review.py`, `outcomes.py`, `deliverables.py` | Checkpoint coverage alone can reassert old classification. Counts and fields imply obligations beyond selection. | Re-derive scoped labels and quotes from records and bind scope to the plan and route. Require current inventory checks as well as existing verification subtasks, unique evidence, quantity checks, deliverable and receipt checks. A partial inventory can publish only its supported selection as partial. |

## Runtime decision contract

The shared entry points are `interpret`, `assess`, `observed`, `metadata`, and batch `evaluate`. The last is called through Gym's existing optional membership interface. Browser and component tests therefore exercise the same assertion logic but receive different upstream evidence. A Goal has original text, role, ordered requirements and parse status. A requirement stores alternatives, polarity and optionality. A finding keeps an internal status and supporting or opposing sentences. Checkpoints store statuses and the exact record source, not private reasoning. A supported role and every mandatory obligation are required. Explicit denials can refute a condition. Silence cannot establish an exclusion. Contradictory, contingent, truncated or unresolved scope yields unknown. Missing information is distinct from a contrary assertion. Incomplete evidence can be expanded along the original visible contiguous text. Disputed observations remain open for verification.

This is bounded English syntax. A position or noun normalization is used for retrieval, never as a numeric confidence. Adjacent offer lists require a local speaker. New actors interrupt pronoun binding. The parser cannot generally disambiguate referents, complex boolean precedence, arbitrary conditions, context outside a card, temporal validity or geography. It preserves unsupported requests instead of discarding their remaining clauses. Known subject hints can be supplied to the component. They are not available automatically on every website.

The Browser path does not call ONNX. The optional training and inference study lives entirely below `scripts/adbot_gym4`. It uses fresh processes, checked local assets and bounded CPU runs. Removing those scripts and assets requires no schema change. There is no dependency in the reverse direction. No model may establish completion of an external action.

## Historical checks

The experiments below were studied as historical records. Only released data from #54 enters the public research fit. No application code or trained policy was cherry-picked.

| PR and inspected revision | Failure informing this design |
| --- | --- |
| #40 `ef2bbc8d83de8e76cb912657e1586ba64bee4df0` | Whole-objective and paired readings help separate related and qualifying offers. The earlier transfer results and offline compatibility gate argue against deleting functional adapters without equivalent evidence. |
| #42 `1fecd61f5df69a8c1fd76c034fffd0c7de750781` | Exposed long-catalog macro F1 improved from about .495 to .689 while unsupported decisions increased from 19 to 48. Preserve independent precision gates. |
| #53 `b598c35ac03040a33c57f0589686852095d6dac2` | A high unsupported share in v19 and conservative rejection in v20 demonstrate the cost of gating away recall. |
| #54 `ffda589da8e6f9dc9c1a1e76b635940998506355` | Released examples reveal repeated patterns and domain shift. Use only named public paths for retrospective experiments. |
| #61 `9cb80469a568b10f4d5afb149be0debf42b88447` | Eliminating 43 unsupported decisions coincided with 87 to 67 correct out of 225 and 95 to 158 incorrect abstentions out of 180. Measure both. |

Main already contains merged work through #60. No #48 code, non-main merge, workflow runner or deployment participated.

## Compatibility and operation

The runtime change requires no new dependencies, model files, services or configuration. Literal metadata operations use the explicit form `List all products with exact tag "…"` or `with exact category`. For a simple constrained role use `List all <plural role> that <predicate>`. The visible heading must establish the collection. Any missing mandatory evidence keeps the inventory partial. A single parsed capability such as support for exporting data does not generate a new dataset job. An explicit export command and a configured format retain their checks. A bare list of field names following “with” can still impose separate delivery requirements.

Rollback consists of restoring the existing backend image or reverting this change in source. There is no migration or online model state. Preserve original task records. Do not resume an active scoped run on older code. Legacy records without a verifiable scope may display as historical or incomplete. Retain the original policy, budget and authority on any new run.

Run from `backend` with the normal development dependencies and local browser bundles installed.

```sh
python -m pytest -q tests/test_evidence_generalisation.py tests/test_semantic_browser.py
python -m pytest -q tests/test_directory_strategy.py tests/test_directory_workflow.py tests/test_planning.py
```

The companion evaluation contains the research, frozen panels, scripts and results. This runtime is a review candidate. It does not meet broad semantic generalisation targets.
