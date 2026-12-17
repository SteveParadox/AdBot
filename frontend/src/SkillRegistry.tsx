import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, type Collection, type Website } from "./api";
import { Badge, Button, Field, Pager } from "./ui";
import "./skills.css";

const ROOT = "/skills/v1";
type Action = "approve" | "retire" | "rollback";
export type SkillVersion = {
  id: string; skill_id: string; version: number; revision: number; digest: string;
  state: "candidate" | "active" | "retired" | "superseded";
  website_id: string; source_job_id: string; evidence_ids: string[]; uses: number;
  created_at: number; reviewed_at: number | null; last_action: string;
  engine: string; operations: string[]; fields: string[]; compatible: boolean;
  permission: string; capability: string; budget: Record<string, number>;
  fixture_count: number; failed_fixtures: number;
  mapping?: {
    strategy: string; identity_field: string; row_limit: number; proposal_limit: number;
    evaluation: {
      suite: string; positive: number; negative: number; baseline_correct: number;
      candidate_correct: number; incorrect_proposals: number;
    };
  };
};
export type SkillReportData = {
  skill_id: string; version: number; columns: string[]; source_rows: number; distinct_rows: number;
  rows: { values: string[]; evidence_ids: string[]; record_indices: number[] }[];
};

export function SkillReport({ report }: { report?: SkillReportData }) {
  if (!report) return null;
  return <details className="skill-report">
    <summary>Reviewed skill v{report.version} · {report.distinct_rows} distinct {report.distinct_rows === 1 ? "row" : "rows"} from {report.source_rows} {report.source_rows === 1 ? "record" : "records"}</summary>
    <p>Grouped by identical field values. Row numbers refer to the original capture.</p>
    <div className="skill-scroll" tabIndex={0} role="region" aria-label="Grouped records">
      <table>
        <thead><tr>{report.columns.map(name => <th key={name}>{name}</th>)}<th>Original rows</th><th>Evidence</th></tr></thead>
        <tbody>{report.rows.map((row, i) => <tr key={i}>
          {row.values.map((cell, j) => <td key={j}>{cell}</td>)}
          <td>{row.record_indices.map(index => index + 1).join(", ")}</td>
          <td>{row.evidence_ids.join(", ")}</td>
        </tr>)}</tbody>
      </table>
    </div>
    <small>Skill ID {report.skill_id}</small>
  </details>;
}

const label = {approve: "Approve", retire: "Retire", rollback: "Roll back to"};
const readable = (value: string) => value.replaceAll("_", " ");

export function VersionReview({ skill, site, disabled, review }: {
  skill: SkillVersion; site?: Website; disabled: boolean; review: (action: Action) => void;
}) {
  const [action, setAction] = useState<Action>();
  const mapping = skill.mapping;
  const score = mapping?.evaluation;
  const mappingSafe = mapping && score ? score.positive > 0 && score.negative > 0 &&
    score.candidate_correct === score.positive && score.candidate_correct > score.baseline_correct &&
    score.incorrect_proposals === 0 : skill.permission === "verified_output_only";
  const eligible = skill.compatible && skill.fixture_count > 0 && skill.failed_fixtures === 0 && mappingSafe;
  const activate = skill.state === "candidate" ? "approve" :
    skill.state === "superseded" && skill.reviewed_at ? "rollback" : null;
  return <details className="skill-version" onToggle={event => {if (!event.currentTarget.open) setAction(undefined);}}>
    <summary><Badge status={skill.state} /> v{skill.version} · {site?.name || skill.website_id} · {skill.fields.join(", ")}</summary>
    <p>{skill.fixture_count - skill.failed_fixtures} of {skill.fixture_count} fixtures passed · {skill.uses} uses
      {skill.reviewed_at && <> · Last review {new Date(skill.reviewed_at * 1000).toLocaleString()}</>}</p>
    {!eligible && <p role="status">This version cannot be activated. Check compatibility and validation results.</p>}
    <dl>
      <dt>Operations</dt><dd>{skill.operations.map(readable).join(" → ")}</dd>
      <dt>Scope</dt><dd>{readable(skill.permission)} · {readable(skill.capability)} · {skill.engine}</dd>
      {mapping && score && <>
        <dt>Identity field</dt><dd>{mapping.identity_field} · {mapping.strategy}</dd>
        <dt>Read-only mapping</dt><dd>Up to {mapping.proposal_limit} proposal per task on a single visible table
          of up to {mapping.row_limit} rows. The objective must request the exact columns.</dd>
        <dt>Offline validation</dt><dd>{score.suite} · {score.candidate_correct}/{score.positive} correct mappings
          versus {score.baseline_correct}/{score.positive} without this skill.
          {" "}{score.incorrect_proposals} incorrect proposals in {score.negative} rejection tests.</dd>
      </>}
      <dt>Limits</dt><dd>{Object.entries(skill.budget).map(([name, n]) => n.toLocaleString() + " " + name).join(" · ")}</dd>
      <dt>Source task</dt><dd>{skill.source_job_id}</dd>
      <dt>Evidence</dt><dd>{skill.evidence_ids.join(", ")}</dd>
      <dt>Skill ID</dt><dd>{skill.skill_id}</dd>
      <dt>Version digest</dt><dd><code>{skill.digest}</code></dd>
    </dl>
    {action ? <div role="group" aria-label="Confirm review">
      <p>{action === "retire" ? "Retirement permanently prevents reuse of this version." : mapping ?
        "This version replaces the active version for these fields on this site. It can propose a read-only mapping before model selection. Each row still requires fresh classification and verification." :
        "This version will replace any active version for these fields on this site. It can only process verified captures."}</p>
      <div className="skill-actions">
        <Button disabled={disabled} onClick={() => {setAction(undefined); review(action);}}>
          Confirm {action === "approve" ? "approval of" : action === "retire" ? "retirement of" : "rollback to"} v{skill.version}
        </Button>
        <Button variant="outline" disabled={disabled} onClick={() => setAction(undefined)}>Cancel</Button>
      </div>
    </div> : <div className="skill-actions">
      {activate && <Button disabled={!eligible || disabled} onClick={() => setAction(activate)}>{label[activate]} v{skill.version}</Button>}
      {skill.state !== "retired" && <Button variant="outline" disabled={disabled} onClick={() => setAction("retire")}>Retire v{skill.version}</Button>}
    </div>}
  </details>;
}

