import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, type Collection, type Website } from "./api";
import { Button, Empty, Field } from "./ui";
import "./memory.css";
import { Experience } from "./Experience";
import { SkillRegistry } from "./SkillRegistry";

type Memory = { id: string; revision: number; category: string; kind: string; content: string; state: string;
  usefulness?: number; confidence: number; created_at: number; last_accessed_at: number | null; expires_at: number; valid_from: number;
  valid_until: number | null; subject: string; predicate: string; object: string;
  provenance: { type: string; reference: string; evidence_ids?: string[] }[];
  versions?: { revision: number; recorded_at: number; reason: string; snapshot: MemoryText }[] };
type MemoryText = { content: string; subject?: string };
type MemoryResults = {
  items: Memory[]; total?: number;
  metrics?: {disabled?: boolean; candidates?: number; retrieval_ms?: number; vector_used?: boolean; reformulated?: boolean};
};
type Retention = { revision: number; enabled: boolean; retention_days: number };
const date = (value: number | null) => value === null ? "Never" : new Date(value * 1000).toLocaleString();
const categories = ["working", "episodic", "semantic", "procedural", "user", "workspace"];

function Finding({ subject, content }: MemoryText) {
  return <p>{subject && <><strong><bdi>{subject}</bdi></strong><br /></>}{content}</p>;
}

