import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { AgentResults } from "./AgentResults";
import { objectiveOutcome } from "./taskAssessment";

const evidence = [{id: "parsed", quote: "Column present.", record_subject: "North", step_id: 3, url: "https://example.invalid/"}];
const result = {
  evidence, partial: true, evaluator_digest: "a".repeat(64), revision: 2,
  verification: {complete: false},
  directory: {
    records: [{name: "North", fields: {Grade: "M17", token: "private-term"}, evidence_ids: ["parsed"]}],
    unique_records: 2, matched: 1, excluded: 0, disputed: 1, unknown: 1, missing_fields: 0, outstanding: 0,
    issues: [], reviews: [
      {name: "Elsewhere", status: "unknown", primary: "insufficient", initial: "contradicted", checks: 2,
        pivotal: [1], objections: 1, missing: ["Width"], unresolved: [{node: 2, reason: "conflict", check: "detail"}],
        steps: [9, 10]},
    ],
  },
};

it("shows supported cells, source links and remaining work even for a failed job", () => {
  const output = renderToStaticMarkup(<AgentResults result={result} outcome="verified_partial" id="test" token=""
    busy={false} run={async () => {}}/>);
  expect(output).toContain("Partial task result");
  for (const text of ["North", "M17", "Grade", "Elsewhere", "Width", "conflict", "Step 3", "#agent-source-0"])
    expect(output).toContain(text);
  expect(output).not.toContain("private-term");
  expect(output).not.toContain("No verified matches");
});

it("keeps outstanding disagreement separate from failure", () => {
  expect(objectiveOutcome({
    status: "failed", result,
    execution: {assessment: {
      outcome: "partial", runtime: "fixture", objective_outcome: {
        version: 1, outcome: "unresolved_conflict", verified_count: 1, missing: ["consistency"], unit: "records",
        required_count: null,
      },
    }},
  })).toBe("unresolved_conflict");
});

it("does not attach a citation recorded for a different subject", () => {
  const changed = {...result, evidence: [{...evidence[0], record_subject: "Other"}]};
  const output = renderToStaticMarkup(<AgentResults result={changed} outcome="verified_partial" id="test" token=""
    busy={false} run={async () => {}}/>);
  expect(output).toContain("Unresolved source");
  expect(output).not.toContain('href="#agent-source-0"');
});


it("shows the evidence behind a withheld row, separate from verified matches",()=>{
  const withheld={...result.directory.reviews[0],
    findings:[{node:2,status:"contradicted",steps:[10]}],
    sources:[{step_id:10,record_subject:"Elsewhere",quote:"No clearance was observed."},
      {step_id:11,record_subject:"Other",quote:"Do not attach this."}]};
  const data={...result,directory:{...result.directory,reviews:[withheld]}};
  const text=renderToStaticMarkup(<AgentResults result={data} outcome="verified_partial" id="test" token=""
    busy={false} run={async()=>{}}/>);
  expect(text).toContain("No clearance was observed.");
  expect(text).not.toContain("Do not attach this.");
  expect(text).toContain("contradicted");
});


it("offers bounded evidence checks only for published results", () => {
  const view = (outcome: "verified_partial" | "unresolved") =>
    renderToStaticMarkup(<AgentResults result={result} outcome={outcome} id="abc" token="api-private"
      busy={false} run={async () => {}}/>);
  const html=view("verified_partial");
  expect(html).toContain("Check recorded evidence");
  expect(html).toContain("Yes or no question");
  expect(html).not.toContain("api-private");
  expect(view("unresolved")).not.toContain("Check recorded evidence");
});
