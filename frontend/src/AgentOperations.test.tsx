import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { AgentResources } from "./AgentResources";
import { AgentResults, type AgentResult } from "./AgentResults";
import { DecisionRecord } from "./DecisionRecord";
import { displayedSource, displayText, exportPath, sourceLink } from "./agentDisplay";
import { confirmed, objectiveOutcome, type Assessment, type Outcome } from "./taskAssessment";

const worker = {
  version: 1, unit: "records" as const, outcome: "verified_complete" as const,
  verified_count: 100, required_count: 100, missing: [],
};
const assessment: Assessment = {runtime: "configured", outcome: "verified", objective_outcome: worker};
const complete = {status: "completed", result: {verification: {complete: true}}};
const verdict = (change: Partial<Assessment>) =>
  objectiveOutcome({...complete, execution: {assessment: {...assessment, ...change}}});

describe("objective and job status", () => {
  it("keeps old verification readable without treating job completion as proof", () => {
    expect(objectiveOutcome({status: "completed", result: {}})).toBe("unresolved");
    expect(objectiveOutcome(complete)).toBe("verified");
    expect(verdict({})).toBe("verified_complete");
    expect(objectiveOutcome({...complete, result: {verification: {complete: true, historical_unverified: true}}}))
      .toBe("historical_unverified");
    expect(objectiveOutcome({...complete, status: "running", execution: {assessment}})).toBe("unresolved");
  });

  it.each(["verified_partial", "insufficient_evidence", "blocked_by_authorization", "unresolved", "failed",
    "external_outcome_unknown"] as const)("respects the worker's %s result", outcome => {
    const state = verdict({objective_outcome: {...worker, outcome}});
    expect(state).toBe(outcome);
    expect(confirmed(state)).toBe(false);
  });

  it("withholds confirmation for conflicting, pending, incomplete or unfamiliar receipts", () => {
    const checks: Partial<Assessment>[] = [
      {outcome: "partial"},
      {objective_outcome: {...worker, verified_count: 73}},
      {objective_outcome: {...worker, missing: ["source_binding"]}},
      {objective_outcome: {...worker, version: 9}},
      {record_review: {...worker, duplicate_count: 2}},
      {effects: {confirmed: 2, uncertain: 1, blocked_duplicates: 1}},
      {review: {version: 2, mode: "pending", vetoes: 1}},
      {review: {version: 2, mode: "inline", observations: 3, assertions: 2, disputed: true, findings: [], vetoes: 0}},
    ];
    for (const check of checks) expect(confirmed(verdict(check))).toBe(false);
  });
});

it("summarizes roles, disputed citations, recovered work and historical evaluations without private metadata", () => {
  const mixed = {
    ...assessment, model: "local-model", ledger: "private-receipt",
    review: {version: 2, mode: "paired" as const, assertions: 3, observations: 8, disputed: true,
      roles: ["analyst", "critic", "researcher"], used: 7, maximum: 12, reused: ["researcher"],
      publication: "private-publication", vetoes: 2,
      findings: [{role: "researcher", claim: 2, problem: "disputed_attribution", evidence: ["source-4"]}]},
    routing: {source: "evaluated" as const, mode: "live", samples: 110, verified: 102, revision: 4,
      p95_ms: 580, mean_cost_microusd: null, report_sha256: "private-report"},
  };
  const html = renderToStaticMarkup(<DecisionRecord assessment={mixed} outcome={verdict(mixed)}/>);
  for (const text of ["unresolved", "7 of 12", "restored from checkpoint", "disputed attribution · source-4",
    "The sources disagree", "102 of 110 tasks verified", "live evaluation", "p95 latency 580 ms", "cost unavailable"]) {
    expect(html).toContain(text);
  }
  expect(html).not.toContain("private-");
});

it("describes an independent objection to a comparison input", () => {
  const disputed = {...assessment, review: {mode: "paired" as const, assertions: 1, observations: 3,
    roles: ["analyst", "critic", "reconciler"], disputed: true, vetoes: 1,
    findings: [{role: "reconciler", claim: 1, problem: "disputed_operand", evidence: ["source-3"]}]}};
  const html = renderToStaticMarkup(<DecisionRecord assessment={disputed} outcome={verdict(disputed)}/>);
  expect(html).toContain("checks both comparison inputs against other observations");
  expect(html).toContain("disputed operand · source-3");
  expect(html).toContain("unresolved");
});

