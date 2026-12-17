import type { Planning } from "./AgentPlan";

export type Assessment = {
  runtime: "fixture" | "configured" | "unknown";
  outcome: "verified" | "partial" | "unresolved" | "failed" | "cancelled" | "unverified_effect";
  model?: string;
  routing?: { source: string; mode: string; revision: number; samples: number; verified: number };
  review?: {
    mode: "paired" | "inline"; assertions: number; observations: number;
    used?: number; maximum?: number; vetoes: number;
    findings: { claim: number; role: string; problem: string; evidence: string[] }[];
  };
};

const labels = {
  fixture: "Fixture environment",
  configured: "Configured environment",
  unknown: "Historical run, environment unknown",
};

const describe = (value: string) => value.replaceAll("_", " ");

export function DecisionRecord({ assessment, planning }: { assessment?: Assessment; planning?: Planning }) {
  if (!assessment) return null;
  const { runtime, outcome, model, routing, review } = assessment;
  const strategy = planning?.strategy;
  return <section className="panel form-panel" aria-label="Decision and verification">
    <h2>Decision and verification</h2>
    <p>{labels[runtime]} · {describe(outcome)}</p>
    {outcome === "unverified_effect" &&
      <p role="alert" className="error">An action may have changed the site. Check the site before retrying.</p>}
    {strategy && <>
      <p><strong>{describe(strategy.method)}</strong> · {strategy.reason}</p>
      <p className="hint">At decision time, {strategy.observed_controls} actionable controls,
        {" "}{strategy.observation_count} evidence records and {strategy.history_items} historical hints.
        {" "}Evidence state was {describe(strategy.evidence_state)}.</p>
      {strategy.uncovered.length > 0 && outcome !== "verified" &&
        <p>Missing candidate evidence for requirements {strategy.uncovered.map(i => i + 1).join(", ")}</p>}
      {!!planning?.strategy_changes?.length && <details>
        <summary>Strategy changes ({planning.strategy_changes.length})</summary>
        <ol>{planning.strategy_changes.map((event, i) =>
          <li key={i}>{describe(event.from)} to {describe(event.to)} · {event.reason}</li>)}</ol>
      </details>}
    </>}
    {model && <p className="hint">Most recent model request used {model}</p>}
    {routing?.source === "evaluated" && <p>Routing review v{routing.revision} · {routing.mode} evaluation ·
      {" "}{routing.verified} of {routing.samples} tasks verified</p>}
    {review && <>
      <p>{review.mode === "paired" ? "Local analyst and critic" : "Inline evidence checks"} ·
        {" "}{review.assertions} claims checked against {review.observations} observations · {review.vetoes} objections</p>
      {review.maximum != null && <p className="hint">{review.used} of {review.maximum} local review units used</p>}
      {review.findings.length > 0 && <ul>{review.findings.map((finding, i) =>
        <li key={i}>Claim {finding.claim} · {finding.role} · {describe(finding.problem)}
          {finding.evidence.length > 0 && " · " + finding.evidence.join(", ")}</li>)}</ul>}
    </>}
  </section>;
}