export default function MemoryPanel({ token, sites }: { token: string; sites: Website[] }) {
  const [namespace, setNamespace] = useState("workspace");
  const [category, setCategory] = useState("");
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [selected, setSelected] = useState<string[]>([]);
  const [editing, setEditing] = useState<Memory | null>(null);
  const [content, setContent] = useState("");
  const [object, setObject] = useState("");
  const [newContent, setNewContent] = useState("");
  const [entity, setEntity] = useState("");
  const [graphEntity, setGraphEntity] = useState("");
  const [at, setAt] = useState("");
  const [details, setDetails] = useState<string | null>(null);
  const params = `namespace=${encodeURIComponent(namespace)}`;
  const records = useQuery({ queryKey: ["memory", token, namespace, category, search, page],
    queryFn: ({signal}) => search ? api<MemoryResults>("/memory/v1/search", token, "POST", {
      query: search, namespace, category: category || null, limit: 50 }, undefined, signal)
      : api<MemoryResults>(`/memory/v1/memories?${params}&category=${category}&offset=${page * 25}&limit=25`, token, "GET", undefined, undefined, signal) });
  const retention = useQuery({ queryKey: ["memory-policy", token], queryFn: () => api<Retention>("/memory/v1/retention", token) });
  const stats = useQuery({ queryKey: ["memory-stats", token], queryFn: () => api<{ records: number; content_bytes: number; operator_enabled: boolean }>("/memory/v1/statistics", token) });
  const history = useQuery({ queryKey: ["memory-history", token, namespace, details], enabled: !!details,
    queryFn: () => api<Memory>(`/memory/v1/memories/${details}?${params}`, token) });
  const graph = useQuery({ queryKey: ["memory-graph", token, namespace, graphEntity, at], enabled: !!graphEntity,
    queryFn: () => api<{ facts: Memory[] }>(`/memory/v1/graph?${params}&entity=${encodeURIComponent(graphEntity)}&depth=2${at ? `&at=${new Date(at).getTime() / 1000}` : ""}`, token) });
  async function run(action: () => Promise<unknown>) {
    setBusy(true); setError("");
    // The authenticated workspace mutation listener already refreshes these
    // queries. A second invalidation would double-count search retrievals.
    try { await action(); setSelected([]); setEditing(null); setDetails(null); }
    catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }
  async function exportMemories() {
    const all: Memory[] = [];
    for (let offset = 0; ; offset += 200) {
      const data = await api<Collection<Memory>>(`/memory/v1/export?${params}&offset=${offset}&limit=200`, token);
      all.push(...data.items); if (all.length >= data.total || !data.items.length) break;
    }
    const url = URL.createObjectURL(new Blob([JSON.stringify({ format: "adbot-memory-v1", memories: all }, null, 2)], { type: "application/json" }));
    const a = document.createElement("a"); a.href = url; a.download = "adbot-memories.json"; a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  const retrieval = records.data?.metrics;
  const nodes = [...new Set((graph.data?.facts || []).flatMap(f => [f.subject, f.object]))].slice(0, 20);
  return <section className="memory-panel">
    <p>Current instructions take precedence. Ratings affect retrieval priority. Historical findings require fresh evidence.</p>
    {(error || records.error || retention.error || stats.error || graph.error || history.error) && <div role="alert" className="notice error">{error || (records.error || retention.error || stats.error || graph.error || history.error)?.message}</div>}
    {stats.data && <p>{stats.data.records} memories · {stats.data.content_bytes.toLocaleString()} content bytes {stats.data.operator_enabled ? "" : "· Memory is disabled by the operator"}</p>}
    <div className="memory-toolbar">
      <Field label="Scope"><select value={namespace} onChange={e => { setNamespace(e.target.value); setEditing(null); setPage(0); setSelected([]); setDetails(null); }}><option value="workspace">Workspace</option>{sites.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}</select></Field>
      <Field label="Category"><select value={category} onChange={e => { setCategory(e.target.value); setPage(0); }}>{["", ...categories].map(c => <option key={c} value={c}>{c || "All categories"}</option>)}</select></Field>
      <form onSubmit={e => { e.preventDefault(); setSearch(query); setPage(0); }}><Field label="Search memories"><input value={query} onChange={e => setQuery(e.target.value)} maxLength={2000} /></Field><Button type="submit">Search</Button></form>
      <Button disabled={busy} onClick={() => void run(exportMemories)}>Export JSON</Button>
      <Button disabled={busy} onClick={() => void run(() => api(`/memory/v1/consolidate?${params}`, token, "POST"))}>Consolidate</Button>
      <Button disabled={busy || !selected.length} onClick={() => void run(() => api(`/memory/v1/delete?${params}`, token, "POST", { ids: selected }))}>Delete selected ({selected.length})</Button>
    </div>
    {namespace !== "workspace" && <Experience key={"history-" + namespace} token={token} site={namespace} />}
    <SkillRegistry key={namespace} token={token} sites={sites} namespace={namespace} />
    {retrieval?.candidates !== undefined && <p role="status">
      {records.data?.items.length} results from {retrieval.candidates} candidates · {retrieval.retrieval_ms} ms
      {retrieval.vector_used ? " · Includes semantic matches" : " · Lexical search"}
      {retrieval.reformulated && " · Expanded search terms"}
    </p>}
    {records.isLoading ? <p role="status">Loading memories…</p> : !records.data?.items.length ? <Empty text="No saved memories. Save useful knowledge or enable memory for authorized tasks." /> : <div className="memory-list">{records.data.items.map(m => <article className="panel" key={m.id} aria-label={m.subject ? `Memory for ${m.subject}` : undefined}>
      <label><input type="checkbox" aria-label={`Select memory ${m.id}`} checked={selected.includes(m.id)} onChange={e => setSelected(s => e.target.checked ? [...s, m.id] : s.filter(id => id !== m.id))} /> {m.category} · {m.kind === "research" ? "Evidence-backed research" : m.kind === "inference" ? "Unverified inference" : m.kind === "user" ? "User-provided" : "Observed"} · {m.state}</label>
      <Finding subject={m.subject} content={m.content} />
      <small>Confidence signal {Math.round(m.confidence * 100)}% · Created {date(m.created_at)} · Last accessed {date(m.last_accessed_at)}</small>
      <div><Button onClick={() => setDetails(details === m.id ? null : m.id)}>Sources and history</Button><Button disabled={m.kind !== "user" || busy} onClick={() => { setEditing(m); setContent(m.content); setObject(m.object); }}>Correct</Button><Button disabled={busy} onClick={() => void run(() => api(`/memory/v1/memories/${m.id}?${params}`, token, "DELETE"))}>Delete</Button></div>
      {m.state === "active" && m.expires_at * 1000 > Date.now() && stats.data?.operator_enabled && retention.data?.enabled && m.usefulness !== undefined &&
        <div role="group" aria-label="Memory usefulness">
          <span>Useful for future tasks?</span>
          {[true, false].map(helpful => {
            const selected = m.usefulness === (helpful ? 1 : -1);
            return <Button key={String(helpful)} variant={selected ? "default" : "outline"} disabled={busy}
              aria-pressed={selected} onClick={() => void run(() => api(
                `/memory/v1/memories/${m.id}/feedback?${params}`, token, "PUT",
                {revision: m.revision, helpful: selected ? null : helpful},
              ))}>{helpful ? "Helpful" : "Unhelpful"}</Button>;
          })}
        </div>}
      {details === m.id && history.data && <details open>
        <summary>Provenance and timeline</summary>
        <p>Valid from {date(m.valid_from)} to {m.valid_until === null ? "open" : date(m.valid_until)} · Expires {date(m.expires_at)}</p>
        {history.data.provenance.map((p, i) => <p key={i}>{p.type}: {p.reference} {p.evidence_ids?.join(", ")}</p>)}
        <ol>{history.data.versions?.map(v => <li key={v.revision}>{date(v.recorded_at)} · v{v.revision} · {v.reason}
          <Finding subject={v.snapshot.subject} content={v.snapshot.content} />
        </li>)}</ol>
      </details>}
    </article>)}</div>}
    {!search && <div className="memory-toolbar"><Button disabled={!page} onClick={() => setPage(p => p - 1)}>Previous</Button><span>Page {page + 1}</span><Button disabled={(page + 1) * 25 >= (records.data?.total || 0)} onClick={() => setPage(p => p + 1)}>Next</Button></div>}
    {editing && <form className="panel" onSubmit={e => { e.preventDefault(); void run(() => api(`/memory/v1/memories/${editing.id}?${params}`, token, "PATCH", { revision: editing.revision, content, reason: "Explicit user correction", ...(editing.subject ? { object } : {}) })); }}><Field label="Correct saved information"><textarea value={content} onChange={e => setContent(e.target.value)} minLength={10} maxLength={4000} required /></Field>{editing.subject && <Field label="Corrected relationship value"><input value={object} onChange={e => setObject(e.target.value)} required maxLength={400} /></Field>}<Button type="submit" disabled={busy}>Save correction</Button><Button type="button" onClick={() => setEditing(null)}>Cancel</Button></form>}
    <details className="panel"><summary>Save a preference or project fact</summary><form onSubmit={e => { e.preventDefault(); void run(async () => { await api("/memory/v1/memories", token, "POST", { category: "user", kind: "user", namespace, content: newContent, provenance: [{ type: "user", reference: "Memory management: explicit user input" }] }); setNewContent(""); }); }}><Field label="Information to remember"><textarea required minLength={10} maxLength={4000} value={newContent} onChange={e => setNewContent(e.target.value)} /></Field><Button type="submit" disabled={busy || !stats.data?.operator_enabled}>Save memory</Button></form></details>
    <details className="panel"><summary>Retention and enablement</summary>{retention.data && <form key={retention.data.revision} onSubmit={e => { e.preventDefault(); const values = new FormData(e.currentTarget); void run(() => api("/memory/v1/retention", token, "PUT", { revision: retention.data.revision, enabled: values.get("enabled") === "on", retention_days: Number(values.get("days")) })); }}><label><input type="checkbox" name="enabled" defaultChecked={retention.data.enabled} /> Enable workspace memory</label><Field label="Retention days"><input name="days" type="number" min={1} max={3650} defaultValue={retention.data.retention_days} required /></Field><Button type="submit" disabled={busy}>Save settings</Button></form>}</details>
    <details className="panel"><summary>Temporal relationships and conflicts</summary><form onSubmit={e => { e.preventDefault(); setGraphEntity(entity); }}><Field label="Entity"><input required maxLength={200} value={entity} onChange={e => setEntity(e.target.value)} /></Field><Field label="Historical date (optional)"><input type="datetime-local" value={at} onChange={e => setAt(e.target.value)} /></Field><Button type="submit">Explore</Button></form>
      {nodes.length > 0 && <svg role="img" aria-label="Stored entity relationships" viewBox={`0 0 720 ${Math.max(150, nodes.length * 45)}`} style={{ width: "100%", maxHeight: 600 }}>
        {(graph.data?.facts || []).filter(f => nodes.includes(f.subject) && nodes.includes(f.object)).map(f => <g key={f.id}><line x1={nodes.indexOf(f.subject) % 2 ? 520 : 180} y1={nodes.indexOf(f.subject) * 45 + 25} x2={nodes.indexOf(f.object) % 2 ? 520 : 180} y2={nodes.indexOf(f.object) * 45 + 25} stroke="currentColor" /><text x="270" y={(nodes.indexOf(f.subject) + nodes.indexOf(f.object)) * 22.5 + 20} fill="currentColor" fontSize="12">{f.predicate.slice(0, 30)}</text></g>)}
        {nodes.map((n, i) => <g key={n}><rect x={i % 2 ? 520 : 0} y={i * 45 + 5} width="180" height="34" rx="6" fill="var(--surface, #e6eef4)" /><text x={i % 2 ? 530 : 10} y={i * 45 + 27} fill="#172b3a" fontSize="13">{n.slice(0, 23)}</text></g>)}
      </svg>}
      {(graph.data?.facts || []).map(f => <p key={f.id}>{f.subject} → {f.predicate} → {f.object} · {f.state} · {date(f.valid_from)}</p>)}
    </details>
  </section>;
}
