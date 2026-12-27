import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { defaults } from "./api";
import AgentPanel, { inventoryOptions } from "./AgentPanel";
import { AgentPlan, type Planning } from "./AgentPlan";
import { matchesRequest } from "./EvaluatorDetails";

const objective = "List up to three entries with provenance. Show title.";
const evaluator = {
  version: 1, revision: 3, parent: {job: "past-task", revision: 2, digest: "a".repeat(64)},
  instruction: objective, criteria: ["Provide a location."], digest: "b".repeat(64),
  roles: {
    mandatory: ["entries", "provenance"], fields: ["title", "location"],
    optional: Array.from({length: 12}, (_, index) => "Preference " + index),
    coverage: ["up to three"],
  },
  exhaustive: false,
  nodes: [{source: 1, start: 10, end: 18, role: "fields", origin: "explicit", op: "atom",
    children: [], text: "location", kind: "field", negative: false}],
  proof: {positive: "a supported path", negative: "every path ruled out", missing: "seek evidence", completion: "check fields"},
  issues: [{code: "scope", ask: "Which period applies?"}],
  reading: {status: "advisory", differences: [{start: objective.indexOf("title"), end: objective.length-1,
    role: "fields", alternative: "mandatory"}]},
};
const planning: Planning = {
  specification: {adaptive: true, evaluator, objective, instruction_clauses: [objective], constraints: [], success_criteria: [],
    output_format: "answer", ambiguities: [], quantity: {minimum: null, maximum: 3}},
  plan: {intent: {entities: [], secondary_objectives: [], optional_outcomes: [], ambiguities: []}, subtasks: []},
  generation: 5, active_subtask: null, warnings: [], replans: [],
};

it("separates evaluator scope and lineage from recovery, including upper-only counts", () => {
  const html = renderToStaticMarkup(<AgentPlan planning={planning}/>);
  for (const detail of ["Objective revision 3", "past-task", "Plan version 5", "maximum 3", "Required conditions",
      "Preference 11", "Fields to return", "location", "Criterion 1", "10–18", "Which period applies?", "check fields"])
    expect(html).toContain(detail);
  expect(html).not.toContain("minimum");
  expect(html).toContain("Suggested role mandatory");
  expect(html).not.toContain("Exhaustive coverage");
  const all = {...planning, specification: {...planning.specification, evaluator: {...evaluator, exhaustive: true}}};
  expect(renderToStaticMarkup(<AgentPlan planning={all}/>)).toContain("Exhaustive coverage");
});

it("withholds extracted fragments when the source needs redaction", () => {
  const sensitive = {
    ...evaluator, criteria: ["Use token=LEAK."],
    roles: {...evaluator.roles, fields: ["LEAK"]},
    nodes: [{...evaluator.nodes[0], text: "LEAK"}],
  };
  const spec = {...planning.specification, evaluator: sensitive, success_criteria: sensitive.criteria};
  const html = renderToStaticMarkup(<AgentPlan planning={{...planning, specification: spec}}/>);
  expect(html).not.toContain("LEAK");
  expect(html).not.toContain("Suggested role");
  expect(html).toContain("redacted");
});

it("narrows both preview and submission, carrying only a selected revision", () => {
  const options = inventoryOptions("earlier");
  expect(options).toEqual({
    adaptive: true, revision_of: "earlier", output_format: "answer",
    dataset_id: null, dataset_query: null, memory_enabled: false, visual_reasoning: false,
    session_persistence: false, allow_form_input: false, allow_search_input: false,
    allow_downloads: false, approved_post_search: [],
  });
  expect(inventoryOptions(null)).not.toHaveProperty("revision_of");
});

it("accepts only a preview with the current objective, parent and ordered criteria", () => {
  expect(matchesRequest(evaluator, objective, evaluator.criteria, "past-task")).toBe(true);
  expect(matchesRequest(evaluator, objective, evaluator.criteria, null)).toBe(false);
  expect(matchesRequest(evaluator, objective, [], "past-task")).toBe(false);
  expect(matchesRequest(evaluator, objective + " More.", evaluator.criteria, "past-task")).toBe(false);
  const first = {...evaluator, parent: null, criteria: [objective]};
  expect(matchesRequest(first, objective, [], null)).toBe(true);
  expect(matchesRequest(undefined, objective, [], null)).toBe(false);
});