export function SkillRegistry({ token, sites, namespace }: { token: string; sites: Website[]; namespace: string }) {
  const [open, setOpen] = useState(false);
  const [page, setPage] = useState(0);
  const [job, setJob] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const filter = namespace === "workspace" ? "" : "&website_id=" + encodeURIComponent(namespace);
  const versions = useQuery({
    queryKey: ["skills", token, namespace, page], enabled: open, staleTime: 0,
    queryFn: ({signal}) => api<Collection<SkillVersion>>(`${ROOT}?offset=${page*25}&limit=25${filter}`, token, "GET", undefined, undefined, signal),
  });
  async function change(path: string, body: object) {
    if (busy) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const result = await api<SkillVersion>(ROOT + path, token, "POST", body);
      setNotice(`Skill v${result.version} is ${result.state}.`);
      if (path === "/from-task") {setJob(""); setPage(0);}
    } catch (err) {
      setError((err as Error).message);
      await versions.refetch();
    } finally {
      setBusy(false);
    }
  }
  return <details className="panel skill-registry" onToggle={event => setOpen(event.currentTarget.open)}>
    <summary>Review reusable skills</summary>
    <p>Verified captures can suggest a report format or a read-only table mapping for the same site. Review each version before reuse.</p>
    {namespace === "workspace" && <form className="skill-actions" onSubmit={event => {
      event.preventDefault();
      if (job.trim()) void change("/from-task", {job_id: job.trim()});
    }}>
      <Field label="Verified capture task ID"><input value={job} maxLength={36} required disabled={busy}
        onChange={event => setJob(event.target.value)} /></Field>
      <Button type="submit" disabled={busy || !job.trim()}>Propose version</Button>
    </form>}
    <div className="skill-actions">
      <Button variant="outline" disabled={busy || versions.isFetching} onClick={() => void versions.refetch()}>Refresh versions</Button>
      {versions.isFetching && <span role="status">Loading versions…</span>}
    </div>
    {notice && <p role="status">{notice}</p>}
    {(error || versions.error) && <p className="notice error" role="alert">{error || versions.error?.message}</p>}
    {versions.data?.total === 0 && <p>No eligible versions in this scope. Reuse requires enabled memory and a retained source task.</p>}
    {versions.data?.items.map(skill =>
      <VersionReview key={`${skill.id}:${skill.revision}:${skill.digest}`} skill={skill}
        site={sites.find(site => site.id === skill.website_id)} disabled={busy || versions.isFetching || versions.isError}
        review={action => void change(`/${encodeURIComponent(skill.id)}/review`, {action, revision: skill.revision, digest: skill.digest,
          ...(action !== "retire" && skill.mapping ? {acknowledge_mapping: true} : {})})} />
    )}
    {(page > 0 || (versions.data?.total || 0) > 25) && <Pager page={page} setPage={setPage} total={versions.data?.total || 0} />}
  </details>;
}
