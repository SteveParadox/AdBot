import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, type Collection, type Website } from "./api";
import { Badge, Button, Field, Pager } from "./ui";
import { displayText, units } from "./agentDisplay";
import "./skills.css";

const ROOT = "/skills/v1";
type Action = "approve" | "retire" | "rollback";
export type SkillVersion = {
  id: string; skill_id: string; version: number; revision: number; digest: string;
  state: "candidate" | "active" | "retired" | "superseded";
  website_id: string; source_job_id: string; evidence_ids: string[]; uses: number;
  created_at: number; reviewed_at: number | null; last_action: string;
  engine: string; operations: string[]; fields: string[]; compatible: boolean;
  unavailable_reason?: "negative_source_feedback" | "missing_render_example";
  permission: string; capability: string; budget: Record<string, number>;
  fixture_count: number; failed_fixtures: number;
  validation?: {
    suite: string; challenges: number; required: number; passed: number; baseline_passed: number; panel_digest: string;
  };
  lookup?: {kind: string; pattern: string; precision: number; unit: string};
  recovery?: {control: "link" | "button"; busy: boolean};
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
  identity_review?: {
    identity_field: string; rows_checked: number; repeated_groups: number; alias_groups: number; conflicting_groups: number;
    findings: {record_indices: number[]; evidence_ids: string[]; identity_forms: number; conflicting_fields: string[]}[];
  };
};