it("displays capability routing without inventing historical ratings", () => {
  const html = renderToStaticMarkup(<DecisionRecord assessment={{...assessment,
    routing: {source: "capability", eligible_deployments: 1, local_only: true}}}/>);
  expect(html).toContain("local processing required");
  expect(html).not.toContain("Historical evaluation");
});

it("separates submitted ceilings, worker limits, elapsed time and usage at zero", () => {
  const html = renderToStaticMarkup(<AgentResources steps={7} task={{
    budget: {elapsed_seconds: 8.6, remaining_seconds: 0, remaining_tokens: 0, remaining_model_calls: 0, effective_max_steps: 8, remaining_steps: 1},
    options: {max_steps: 100, max_tokens: 50000}, execution: {time_to_first_evidence: 0},
    pages_visited: 2, model_calls: 6, prompt_tokens: 1200, completion_tokens: 450, model_latency_ms: 0,
  }}/>);
  for (const item of ["7/8 steps", "Submitted ceilings · 100 steps", "1 remaining", "6 model calls", "0 remaining", "0s remaining",
    "450 output tokens", "First evidence after 0.0 seconds", "Billing data is unavailable"]) expect(html).toContain(item);
});

const resultPage = (result: AgentResult, outcome: Outcome = "verified_complete") =>
  renderToStaticMarkup(<AgentResults result={result} outcome={outcome} id="job-1" token="fixture-session"
    busy={false} run={async () => {}}/>);

it("links only unambiguous references and presents untrusted observations as text", () => {
  const evidence = {id: "a", url: "https://source.test/a", quote: "Source quote", step_id: 4};
  const html = resultPage({
    claims: [{text: "<script>unsafe()</script>", evidence_ids: ["a", "b", "c"]}],
    evidence: [evidence, {...evidence, id: "b", url: "javascript:alert(1)"}, {...evidence, id: "b"}],
  });
  expect(html).toContain('href="#agent-source-0"');
  expect(html).not.toContain('href="#agent-source-1"');
  expect(html).toContain("b (unresolved)");
  expect(html).toContain("c (unresolved)");
  expect(html).not.toContain("javascript:");
  expect(html).not.toContain("<script>");
  expect(html).not.toContain("fixture-session");
});

it("preserves fields missing in the first partial row and never offers an unverified artifact", () => {
  const row = {step_id: 4, source_url: "https://source.test/"};
  const html = resultPage({
    partial: true, artifact: {download_url: "/api/extraction/exports/job-1/download", format: "csv"},
    structured_records: [{...row, fields: {name: "A"}}, {...row, fields: {name: "B", price: "001.20"}}],
    verification: {complete: false, checks: [{criterion: "All prices", met: false, evidence_ids: []}]},
  }, "verified_partial");
  for (const item of ["Partial task result", "price", "001.20", "Unmet", "All prices"]) expect(html).toContain(item);
  expect(html).not.toContain("Download verified");
});

it("confines bearer-authenticated downloads to this task's exact export route", () => {
  const expected = "/api/extraction/exports/job-1/download";
  expect(exportPath("job-1", {format: "json", download_url: expected})).toBe(expected);
  for (const download_url of [expected + "?extra", "https://site.test" + expected, expected.replace("job-1", "job-2")]) {
    expect(exportPath("job-1", {format: "csv", download_url})).toBeUndefined();
    expect(resultPage({artifact: {format: "csv", download_url}})).not.toContain("Download verified");
  }
  expect(exportPath("..", {format: "csv", download_url: expected.replace("job-1", "..")})).toBeUndefined();
  expect(exportPath("job-1", {format: "html", download_url: expected})).toBeUndefined();
});

it("withholds private fields, tagged thought and credential-bearing links", () => {
  const text = 'Public <think>private-reasoning</think> "api_key":"private-key" Bearer private-bearer';
  expect(displayText(text)).not.toContain("private-");
  expect(displayText(text)).toContain("Public");
  for (const url of ["https://source.test/?access_token=private-value", "https://source.test/?api%5Fkey=private-value",
    "https://user:private-value@source.test/path", "data:text/plain,private-value"]) {
    expect(sourceLink(url)).toBeUndefined();
    expect(displayedSource(url)).not.toContain("private-value");
  }
  expect(sourceLink("https://source.test/?page=2")).toBe("https://source.test/?page=2");
});
