import type { Planning } from "./AgentPlan";
import { confirmed, type Assessment, type Outcome, type Review } from "./taskAssessment";
import { displayText, units } from "./agentDisplay";
import "./agentOperations.css";

const labels = {
  fixture: "Fixture environment",
  configured: "Configured environment",
  unknown: "Historical run, environment unknown",
};

const describe = (value: string) => value.replaceAll("_", " ");
const responsibilities = new Map([
  ["analyst", "checks support in cited passages"],
  ["critic", "checks for conflicting observations"],
  ["researcher", "checks attribution of numerical claims"],
  ["reconciler", "checks both comparison inputs against other observations"],
]);

function EvidenceReview({ review }: {review: Review}) {
  // Pending is an intentionally incomplete receipt. Its veto is a publication
  // guard, not a specialist's objection.
  if (review.mode === "pending") return <p role="status">Evidence review pending</p>;
  return <div className="agent-review">
    <h3>{review.mode === "paired" ? "Parallel evidence review" : "Inline evidence checks"}</h3>
    <p>{units(review.assertions, "claim")} checked against {units(review.observations, "observation")} · {units(review.vetoes, "objection")}</p>
    {review.disputed && <p role="status">The sources disagree. The disputed conclusion remains unresolved.</p>}
    {review.used != null && review.maximum != null &&
      <p>{review.used} of {review.maximum} local review units used</p>}
    {!!review.roles?.length && <ul>{review.roles.map(role => <li key={role}>
      <strong>{role}</strong> {responsibilities.get(role)}
      {review.reused?.includes(role) && " · restored from checkpoint"}
    </li>)}</ul>}
    {!!review.findings?.length && <ul className="agent-gaps">{review.findings.map((finding, i) =>
      <li key={i}>Claim {finding.claim} · {finding.role} · {describe(finding.problem)}
        {finding.evidence.length > 0 && " · " + finding.evidence.join(", ")}</li>)}</ul>}
    {review.vetoes > review.findings?.length &&
      <p>Showing the first {review.findings.length} objections.</p>}
  </div>;
}

function ModelSelection({ assessment, provider }: {assessment: Assessment; provider?: string}) {
  const {model, routing} = assessment;
  if (!provider && !model && !routing) return null;
  return <div className="agent-review">
    <h3>Most recent model request</h3>
    <p>{[provider, model].map(displayText).filter(Boolean).join(" · ")}</p>
    {routing?.source === "capability" && <p>Selected by capability · {routing.eligible_deployments} eligible
      {routing.local_only && " · local processing required"}</p>}
    {routing?.source === "evaluated" && <>
      <p>Routing review v{routing.revision} · {routing.mode === "fixture" ? "simulated" : routing.mode} evaluation
        {routing.complexity && " · " + routing.complexity + " tasks"} · {routing.verified} of {routing.samples} tasks verified</p>
      <p>Historical evaluation{routing.p95_ms != null && " · p95 latency " + routing.p95_ms.toLocaleString() + " ms"}
        {" · "}{routing.mean_cost_microusd == null ? "cost unavailable" :
          "mean cost $" + (routing.mean_cost_microusd / 1e6).toFixed(6) + " per task"}</p>
    </>}
  </div>;
}

function WorkerReview({ assessment, outcome }: {assessment: Assessment; outcome: Outcome}) {
  const {effects, record_review: records, objective_outcome: receipt} = assessment;
  const worker = receipt?.version === 1 ? receipt : null;
  const missing = new Set([...(worker?.missing ?? []), ...(records?.missing ?? [])]);
  return <>
    {worker && <p>{worker.verified_count}
      {worker.required_count != null && " of " + worker.required_count} {(worker.required_count ?? worker.verified_count) === 1
        ? worker.unit.slice(0, -1) : worker.unit} verified by the worker</p>}
    {receipt && !worker && <p>Unknown worker receipt version. Verification unavailable.</p>}
    {records && <p>Record check · {records.verified_count} supported
      {records.required_count != null && " · minimum " + records.required_count}
      {" · "}{units(records.duplicate_count, "duplicate row")}</p>}
    {!!missing.size && <p className="agent-gaps">Unmet checks · {[...missing].map(describe).join(", ")}</p>}
    {effects && <p>External actions · {effects.confirmed} confirmed · {effects.uncertain} uncertain
      {" · "}{units(effects.blocked_duplicates, "duplicate action")} blocked</p>}
    {(outcome === "unverified_effect" || outcome === "external_outcome_unknown") &&
      <p role="alert" className="agent-gaps">An action may have changed the site. Check the site before retrying.</p>}
    {outcome === "unresolved_conflict" &&
      <p role="status">Sources disagree. The affected items remain unresolved. Review the evidence before acting.</p>}
    {outcome === "blocked_by_authorization" &&
      <p role="status">The task needs authorization. Review the permitted scope before starting another task.</p>}
  </>;
}

export function DecisionRecord({ assessment, planning, provider, outcome }: {
  assessment?: Assessment; planning?: Planning; provider?: string; outcome?: Outcome;
}) {
  if (!assessment) return null;
  const strategy = planning?.strategy;
  const adaptive = planning?.adaptation;
  const status = outcome ?? assessment.outcome;
  return <section id="agent-verification" tabIndex={-1} className="panel form-panel agent-operations" aria-label="Decision and verification">
    <h2>Decision and verification</h2>
    <div className="agent-verdict" data-confirmed={confirmed(status)}>
      <p><strong>{labels[assessment.runtime] ?? labels.unknown} · {describe(status)}</strong>
        {assessment.runtime === "fixture" && " · simulated run"}</p>
      <WorkerReview assessment={assessment} outcome={status}/>
    </div>
    {(strategy || adaptive) && <div className="agent-review">
      <h3>Strategy at the last observation</h3>
      {strategy && <>
        <p><strong>{describe(strategy.method)}</strong> · {displayText(strategy.reason)}</p>
        <p>{units(strategy.observed_controls, "actionable control")} · {units(strategy.observation_count, "evidence record")}
          {" · "}{units(strategy.history_items, "historical hint")} · evidence {describe(strategy.evidence_state)}</p>
        {strategy.uncovered.length > 0 && !confirmed(status) &&
          <p>Missing candidate evidence for requirements {strategy.uncovered.map(i => i + 1).join(", ")}</p>}
      </>}
      {adaptive && <p>Step {adaptive.step} recommendation · {describe(adaptive.strategy)} · {displayText(adaptive.reason)}
        {" · "}{units(adaptive.steps_left, "step")} available then</p>}
      {(!!planning?.strategy_changes?.length || !!strategy?.alternatives.length) && <details>
        <summary>Alternatives and strategy changes</summary>
        {!!strategy?.alternatives.length && <p>Alternatives · {strategy.alternatives.map(describe).join(", ")}</p>}
        <ol>{planning?.strategy_changes?.map((event, i) =>
          <li key={i}>{describe(event.from)} to {describe(event.to)} · {displayText(event.reason)}</li>)}</ol>
      </details>}
    </div>}
    <div className="agent-review-grid">
      {assessment.review && <EvidenceReview review={assessment.review} />}
      <ModelSelection assessment={assessment} provider={provider}/>
    </div>
  </section>;
}
