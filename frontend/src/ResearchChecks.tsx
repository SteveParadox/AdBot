type Calculation = {status: "computed" | "unresolved"; method: string; version: number; answer: string};
type Observation = { id: string; source_id: string; quote: string; location: string };
type Claim = { text: string; kind: string; evidence: string[]; freshness?: string };
type ClaimLink = {
  claim: number; relation: "fact" | "excerpt" | "conflict" | "recommendation" | "inference";
  evidence: string[]; corroborating_sources: string[]; potential_origins: string[]; anchors: string[];
};
type Graph = {
  version: number; claims: ClaimLink[];
  conflicts: {evidence: string[]; reason: "different_value" | "opposite_polarity" | "reported_disagreement"}[];
};
type Metrics = Partial<Record<"model_calls" | "tokens_charged" | "total_ms" | "search_requests" | "pages_attempted" |
  "checkpoint_recoveries" | "context_only_citations" | "disputed_claims" | "invalid_citation_claims", number>>;
export type ResearchChecks = {
  calculation?: Calculation; evidence_graph?: Graph; claims?: Claim[]; metrics?: Metrics;
};

const relationships = {
  fact: "Factual claim", excerpt: "Source excerpt", conflict: "Disputed claim",
  recommendation: "Recommendation", inference: "Inference",
};
const reasons = {
  different_value: "Different values", opposite_polarity: "Opposite statements", reported_disagreement: "Reported disagreement",
};

export function ResearchSummary({ result }: {result: ResearchChecks}) {
  const {calculation, evidence_graph: graph, metrics} = result;
  const count = graph?.version === 1 ? graph.conflicts.length : 0;
  const measurements: [keyof Metrics, string][] = [
    ["search_requests", "Search requests"], ["pages_attempted", "Pages attempted"], ["model_calls", "Model calls"],
    ["tokens_charged", "Tokens charged"], ["total_ms", "Elapsed ms"], ["checkpoint_recoveries", "Checkpoint recoveries"],
    ["invalid_citation_claims", "Rejected claims"], ["context_only_citations", "Context citations removed"],
    ["disputed_claims", "Disputed claims"],
  ];
  const entries = measurements.filter(([name]) => metrics?.[name] !== undefined);
  return <>
    {calculation && <p className="research-calculation">
      <strong>{calculation.status === "computed" ? "Calculated locally" : "Unresolved calculation"}</strong>
      {" · "}{calculation.method.replaceAll("_", " ")} v{calculation.version}</p>}
    {count > 0 && <p className="research-partial">{count} unresolved {count === 1 ? "disagreement" : "disagreements"}. Review the cited passages below.</p>}
    {entries.length > 0 && <details className="research-sources"><summary>Usage and verification</summary>
      <dl className="research-measures">{entries.map(([name, label]) =>
        <div key={name}><dt>{label}</dt><dd>{metrics?.[name]?.toLocaleString()}</dd></div>)}</dl>
    </details>}
  </>;
}

export function ClaimReview({ result, evidence, sources }: {
  result: ResearchChecks; evidence: Observation[]; sources: {id: string; title: string}[];
}) {
  const graph = result.evidence_graph;
  if (graph?.version !== 1 || !(graph.claims.length || graph.conflicts.length)) return null;
  const byId = new Map(evidence.map(row => [row.id, row]));
  const sourceNumbers = new Map(sources.map((row, index) => [row.id, index + 1]));
  const passages = (ids: string[]) => ids.map(id => {
    const row = byId.get(id);
    const number = row && sourceNumbers.get(row.source_id);
    if (!row || !number) return <p key={id}>Passage unavailable · {id}</p>;
    return <details key={id}>
      <summary>Source {number} · {sources[number - 1].title} · {row.location}</summary>
      <blockquote>{row.quote}</blockquote>
    </details>;
  });
  return <section className="research-checks" aria-label="Claim review">
    {graph.conflicts.map((conflict, index) => <div key={index} className="research-partial">
      <strong>{reasons[conflict.reason]}</strong>
      {passages(conflict.evidence)}
    </div>)}
    {graph.claims.length > 0 && <>
      <h4>Claim review</h4>
      <p>Possible origins are an upper bound. Sources can share material even when they have different publishers.</p>
      <ol>{graph.claims.map(link => {
        const claim = result.claims?.[link.claim];
        if (!claim || claim.kind !== link.relation || claim.evidence.length !== link.evidence.length ||
            link.evidence.some(id => !claim.evidence.includes(id))) return <li key={link.claim}>Claim references unavailable.</li>;
        return <li key={link.claim}>
          <strong>{relationships[link.relation]}</strong>{claim.freshness && <> · Date status {claim.freshness}</>}
          <div>{claim.text}</div>
          <p>{link.corroborating_sources.length} supporting {link.corroborating_sources.length === 1 ? "source" : "sources"}
            {" · "}{link.potential_origins.length} possible {link.potential_origins.length === 1 ? "origin" : "origins"}</p>
          {passages(link.evidence)}
        </li>;
      })}</ol>
    </>}
  </section>;
}
