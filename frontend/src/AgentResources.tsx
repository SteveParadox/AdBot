import { displayText, units } from "./agentDisplay";

type Budget = {
  elapsed_seconds: number; remaining_seconds: number; remaining_tokens: number;
  remaining_pages?: number; remaining_model_calls?: number | null; remaining_steps?: number | null;
  effective_max_steps?: number;
  adaptive_tier?: string | null;
};

type Reasoning = {
  available?: boolean; policy_revision: string; verified: boolean; unresolved: number; cache_hits: number;
  levels: number[]; decisions: number; visited: number; controls: number;
  escalations: number; deescalations: number; limitations: string[]; advice: string;
};

const levels = ["Literal check", "Context check", "Separate readings", "Counterfactual review", "Independent verification"];
const suggestions = new Map([
  ["ranked", "The local model prioritized a detail read."],
  ["uncertain", "The local model had no preference."],
  ["invalid", "The local model returned an invalid choice."],
  ["unissued", "Local ranking stopped before dispatch."],
  ["unavailable", "Local ranking failed."],
  ["refused", "The model declined. Work stopped."],
  ["pending", "Local ranking has no confirmed outcome."],
]);

function Assessments({info}: {info: Reasoning}) {
  if (info.available === false || !Array.isArray(info.levels) || info.levels.length !== levels.length || !Array.isArray(info.limitations))
    return <p>Reading strategy unavailable.</p>;
  return <details>
    <summary>Reading strategy · {info.verified ? "Verified completion" : "Verification incomplete"}</summary>
    <p>{units(info.visited, "observation")} · {units(info.decisions, "assessment")} · {info.cache_hits} reused
      {" · "}{info.unresolved} unresolved</p>
    <ol>{levels.map((level, index) => <li key={level}>{info.levels[index]} · {level}</li>)}</ol>
    <p>{info.controls} evidence changes tested · {info.escalations} escalations · {info.deescalations} de-escalations</p>
    {suggestions.has(info.advice) && <p>{suggestions.get(info.advice)}</p>}
    {info.limitations.map((item, index) => <p key={index} className="agent-gaps">
      {item === "model_unavailable" ? "Local model unavailable" :
        item === "ranking_skipped" ? "Capacity was unavailable for local ranking" :
        item === "deterministic_only" ? "Local suggestions are off" : displayText(item).replaceAll("_", " ")}
    </p>)}
    <p className="hint">Policy {displayText(info.policy_revision)}. Reassessments after new evidence count separately.
      All readings use the same sources.</p>
  </details>;
}

export type Resources = {
  learning?: Learning;
  reasoning?: Reasoning;
  budget?: Budget; pages_visited: number;
  options: {max_steps: number; max_tokens: number; memory_enabled?: boolean; adaptive?: boolean; adaptive_experience?: "consult" | "record"};
  model_calls: number; prompt_tokens: number; completion_tokens: number; model_latency_ms: number;
  execution?: {provider_failures?: number; time_to_first_evidence?: number | null; classification_calls?: number};
};

export function AgentResources({task, steps}: {task: Resources; steps?: number}) {
  const {budget, execution} = task;
  const first = execution?.time_to_first_evidence;
  const ceiling = budget?.effective_max_steps ?? task.options.max_steps;
  return <div className="agent-usage">
    <div className="agent-measures" role="group" aria-label="Task resource use">
      <div><strong>{steps ?? "—"}/{ceiling} steps</strong>
        {budget?.remaining_steps != null && <span>{budget.remaining_steps} remaining</span>}</div>
      <div><strong>{task.reasoning || task.options.adaptive ? units(task.pages_visited, "page attempt") : units(task.pages_visited, "page") + " visited"}</strong>
        {budget?.remaining_pages != null && <span>{budget.remaining_pages} remaining</span>}</div>
      <div><strong>{units(task.model_calls, "model call")}</strong>
        {budget?.remaining_model_calls != null && <span>{budget.remaining_model_calls} remaining</span>}</div>
      <div><strong>{(task.prompt_tokens + task.completion_tokens).toLocaleString()} tokens</strong>
        {budget && <span>{budget.remaining_tokens.toLocaleString()} remaining</span>}</div>
      {budget && <div><strong>{Math.floor(budget.elapsed_seconds)}s elapsed</strong>
        <span>{Math.floor(budget.remaining_seconds)}s remaining</span></div>}
    </div>
    <details>
      <summary>Resource limits and model usage</summary>
      <p>Submitted ceilings · {task.options.max_steps} steps · {task.options.max_tokens.toLocaleString()} tokens</p>
      {budget?.adaptive_tier && <p>Budget tier · {budget.adaptive_tier}. The worker may lower these ceilings.</p>}
      <p>{task.prompt_tokens.toLocaleString()} input tokens · {task.completion_tokens.toLocaleString()} output tokens
        {" · "}{task.model_latency_ms.toLocaleString()} ms total model latency</p>
      <p>Task accounting includes reservations. Billing data is unavailable.</p>
      {execution?.provider_failures != null && <p>{units(execution.provider_failures, "recorded provider failure")}
        {execution.classification_calls != null && " · " + units(execution.classification_calls, "classification call")}</p>}
      {first != null && <p>First evidence after {first.toFixed(1)} seconds</p>}
    </details>
    {task.reasoning && <Assessments info={task.reasoning}/>}
    {task.learning && <LearningDetail info={task.learning}/>}
  </div>;
}

