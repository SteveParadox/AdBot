# Coordination in short listings

This public development probe tests whether a reader can decide which listings satisfy a request to find or list items. All requests, names and listings were written for this probe. Each case stands alone.

## Files

- `projected.jsonl` contains the case ID, English objective, candidate name and ordered passages. Each passage's `subject` identifies the owner of the listing. The text can attribute an action or possession to someone else.
- `keys.jsonl` contains the outcome, domain, evidence indices, pair ID, change type and a short reason. Join the files by case ID. The two files have independent row orders.

IDs are alphanumeric strings generated with Python's seeded random generator using seed 32791. The projection and key shuffles used seeds 86023 and 91337, respectively. Neither outcome nor pair ID appears as a field in the projection.

## Reading the listings

Evaluate all required properties together, including who does what, for whom, to which object and under which conditions. A first-person statement belongs to the listing owner unless the text attributes it elsewhere. The listing's presence in a collection supplies no evidence. Read each variant without borrowing facts from its partner.

- **match** requires textual support for every obligation, including any exclusion.
- **nonmatch** requires a direct contradiction or facts that jointly rule out at least one obligation.
- **unknown** applies when a required fact or link is missing or ambiguous and there is no decisive contradiction.

Evidence uses zero-based positions within the current passage list. A decisive set supports the complete request or establishes a contradiction. For an unresolved case, the indices point to relevant partial support and can be empty. The reason may also explain why an uncited distractor fails to fill a gap.

## Coverage and limits

The 180 cases cover 30 subject areas. Each of 90 pairs keeps the objective and candidate fixed. In 60 directional pairs the outcome changes. In 30 invariant pairs it survives a paraphrase, a change in context or both. Each outcome occurs 60 times. The cases range from simple statements to evidence spread across passages. They include linked actions, shared and separate objects, relative clauses, negative conditions, possessives and changes of ownership.

These are short, invented English listings with one author's judgments. The balanced frequencies and repeated structures may differ from real collections. Keep both members of a pair together when partitioning data and account for their dependence when reporting results. Public development results provide no estimate of performance on unseen material.
