import { displayText } from "./agentDisplay";
import { EvaluatorDetails, type Evaluator } from "./EvaluatorDetails";

type Ambiguity = {detail: string; category: string};
type Subtask = {
  id: string; description: string; kind: string; parent_id?: string | null; dependencies: string[];
  status: string; attempts: number; actions?: number; max_attempts?: number; step_budget: number;
  outcome: string; expected_result?: string; criteria?: string[]; evidence_ids?: string[];
};
type Progress = {
  step: number; gains: string[]; stagnation: number; coverage_stalls: number;
  current: {observations: number; criteria: number; dependencies: number; observed_records: number; verified_records: number};
};

export type Planning = {
  specification: {
    dataset_query?: unknown; objective: string; instruction_clauses: string[]; constraints: string[];
    success_criteria: string[]; output_format: string; ambiguities: Ambiguity[];
    adaptive?: boolean;
    evaluator?: Evaluator;
    quantity?: {minimum: number | null; maximum: number | null} | null;
    allowed_domains?: string[];
    permissions?: {form_input: boolean; read_search?: boolean; downloads: boolean; approved_post_search?: unknown[]};
  };
  plan: {
    intent: { secondary_objectives: string[]; entities: string[]; optional_outcomes: string[]; ambiguities: Ambiguity[] };
    subtasks: Subtask[];
  };
  strategy?: {
    method: string; reason: string; alternatives: string[]; remaining_steps: number;
    observation_count: number; uncovered: number[]; evidence_state: string;
    stagnant: number; observed_controls: number; history_items: number;
  };
  adaptation?: {strategy: string; reason: string; step: number; steps_left: number; stagnation: number};
  observed_progress?: Progress;
  strategy_changes?: { from: string; to: string; reason: string }[];
  ready_subtasks?: string[];
  active_subtask: string | null;
  generation: number;
  warnings: string[];
  replans: { generation: number; reason: string; classification: string; subtask_id: string | null; url: string }[];
};

const permitted = (value: boolean) => value ? "allowed" : "off";

function Requirements({ planning }: {planning: Planning}) {
  const {specification: spec, plan: {intent}} = planning;
  const {permissions, quantity} = spec;
  return <>
    <p>{displayText(spec.objective)}</p>
    {spec.dataset_query != null && <p className="hint">Dataset selection: {displayText(JSON.stringify(spec.dataset_query))}</p>}
    <p className="hint">Output: {spec.output_format} · Active: {planning.active_subtask || "None"} · Plan version {planning.generation}</p>
    {quantity && <p>Record target{quantity.minimum != null && " · minimum " + quantity.minimum}
      {quantity.maximum != null && " · maximum " + quantity.maximum}</p>}
    {spec.adaptive && <EvaluatorDetails evaluator={spec.evaluator}/>}
    <details><summary>Original requirements and interpretation</summary>
      <ul>{spec.instruction_clauses.map((value, i) => <li key={i}>{displayText(value)}</li>)}</ul>
      {!spec.adaptive && <p>Explicit constraints: {spec.constraints.map(displayText).join("; ") || "None supplied"}</p>}
      <p>Success criteria: {spec.success_criteria.map(displayText).join("; ") || "Original objective"}</p>
      {spec.allowed_domains && <p>Allowed domains · {spec.allowed_domains.join(", ")}</p>}
      {permissions && <p>Form input {permitted(permissions.form_input)} · downloads {permitted(permissions.downloads)}
        {permissions.read_search != null && " · read-only search " + permitted(permissions.read_search)}
        {!!permissions.approved_post_search?.length && " · " + permissions.approved_post_search.length + " approved POST search endpoints"}</p>}
      {!spec.adaptive && <>
        <h3>Inferred from the objective</h3>
        <p>Entities: {intent.entities.map(displayText).join(", ") || "No additional entities inferred"}</p>
        <p>Secondary outcomes: {intent.secondary_objectives.map(displayText).join("; ") || "None"}</p>
        <p>Optional outcomes: {intent.optional_outcomes.map(displayText).join("; ") || "None"}</p>
      </>}
    </details>
    {!spec.adaptive && [...spec.ambiguities, ...intent.ambiguities].map((a, i) =>
      <p className="agent-gaps" key={i}>{a.category.replaceAll("_", " ")} · {displayText(a.detail)}</p>)}
    {planning.warnings.map((warning, i) => <p role="status" key={i}>{displayText(warning)}</p>)}
  </>;
}

function ProgressSnapshot({ progress }: {progress: Progress}) {
  const {current, step, gains, stagnation, coverage_stalls} = progress;
  return <div className="agent-progress">
    <h3>Observed progress at step {step}</h3>
    <p>{current.observations} distinct observations · {current.criteria} criteria with candidate evidence
      {" · "}{current.dependencies} finished subtasks</p>
    {current.observed_records > 0 && <p>{current.observed_records} records observed · {current.verified_records} supported</p>}
    <p>{gains.length ? "Increased " + gains.map(key => key.replaceAll("_", " ")).join(", ") : "No new progress"}
      {" · "}{stagnation} steps without gains · {coverage_stalls} steps without coverage gains</p>
  </div>;
}

export function AgentPlan({ planning, verified }: { planning?: Planning | null; verified?: boolean }) {
  return <section id="agent-plan" tabIndex={-1} className="panel form-panel agent-operations" aria-label="Task plan">
    <h2>Task understanding and plan</h2>
    {!planning ? <p>Waiting for a saved plan.</p> : <>
      <Requirements planning={planning} />
      {planning.observed_progress && <ProgressSnapshot progress={planning.observed_progress}/>}
      <p className="hint">Checkpoints record observed progress. Final completion requires separate evidence verification.</p>
      {planning.ready_subtasks && planning.ready_subtasks.length > 1 &&
        <p className="hint">Ready branches {planning.ready_subtasks.join(", ")}</p>}
      <ol className="agent-subtasks">{planning.plan.subtasks.map(node => <li key={node.id} data-state={node.status}>
        <strong>{displayText(node.description)}</strong> · {node.status}{node.id === planning.active_subtask ? " (current)" : ""}
        <p>{node.id}{node.parent_id && " · Parent " + node.parent_id} · Depends on: {node.dependencies.join(", ") || "None"}
          {" · "}Actions {node.actions ?? node.attempts}/{node.step_budget}
          {node.actions !== undefined && node.max_attempts !== undefined ? ` · Attempts ${node.attempts}/${node.max_attempts}` : ""}</p>
        {node.outcome && <p>{node.kind === "verify" && node.status === "completed" && verified === false
          ? "The saved checkpoint does not establish objective completion." : displayText(node.outcome)}</p>}
        {(node.expected_result || !!node.criteria?.length || !!node.evidence_ids?.length) && <details>
          <summary>Expected outcome and evidence</summary>
          {node.expected_result && <p>{displayText(node.expected_result)}</p>}
          {!!node.criteria?.length && <ul>{node.criteria.map((item, index) => <li key={index}>{displayText(item)}</li>)}</ul>}
          <p>Evidence references · {node.evidence_ids?.join(", ") || "None yet"}</p>
        </details>}
      </li>)}</ol>
      {!!planning.replans.length && <details open><summary>Replanning history</summary><ol>{planning.replans.map(r => <li key={r.generation}>
        Version {r.generation} · {r.subtask_id || "Task"} · {r.classification}: {displayText(r.reason)}
      </li>)}</ol></details>}
    </>}
  </section>;
}