type Learning = {
  recorded?: "episode" | "proposed" | "skipped";
  experience?: {reason: string; version: number | null; suggested: number; positive: number; negative: number};
  mode: string; reason: string; support: number; positive: number; negative: number;
  read_checks: number; ranked: number; controls: number; supported_reads: number; elapsed_us: number;
};

const learningReasons = new Map([
  ["adverse_ordering", "Priority did not improve the observed yield."],
  ["small", "This inventory is too small to justify sampling."],
  ["capacity", "This inventory exceeds the sampling capacity."],
  ["budget", "The sampling budget was used."],
  ["no_amortization", "Too few reads remain to justify sampling."],
  ["full_review", "The budget covers all known records."],
  ["ineligible_structure", "The available records do not permit independent measurement checks."],
  ["insufficient_labels", "Too few verified examples of each outcome."],
  ["missing_membership", "Several measured records lack evidence of category membership. Check a source that identifies each item before relying on its measurements."],
  ["uncertain", "Too many recent reads were inconclusive."],
  ["no_expected_gain", "Sampling costs more than the expected benefit."],
  ["stale_scope", "The previous task model has expired."],
  ["changed_evidence", "The underlying evidence changed."],
  ["operator_disabled", "Task learning is disabled."],
  ["pilot", "Testing whether the remaining reads would benefit."],
  ["expected_gain", "The trial indicated a possible benefit."],
]);

const priorReasons = new Map([
  ["adverse", "The choice missed a requirement. Reuse stopped for this task."],
  ["uncertain", "Current evidence is inconclusive. Reuse stopped for this task."],
  ["unavailable", "Reading advice is unavailable."],
  ["no_review", "No eligible approval for this site and task."],
  ["no_contrast", "The current evidence does not distinguish the alternatives."],
  ["cost", "Checking experience was too expensive."],
  ["limit", "The suggestion limit was reached."],
  ["collecting", "Checking records in their original order."],
  ["selected", "A suggestion awaits a fresh check."],
  ["confirmed", "The measured fields passed a fresh check."],
  ["changed", "The evidence or review changed. Reuse stopped for this task."],
  ["incompatible", "This task cannot reuse a reading strategy."],
  ["unchanged", "The direct choice retained priority."],
]);

function LearningDetail({info}: {info: Learning}) {
  const prior = info.experience;
  const title = prior?.suggested ? "Reviewed reading order" : info.mode === "demoted" ? "Task learning stopped" : info.mode === "ranking"
    ? "Task learning · reading priority only" : info.mode === "sampling" ? "Sampling records" : "Direct investigation";
  return <details>
    <summary>{title}</summary>
    {info.recorded === "episode" && <p>Comparison saved as an episode. No strategy proposed.</p>}
    {info.recorded === "proposed" && <p>Proposed for review at completion. Open the skill list for current status.</p>}
    {info.recorded === "skipped" && <p>No comparison saved. The task result is independent of retention.</p>}
    {prior && <>
      <p>{prior.version ? "Reviewed strategy v" + prior.version : "Reading strategy"}
        {" · "}{priorReasons.get(prior.reason) ?? "No assessment available."}</p>
      <p>{units(prior.suggested, "suggestion")} · {prior.positive} positive · {prior.negative} negative</p>
    </>}
    {(!prior || info.reason !== "small") && <>
    <p>{learningReasons.get(info.reason) ?? "No priority estimate available."}</p>
    <p>{units(info.support, "verified example")} · {info.positive} positive · {info.negative} negative</p>
    <p>{units(info.ranked, "prioritized read")} · {units(info.controls, "random check")}</p>
    <p>{info.supported_reads} of {info.read_checks} checked records met the measured criteria.</p>
    </>}
    <p>{Math.round(info.elapsed_us / 1000)} ms in sampling and review.</p>
    <p className="hint">Read priority cannot establish qualification or completion.
      Unread candidates remain unresolved.</p>
  </details>;
}
