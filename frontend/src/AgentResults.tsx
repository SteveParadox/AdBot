import { useState } from "react";
import { displayedSource, displayText, exportPath, sourceLink, units } from "./agentDisplay";
import { confirmed, type Outcome } from "./taskAssessment";
import { SkillReport, type SkillReportData } from "./SkillRegistry";
import { InspectEvidence } from "./InspectEvidence";
import { InventoryDelivery, type Inventory } from "./InventoryDelivery";
import { Button } from "./ui";

type Evidence = {id: string; record_subject?: string; url: string; quote: string; step_id: number};
type RecordRow = {identity?: string; fields: Record<string, string>; source_url: string; step_id: number};
export type AgentResult = {
  evaluator_digest?: string;
  directory?: Inventory;
  skill_report?: SkillReportData;
  report?: {
    version: number; requested: number; qualifying: number; duplicates: number; disputed: number; sources: number;
    drafts: {identity: string; contact: string; body: string; evidence_id: string; status: "draft"}[];
  };
  artifact?: {format: string; download_url: string};
  partial?: boolean;
  claims?: {text: string; evidence_ids: string[]}[];
  evidence?: Evidence[];
  structured_records?: RecordRow[];
  verification?: {
    complete: boolean; explanation?: string; dimensions?: Record<string, boolean>;
    historical_unverified?: boolean; missing_criteria?: string[];
    checks?: {criterion: string; met: boolean; evidence_ids: string[]}[];
  };
};

function StructuredRecords({records}: {records: RecordRow[]}) {
  // A partial capture may have fields that were absent in the first row.
  const columns = [...new Set(records.flatMap(record => Object.keys(record.fields)))];
  return <div className="table-wrap" tabIndex={0} role="region" aria-label="Captured records">
    <table>
      <caption>Captured records</caption>
      <thead><tr>{columns.map(name => <th key={name} scope="col">{displayText(name)}</th>)}<th scope="col">Source</th></tr></thead>
      <tbody>{records.map((record, index) => <tr key={index}>
        {columns.map(name => <td key={name}>{Object.hasOwn(record.fields, name) ? displayText(record.fields[name]) : "—"}</td>)}
        <td className="url">{displayedSource(record.source_url)} · step {record.step_id}</td>
      </tr>)}</tbody>
    </table>
  </div>;
}

function ReportSummary({result, verified}: {result: AgentResult; verified: boolean}) {
  const [open, setOpen] = useState(false);
  const {report, structured_records: records = [], evidence = []} = result;
  if (report?.version !== 1) return null;
  // Drafts never create outbound links or actions. Bind each small preview
  // to the exact worker-verified capture, not merely to a similar company name.
  const reviewable = verified && result.verification?.complete && !result.partial && report.drafts?.length;
  return <>
    <p>Report · {report.qualifying} qualifying records · {report.requested} requested
      {" · "}{report.duplicates} duplicates · {report.disputed} disputed · {units(report.sources, "source")}</p>
    {!!reviewable && <details onToggle={e => setOpen(e.currentTarget.open)}>
      <summary>Preview unsent drafts ({report.drafts.length})</summary>
      <p>Review only. Showing up to three drafts. Delivery and mailbox availability are unverified.</p>
      {open && report.drafts.slice(0, 3).map((draft, i) => {
        const rows = records.filter(row => row.identity === draft.identity);
        const sources = evidence.filter(item => item.id === draft.evidence_id);
        const row = rows[0], source = sources[0];
        if (draft.status !== "draft" || !draft.identity || !draft.contact || !draft.body ||
            rows.length !== 1 || sources.length !== 1 || !Object.values(row.fields).includes(draft.contact) ||
            draft.evidence_id !== "capture-" + row.step_id || row.step_id !== source.step_id ||
            row.source_url !== source.url || !source.quote?.split("\n").some(line => {
              const fields = line.split(" | ");
              return fields.includes(draft.identity) && fields.includes(draft.contact);
            })) return <p key={i}>Draft evidence unavailable.</p>;
        return <blockquote key={i}>
          <strong>{displayText(draft.identity)} · {displayText(draft.contact)}</strong>
          <p>{displayText(draft.body).slice(0, 500)}{draft.body.length > 500 && "…"}</p>
          <small>Evidence · {draft.evidence_id}</small>
        </blockquote>;
      })}
    </details>}
  </>;
}

