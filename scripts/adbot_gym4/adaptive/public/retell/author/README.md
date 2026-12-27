# Retell

This English diagnostic asks whether one named candidate meets an objective involving several actions on the same object or set of objects. It tests whether the reader keeps track of who does each action, what it applies to and which conditions it must meet.

## Origin and release

An AI author wrote the fictional objectives, candidates and passages individually for this exercise, independently of the implementation under evaluation. No repository examples, external documents, real user records or system predictions were consulted. The prose was composed case by case. Local scripts handled formatting, opaque identifiers, shuffling and consistency checks. The author reread the shuffled cases with the key hidden, compared judgments and citations, then rechecked edited cases. This was a second pass by the same author.

There is one evaluation split, intended to be public on release. It includes 162 candidates, 18 domains, one distinct objective per domain and 393 passages. Each domain has nine candidates, three per outcome. No training or development split is provided. Evaluate on the inputs alone and join the separate key by ID for scoring. Once the key or per-case results inform revisions to a system, subsequent scores on this set are regression results.

## Data and judgments

Both files are UTF-8 JSON Lines. Each row of `inputs.jsonl` has an opaque `id`, an `objective`, an `entity` and an ordered list of `passages`. A passage has a `subject`, `text`, a string `id` and a placeholder `source`. Passage numbering starts at zero in every row. The invalid URLs are local citation markers. They identify no external sources.

Each row of `keys.jsonl` has the same case `id`, a `domain`, a `label` and an `evidence` list of zero-based integer passage positions. Treat each case independently. Use ordinary English meaning, including clear aliases and paraphrases. Follow the speaker and the grammatical subject. A passage about a candidate can quote another person describing that person's own work.

- **match** requires evidence for the candidate's type and every requested action, object and qualification. The citations form a minimal sufficient set. Twenty cases use one passage, 29 use two and five use three.
- **nonmatch** requires a direct contradiction of at least one requirement. One decisive citation suffices. Missing information alone does not contradict a claim.
- **unknown** covers an unsupported requirement in 39 cases and unresolved conflicting claims in 15. Missing information has an empty list. Conflicts cite both sides. No source takes precedence merely because of its position.

## Design and limits

Cases vary coordination, passive voice, paraphrases, order, aliases, quoted speech, negation, omitted objects, qualifiers and information spread over several sources. Some include other people or organizations doing closely related work. Each outcome has the same passage-count distribution and the same number of cases with an additional named passage subject.

The short synthetic passages do not model retrieval, source authenticity, real-world prevalence or the full ambiguity of longer documents. Vocabulary, negation and writing style may still give clues. Cases with the same objective are related, and nine cases per domain support only coarse comparisons. Public release also limits future claims about unseen data.

## Frozen data

SHA-256 checksums cover the exact files, including their final newlines.

```
4fd79cc44f57c89e2ae9ab17ede4865185321b338250935c39f722c75146be55  inputs.jsonl
54be177476d16efd0cb71c7678d340dd4aff0f800f1656cd6f361053366a565a  keys.jsonl
```
