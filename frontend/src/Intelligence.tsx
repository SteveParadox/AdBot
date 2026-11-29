import { useState, type FormEvent } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api, queryApi, type Collection } from './api';
import { Badge, Button, Empty, Field, Pager } from './ui';
import './intelligence.css';

type Status = {enabled: boolean; can_administer: boolean; limitations: string[]};
type Policy = {profile: string; intelligence_profile: string | null; allowed_models: string[]; allowed_tools: string[];
  denied_tools: string[]; local_only: boolean; revoked: boolean; daily_limits: Record<string, number>;
  concurrency: number; cache_enabled: boolean; cache_ttl_seconds: number; [key: string]: unknown};
type PolicyState = {revision: number; policy: Policy};
type Model = {id: string; provider: string; native_model: string; local: boolean; context_tokens: number; capabilities: string[];
  input_microusd_per_token: number | null; output_microusd_per_token: number | null;
  health: {samples: number; success_rate: number; available: boolean}};
type Doc = {id: string; job_id: string; filename: string; status: string; metadata: {chunks?: number; truncated?: boolean}};
type RecordRow = {id: string; name: string; version: number; value: Record<string, unknown>};
type Tool = {name: string; status: string; version: number; read_only: boolean};
type Connection = {id: string; transport: string; approved: boolean; tool_count: number; health: string};
type Trace = {id: string; kind: string; status: string; trace_id: string; task_id: string; model_id: string; metrics: Record<string, number>; created_at: number};
type Budget = {key: string; scope: string; window: number; used: Record<string, number>};
type Retrieval = {mode: string; degraded: string | null; evidence: {id: string; filename: string; page: number; location_kind: string; text: string}[]};
const sections = ['Models & routing', 'Budgets & traces', 'Documents & knowledge', 'Tools & MCP', 'Prompts', 'Policies & cache'] as const;
const routingProfiles = ['economy','balanced','performance','maximum_quality','local_only','cloud_only','custom'];
const readable = (value: string) => value.replaceAll('_', ' ');