function Citations({claims, evidence = []}: Pick<AgentResult, "claims" | "evidence">) {
  const index = new Map<string, number>();
  evidence.forEach((item, i) => index.set(item.id, index.has(item.id) ? -1 : i));
  return <>
    {claims?.map((claim, i) => <div className="agent-claim" key={i}>
      <p>{displayText(claim.text)}</p>
      <small>Citations {claim.evidence_ids.map((id, j) => {
        const position = index.get(id);
        return position != null && position >= 0
          ? <a key={j} href={"#agent-source-" + position}>{displayText(id)}</a>
          : <span key={j}> {displayText(id)} (unresolved) </span>;
      })}</small>
    </div>)}
    {evidence.map((item, i) => {
      const href = sourceLink(item.url);
      return <blockquote key={i} id={"agent-source-" + i} tabIndex={-1}>
        <p>{displayText(item.quote)}</p>
        <small>{displayText(item.id)} · step {item.step_id} · </small>
        {href ? <a href={href} target="_blank" rel="noopener noreferrer">{href}</a> :
          <small>Source link unavailable</small>}
      </blockquote>;
    })}
  </>;
}

export function AgentResults({result, outcome, id, token, busy, run}: {
  result: AgentResult; outcome: Outcome; id: string; token: string; busy: boolean;
  run: (action: () => Promise<unknown>) => Promise<void>;
}) {
  const {verification, artifact, claims, structured_records: records} = result;
  const verified = confirmed(outcome);
  const partial = result.partial || outcome === "verified_partial";
  if (!partial && !verified && !verification && !claims?.length && !records?.length && !result.evidence?.length) return null;
  const path = exportPath(id, artifact);
  return <section id="agent-results" tabIndex={-1} className="panel form-panel agent-operations agent-results" aria-label="Task results">
    <h2>{verification?.historical_unverified ? "Unverified historical result" :
      verified ? "Verified task result" : partial ? "Partial task result" : "Result without confirmation"}</h2>
    {verified && artifact && (path ? <Button disabled={busy} onClick={() => run(async () => {
      const response = await fetch(path, {headers: {Authorization: "Bearer " + token}, redirect: "error"});
      if (!response.ok) throw new Error("Export unavailable or expired");
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = `agent-${id}.${artifact.format}`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    })}>Download verified artifact</Button> : <p role="status">This export could not be linked to the task.</p>)}
    {verification?.explanation && <p>{displayText(verification.explanation)}</p>}
    {verification?.dimensions && <ul>
      {Object.entries(verification.dimensions).map(([name, passed]) =>
        <li key={name}>{name.replaceAll("_", " ")} · {passed ? "Verified" : "Unverified"}</li>)}
    </ul>}
    {!!verification?.missing_criteria?.length && <div className="agent-gaps">
      <p>Unverified criteria</p>
      <ul>{verification.missing_criteria.map((item, i) => <li key={i}>{displayText(item)}</li>)}</ul>
    </div>}
    {!!verification?.checks?.length && <details>
      <summary>Inspect individual checks ({verification.checks.length})</summary>
      <ul>{verification.checks.map((check, i) => <li key={i}>
        <strong>{check.met ? "Met" : "Unmet"}</strong> · {displayText(check.criterion)}
        {!!check.evidence_ids?.length && " · " + check.evidence_ids.map(displayText).join(", ")}
      </li>)}</ul>
    </details>}
    <ReportSummary result={result} verified={verified}/>
    {verified && <SkillReport report={result.skill_report} />}
    {!!records?.length && <StructuredRecords records={records}/>}
    {result.evaluator_digest && result.directory?.reviews &&
      <InventoryDelivery inventory={result.directory} evidence={result.evidence ?? []}/>}
    {result.evaluator_digest && result.directory?.reviews && (verified || outcome === "verified_partial") &&
      <InspectEvidence key={id + result.evaluator_digest} id={id} token={token} digest={result.evaluator_digest}
        records={result.directory.records}/> }
    {partial && !claims?.length && !records?.length && !result.directory?.records?.length && <p>No verified matches were collected.</p>}
    <Citations claims={claims} evidence={result.evidence}/>
  </section>;
}
