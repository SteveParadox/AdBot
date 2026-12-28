import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { type SkillVersion, VersionReview } from "./SkillRegistry";
import { inventoryOptions } from "./AgentPanel";
import { AgentResources } from "./AgentResources";

const ordering = {records: 12, anchors: 4, examined: 4, direct: 0, guided: 4, improved: 2, worse: 0,
  earlier_hits: 4, later_hits: 0, eligible_blocks: 2, first_direct: 6, first_guided: 2, wall_ms: 3000, useful: true};
const candidate: SkillVersion = {
  id: "id", skill_id: "stream", version: 3, revision: 1, website_id: "site", source_job_id: "source",
  digest: "c".repeat(64), last_action: "suggest", uses: 0, state: "candidate", created_at: 1, reviewed_at: null,
  evidence_ids: ["a".repeat(64)], fields: [], operations: ["propose_read_order"],
  engine: "contrastive-reading/2", permission: "prioritize_observed_links", capability: "reading_order",
  budget: {source_records: 32, suggestions: 3, added_reads: 0, model_calls: 0},
  ordering, compatible: true, fixture_count: 4, failed_fixtures: 0,
};

function card(changes: Partial<SkillVersion> = {}) {
  return renderToStaticMarkup(<VersionReview skill={{...candidate, ...changes}} disabled={false} review={() => {}}/>);
}

it("distinguishes current support, recording and approved strategy lookup", () => {
  expect(inventoryOptions(null, false, true)).not.toHaveProperty("adaptive_experience");
  for (const mode of ["record", "consult"] as const) {
    expect(inventoryOptions(null, false, true, mode)).toMatchObject({adaptive_experience: mode, memory_enabled: true});
    expect(inventoryOptions(null, false, false, mode)).not.toHaveProperty("adaptive_experience");
    expect(inventoryOptions(null, true, true, mode)).not.toHaveProperty("adaptive_experience");
  }
});

it("displays a source replay as a proposal with limited evidence", () => {
  const withheld = /<button [^>]*disabled[^>]*>Approve/;
  for (const term of ["Reading order", "12 records", "4 of 4", "0 of 4", "new task", "fresh evidence", "three"]) {
    expect(card()).toContain(term);
  }
  expect(card()).not.toMatch(withheld);
  expect(card()).not.toContain("fixtures passed");
  for (const change of [
    {ordering: undefined}, {engine: "changed"}, {permission: "verified_output_only"},
    {budget: {...candidate.budget, added_reads: 1}}, {operations: ["propose_field_citation"]},
    {ordering: {...ordering, guided: 0}}, {ordering: {...ordering, direct: -1}},
    {ordering: {...ordering, earlier_hits: 0}}, {ordering: {...ordering, later_hits: 1}},
    {ordering: {...ordering, worse: 1}}, {ordering: {...ordering, first_guided: 9}},
    {ordering: {...ordering, examined: 5}}, {ordering: {...ordering, wall_ms: -2}},
    {recovery: {control: "link" as const, busy: false}},
  ]) expect(card(change)).toMatch(withheld);
});

it("discloses poor transfer separately from qualification", () => {
  const html = renderToStaticMarkup(<AgentResources task={{
    options: {max_steps: 7, max_tokens: 6000}, pages_visited: 7, model_calls: 0,
    prompt_tokens: 0, completion_tokens: 0, model_latency_ms: 0,
    learning: {mode: "direct", reason: "small", support: 0, positive: 0, negative: 0, read_checks: 0,
      controls: 0, ranked: 0, supported_reads: 0, elapsed_us: 34567,
      experience: {reason: "adverse", version: 3, suggested: 1, positive: 0, negative: 1}},
  }}/>);
  for (const term of ["Reviewed strategy v3", "stopped", "1 suggestion", "0 positive", "1 negative"]) {
    expect(html).toContain(term);
  }
  expect(html).toContain("Reviewed reading order");
  expect(html).not.toContain("Verified completion");
});

it("tells the operator which retention request was actually recorded", () => {
  for (const recorded of ["episode", "proposed", "skipped"] as const) {
    const html = renderToStaticMarkup(<AgentResources task={{
      options: {max_steps: 10, max_tokens: 100, adaptive_experience: "record"},
      pages_visited: 6, model_calls: 0, prompt_tokens: 0, completion_tokens: 0, model_latency_ms: 0,
      learning: {mode: "direct", reason: "small", support: 0, positive: 0, negative: 0, read_checks: 0,
        controls: 0, ranked: 0, supported_reads: 0, elapsed_us: 120, recorded},
    }}/>);
    expect(html).toContain({episode: "Comparison saved", proposed: "Proposed for review",
                            skipped: "No comparison saved"}[recorded]);
  }
});

it("keeps the suspension visible after the old measurements are unavailable", () => {
  const html = card({ordering: undefined, engine: "unavailable", compatible: false, operations: [], fixture_count: 0,
                     unavailable_reason: "adverse_replay"});
  expect(html).toContain("Reading order");
  expect(html).toContain("Suspended");
  expect(html).not.toContain("0 of 0 fixtures");
});