export default function Intelligence({token}: {token: string}) {
  const client = useQueryClient();
  const [section, setSection] = useState<typeof sections[number]>('Models & routing');
  const [page, setPage] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [draft, setDraft] = useState<PolicyState | null>(null);
  const [diagnostic, setDiagnostic] = useState<unknown>(null);
  const [question, setQuestion] = useState('');
  const [result, setResult] = useState<Retrieval | null>(null);
  const [traceFilter, setTraceFilter] = useState('');
  const [promptKind, setPromptKind] = useState('classify');
  const [prompt, setPrompt] = useState({name:'', template:'', review_note:'', evaluation_revision:''});
  const [toolSelection, setToolSelection] = useState<string[] | null>(null);
  const status = useQuery({queryKey:['ai-status',token], queryFn:({signal}) => queryApi<Status>('/ai/v1/status',token,signal)});
  const enabled = !!status.data?.enabled;
  const policy = useQuery({queryKey:['ai-policy',token], queryFn:({signal}) => queryApi<PolicyState>('/ai/v1/policy',token,signal), enabled});
  const models = useQuery({queryKey:['ai-models',token], queryFn:({signal}) => queryApi<Collection<Model>>('/ai/v1/models',token,signal), enabled});
  const documents = useQuery({queryKey:['ai-documents',token,page], queryFn:({signal}) => queryApi<Collection<Doc>>('/ai/v1/documents?offset='+page*25+'&limit=25',token,signal),
    enabled:enabled && section==='Documents & knowledge',
    refetchInterval:q => q.state.data?.items.some(d => ['queued','running','paused'].includes(d.status)) ? 2000 : false});
  const traces = useQuery({queryKey:['ai-traces',token,page,traceFilter], queryFn:({signal}) => queryApi<Collection<Trace>>('/ai/v1/events?offset='+page*25+'&limit=25&task_id='+encodeURIComponent(traceFilter),token,signal), enabled:enabled && section==='Budgets & traces'});
  const budgets = useQuery({queryKey:['ai-budgets',token], queryFn:({signal}) => queryApi<Collection<Budget> & {pending_reservations:number; operator_limits:Record<string,number>}>('/ai/v1/budgets',token,signal), enabled:enabled && ['Budgets & traces','Policies & cache'].includes(section)});
  const tools = useQuery({queryKey:['ai-tools',token], queryFn:({signal}) => queryApi<Collection<Tool>>('/ai/v1/tools',token,signal), enabled:enabled && section==='Tools & MCP'});
  const connections = useQuery({queryKey:['ai-mcp',token], queryFn:({signal}) => queryApi<Collection<Connection>>('/ai/v1/mcp',token,signal), enabled:enabled && section==='Tools & MCP'});
  const prompts = useQuery({queryKey:['ai-prompts',token,page], queryFn:({signal}) => queryApi<Collection<RecordRow>>('/ai/v1/records/prompt?offset='+page*25+'&limit=25',token,signal), enabled:enabled && section==='Prompts'});
  const selections = useQuery({queryKey:['ai-prompt-selections',token], queryFn:({signal}) => queryApi<Collection<RecordRow>>('/ai/v1/records/prompt_selection?limit=200',token,signal), enabled:enabled && section==='Prompts'});
  const history = useQuery({queryKey:['ai-policy-history',token,page], queryFn:({signal}) => queryApi<Collection<RecordRow>>('/ai/v1/records/policy?offset='+page*25+'&limit=25',token,signal), enabled:enabled && section==='Policies & cache'});
  const metrics = useQuery({queryKey:['ai-metrics',token], queryFn:({signal}) => queryApi<{sample_size:number; sample_limit:number; counts:Record<string,number>}>('/ai/v1/metrics',token,signal), enabled:enabled && section==='Policies & cache'});
  const profiles = useQuery({queryKey:['ai-profiles',token], queryFn:({signal}) => queryApi<{items:{id:string; ceilings:Record<string,number>}[]}>('/ai/v1/profiles',token,signal), enabled:enabled && section==='Policies & cache'});
  const errors = [status.error,policy.error,models.error,documents.error,traces.error,budgets.error,tools.error,connections.error,prompts.error,selections.error,history.error,metrics.error,profiles.error].filter(Boolean);
  const refresh = () => client.invalidateQueries({predicate:q => String(q.queryKey[0]).startsWith('ai-')});
  const run = async (action:() => Promise<unknown>, message:string) => {
    setBusy(true); setError(''); setNotice('');
    try {await action(); await refresh(); setNotice(message);}
    catch(e) {setError((e as Error).message);}
    finally {setBusy(false);}
  };
  const current = draft || policy.data;
  const update = (patch:Partial<Policy>) => current && setDraft({revision:current.revision,policy:{...current.policy,...patch}});
  const allowedTools = toolSelection || policy.data?.policy.allowed_tools || [];
  const publish = (e:FormEvent) => {
    e.preventDefault();
    void run(async () => {
      const version = Math.max(0,...(prompts.data?.items.filter(p => p.name===prompt.name).map(p => p.version) || []));
      await api('/ai/v1/prompts',token,'POST',{...prompt,expected_version:version});
      setPrompt({name:'',template:'',review_note:'',evaluation_revision:''});
    },'Reviewed prompt version published');
  };
  if(status.isPending) return <p role="status">Loading intelligence configuration…</p>;
  return <section className="intelligence" aria-label="Intelligence administration">
    <div className="intelligence-toolbar"><p>Model-independent inference, knowledge and execution controls.</p><Button variant="outline" disabled={busy} onClick={() => void refresh()}>Refresh</Button></div>
    {(error || errors.length>0) && <div role="alert" className="alert error">{error || errors[0]?.message}<Button variant="ghost" onClick={() => {setError(''); void refresh();}}>Retry</Button></div>}
    {notice && <p role="status" className="alert success">{notice}</p>}
    {!enabled && !status.error && <p role="status" className="alert">AI infrastructure is disabled. The operator can enable it after applying the database migration and configuring model metadata.</p>}
    {enabled && <>
      <div className="intelligence-tabs" role="group" aria-label="Intelligence sections">{sections.map(s => <Button key={s} aria-pressed={s===section} variant={s===section?'default':'outline'} onClick={() => {setSection(s);setPage(0);setDiagnostic(null);}}>{s}</Button>)}</div>
      {section==='Models & routing' && <>
        <h2>Model registry and provider health</h2><p>Capabilities and quality hints are operator declarations. Health is a bounded sample of this workspace’s recent outcomes.</p>
        {models.isPending ? <p role="status">Loading models…</p> : !models.data?.items.length ? <Empty text="No model providers configured."/> :
          <div className="intelligence-table"><table><thead><tr><th>Model</th><th>Capabilities</th><th>Context</th><th>Price per token (µUSD)</th><th>Health</th></tr></thead><tbody>{models.data.items.map(m => <tr key={m.id}><td><strong>{m.id}</strong><small>{m.provider} · {m.native_model} · {m.local?'Local':'Cloud'}</small></td><td>{m.capabilities.join(', ')}</td><td>{m.context_tokens.toLocaleString()}</td><td>{m.input_microusd_per_token===null?'Unpriced: routing blocked':m.input_microusd_per_token+' in / '+m.output_microusd_per_token+' out'}</td><td>{m.health.samples?Math.round(m.health.success_rate*100)+'% success · '+m.health.samples+' outcomes':'No observations'}<small>{m.health.available?'Circuit closed':'Circuit cooling down'}</small></td></tr>)}</tbody></table></div>}
        <Button disabled={busy || !models.data?.total} onClick={() => void run(async () => {setDiagnostic(await api('/ai/v1/routing/diagnose',token,'POST',{kind:'classify',input_tokens:1000,output_tokens:500}));},'Routing explained without inference')}>Explain a routing decision</Button>
        {diagnostic!==null && <pre>{JSON.stringify(diagnostic,null,2)}</pre>}
      </>}
      {section==='Budgets & traces' && <>
        <h2>Shared resource budgets</h2><p>Uncertain provider outcomes retain reservations. Expenditure uses configured prices and is not a provider invoice.</p><p>{budgets.data?.pending_reservations ?? '…'} pending reservations</p>
        {budgets.data?.items.length ? <div className="intelligence-table"><table><thead><tr><th>Scope</th><th>Window</th><th>Charged / reserved resources</th></tr></thead><tbody>{budgets.data.items.map(b => <tr key={b.key}><td>{b.scope}</td><td>{b.window?new Date(b.window*86400000).toISOString().slice(0,10)+' UTC':'Task lifetime'}</td><td>{Object.entries(b.used).map(([k,v]) => <span className="intelligence-value" key={k}>{readable(k)}: {v.toLocaleString()}</span>)}</td></tr>)}</tbody></table></div> : <Empty text="No resources have been reserved."/>}
        <h2>Execution traces</h2><Field label="Filter by task ID"><input value={traceFilter} onChange={e => {setTraceFilter(e.target.value);setPage(0);}}/></Field>
        {traces.isPending ? <p role="status">Loading traces…</p> : !traces.data?.items.length ? <Empty text="No execution traces in this view."/> :
          <div className="intelligence-table"><table><thead><tr><th>Time</th><th>Operation</th><th>Result</th><th>Correlation</th><th>Measurements</th></tr></thead><tbody>{traces.data.items.map(t => <tr key={t.id}><td>{new Date(t.created_at*1000).toLocaleString()}</td><td>{t.kind}<small>{t.model_id}</small></td><td><Badge status={t.status}/></td><td><small>{t.trace_id}<br/>{t.task_id}</small></td><td>{Object.entries(t.metrics).map(([k,v]) => <span className="intelligence-value" key={k}>{readable(k)}: {v}</span>)}</td></tr>)}</tbody></table></div>}
        <Pager page={page} total={traces.data?.total || 0} setPage={setPage}/>
      </>}
      {section==='Documents & knowledge' && <>
        <h2>Document ingestion and knowledge index</h2><p>Native workers process uploads. Citations distinguish physical PDF pages from sheets, slides and logical sections. Images and scanned documents require an optional OCR adapter.</p>
        <Field label="Upload a document (up to 8 MB)"><input type="file" disabled={busy} accept=".pdf,.docx,.xlsx,.pptx,.csv,.html,.md,.json,.xml,.txt,.png,.jpg,.jpeg,.webp,.tiff" onChange={e => {
          const file=e.target.files?.[0]; if(!file) return;
          void run(async () => {
            if(file.size>8000000) throw new Error('Document exceeds the 8 MB upload limit');
            const response=await fetch('/api/ai/v1/documents?filename='+encodeURIComponent(file.name),{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/octet-stream'},body:file});
            const data=await response.json(); if(!response.ok) throw new Error(typeof data.detail==='string'?data.detail:'Document upload failed');
          },'Document queued for ingestion'); e.target.value='';
        }}/></Field>
        {documents.isPending ? <p role="status">Loading documents…</p> : !documents.data?.items.length ? <Empty text="Upload a document to build this workspace’s knowledge index."/> :
          <div className="intelligence-table"><table><thead><tr><th>Document</th><th>Status</th><th>Passages</th><th>Coverage</th><th>Action</th></tr></thead><tbody>{documents.data.items.map(d => <tr key={d.id}><td>{d.filename}<small>{d.job_id}</small></td><td><Badge status={d.status}/></td><td>{d.metadata.chunks ?? '—'}</td><td>{d.metadata.truncated?'Extraction limited':d.status==='completed'?'Within parser bounds':'Pending'}</td><td><Button variant="destructive" disabled={busy} onClick={() => void run(() => api('/ai/v1/documents/'+d.id,token,'DELETE'),'Document and indexed passages deleted')}>Delete</Button></td></tr>)}</tbody></table></div>}
        <Pager page={page} total={documents.data?.total || 0} setPage={setPage}/>
        <h2>Search across documents</h2><form onSubmit={e => {e.preventDefault();void run(async () => {setResult(await api<Retrieval>('/ai/v1/retrieval',token,'POST',{query:question}));},'Source passages retrieved');}}>
          <Field label="Question"><input required minLength={2} maxLength={1400} value={question} onChange={e => setQuestion(e.target.value)}/></Field><Button type="submit" disabled={busy}>Retrieve evidence</Button>
        </form>
        {result && <><p>{result.mode} retrieval{result.degraded?' · Embeddings unavailable; lexical results shown':''}. These are source excerpts, not independently verified synthesis.</p>{result.evidence.length?result.evidence.map(r => <article className="intelligence-evidence" key={r.id}><strong>{r.filename} · {r.location_kind} {r.page}</strong><small>{r.id}</small><blockquote>{r.text}</blockquote></article>):<Empty text="No matching passages found within the index search bounds."/>}</>}
      </>}
      {section==='Tools & MCP' && <>
        <h2>Tool registry and permissions</h2><p>Native browser and research tools retain their existing controllers. Discovery does not authorize tools.</p>
        {tools.isPending?<p role="status">Loading tools…</p>:tools.data?.items.map(t => <label className="intelligence-tool" key={t.name}><input type="checkbox" disabled={!status.data?.can_administer || !t.name.startsWith('mcp/')} checked={allowedTools.includes(t.name)} onChange={e => setToolSelection(e.target.checked?[...allowedTools,t.name]:allowedTools.filter(n => n!==t.name))}/><span>{t.name}<small>v{t.version} · {readable(t.status)} · {t.read_only?'Read only':'Controller policy'}</small></span></label>)}
        <Button disabled={busy || !status.data?.can_administer || !policy.data || toolSelection===null} onClick={() => void run(async () => {await api('/ai/v1/policy',token,'PUT',{expected_revision:policy.data!.revision,policy:{...policy.data!.policy,allowed_tools:allowedTools}});setToolSelection(null);},'Tool permissions updated')}>Save tool permissions</Button>
        <h2>MCP connections</h2>{!connections.data?.items.length?<Empty text="No operator-approved MCP connections configured."/>:connections.data.items.map(c => <article className="intelligence-evidence" key={c.id}><strong>{c.id}</strong><p>{c.transport} · {c.tool_count} pinned tools · {readable(c.health)}</p><Button disabled={busy || !status.data?.can_administer || !c.approved} onClick={() => void run(async () => {const d=await api<{tools:unknown[];resources:unknown[];prompts:unknown[]}>('/ai/v1/mcp/'+c.id+'/discover',token,'POST',{});setDiagnostic({tools:d.tools.length,resources:d.resources.length,prompts:d.prompts.length});},'Discovery completed; no tools were automatically approved')}>Check connection and discover</Button></article>)}
        {diagnostic!==null && <pre>{JSON.stringify(diagnostic,null,2)}</pre>}
      </>}
      {section==='Prompts' && <>
        <h2>Reviewed prompt versions</h2><p>Immutable overlays extend native instructions. Select an older version to roll back. Publication records a human review; independent evaluation integration remains pending.</p>
        {status.data?.can_administer && <form onSubmit={publish}><div className="intelligence-grid"><Field label="Prompt name"><input required pattern="[a-zA-Z0-9_-]{1,80}" value={prompt.name} onChange={e => setPrompt({...prompt,name:e.target.value})}/></Field><Field label="Evaluation revision"><input required value={prompt.evaluation_revision} onChange={e => setPrompt({...prompt,evaluation_revision:e.target.value})}/></Field></div><Field label="Reviewed task guidance"><textarea required maxLength={12000} value={prompt.template} onChange={e => setPrompt({...prompt,template:e.target.value})}/></Field><Field label="Review note"><input required minLength={8} value={prompt.review_note} onChange={e => setPrompt({...prompt,review_note:e.target.value})}/></Field><Button type="submit" disabled={busy}>Publish reviewed version</Button></form>}
        <Field label="Task purpose for selection"><select value={promptKind} onChange={e => setPromptKind(e.target.value)}>{['classify','route','plan','decide','verify','synthesize','research_plan','research_synthesis','research_verify'].map(k => <option key={k}>{k}</option>)}</select></Field>
        {prompts.isPending?<p role="status">Loading prompt versions…</p>:!prompts.data?.items.length?<Empty text="No reviewed prompts have been published."/>:prompts.data.items.map(p => <article className="intelligence-evidence" key={p.id}><strong>{p.name} · v{p.version}</strong><p>Evaluation: {String(p.value.evaluation_revision || '')}</p><details><summary>Template and review</summary><pre>{String(p.value.template)}</pre><p>{String(p.value.review_note)}</p></details><Button disabled={busy || !status.data?.can_administer} onClick={() => void run(() => api('/ai/v1/prompts/select',token,'POST',{kind:promptKind,prompt_name:p.name,prompt_version:p.version,expected_version:Math.max(0,...(selections.data?.items.filter(s => s.name===promptKind).map(s => s.version) || []))}),'Prompt selection updated')}>Select for {promptKind}</Button></article>)}
        <Pager page={page} total={prompts.data?.total || 0} setPage={setPage}/>
      </>}
      {section==='Policies & cache' && <>
        <h2>Routing policy and resource ceilings</h2>{current && <form onSubmit={e => {e.preventDefault();void run(async () => {await api('/ai/v1/policy',token,'PUT',{expected_revision:current.revision,policy:current.policy});setDraft(null);},'Versioned policy saved');}}>
          <p>Configuration revision {current.revision}. Changes are validated and audited server-side.</p>
          <div className="intelligence-grid"><Field label="Routing profile"><select disabled={!status.data?.can_administer} value={current.policy.profile} onChange={e => update({profile:e.target.value})}>{routingProfiles.map(p => <option key={p} value={p}>{readable(p)}</option>)}</select></Field>
          <Field label="Task resource profile"><select disabled={!status.data?.can_administer} value={current.policy.intelligence_profile || ''} onChange={e => update({intelligence_profile:e.target.value || null})}><option value="">Use operator/workspace ceilings</option>{profiles.data?.items.map(p => <option key={p.id} value={p.id}>{readable(p.id)}</option>)}</select></Field>
          <Field label="Concurrent model/tool operations"><input disabled={!status.data?.can_administer} type="number" min={1} max={64} value={current.policy.concurrency} onChange={e => update({concurrency:Number(e.target.value)})}/></Field>
          <Field label="Cache TTL (seconds)"><input disabled={!status.data?.can_administer} type="number" min={0} max={3600} value={current.policy.cache_ttl_seconds} onChange={e => update({cache_ttl_seconds:Number(e.target.value)})}/></Field></div>
          <label className="intelligence-tool"><input disabled={!status.data?.can_administer} type="checkbox" checked={current.policy.local_only} onChange={e => update({local_only:e.target.checked})}/>Keep inference on local providers</label>
          <label className="intelligence-tool"><input disabled={!status.data?.can_administer} type="checkbox" checked={current.policy.cache_enabled} onChange={e => update({cache_enabled:e.target.checked})}/>Enable exact query and document caches</label>
          <p>Permitted models (empty selection permits all eligible configured models)</p>{models.data?.items.map(m => <label className="intelligence-tool" key={m.id}><input disabled={!status.data?.can_administer} type="checkbox" checked={current.policy.allowed_models.includes(m.id)} onChange={e => update({allowed_models:e.target.checked?[...current.policy.allowed_models,m.id]:current.policy.allowed_models.filter(n => n!==m.id)})}/>{m.id}</label>)}
          <h2>Daily workspace limits</h2><p>Blank uses the operator ceiling; zero prevents use. 1,000,000 µUSD = US$1. Profiles never grant new permissions.</p><div className="intelligence-grid">{Object.entries(budgets.data?.operator_limits || {}).map(([dimension,ceiling]) => <Field key={dimension} label={readable(dimension)}><input disabled={!status.data?.can_administer} type="number" min={0} max={ceiling} placeholder={'Operator ceiling: '+ceiling} value={current.policy.daily_limits[dimension] ?? ''} onChange={e => {const limits={...current.policy.daily_limits};if(e.target.value==='')delete limits[dimension];else limits[dimension]=Number(e.target.value);update({daily_limits:limits});}}/></Field>)}</div>
          <Button type="submit" disabled={busy || !status.data?.can_administer || !draft}>Save policy</Button>
        </form>}
        <h2>Cache performance</h2><p>Exact caches use current authorization epochs. Semantic answer caching is disabled. Recent sample: {metrics.data?.sample_size ?? '…'} / {metrics.data?.sample_limit ?? 1000} events.</p>
        {metrics.data && <div className="intelligence-table"><table><thead><tr><th>Event</th><th>Count</th></tr></thead><tbody>{Object.entries(metrics.data.counts).map(([k,v]) => <tr key={k}><td>{readable(k)}</td><td>{v}</td></tr>)}</tbody></table></div>}
        <Button variant="outline" disabled={busy || !status.data?.can_administer} onClick={() => void run(() => api('/ai/v1/cache/invalidate',token,'POST',{}),'Workspace cache invalidated')}>Invalidate workspace cache</Button>
        <h2>Configuration audit history</h2>{history.data?.items.length?history.data.items.map(r => <details key={r.id}><summary>Workspace policy · revision {r.version}</summary><pre>{JSON.stringify(r.value,null,2)}</pre></details>):<Empty text="No policy changes recorded."/>}<Pager page={page} total={history.data?.total || 0} setPage={setPage}/>
      </>}
    </>}
  </section>;
}
