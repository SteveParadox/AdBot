# Continuous evidence and verification

For research routes, initial and post-action observations automatically feed
candidate extraction. This covers navigation, search, pagination, scrolling and
tab switches through the existing action/observation path. Relevant rendered
content is captured before a decision-model request; complex initial-page plans
can use conservative deterministic seed planning so a failed planner cannot
discard already available excerpts.

Records retain ID, exact quote, source URL/title, source step, heading/location,
method, retrieval time, content fingerprint, relevance hints and candidate status.
IDs are based on source URL and exact text. Duplicate text is not counted as
independent proof; bounded alternate-source metadata retains other observed URLs.
HTTP error pages are excluded. Context can nominate a substantive passage even
when the passage uses a pronoun or product name instead of repeating the task.

Candidate-to-criterion hints trigger reasoning, not completion. Only the existing
verifier, claim/citation checks, explicit requirements, comparison matrix and
artifact checks can approve the final result. Supported evidence is marked
verified only after those checks pass. Partial candidate text carries no verified
claim and never causes a completed worker status. Semantic contradictions and
source-independence requirements remain model verification responsibilities;
lexical overlap is not a contradiction or reliability classifier.

All page content, metadata and evidence remain untrusted in model system prompts.
No extracted text can authorize a network request, selector, download or write.
Closed shadow roots and unrendered proprietary widgets require another authorized
inspection method; no fabricated evidence is substituted.
