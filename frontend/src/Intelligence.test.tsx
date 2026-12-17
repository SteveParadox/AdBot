import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { SkillReport, VersionReview, type SkillVersion } from "./SkillRegistry";
import { StrategyHistory } from "./Experience";
import { ClaimReview, ResearchSummary, type ResearchChecks } from "./ResearchChecks";
import { mutationKeys } from "./queryClient";

const candidate: SkillVersion = {
  id: "id", skill_id: "skill-1", website_id: "site-1", source_job_id: "job-1", state: "candidate",
  evidence_ids: ["capture-1"], uses: 0, last_action: "", reviewed_at: null, created_at: 1,
  version: 5, revision: 1, engine: "capture-matrix-v1", permission: "verified_output_only",
  capability: "structured_records", budget: {rows: 100}, digest: "e".repeat(64),
  compatible: true, fields: ["Name", "<script>"], operations: ["deduplicate"], fixture_count: 5, failed_fixtures: 0,
};

it("binds review controls to lifecycle, validation and compatibility", () => {
  const card = (change: Partial<SkillVersion>) => renderToStaticMarkup(
    <VersionReview skill={{...candidate, ...change}} disabled={false} review={() => {}} />,
  );
  expect(card({})).toContain("Approve v5");
  expect(card({})).toContain("&lt;script&gt;");
  expect(card({})).toContain("capture-1");
  expect(card({failed_fixtures: 1})).toMatch(/<button [^>]*disabled[^>]*>Approve/);
  expect(card({compatible: false})).toMatch(/<button [^>]*disabled[^>]*>Approve/);
  expect(card({state: "active"})).not.toContain("Approve");
  expect(card({state: "retired"})).not.toContain("<button");
  expect(card({state: "superseded", reviewed_at: 1})).toContain("Roll back to v5");
  expect(card({state: "superseded"})).not.toContain("Roll back");
});

it("displays the proposal scope and rejects missing or non-improving mapping evaluations", () => {
  const mapping = {strategy: "explicit-table-v1", identity_field: "Meter ID", row_limit: 32, proposal_limit: 1,
    evaluation: {suite: "table-transfer-v1", positive: 4, negative: 12, baseline_correct: 1, candidate_correct: 4, incorrect_proposals: 0}};
  const card = (data?: typeof mapping) => renderToStaticMarkup(
    <VersionReview skill={{...candidate, permission: "propose_read_only_mapping_and_project_verified_output", mapping: data}}
      disabled={false} review={() => {}} />,
  );
  for (const phrase of ["Meter ID", "4/4 correct mappings", "1/4 without", "0 incorrect proposals", "32 rows"]) {
    expect(card(mapping)).toContain(phrase);
  }
  expect(card(mapping)).not.toMatch(/<button [^>]*disabled[^>]*>Approve/);
  expect(card()).toMatch(/<button [^>]*disabled[^>]*>Approve/);
  expect(card({...mapping, evaluation: {...mapping.evaluation, baseline_correct: 4}})).toMatch(/<button [^>]*disabled[^>]*>Approve/);
});

it("preserves literal capture values and original row references in a skill report", () => {
  const html = renderToStaticMarkup(<SkillReport report={{
    version: 5, skill_id: "skill-1", source_rows: 3, distinct_rows: 1, columns: ["Price", "Title"],
    rows: [{values: ["001.00", "<script>bad()</script>"], record_indices: [0,1,2], evidence_ids: ["capture-1"]}],
  }}/>);
  for (const value of ["001.00", "1, 2, 3", "capture-1", "Reviewed skill v5"]) expect(html).toContain(value);
  expect(html).not.toContain("<script>");
  expect(renderToStaticMarkup(<SkillReport />)).toBe("");
});

it("scopes cached skill reviews and experience to the current workspace", () => {
  for (const path of ["/skills/v1/r1/review", "/skills/v1/from-task", "/memory/v1/workspace/deleted", "/websites/a/deleted"]) {
    expect(mutationKeys(path, "owner")).toContainEqual(["skills", "owner"]);
  }
  expect(mutationKeys("/memory/v1/memories/id/deleted", "owner")).toContainEqual(["experience", "owner"]);
  expect(mutationKeys("/memory/v1/memories/id/feedback?namespace=site", "owner")).toContainEqual(["experience", "owner"]);
  expect(mutationKeys("/memory/v1/search", "owner")).toEqual([]);
});

