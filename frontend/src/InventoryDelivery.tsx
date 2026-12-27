import { useState } from "react";
import { displayText } from "./agentDisplay";

export type Inventory = {
  records: {name: string; fields: Record<string, string>; evidence_ids: string[]}[];
  reviews: {
    name: string; status: string; primary: string; initial: string;
    level?: number; route_reason?: string;
    findings?: {node: number; status: string; steps: number[]}[];
    sources?: {step_id: number; record_subject: string; quote: string}[];
    checks: number; pivotal: number[]; objections: number; missing: string[];
    limitation?: string | null; unresolved: {node: number; reason: string; check: string}[]; steps: number[];
  }[];
  unique_records: number; excluded: number; disputed: number;
  unknown: number; outstanding: number; missing_fields: number; issues: string[];
};

type Source = {id: string; step_id: number; record_subject?: string};

function cell(key: string, value: string) {
  // Consider sensitive keys and values together, even across DOM nodes.
  const pair = key + "=" + value;
  return displayText(pair) === pair ? displayText(value) : "[redacted]";
}

export function InventoryDelivery({inventory, evidence}: {inventory: Inventory; evidence: Source[]}) {
  const [limit, setLimit] = useState(25);
  const index = new Map<string, number>();
  evidence.forEach((proof, i) => index.set(proof.id, index.has(proof.id) ? -1 : i));
  const {records, reviews} = inventory;
  const columns = [...new Set(records.flatMap(row => Object.keys(row.fields)))];
  return <section aria-label="Cited listing">
    <p>{inventory.unique_records} considered · {records.length} delivered · {inventory.excluded} excluded
      {" · "}{inventory.unknown} unresolved · {inventory.missing_fields} with missing fields</p>
    {inventory.outstanding > 0 && <p>{inventory.outstanding} reads still outstanding</p>}
    {!!inventory.issues.length && <p className="agent-gaps">{inventory.issues.map(displayText).join(", ").replaceAll("_", " ")}</p>}
    {!!records.length && <div className="table-wrap" tabIndex={0} role="region" aria-label="Delivered items">
      <table>
        <caption>Items supported by recorded observations</caption>
        <thead><tr>
          <th scope="col">Item</th>
          {columns.map(field => <th key={field} scope="col"><bdi>{displayText(field)}</bdi></th>)}
          <th scope="col">Evidence</th>
        </tr></thead>
        <tbody>{records.slice(0, limit).map((row, i) => <tr key={i}>
          <th scope="row"><bdi>{displayText(row.name)}</bdi></th>
          {columns.map(key => <td key={key}><bdi>
            {Object.hasOwn(row.fields, key) ? cell(key, row.fields[key]) : "—"}
          </bdi></td>)}
          <td>{row.evidence_ids.map((ref, j) => {
            const pos = index.get(ref);
            return pos != null && pos >= 0 && evidence[pos].record_subject === row.name
              ? <span key={j}><a href={"#agent-source-" + pos}>Step {evidence[pos].step_id}</a>{" "}</span>
              : <span key={j}>Unresolved source</span>;
          })}</td>
        </tr>)}</tbody>
      </table>
    </div>}
    <details>
      <summary>Review decisions and missing evidence ({reviews.length})</summary>
      <p>Each reading uses the recorded sources. Clause numbers refer to the objective revision.</p>
      <ol>{reviews.slice(0, limit).map((row, i) => <li key={i}>
        <strong><bdi>{displayText(row.name)}</bdi> · {displayText(row.status)}</strong>
        {row.level && <p>Level {row.level} · {displayText(row.route_reason ?? "").replaceAll("_", " ")}</p>}
        {row.initial === "not_run" ? <p>Direct reading · {displayText(row.primary)}</p> :
          <p>Initial readings · {displayText(row.primary)} and {displayText(row.initial)}
            {" · "}{row.objections} objections · {row.checks} changes tested</p>}
        {!!row.steps.length && <p>Source steps · {row.steps.join(", ")}</p>}
        {!!row.findings?.length && <ul>{row.findings.map((f, j) => <li key={j}>
          Clause {f.node + 1} · {displayText(f.status)}{f.steps.length ? " · Steps " + f.steps.join(", ") : ""}
        </li>)}</ul>}
        {row.sources?.filter(s => s.record_subject === row.name && row.steps.includes(s.step_id)).map((s, j) =>
          <blockquote key={j}><bdi>{displayText(s.quote)}</bdi> <cite>Step {s.step_id}</cite></blockquote>)}
        {!!row.pivotal.length && <p>Decisive clauses · {row.pivotal.map(n => n + 1).join(", ")}</p>}
        {!!row.missing.length && <p>Missing fields · {row.missing.map(displayText).join(", ")}</p>}
        {row.limitation && <p>{displayText(row.limitation).replaceAll("_", " ")}</p>}
        {row.unresolved.map((gap, j) => <p key={j}>Clause {gap.node + 1} · {displayText(gap.reason).replaceAll("_", " ")}
          {" · "}Next check · {displayText(gap.check).replaceAll("_", " ")}</p>)}
      </li>)}</ol>
    </details>
    {Math.max(records.length, reviews.length) > limit &&
      <button type="button" onClick={() => setLimit(limit + 25)}>Show more items and decisions</button>}
  </section>;
}