export function SkillReport({ report }: { report?: SkillReportData }) {
  if (!report) return null;
  const identity = report.identity_review;
  return <details className="skill-report">
    <summary>Reviewed skill v{report.version} · {report.distinct_rows} distinct {report.distinct_rows === 1 ? "row" : "rows"} from {report.source_rows} {report.source_rows === 1 ? "record" : "records"}</summary>
    <p>Grouped by identical field values. Row numbers refer to the original capture.</p>
    {identity && <>
      <h3>Identity review · {displayText(identity.identity_field)}</h3>
      <p>{identity.rows_checked} rows checked · {identity.repeated_groups} repeated groups · {identity.alias_groups} possible aliases
        {" · "}{identity.conflicting_groups} conflicting groups</p>
      {!!identity.findings.length && <>
        <p>Case or Unicode variants can refer to different entities. No records were merged to resolve these warnings.</p>
        <ul>{identity.findings.map((item, i) => <li key={i}>
          Rows {item.record_indices.map(index => index + 1).join(", ")} · {units(item.identity_forms, "identifier spelling")}
          {!!item.conflicting_fields.length && " · conflicting fields " + item.conflicting_fields.map(displayText).join(", ")}
          {" · "}Evidence {item.evidence_ids.join(", ")}
        </li>)}</ul>
      </>}
    </>}
    <div className="skill-scroll" tabIndex={0} role="region" aria-label="Grouped records">
      <table>
        <thead><tr>{report.columns.map(name => <th key={name}>{displayText(name)}</th>)}<th>Original rows</th><th>Evidence</th></tr></thead>
        <tbody>{report.rows.map((row, i) => <tr key={i}>
          {row.values.map((cell, j) => <td key={j}>{displayText(cell)}</td>)}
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

function fieldFormat(value: SkillVersion["lookup"]) {
  if (!value || !Number.isSafeInteger(value.precision) || value.precision < 0 || value.precision > 6) return "";
  const {kind, pattern, precision, unit} = value;
  if (kind === "date" && !pattern && !precision && !unit) return "Calendar date · YYYY-MM-DD";
  if (kind === "identifier" && !unit && !precision && /^[LD.-]{3,16}$/.test(pattern)
    && pattern.includes("L") && pattern.includes("D")) return pattern + " · L means letter and D means digit";
  if (pattern || !(kind === "decimal" && !unit || kind === "measurement" && /^(?:[a-zA-Z]{1,4}|%)$/.test(unit))) return "";
  return units(precision, "decimal place") + (unit ? " · " + unit : "");
}

export function VersionReview({ skill, site, disabled, review }: {
  skill: SkillVersion; site?: Website; disabled: boolean; review: (action: Action) => void;
}) {
  const [action, setAction] = useState<Action>();
  const mapping = skill.mapping;
  const score = mapping?.evaluation;
  const checks = skill.validation;
  const format = fieldFormat(skill.lookup);
  const recovery = skill.recovery;
  const scopeSafe = recovery ? !mapping && !skill.lookup && ["link", "button"].includes(recovery.control) &&
    typeof recovery.busy === "boolean" && skill.permission === "propose_one_passive_observation" &&
    skill.capability === "render_recovery" && skill.engine === "passive-render-v3" && skill.fields.length === 0 &&
    skill.operations.length === 1 && skill.operations[0] === "propose_render_refresh" &&
    skill.budget.proposals === 1 && skill.budget.observations === 1 && skill.budget.wait_ms === 300 &&
    skill.budget.verified_examples === 2 && Object.keys(skill.budget).length === 4 &&
    checks?.suite === "passive-render-transfer-v3" && checks.challenges === 27 && checks.baseline_passed >= 24 &&
    checks.challenges === skill.fixture_count :
    skill.lookup ? !!format && !mapping && skill.permission === "propose_observed_field_for_verification" &&
    skill.operations.length === 1 && skill.operations[0] === "propose_field_citation" && skill.capability === "rendered_field" &&
    skill.engine === "literal-field-v3" && skill.fields.length === 1 && skill.budget.proposals === 1 &&
    skill.budget.references === 1 && skill.budget.observations === 1 && skill.budget.fields === 12 &&
    skill.budget.characters === 4000 && Object.keys(skill.budget).length === 5 && checks?.suite === "field-transfer-v3" &&
    checks.challenges === 32 && checks.challenges === skill.fixture_count :
    mapping ? skill.permission === "propose_read_only_mapping_and_project_verified_output" &&
    score && score.positive > 0 && score.negative > 0 &&
    score.candidate_correct === score.positive && score.candidate_correct > score.baseline_correct &&
    score.incorrect_proposals === 0 : skill.permission === "verified_output_only";
  const identityAudit = skill.operations.includes("audit_identities");
  const transferPassed = checks ? Number.isSafeInteger(checks.challenges) && checks.challenges > 0 &&
    checks.required === checks.challenges && checks.passed === checks.required &&
    Number.isSafeInteger(checks.baseline_passed) && checks.baseline_passed >= 0 &&
    (mapping || skill.lookup || recovery ? checks.passed > checks.baseline_passed : checks.passed >= checks.baseline_passed) &&
    /^[a-f0-9]{64}$/.test(checks.panel_digest) : !identityAudit;
  const eligible = skill.compatible && !skill.unavailable_reason && skill.fixture_count > 0 &&
    skill.failed_fixtures === 0 && scopeSafe && transferPassed;
  const activate = skill.state === "candidate" ? "approve" :
    skill.state === "superseded" && skill.reviewed_at ? "rollback" : null;
  return <details className="skill-version" onToggle={event => {if (!event.currentTarget.open) setAction(undefined);}}>
    <summary><Badge status={skill.state} /> v{skill.version} · {site?.name || skill.website_id} · {recovery ? "Render recovery" : skill.fields.join(", ")}
      {skill.unavailable_reason === "negative_source_feedback" && " · Unavailable after negative feedback"}
      {skill.unavailable_reason === "missing_render_example" && " · Missing corroborating example"}</summary>
    <p>{skill.fixture_count - skill.failed_fixtures} of {skill.fixture_count} fixtures passed · {skill.uses} uses
      {skill.reviewed_at && <> · Last review {new Date(skill.reviewed_at * 1000).toLocaleString()}</>}</p>
    {!eligible && <p role="status">{skill.unavailable_reason === "negative_source_feedback"
      ? "Negative feedback on the source prevents activation and reuse."
      : skill.unavailable_reason === "missing_render_example"
      ? "The second demonstration is no longer eligible. Activation and reuse are blocked."
      : "This version cannot be activated. Check compatibility and validation results."}</p>}
    <dl>
      <dt>Operations</dt><dd>{skill.operations.map(readable).join(" → ")}</dd>
      <dt>Scope</dt><dd>{readable(skill.permission)} · {readable(skill.capability)} · {skill.engine}</dd>
      {recovery && <>
        <dt>Passive observation</dt><dd>One recheck on the same origin for a single requested field.
          The initial page must match the observed status, busy flag ({String(recovery.busy)}) and one {recovery.control},
          including its visible label and any link path.
          This spends a step and waits up to 300 ms. It cannot click, reload, navigate or supply an answer.
          Only an unavailable first model decision can trigger it. An existing call or token limit must block
          the decision before any model request is admitted. Ordinary routes take priority.
          Fresh evidence and independent verification are required.</dd>
        <dt>Eligible tasks</dt><dd>Use autonomous mode with memory enabled. Turn off form input, search input,
          downloads and session persistence. Leave the dataset and output format unset.</dd>
        <dt>Live prerequisites</dt><dd>Approval and use require the retained source and another current verified
          example for a different subject. Proposals search up to eight recent tasks on this site.
          Both original examples must remain eligible for reuse.</dd>
        <dt>Comparison</dt><dd>Synthetic checks measure when to recheck a page. The baseline takes the better
          result from always declining and accepting every eligible sparse state. A match does not guarantee
          that a field will appear.</dd>
      </>}
      {skill.lookup && <>
        <dt>Field format</dt><dd>{format || "Unavailable"}</dd>
        <dt>Read-only field selection</dt><dd>Proposes one source excerpt on this site for independent verification.
          The visible page must match the requested subject, field and observed value format.
          Other fields must match the source names and value types, in any order.
          Changed or ambiguous fields follow normal review.</dd>
        <dt>Comparison</dt><dd>The synthetic baseline uses the better result from literal field matching and
          matching with all observation checks except the learned format.</dd>
      </>}
      {mapping && score && <>
        <dt>Identity field</dt><dd>{mapping.identity_field} · {mapping.strategy}</dd>
        <dt>Read-only mapping</dt><dd>Up to {mapping.proposal_limit} proposal per task on a single visible table
          of up to {mapping.row_limit} rows. The objective must request the exact columns.</dd>
        <dt>Offline validation</dt><dd>{score.suite} · {score.candidate_correct}/{score.positive} correct mappings
          versus {score.baseline_correct}/{score.positive} without this skill.
          {" "}{score.incorrect_proposals} incorrect proposals in {score.negative} rejection tests.</dd>
      </>}
      {checks && <>
        <dt>Transfer checks</dt><dd>{checks.passed}/{checks.challenges} passed · baseline {checks.baseline_passed}
          {" · "}{checks.required} required · {displayText(checks.suite)}</dd>
        <dt>Test panel digest</dt><dd><code>{checks.panel_digest}</code></dd>
      </>}
      {identityAudit && <><dt>Identity warnings</dt>
        <dd>Flags repeated identifiers, spelling variants and conflicting fields in verified output. Records stay separate.</dd></>}
      <dt>Limits</dt><dd>{Object.entries(skill.budget).map(([name, n]) => n.toLocaleString() + " " + name).join(" · ")}</dd>
      <dt>Source task</dt><dd>{skill.source_job_id}</dd>
      <dt>Evidence</dt><dd>{skill.evidence_ids.join(", ")}</dd>
      <dt>Skill ID</dt><dd>{skill.skill_id}</dd>
      <dt>Version digest</dt><dd><code>{skill.digest}</code></dd>
    </dl>
    {action ? <div role="group" aria-label="Confirm review">
      <p>{action === "retire" ? "Retirement permanently prevents reuse of this version." : recovery ?
        "This replaces the active version for this render pattern. Allow one passive recheck if the first model decision cannot fit the budget. It uses the existing step and time limits. It cannot authorize another action or verify a result." : skill.lookup ?
        "This version replaces the active version for this field on this site. It can select one observed excerpt before verification. It cannot authorize an action or verify an answer." : mapping ?
        "This version replaces the active version for these fields on this site. It can propose a read-only mapping before model selection. Each row still requires fresh classification and verification." :
        "This version will replace any active version for these fields on this site. It can only process verified captures."}</p>
      <div className="skill-actions">
        <Button disabled={disabled || (action !== "retire" && (!eligible || activate !== action))}
          onClick={() => {setAction(undefined); review(action);}}>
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
    <p>Verified tasks can suggest a report format, table mapping, literal field selection or passive render recovery for the same site. Review each version before reuse.</p>
    {namespace === "workspace" && <form className="skill-actions" onSubmit={event => {
      event.preventDefault();
      if (job.trim()) void change("/from-task", {job_id: job.trim()});
    }}>
      <Field label="Verified capture or lookup task ID"><input value={job} maxLength={36} required disabled={busy}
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
          ...(action !== "retire" && skill.mapping ? {acknowledge_mapping: true} : {}),
          ...(action !== "retire" && skill.recovery ? {acknowledge_recovery: true} : {}),
          ...(action !== "retire" && skill.lookup ? {acknowledge_lookup: true} : {})})} />
    )}
    {(page > 0 || (versions.data?.total || 0) > 25) && <Pager page={page} setPage={setPage} total={versions.data?.total || 0} />}
  </details>;
}