function panel(enabled?: boolean) {
  const client = new QueryClient();
  const sites = [{id: "saved", name: "Lab", base_url: "https://example.invalid", allowed_domains: [], configuration: defaults}];
  const sample = {website_id: "saved", status: "failed", planning, objective, prompt_tokens: 0,
    completion_tokens: 0, model_calls: 0, pages_visited: 0, result: {}};
  const items = [sample, {...sample, status: "running"}, {...sample, planning: undefined}, {...sample, website_id: "missing"}]
    .map((item, index) => ({...item, id: "task" + index}));
  client.setQueryData(["agent-config", "test"], {adaptive_intelligence: enabled, max_steps: 50, max_tokens: 4000});
  client.setQueryData(["agent-tasks", "test", 0], {items, total: items.length});
  const html = renderToStaticMarkup(<QueryClientProvider client={client}>
    <AgentPanel sites={sites} token="test" busy={false} run={async () => {}}/>
  </QueryClientProvider>);
  client.clear();
  return html;
}

it("offers revisions only for finished adaptive tasks on available targets when enabled", () => {
  for (const disabled of [undefined, false]) {
    const html = panel(disabled);
    expect(html).not.toContain("Use adaptive inventory");
    expect(html).not.toContain("Revise objective");
  }
  const html = panel(true);
  expect(html).toContain("Use adaptive inventory");
  expect(html.match(/Revise objective/g)).toHaveLength(1);
});


it("shows a shared predicate as a source reference even under negation", () => {
  const nodes = [
    {...evaluator.nodes[0], source: 0, role: "operand", text: "do not transport sand", negative: true},
    {...evaluator.nodes[0], source: 0, role: "operand", text: "stones", governed_by: 0, negative: true},
  ];
  const specification = {...planning.specification, evaluator: {...evaluator, nodes}};
  const html = renderToStaticMarkup(<AgentPlan planning={{...planning, specification}}/>);
  expect(html).toContain("Uses the predicate from clause 1");
});

it("keeps local prioritization opt-in even for an objective revision", () => {
  expect(inventoryOptions("prior")).not.toHaveProperty("adaptive_advice");
  expect(inventoryOptions("prior", true)).toHaveProperty("adaptive_advice", true);
});

it("distinguishes review work, reservations and unresolved items from verification", async () => {
  const {AgentResources} = await import("./AgentResources");
  const task = {options: {max_tokens: 2048, max_steps: 4}, pages_visited: 3, model_calls: 0,
    prompt_tokens: 0, completion_tokens: 0, model_latency_ms: 0,
    reasoning: {policy_revision: "reading-1", verified: false, unresolved: 2, cache_hits: 4,
      levels: [2,1,0,3,0], decisions: 6, visited: 2, controls: 8, deescalations: 1,
      escalations: 0, limitations: ["model_unavailable"], advice: "not_used"}};
  const html = renderToStaticMarkup(<AgentResources steps={2} task={task}/>);
  for (const item of ["3 page attempts", "2 observations", "6 assessments", "4 reused", "2 unresolved",
    "Local model unavailable", "3 · Counterfactual review", "Verification incomplete"])
    expect(html).toContain(item);
  expect(html).not.toContain("Verified completion");
});
it("requires a new task opt-in to prioritize repeated evidence reads", async () => {
  expect(inventoryOptions(null)).not.toHaveProperty("adaptive_learning");
  expect(inventoryOptions("prior", true)).not.toHaveProperty("adaptive_learning");
  expect(inventoryOptions(null, false, true)).toHaveProperty("adaptive_learning", true);
  const {AgentResources} = await import("./AgentResources");
  const html = renderToStaticMarkup(<AgentResources task={{
    options: {max_steps: 500, max_tokens: 6000}, pages_visited: 18, model_calls: 0,
    prompt_tokens: 0, completion_tokens: 0, model_latency_ms: 0,
    learning: {mode: "demoted", reason: "adverse_ordering", support: 9, positive: 4, negative: 5, read_checks: 16,
      controls: 2, ranked: 5, supported_reads: 6, elapsed_us: 34567},
  }}/>);
  expect(html).toContain("Task learning stopped");
  expect(html).toContain("9 verified examples");
  expect(html).toContain("5 prioritized reads");
  expect(html).toContain("2 random checks");
  expect(html).toContain("Priority did not improve the observed yield");
  expect(html).not.toContain("Verified completion");
});

it("distinguishes an observed measurement from unverified membership", async () => {
  const {AgentResources} = await import("./AgentResources");
  const html = renderToStaticMarkup(<AgentResources task={{
    options: {max_steps: 21, max_tokens: 6000}, pages_visited: 5, model_calls: 0,
    prompt_tokens: 0, completion_tokens: 0, model_latency_ms: 0,
    learning: {mode: "demoted", reason: "missing_membership", support: 0, positive: 0, negative: 0, read_checks: 4,
      controls: 0, ranked: 0, supported_reads: 0, elapsed_us: 250},
  }}/>);
  expect(html).toContain("membership");
  expect(html).toContain("source");
  expect(html).toContain("0 verified examples");
  expect(html).not.toContain("Verified completion");
});
