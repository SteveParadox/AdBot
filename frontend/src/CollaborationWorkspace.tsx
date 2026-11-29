import { useRef, useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, queryApi, type Website } from "./api";
import { Badge, Button, Field } from "./ui";

type Budget = { tokens: number; steps: number; pages: number; seconds: number };
type Evidence = { id: string; url: string; quote: string };
type Finding = { id: string; job_id: string; role: string; text: string; evidence: Evidence[] };
type Analysis = {
  job_id: string; status: string; narrative_verified?: boolean; truncated?: boolean;
  findings?: Finding[];
  comparisons?: { left: string; right: string; relation: string; explanation: string }[];
  sections?: { text: string; finding_ids: string[] }[];
};
type Report = {
  id: string; objective: string; complete: boolean; terminal: boolean;
  budget: Budget; usage: Budget; over_budget: string[];
  tasks: { job_id: string; role: string; status: string; verified: boolean; retry_count: number }[];
  claims: { text: string; status: string; findings: { job_id: string; role: string; evidence: Evidence[] }[] }[];
  criterion_disagreements: { criterion: string; checks: { job_id: string; met: boolean }[] }[];
  analyses?: Analysis[];
};
type Manifest = { id: string };
type History = { items: { id: string; objective: string }[] };
const dimensions = ["tokens", "steps", "pages", "seconds"] as const;

