import { displayText } from "./agentDisplay";

export type Evaluator = {
  version: number; revision: number; digest: string; instruction: string; criteria: string[];
  parent?: {job: string; revision: number; digest: string} | null;
  exhaustive: boolean;
  roles: {mandatory: string[]; optional: string[]; fields: string[]; coverage: string[]};
  nodes: {
    source: number; start: number; end: number; text: string; kind: string; role: string;
    origin: string; op: string; children: number[]; negative: boolean; governed_by?: number;
  }[];
  proof: {positive: string; negative: string; missing: string; completion: string};
  issues: {code: string; ask: string}[];
  reading?: {status: string; differences: {start: number; end: number; role: string; alternative: string}[]; omitted?: number};
};

const roles = [
  ["mandatory", "Required conditions"], ["fields", "Fields to return"],
  ["optional", "Preferences only"], ["coverage", "Requested coverage"],
] as const;

// Redacting a partial span alone can miss a value split from its sensitive key.
export function safeToQuote(evaluator: Evaluator) {
  return [evaluator.instruction, ...evaluator.criteria].every(text => displayText(text) === text);
}

export function matchesRequest(evaluator: Evaluator | undefined, objective: string, criteria: string[], parent: string | null) {
  const expected = criteria.length ? criteria : [objective];
  return evaluator?.version === 1 && evaluator.instruction === objective && (evaluator.parent?.job ?? null) === parent
    && expected.length === evaluator.criteria.length && expected.every((text, i) => text === evaluator.criteria[i]);
}

export function EvaluatorDetails({evaluator}: {evaluator?: Evaluator}) {
  if (evaluator?.version !== 1) return <p className="agent-gaps">The saved evaluator is unavailable.</p>;
  const {parent, proof} = evaluator;
  return <section className="agent-progress" aria-label="Adaptive inventory">
    <h3>Objective revision {evaluator.revision}</h3>
    {parent && <p>Revises task <bdi>{displayText(parent.job)}</bdi> · revision {parent.revision}</p>}
    <p>Read-only inventory · Cited answer{evaluator.exhaustive && " · Exhaustive coverage"}</p>
    {!safeToQuote(evaluator) ? (
      <p>Parts of the request were redacted. The extracted clauses are hidden for privacy.</p>
    ) : <>
      <div className="agent-review-grid">
        {roles.map(([role, title]) => evaluator.roles[role].length > 0 && <div key={role}>
          <p><strong>{title}</strong></p>
          <ul>{evaluator.roles[role].map((text, i) => <li key={i}><bdi>{displayText(text)}</bdi></li>)}</ul>
        </div>)}
      </div>
      {evaluator.issues.map(({code, ask}, i) => <p key={i} className={ask ? "agent-gaps" : "hint"}>
        {ask ? "Clarification needed · " + displayText(ask) : displayText(code).replaceAll("_", " ")}
      </p>)}
      {evaluator.reading && evaluator.reading.status !== "advisory" &&
        <p className="hint">The optional language check was unavailable for this instruction.</p>}
      {evaluator.reading?.status === "advisory" && evaluator.reading.differences.length > 0 && <details>
        <summary>Review possible differences in meaning</summary>
        <p>A local language model suggested another reading. The listed requirements remain unchanged.</p>
        <ul>{evaluator.reading.differences.map((change, i) => <li key={i}>
          <bdi>{displayText(Array.from(evaluator.instruction).slice(change.start, change.end).join(""))}</bdi>
          {" · "}{displayText(change.role)} · Suggested role {displayText(change.alternative)}
        </li>)}</ul>
        {Boolean(evaluator.reading.omitted) && <p>Additional differences were omitted. Try a shorter request.</p>}
      </details>}
      <details>
        <summary>Source spans and logical dependencies</summary>
        <p>Character positions start at zero and exclude the end position. References point to numbered clauses.</p>
        <ol>{evaluator.nodes.map((node, i) => <li key={i}>
          <strong>{node.source ? "Criterion " + node.source : "Objective"} · {node.start}–{node.end}</strong>
          {" · "}{displayText(node.role)} · {displayText(node.kind)} · {displayText(node.origin)}
          {node.negative && " · negative"}
          {node.governed_by != null && <> · Uses the predicate from clause {node.governed_by + 1}</>}
          {node.children.length > 0 && <> · {displayText(node.op)} ({node.children.map(child => child + 1).join(", ")})</>}
          <p><bdi>{displayText(node.text)}</bdi></p>
        </li>)}</ol>
      </details>
    </>}
    <details>
      <summary>Evidence requirements and revision identifiers</summary>
      <p>Inclusion · {displayText(proof.positive)}</p>
      <p>Exclusion · {displayText(proof.negative)}</p>
      <p>Missing evidence · {displayText(proof.missing)}</p>
      <p>Completion · {displayText(proof.completion)}</p>
      <p>Evaluator digest · <code>{displayText(evaluator.digest)}</code></p>
      {parent && <p>Parent digest · <code>{displayText(parent.digest)}</code></p>}
    </details>
  </section>;
}
