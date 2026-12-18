import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { type SkillVersion, VersionReview } from "./SkillRegistry";

const candidate: SkillVersion = {
  id: "id", skill_id: "stream", version: 3, revision: 1, website_id: "site", source_job_id: "source",
  digest: "c".repeat(64), last_action: "suggest", uses: 0, state: "candidate", created_at: 1, reviewed_at: null,
  evidence_ids: ["dom-verified"], fields: [], operations: ["propose_render_refresh"],
  engine: "passive-render-v2", permission: "propose_one_passive_observation", capability: "render_recovery",
  budget: {proposals: 1, observations: 1, wait_ms: 300, verified_examples: 2},
  recovery: {control: "link", busy: false}, compatible: true, fixture_count: 27, failed_fixtures: 0,
  validation: {suite: "passive-render-transfer-v2", challenges: 27, required: 27, passed: 27,
               baseline_passed: 24, panel_digest: "d".repeat(64)},
};

function card(changes: Partial<SkillVersion> = {}) {
  return renderToStaticMarkup(<VersionReview skill={{...candidate, ...changes}} disabled={false} review={() => {}}/>);
}

const withheld = /<button [^>]*disabled[^>]*>Approve/;

it("explains the passive operation, scope and limits before review", () => {
  expect(card()).not.toMatch(withheld);
  for (const term of ["Render recovery", "cannot click", "300 ms", "one link", "another current verified",
                        "independent verification", "27/27", "24", "cannot click, reload, navigate"]) {
    expect(card()).toContain(term);
  }
});

it("does not offer broader recovery authority or bypass validation", () => {
  const missing = card({unavailable_reason: "missing_render_example"});
  expect(missing).toContain("Activation and reuse are blocked");
  expect(missing).toMatch(withheld);
  for (const patch of [
    {recovery: undefined}, {validation: undefined}, {permission: "verified_output_only"},
    {operations: ["propose_render_refresh", "propose_table_mapping"]},
    {lookup: {kind: "date", precision: 0, pattern: "", unit: ""}}, {failed_fixtures: 1},
    {budget: {...candidate.budget, observations: 2}}, {budget: {...candidate.budget, wait_ms: 301}},
    {budget: {...candidate.budget, verified_examples: 1}}, {validation: {...candidate.validation!, baseline_passed: 27}},
    {validation: {...candidate.validation!, suite: "field-transfer-v3"}}, {engine: "passive-render-v3"},
  ]) expect(card(patch)).toMatch(withheld);
});

