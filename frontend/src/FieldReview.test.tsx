import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { type SkillVersion, VersionReview } from "./SkillRegistry";

const field: SkillVersion = {
  id: "id", skill_id: "version-group", version: 7, revision: 1, website_id: "site", source_job_id: "trace",
  digest: "a".repeat(64), last_action: "suggest", uses: 0, state: "candidate", created_at: 1, reviewed_at: null,
  evidence_ids: ["dom-literal"], fields: ["Gauge reference"], operations: ["propose_field_citation"],
  engine: "literal-field-v2", permission: "propose_observed_field_for_verification", capability: "rendered_field",
  budget: {proposals: 1, references: 1, observations: 1, fields: 12, characters: 4000},
  lookup: {kind: "identifier", unit: "", precision: 0, pattern: "LL-DDD"},
  compatible: true, fixture_count: 28, failed_fixtures: 0,
  validation: {suite: "field-transfer-v2", challenges: 28, required: 28, passed: 28,
               baseline_passed: 26, panel_digest: "b".repeat(64)},
};

function card(changes: Partial<SkillVersion> = {}) {
  return renderToStaticMarkup(<VersionReview skill={{...field, ...changes}} disabled={false} review={() => {}}/>);
}

const withheld = /<button [^>]*disabled[^>]*>Approve/;

it("discloses field scope and mandatory independent verification", () => {
  const html = card();
  expect(html).not.toMatch(withheld);
  for (const term of ["Gauge reference", "LL-DDD", "source excerpt", "independent verification", "28/28", "26"]) {
    expect(html).toContain(term);
  }
  expect(card({lookup: {kind: "measurement", unit: "mL", precision: 2, pattern: ""}})).toContain("2 decimal places · mL");
  expect(card({lookup: {kind: "date", unit: "", precision: 0, pattern: ""}})).toContain("YYYY-MM-DD");
});

it("disables activation for absent or incompatible evaluation, authority or schema", () => {
  for (const patch of [
    {lookup: undefined}, {lookup: {...field.lookup!, pattern: "sample text"}},
    {validation: undefined}, {permission: "verified_output_only"}, {capability: "structured_records"},
    {validation: {...field.validation!, baseline_passed: 28}}, {engine: "literal-field-v1"},
    {budget: {...field.budget, extra: 1}}, {validation: {...field.validation!, suite: "field-transfer-v1"}},
    {validation: {...field.validation!, panel_digest: "unverified"}},
    {budget: {...field.budget, references: 5}}, {fields: ["Gauge reference", "Title"]},
    {operations: ["propose_field_citation", "new_operation"]},
  ]) expect(card(patch)).toMatch(withheld);
});