it("distinguishes retained worker receipts and unreviewed strategy suggestions", () => {
  const row = {strategy: "reviewed_table_skill", version: 4, tasks: 7, worker_verified: 3, failed: 2,
    partial: 1, helpful: 2, unhelpful: 1, review_recommended: true, input_tokens: 70, output_tokens: 25,
    model_calls: 14, model_ms: 305, successful_steps: 15, failed_steps: 2, verification_failures: 1};
  const html = renderToStaticMarkup(<StrategyHistory rows={[row]}/>);
  for (const phrase of ["reviewed table skill v4", "3/7 verified by worker receipt", "25 output tokens",
    "Review recommended", "No automatic changes"]) expect(html).toContain(phrase);
  expect(renderToStaticMarkup(<StrategyHistory />)).toBe("");
});

const research: ResearchChecks = {
  claims: [{kind: "excerpt", text: "A measurement", evidence: ["a"]}],
  evidence_graph: {
    version: 1, claims: [{claim: 0, relation: "excerpt", evidence: ["a"], corroborating_sources: [],
      potential_origins: ["1"], anchors: ["measurement"]}],
    conflicts: [{evidence: ["a", "b"], reason: "different_value"}],
  },
  metrics: {model_calls: 0, tokens_charged: 0, total_ms: 102, disputed_claims: 1},
};

it("distinguishes disagreements and excerpts, escapes source data and withholds broken links", () => {
  const page = (result: ResearchChecks) => renderToStaticMarkup(<ClaimReview result={result}
    evidence={[{id: "a", source_id: "source", quote: "<script>123</script>", location: "page 3"}]}
    sources={[{id: "source", title: "Study"}]} />);
  const html = page(research);
  for (const value of ["Different values", "Source excerpt", "Passage unavailable", "page 3", "upper bound"]) {
    expect(html).toContain(value);
  }
  expect(html).not.toContain("<script>");
  expect(page({...research, claims: []})).toContain("Claim references unavailable");
  expect(page({})).toBe("");
  const summary = renderToStaticMarkup(<ResearchSummary result={research} />);
  expect(summary).toContain("1 unresolved disagreement");
  expect(summary).toContain("Model calls</dt><dd>0");
});

it("does not present unresolved calculations as computed", () => {
  const html = renderToStaticMarkup(<ResearchSummary result={{
    calculation: {status: "unresolved", method: "calendar", version: 1, answer: "Ambiguous date"},
  }}/>);
  expect(html).toContain("Unresolved calculation");
  expect(html).not.toContain("Calculated locally");
});

it("requires passing transfer checks for new versions while preserving legacy scope", () => {
  const checks = {suite: "held-out-v1", challenges: 8, required: 8, passed: 8, baseline_passed: 8,
    panel_digest: "8".repeat(64)};
  const mapping = {strategy: "explicit-table-v1", identity_field: "ID", row_limit: 32, proposal_limit: 1,
    evaluation: {suite: "fixture", positive: 3, negative: 4, baseline_correct: 0, candidate_correct: 3, incorrect_proposals: 0}};
  const review = (change: Partial<SkillVersion>) => renderToStaticMarkup(
    <VersionReview skill={{...candidate, ...change}} disabled={false} review={() => {}}/>);
  const enhanced = {mapping, permission: "propose_read_only_mapping_and_project_verified_output",
    operations: ["audit_identities"], validation: checks};
  const blocked = /<button [^>]*disabled[^>]*>Approve/;
  expect(review({})).not.toMatch(blocked);
  expect(review({validation: checks})).not.toMatch(blocked);
  expect(review(enhanced)).toMatch(blocked);
  expect(review({...enhanced, validation: undefined})).toMatch(blocked);
  expect(review({validation: {...checks, required: 7}})).toMatch(blocked);
  expect(review({validation: {...checks, panel_digest: ""}})).toMatch(blocked);
  const html = review({...enhanced, validation: {...checks, baseline_passed: 6}});
  expect(html).not.toMatch(blocked);
  for (const phrase of ["Transfer checks", "8/8 passed", "baseline 6", "held-out-v1", "Records stay separate"]) {
    expect(html).toContain(phrase);
  }
});

it("identifies conflicting rows and retained evidence without silently resolving aliases", () => {
  const html = renderToStaticMarkup(<SkillReport report={{
    skill_id: "skill", version: 3, columns: ["ID", "Price"], source_rows: 2, distinct_rows: 2,
    rows: [{record_indices: [0], values: ["N", "5"], evidence_ids: ["a"]},
      {record_indices: [1], values: ["Ｎ", "6"], evidence_ids: ["b"]}],
    identity_review: {identity_field: "ID", rows_checked: 2, repeated_groups: 1, alias_groups: 1, conflicting_groups: 1,
      findings: [{record_indices: [0, 1], evidence_ids: ["a", "b"], identity_forms: 2, conflicting_fields: ["Price"]}]},
  }}/>);
  for (const phrase of ["Rows 1, 2", "conflicting fields Price", "Evidence a, b", "No records were merged", "Ｎ"]) {
    expect(html).toContain(phrase);
  }
});
