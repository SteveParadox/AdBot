import { units } from "./agentDisplay";

type Budget = {
  elapsed_seconds: number; remaining_seconds: number; remaining_tokens: number;
  remaining_pages?: number; remaining_model_calls?: number | null; remaining_steps?: number | null;
  effective_max_steps?: number;
  adaptive_tier?: string | null;
};

export type Resources = {
  budget?: Budget; pages_visited: number;
  options: {max_steps: number; max_tokens: number; memory_enabled?: boolean};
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
      <div><strong>{units(task.pages_visited, "page")} visited</strong>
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
  </div>;
}