export default function CollaborationWorkspace({ token, sites, enabled, maxTokens, maxSteps }: {
  token: string; sites: Website[]; enabled: boolean; maxTokens: number; maxSteps: number;
}) {
  const cache = useQueryClient();
  const [siteId, setSite] = useState("");
  const [objective, setObjective] = useState("");
  const [research, setResearch] = useState("");
  const [verify, setVerify] = useState("");
  const [writer, setWriter] = useState("");
  const [tokens, setTokens] = useState(Math.min(12000, Math.floor(maxTokens / 3)));
  const [steps, setSteps] = useState(Math.min(30, Math.floor(maxSteps / 3)));
  const [selected, setSelected] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const pending = useRef<{ body: string; key: string } | null>(null);
  const site = sites.find(s => s.id === siteId);
  const history = useQuery({
    queryKey: ["collaboration-history", token],
    queryFn: ({ signal }) => queryApi<History>("/agent/collaborations", token, signal),
  });
  const report = useQuery({
    queryKey: ["collaboration-report", token, selected],
    queryFn: ({ signal }) => queryApi<Report>("/agent/collaborations/" + encodeURIComponent(selected), token, signal),
    enabled: Boolean(selected),
    refetchInterval: (query) => query.state.data?.terminal ? false : 2500,
  });
  const budget: Budget = {
    tokens: tokens * 3, steps: steps * 3,
    pages: (site?.configuration.max_pages ?? 0) * 3,
    seconds: (site?.configuration.max_duration_seconds ?? 0) * 3,
  };
  const valid = Boolean(site && [objective, research, verify, writer].every(s => s.trim().length >= 8)
    && Number.isSafeInteger(tokens) && tokens >= 2000 && budget.tokens <= maxTokens
    && Number.isSafeInteger(steps) && steps >= 1 && budget.steps <= maxSteps);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy || !enabled || !valid || !site) return;
    const body = {
      website_id: site.id, objective: objective.trim(), budget,
      members: [
        { item_id: "research", role: "researcher", objective: research.trim(), dependencies: [] },
        { item_id: "verify", role: "verifier", objective: verify.trim(), dependencies: ["research"] },
        { item_id: "writer", role: "writer", objective: writer.trim(), dependencies: ["research", "verify"] },
      ].map(member => ({ ...member, max_tokens: tokens, max_steps: steps })),
    };
    const serialized = JSON.stringify(body);
    if (pending.current?.body !== serialized) {
      pending.current = { body: serialized, key: globalThis.crypto.randomUUID() };
    }
    setBusy(true); setError("");
    try {
      const result = await api<Manifest>("/agent/collaborations", token, "POST", body,
        { "Idempotency-Key": pending.current.key });
      setSelected(result.id);
      await cache.invalidateQueries({ queryKey: ["collaboration-history", token] });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create research group");
    } finally { setBusy(false); }
  }

  return <section className="panel form-panel">
    <div className="panel-heading"><div><h2>Collaborative research</h2>
      <p>Researcher, independent verifier and writer. Uses existing authorized sites and agent budgets.</p></div>
      <Badge status={enabled ? "enabled" : "disabled"} /></div>
    {!enabled && <p className="hint">The operator must enable collaborative research before starting a group.</p>}
    <details><summary>Create research group</summary>
      <form onSubmit={submit}>
        <Field label="Authorized website"><select value={siteId} onChange={e => setSite(e.target.value)} required>
          <option value="">Select a website</option>{sites.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
        </select></Field>
        <Field label="Shared research objective"><textarea value={objective} onChange={e => setObjective(e.target.value)} maxLength={4000} required /></Field>
        <Field label="Researcher objective"><textarea value={research} onChange={e => setResearch(e.target.value)} maxLength={4000} required /></Field>
        <Field label="Independent verification objective"><textarea value={verify} onChange={e => setVerify(e.target.value)} maxLength={4000} required /></Field>
        <Field label="Writer objective"><textarea value={writer} onChange={e => setWriter(e.target.value)} maxLength={4000} required /></Field>
        <Field label="Tokens per agent"><input type="number" min={2000} max={Math.floor(maxTokens / 3)} value={tokens} onChange={e => setTokens(Number(e.target.value))} /></Field>
        <Field label="Steps per agent"><input type="number" min={1} max={Math.floor(maxSteps / 3)} value={steps} onChange={e => setSteps(Number(e.target.value))} /></Field>
        <p className="hint">Total reservation: {dimensions.map(k => budget[k] + " " + k).join(" · ")}.</p>
        <Button type="submit" disabled={busy || !valid || !enabled}>{busy ? "Creating…" : "Start collaboration"}</Button>
      </form>
    </details>
    {error && <p role="alert" className="error">{error}</p>}
    {history.error && <p role="alert" className="error">{history.error.message}</p>}
    <Field label="Research group"><select value={selected} onChange={e => setSelected(e.target.value)}>
      <option value="">Select a group</option>
      {selected && !history.data?.items.some(item => item.id === selected) && <option value={selected}>{selected}</option>}
      {history.data?.items.map(item => <option key={item.id} value={item.id}>{item.objective}</option>)}
    </select></Field>
    {report.error && <p role="alert" className="error">{report.error.message}</p>}
    {report.isLoading && selected && <p>Loading research report…</p>}
    {report.data && <div>
      <h3>{report.data.objective}</h3>
      <Badge status={report.data.complete ? "completed" : report.data.terminal ? "partial" : "running"} />
      <h4>Resource usage</h4>
      {dimensions.map(k => <p key={k}>{k}: {report.data!.usage[k]} / {report.data!.budget[k]}
        {" "}<progress max={report.data!.budget[k]} value={Math.min(report.data!.usage[k], report.data!.budget[k])} /></p>)}
      {report.data.over_budget.length > 0 && <p role="alert">Exceeded: {report.data.over_budget.join(", ")}</p>}
      <h4>Agents</h4>
      {report.data.tasks.map(t => <p key={t.job_id}>{t.role} · <Badge status={t.status} /> · {t.verified ? "Verified" : "Not verified"} · {t.retry_count} retries</p>)}
      <h4>Evidence-backed findings</h4>
      {report.data.claims.map((c, i) => <details key={i}>
        <summary>{c.text} ({c.status.replace(/_/g, " ")})</summary>
        {c.findings.flatMap(f => f.evidence.map((e, j) => <blockquote key={f.job_id + ":" + e.id + ":" + j}>
          <p>{e.quote}</p><small>{f.role} · {e.url}</small>
        </blockquote>))}
      </details>)}
      {report.data.criterion_disagreements.map((c, i) => <p key={i}>Disagreement: {c.criterion}</p>)}
      {(report.data.analyses ?? []).map(a => <div key={a.job_id}>
        <h4>Semantic assessment · {a.status.replace(/_/g, " ")}</h4>
        {a.truncated && <p className="hint">Assessment covers a bounded evidence sample.</p>}
        {a.comparisons?.map((c, i) => <details key={i}><summary>{c.relation.replace(/_/g, " ")}: {c.explanation}</summary>
          {[c.left, c.right].map(id => <p key={id}>{a.findings?.find(f => f.id === id)?.text || id}</p>)}
        </details>)}
        <h4>Collaborative narrative</h4>
        {!a.narrative_verified && <p>Verified narrative unavailable; use the evidence-backed findings above.</p>}
        {a.narrative_verified && a.sections?.map((s, i) => <div key={i}><p>{s.text}</p>
          <details><summary>Cited findings</summary>{s.finding_ids.map(id => {
            const finding = a.findings?.find(f => f.id === id);
            return finding && <blockquote key={id}>{finding.text}{finding.evidence.map((e, j) =>
              <p key={j}>{e.quote} · {e.url}</p>)}</blockquote>;
          })}</details></div>)}
      </div>)}
    </div>}
  </section>;
}
