import { SkillRegistry } from "./SkillRegistry";
import { Experience } from "./Experience";
import { DecisionRecord } from "./DecisionRecord";
import { AgentResults, type AgentResult } from "./AgentResults";
import { AgentResources, type Resources } from "./AgentResources";
import { confirmed, objectiveOutcome, type Assessment } from "./taskAssessment";
import { displayedSource, displayText, sourceLink, units } from "./agentDisplay";
import { useJobEvents } from "./useJobEvents";
import { JobFailure } from "./JobFailure";
import { JobPauseControl } from "./JobPauseControl";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { BrainCircuit, Play, ArrowLeft, RefreshCw, LoaderCircle } from "lucide-react";
import { ApiError, queryApi,
  api,
  type Collection,
  type Job,
  type Website,
} from "./api";
import { Badge, Button, Empty, Field, Pager } from "./ui";
import { AgentPlan, type Planning } from "./AgentPlan";
import { matchesRequest, safeToQuote } from "./EvaluatorDetails";
import { SemanticTrace, SemanticObservation, type SemanticObservationData, type SemanticAction, type SemanticInteraction } from "./SemanticTrace";

type Run = (
  action: () => Promise<unknown>,
  success?: () => void,
) => Promise<void>;
type MemorySummary = {
  id: string; objective: string;
  content?: {summary?: string; claims?: {text: string}[]; evidence?: {id: string}[]};
};
type Task = Job & Resources & {
  planning?: Planning;
  objective: string;
  execution?: { assessment?: Assessment; strategy: string; unique_records: number; matched_records: number; advertised_total: number | null;
    directory_pages: number; prevented_repetitions: number; evidence_count: number; recovery_actions?: number;
    entity?: string | null; collection_kind?: string | null;
    verified_evidence_count?: number; requirement_coverage?: Record<string, boolean>;
    provider?: string; page_relevance?: { category?: string }; phase?: string };
  mode: string;
  result: AgentResult;
  pending_step_id: number | null;
};
type Step = {
  id: number;
  number: number;
  status: string;
  approved?: boolean | null;
  observation: SemanticObservationData & {
    url: string;
    screenshot_path: string | null;
    tab_id?: string;
    tabs?: { tab_id: string; url: string; purpose: string }[];
    elements?: { element_id: string; name: string; role: string }[];
  };
  decision: {
    decision?: string;
    reason?: string;
    text?: string;
    url?: string;
    subtask_id?: string;
    checked?: boolean;
    option?: string;
    slider_value?: number;
    tab_id?: string;
    key?: string;
    expected_result?: string;
    target?: { element_id: string };
  };
  outcome: {
    live_observation?: Step["observation"];
    url_changed?: boolean;
    content_changed?: boolean | null;
    semantic?: SemanticAction;
    trace?: { phase: string; started_at?: number; duration_ms?: number; status?: string }[];
    interaction?: SemanticInteraction & { changed: boolean; scroll?: {y: number; height: number} | null };
    [key: string]: unknown;
  };
};
export function InteractionOutcome({ interaction }: { interaction: Step["outcome"]["interaction"] }) {
  if (!interaction) return null;
  const y = interaction.scroll?.y;
  return <p className="hint">
    UI outcome: {interaction.verified ? "verified" : "no confirmed change"}
    {" · "}{displayText(interaction.verification)}
    {typeof y === "number" && Number.isFinite(y) && <>{" · Scroll "}{y}px</>}
  </p>;
}
type Config = {
  adaptive_intelligence?: boolean;
  adaptive_advice?: boolean;
  adaptive_learning?: boolean;
  adaptive_experience?: boolean;
  provider: string;
  model: string;
  fallback_provider: string;
  fallback_model: string | null;
  configured: boolean;
  max_steps: number;
  max_tokens: number;
  memory_enabled: boolean;
  visual_reasoning: boolean;
  session_persistence: boolean;
  max_tabs: number;
  max_concurrency: number;
  max_agent_browser_concurrency?: number;
  default_target_max_pages?: number;
  default_target_max_duration_seconds?: number;
  max_request_chars?: number;
  max_output_tokens?: number;
  collection_max_rows?: number;
  classification_max_calls?: number;
  max_evidence_records?: number;
  ollama_context_tokens?: number;
  model_timeout_seconds?: number;
  primary_fallback_timeout_seconds?: number;
};
type Metrics = {
  tasks: number;
  success_rate: number | null;
  average_steps: number;
  tokens: number;
  average_model_latency_ms: number;
  statuses: Record<string, number>;
};
const finished = (status: string) =>
  ["completed", "failed", "cancelled"].includes(status);

// Preview and submission must discard every incompatible option, including
// values the user entered before switching to the read-only path.
type Experience = "record" | "consult" | "";
export function inventoryOptions(revisionOf: string | null, advice = false, learning = false, intent: Experience = "") {
  const experience = learning && !advice && intent;
  return {
    adaptive: true, ...(learning && {adaptive_learning: true}), ...(advice && {adaptive_advice: true}), ...(revisionOf && {revision_of: revisionOf}),
    dataset_id: null, dataset_query: null, output_format: "answer",
    ...(experience && {adaptive_experience: experience}),
    memory_enabled: Boolean(experience), visual_reasoning: false, session_persistence: false,
    allow_form_input: false, allow_search_input: false, approved_post_search: [], allow_downloads: false,
  };
}

function inventorySite(sites: Website[], id: string) {
  return sites.some(site => site.id === id && !site.configuration.extraction_dataset_id);
}

export function DecisionStatus({ status, decision, verified }: {
  status: string;
  decision?: Step["decision"];
  verified?: boolean;
}) {
  if (status === "completed") return <p className="hint"><strong>Completed</strong>{verified && " · Result verified"}</p>;
  if (status === "unverified") return <p className="hint"><strong>Unverified</strong> · Historical source type was not verified</p>;
  if (status === "failed") return <p className="hint"><strong>Failed</strong></p>;
  if (status === "cancelled") return <p className="hint"><strong>Cancelled</strong></p>;
  if (status === "queued") return <p className="hint"><strong>Queued</strong> · Waiting for the worker</p>;
  if (status === "paused") return <p className="hint"><strong>Paused</strong></p>;
  if (status === "waiting_user") return <p className="hint"><strong>Waiting for your review</strong></p>;
  return <>
    <p className="hint"><strong>{decision?.decision || "Observing"}</strong>{decision?.reason && ` · ${displayText(decision.reason)}`}</p>
    {decision?.expected_result && <p>{displayText(decision.expected_result)}</p>}
  </>;
}

export function PageChanges({ url, content }: { url?: boolean; content?: boolean | null }) {
  if (typeof url !== "boolean" && typeof content !== "boolean") return null;
  return <p className="hint">
    {typeof url === "boolean" && (url ? "URL changed" : "URL unchanged")}
    {typeof url === "boolean" && " · "}
    {typeof content === "boolean" ? (content ? "Page content changed" : "Page content unchanged") : "Content change not measured"}
  </p>;
}

export function BrowserPreview({ capture, token, status, directory }: {
  capture?: string | null; token: string; status: string; directory?: boolean;
}) {
  if (capture) return <PreviewImage key={capture} capture={capture} token={token} />;
  return <Empty text={finished(status) ? "No browser capture was recorded for this run." :
    directory ? "The browser preview is captured when collection finishes." : "Waiting for a browser capture."} />;
}

function PreviewImage({ capture, token }: { capture: string; token: string }) {
  const [image, setImage] = useState<string>();
  const [unavailable, setUnavailable] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    let blobUrl: string | undefined;
    fetch("/api/artifacts/" + encodeURIComponent(capture), {
      headers: { Authorization: "Bearer " + token },
      signal: controller.signal, redirect: "error",
    })
      .then((r) => {
        if (!r.ok) throw new Error("Preview unavailable");
        return r.blob();
      })
      .then((blob) => {
        if (controller.signal.aborted) return;
        blobUrl = URL.createObjectURL(blob);
        setImage(blobUrl);
      })
      .catch(() => { if (!controller.signal.aborted) setUnavailable(true); });
    return () => {
      controller.abort();
      if (blobUrl) URL.revokeObjectURL(blobUrl);
    };
  }, [capture, token]);
  if (unavailable) return <Empty text="The browser capture is unavailable or has expired." />;
  if (!image) return <Empty text="Loading browser capture…" />;
  return <img className="agent-preview" src={image} alt="Current agent browser page" onError={() => setUnavailable(true)} />;
}

export default function AgentPanel({
  token,
  sites,
  run,
  busy,
}: {
  token: string;
  sites: Website[];
  run: Run;
  busy: boolean;
}) {
  const [selected, setSelected] = useState<string | null>(null),
    [page, setPage] = useState(0);
  const returnTo = useRef<string | null>(null);
  useEffect(() => {
    if (selected || !returnTo.current) return;
    document.getElementById("inspect-" + returnTo.current)?.focus();
    returnTo.current = null;
  }, [selected]);
  const [website, setWebsite] = useState(""),
    [url, setUrl] = useState(""),
    [objective, setObjective] = useState("");
  const [criteria, setCriteria] = useState(""),
    [mode, setMode] = useState("supervised"),
    [maxSteps, setMaxSteps] = useState(500),
    [tokenLimit, setTokenLimit] = useState("");
  const [formInput, setFormInput] = useState(false),
    [authorized, setAuthorized] = useState(false),
    [memory, setMemory] = useState(true),
    [vision, setVision] = useState(true),
    [persist, setPersist] = useState(true);
  const [downloads, setDownloads] = useState(true);
  const [readSearch, setReadSearch] = useState(true);
  const [postSearchUrl, setPostSearchUrl] = useState("");
  const [postSearchField, setPostSearchField] = useState("q");
  const [postSearchVerified, setPostSearchVerified] = useState(false);
  const approvedPostSearch = mode === "autonomous" && readSearch && postSearchVerified && postSearchUrl.trim()
    ? [{ url: postSearchUrl.trim(), query_field: postSearchField.trim(), verified_read_only: true }] : [];
  const [priority, setPriority] = useState(0);
  const [dependency, setDependency] = useState("");
  const [dataset, setDataset] = useState("");
  const [datasetQuery, setDatasetQuery] = useState("{}");
  const [outputFormat, setOutputFormat] = useState("");
  const [preview, setPreview] = useState<{plan: Planning; scope: string} | null>(null);
  const [adaptive, setAdaptive] = useState(false);
  const [advice, setAdvice] = useState(false);
  const [learning, setLearning] = useState(false);
  const [experience, setExperience] = useState<Experience>("");
  const [revisionOf, setRevisionOf] = useState<string | null>(null);
  const objectiveField = useRef<HTMLTextAreaElement>(null);
  const formRevision = useRef(0);
  function invalidatePreview() {
    formRevision.current++;
    setPreview(null);
  }
  // Keep the target and request key when a task response is lost. Any
  // deliberate change to the mounted form starts a new submission.
  const submission = useRef<{revision: number; key: string; target: string} | null>(null);
  const datasets = useQuery({
    queryKey: ["extraction", token, "datasets"],
    queryFn: ({signal}) => queryApi<Collection<{ id: string; name: string; website_id: string }>>("/extraction/datasets", token, signal),
    enabled: Boolean(website) && !adaptive,
  });
  const config = useQuery({
    queryKey: ["agent-config", token],
    queryFn: ({signal}) => queryApi<Config>("/agent/config", token, signal),
  });
  const adaptiveAvailable = config.data?.adaptive_intelligence === true && !config.error;
  const unavailable = adaptive && (!adaptiveAvailable || !inventorySite(sites, website));
  // A target or policy can change while the request is pending without a form event.
  const previewScope = JSON.stringify([sites.find(site => site.id === website), config.data]);
  const taskOptions = () => ({
    objective, success_criteria: criteria.split("\n").filter(s => s.trim()), mode,
    max_steps: Math.min(maxSteps, config.data?.max_steps ?? 500),
    ...(tokenLimit && {max_tokens: Number(tokenLimit)}),
    ...(adaptive ? inventoryOptions(revisionOf, advice && config.data?.adaptive_advice === true,
      learning && config.data?.adaptive_learning === true, config.data?.adaptive_experience ? experience : "") : {
      memory_enabled: memory && Boolean(config.data?.memory_enabled),
      visual_reasoning: vision && Boolean(config.data?.visual_reasoning),
      session_persistence: persist && Boolean(config.data?.session_persistence),
      allow_form_input: formInput, allow_search_input: readSearch,
      approved_post_search: approvedPostSearch,
      allow_downloads: downloads, dataset_id: dataset || null, output_format: outputFormat || null,
      dataset_query: datasetQuery.trim() === "{}" ? null : JSON.parse(datasetQuery),
    }),
  });
  const metrics = useQuery({
    queryKey: ["agent-metrics", token],
    queryFn: ({signal}) => queryApi<Metrics>("/agent/metrics", token, signal),
  });
  useEffect(() => {
    if (config.data) setMaxSteps((n) => Math.min(n, config.data!.max_steps));
  }, [config.data?.max_steps]);
  const tasks = useQuery({
    queryKey: ["agent-tasks", token, page],
    queryFn: ({signal}) =>
      queryApi<Collection<Task>>(`/agent/tasks?limit=25&offset=${page * 25}`, token, signal),
  });
  const memories = useQuery({
    queryKey: ["agent-memories", token],
    queryFn: ({signal}) =>
      queryApi<Collection<MemorySummary>>(
        "/agent/memories",
        token, signal,
      ),
  });
  function revisionButton(task: Task) {
    const spec = task.planning?.specification;
    const definition = spec?.evaluator;
    if (!adaptiveAvailable || !finished(task.status) || !inventorySite(sites, task.website_id)
        || !spec?.adaptive || definition?.version !== 1 || definition.revision >= 32
        || definition.instruction !== task.objective || !safeToQuote(definition)) return null;
    const {criteria} = definition;
    const implicit = criteria.length === 1 && criteria[0] === task.objective;
    if (!implicit && criteria.some(text => /[\n\r]/.test(text))) return null;
    return <Button variant="outline" disabled={busy} onClick={() => {
      invalidatePreview();
      setRevisionOf(task.id);
      setAdaptive(true);
      setAdvice(false); setLearning(false); setExperience("");
      setWebsite(task.website_id);
      setAuthorized(false);
      setFormInput(false);
      setPostSearchVerified(false);
      setDataset("");
      setDependency("");
      setPriority(0);
      setObjective(task.objective);
      setCriteria(implicit ? "" : criteria.join("\n"));
      objectiveField.current?.focus();
    }}>Revise objective</Button>;
  }
  function submit(e: FormEvent) {
    e.preventDefault();
    if (busy || unavailable) return;
    run(async () => {
      const options = taskOptions();
      if (submission.current?.revision !== formRevision.current)
        submission.current = {revision: formRevision.current, key: crypto.randomUUID(), target: website};
      const attempt = submission.current;
      let identifier = attempt.target;
      if (!identifier) {
        const parsed = new URL(url);
        const site = await api<Website>("/websites", token, "POST", {
          name: parsed.hostname,
          base_url: url,
          allowed_domains: [parsed.hostname],
          authorized,
          configuration: {
            max_pages: config.data?.default_target_max_pages ?? 30,
            max_duration_seconds: config.data?.default_target_max_duration_seconds ?? 900,
            screenshots: true,
            delay_seconds: 1,
          },
        });
        attempt.target = identifier = site.id;
      }
      const result = await api<Task>(
        "/agent/tasks",
        token,
        "POST",
        {
          ...options,
          website_id: identifier,
          priority,
          depends_on: dependency || null,
        },
        { "Idempotency-Key": attempt.key },
      );
      submission.current = null;
      if (attempt.revision === formRevision.current) {
        invalidatePreview();
        setAdvice(false); setLearning(false); setExperience("");
        setAuthorized(false);
        setPostSearchVerified(false);
      }
      setSelected(result.id);
    });
  }
  if (selected)
    return (
      <AgentDetail
        id={selected}
        sites={sites}
        token={token}
        run={run}
        busy={busy}
        back={() => setSelected(null)}
      />
    );
  return (
    <>
      <section className="panel form-panel">
        <div className="panel-heading">
          <div>
            <h2>
              <BrainCircuit size={18} /> Goal-driven browser agent
            </h2>
            <p>
              Give the browser an objective. Follow its observations, decisions,
              and evidence.
            </p>
          </div>
          <Badge status={config.data?.configured ? "enabled" : "disabled"} />
        </div>
        {config.error && (
          <p role="alert" className="error">
            {config.error.message}
          </p>
        )}
        <details className="provider-settings">
          <summary>Model and provider settings</summary>
          <p>
            Provider: <strong>{config.data?.provider || "Loading"}</strong> ·
            Model: <strong>{displayText(config.data?.model) || "Not configured"}</strong>
          </p>
          {config.data?.fallback_model && (
            <p>
              Fallback: <strong>{config.data.fallback_provider}</strong> ·
              Model: <strong>{displayText(config.data.fallback_model)}</strong>
            </p>
          )}
          <p className="hint">
            Configure ADBOT_AI_PROVIDER, ADBOT_AI_MODEL and the provider key in
            the server .env, then restart the API and worker. Groq uses
            ADBOT_GROQ_BASE_URL and ADBOT_GROQ_API_KEY. Secrets stay on the
            server.
          </p>
          <p className="hint">
            Limits: {config.data?.max_steps} steps,{" "}
            {config.data?.max_tokens.toLocaleString()} tokens,{" "}
            {config.data?.max_tabs} tabs, {config.data?.max_agent_browser_concurrency ?? config.data?.max_concurrency}{" "}
            configured concurrent agent/browser jobs (actual availability depends on resources).
          </p>
          <p className="hint">
            New targets: {config.data?.default_target_max_pages ?? 30} pages,{" "}
            {(config.data?.default_target_max_duration_seconds ?? 900) / 60} minutes. Existing targets keep their own configured limits.
            {" "}Model request: {config.data?.max_request_chars?.toLocaleString() ?? "server default"} characters; output: {config.data?.max_output_tokens?.toLocaleString() ?? "server default"} tokens.
            {" "}Collection: {config.data?.collection_max_rows?.toLocaleString() ?? "server default"} rows, {config.data?.classification_max_calls ?? "server default"} classification batches.
            {" "}Evidence: {config.data?.max_evidence_records ?? "server default"} records. Model timeout: {config.data?.model_timeout_seconds ?? "server default"} seconds; failover timeout: {config.data?.primary_fallback_timeout_seconds ?? "server default"} seconds.
          </p>
        </details>
        {!config.data?.configured && (
          <div role="status" className="alert error">
            The AI provider is disabled. Visible directory and table collection can run with supported objectives.
          </div>
        )}
        <form onSubmit={submit} onChange={invalidatePreview}>
          {(adaptiveAvailable || adaptive) && <label className="check">
            <input type="checkbox" checked={adaptive} onChange={event => {
              setAdaptive(event.target.checked);
              setAdvice(false); setLearning(false); setExperience("");
              setRevisionOf(null);
              setAuthorized(false);
              setFormInput(false);
              setPostSearchVerified(false);
            }} />
            Use adaptive inventory (experimental, read-only)
          </label>}
          {adaptive && <>
            <p className="hint">This mode returns a cited answer from a saved target. Forms, site search,
              downloads, dataset writes, visual reasoning, saved sessions and general memory recall are off.</p>
            {config.data?.adaptive_learning && !unavailable && <label className="check">
              <input type="checkbox" checked={learning} onChange={event => {
                setLearning(event.target.checked); setExperience("");
              }}/>
              Prioritize reads using measurements verified in this task. Sampling for large inventories
              with numeric filters uses your page budget and can miss useful records.
            </label>}
            {config.data?.adaptive_experience && !unavailable && learning && !advice && <>
              <label>Reviewed reading strategies
                <select value={experience} onChange={event => setExperience(event.target.value as Experience)}>
                  <option value="">Off for this task</option>
                  <option value="record">Save this task’s comparison for review</option>
                  <option value="consult">Try a reviewed strategy from this site</option>
                </select>
              </label>
              <p className="hint">For 12–32 linked records with numeric filters. Saving keeps counts and
                a reference to a verified complete inventory for up to seven days. Review candidates in Skills.
                Trying a strategy can change up to three choices for a quantity request. It saves no examples.
                A poor suggestion can cost a page. Every answer needs new evidence.</p>
            </>}
            {config.data?.adaptive_advice && !unavailable && <label className="check">
              <input type="checkbox" checked={advice} onChange={event => {
                setAdvice(event.target.checked); setExperience("");
              }}/>
              Allow the local model to see the request and observed descriptions to prioritize
              detail reads when capacity is limited. Every result still needs evidence.
            </label>}
            {revisionOf && <div className="agent-progress">
              <p>Revising task <bdi>{displayText(revisionOf)}</bdi>. Supply the full replacement objective and criteria.
                The previous task stays unchanged. Evidence and approvals do not carry over.</p>
              <Button variant="outline" onClick={() => {
                invalidatePreview();
                setRevisionOf(null);
                setAdvice(false); setLearning(false); setExperience("");
              }}>Start a separate objective</Button>
            </div>}
            {unavailable && <p role="status" className="hint">{!adaptiveAvailable
              ? "Adaptive inventory is unavailable. The task cannot start in this mode."
              : "Choose a saved target without a default extraction dataset."}</p>}
          </>}
          <Field label="Natural-language objective">
            <textarea
              ref={objectiveField}
              required
              minLength={8}
              maxLength={4000}
              value={objective}
              onChange={(e) => setObjective(e.target.value)}
              placeholder={adaptive ? "Describe what qualifies, how many results you need and which fields to return."
                : "Find three recent AI articles and summarize their main findings with source quotes."}
            />
          </Field>
          <div className="form-grid">
            <Field label="Agent target">
              <select
                value={website}
                disabled={!!revisionOf}
                onChange={(e) => { setWebsite(e.target.value); setDataset(""); setAdvice(false); setLearning(false); setExperience(""); setAuthorized(false); setPostSearchVerified(false); }}
              >
                <option value="">{adaptive ? "Choose a saved target" : "Register a new URL"}</option>
                {sites.map((s) => (
                  <option value={s.id} key={s.id} disabled={adaptive && !!s.configuration.extraction_dataset_id}>
                    {s.name}
                  </option>
                ))}
              </select>
            </Field>
            {!website && !adaptive && (
              <Field label="Task starting URL">
                <input
                  type="url"
                  required
                  placeholder="https://example.com/"
                  value={url}
                  onChange={(e) => { setUrl(e.target.value); setAuthorized(false); setPostSearchVerified(false); }}
                />
              </Field>
            )}
            <Field label="Autonomy mode">
              <select value={mode} onChange={(e) => setMode(e.target.value)}>
                <option value="supervised">
                  Supervised — live progress and intervention
                </option>
                <option value="autonomous">
                  {adaptive ? "Autonomous · read-only" : "Autonomous — clicks and browsing"}
                </option>
                <option value="assisted">
                  {adaptive ? "Assisted · read-only" : "Assisted — review other actions; autonomous clicks"}
                </option>
              </select>
            </Field>
            <Field label="Maximum agent steps">
              <input
                type="number"
                min={1}
                required
                max={Math.min(config.data?.max_steps || 500, 500)}
                value={maxSteps}
                onChange={(e) => setMaxSteps(+e.target.value)}
              />
            </Field>
            <Field label="Maximum model tokens (optional)">
              <input type="number" min={2000} max={Math.min(config.data?.max_tokens ?? 1000000, 1000000)}
                placeholder={config.data ? "Server limit " + config.data.max_tokens.toLocaleString() : "Server limit"}
                value={tokenLimit} onChange={e => setTokenLimit(e.target.value)} />
            </Field>
            <p className="hint">Leave the token limit blank to use the server limit. Budgets apply to the entire task, including retries. A worker can reduce them.</p>
          </div>
          <Field label="Success criteria (optional, one per line)">
            <textarea
              maxLength={10000}
              value={criteria}
              onChange={(e) => setCriteria(e.target.value)}
              placeholder={adaptive ? "Additional requirements or evidence to verify"
                : "Find three relevant articles\nInclude source citations for each finding"}
            />
          </Field>
          <details className="agent-advanced">
            <summary>{adaptive ? "Priority and dependencies" : "Dataset output, priority and dependencies"}</summary>
            <div className="form-grid">
            <Field label="Agent priority (-10 to 10)"><input type="number" min={-10} max={10} value={priority} onChange={e=>setPriority(+e.target.value)} /></Field>
            <Field label="Required successful job ID (optional)"><input maxLength={36} value={dependency} onChange={e=>setDependency(e.target.value)} /></Field>
            {!adaptive && <>
            <Field label="Dataset filters, sort and limit (JSON)">
              <textarea value={datasetQuery} onChange={e => setDatasetQuery(e.target.value)} />
            </Field>
            <p className="hint">For the cheapest ten captured products, use {'{"sort":[{"field":"price","direction":"asc"}],"limit":10}'}. Applies to captured records.</p>
            <Field label="Structured extraction dataset">
              <select value={dataset} onChange={e => { setDataset(e.target.value); setPreview(null); }}>
                <option value="">Use target default (if configured)</option>
                {datasets.data?.items.filter(d => d.website_id === website).map(d => <option key={d.id} value={d.id}>{d.name}</option>)}
              </select>
            </Field>
            <Field label="Output format">
              <select value={outputFormat} onChange={e => { setOutputFormat(e.target.value); setPreview(null); }}>
                <option value="">From objective</option><option value="answer">Cited answer</option><option value="json">JSON artifact</option><option value="csv">CSV artifact</option>
              </select>
            </Field>
            </>}
            </div>
          </details>
          {!adaptive && <div className="checks">
            <label>
              <input
                type="checkbox"
                checked={memory && Boolean(config.data?.memory_enabled)}
                disabled={!config.data?.memory_enabled}
                onChange={(e) => setMemory(e.target.checked)}
              />
              Reuse successful task memory
            </label>
            <label>
              <input
                type="checkbox"
                checked={formInput}
                onChange={(e) => setFormInput(e.target.checked)}
              />
              Allow general form input
            </label>
            <label>
              <input type="checkbox" checked={readSearch} disabled={mode !== "autonomous"}
                onChange={(e) => setReadSearch(e.target.checked)} />
              Allow read-only site search in autonomous tasks
            </label>
            {mode === "autonomous" && readSearch && (
              <details>
                <summary>Approved read-only POST search (optional)</summary>
                <p>Only configure a search endpoint you have verified is non-mutating. Exact URL and a single query field are required.</p>
                <label>Endpoint URL
                  <input type="url" value={postSearchUrl} placeholder="https://example.com/api/search"
                    onChange={(e) => { setPostSearchUrl(e.target.value); setPostSearchVerified(false); }} />
                </label>
                <label>Query field
                  <input value={postSearchField} onChange={(e) => { setPostSearchField(e.target.value); setPostSearchVerified(false); }} />
                </label>
                <label>
                  <input type="checkbox" checked={postSearchVerified} disabled={!postSearchUrl.trim() || !postSearchField.trim()}
                    onChange={(e) => setPostSearchVerified(e.target.checked)} />
                  I have verified this exact POST endpoint is read-only
                </label>
              </details>
            )}
            <label>
              <input
                type="checkbox"
                checked={vision && Boolean(config.data?.visual_reasoning)}
                disabled={!config.data?.visual_reasoning}
                onChange={(e) => setVision(e.target.checked)}
              />
              Visual reasoning (when a compatible model is configured)
            </label>
            <label>
              <input
                type="checkbox"
                checked={downloads}
                onChange={(e) => setDownloads(e.target.checked)}
              />
              Allow bounded downloads
            </label>
            <label>
              <input
                type="checkbox"
                checked={persist && Boolean(config.data?.session_persistence)}
                disabled={!config.data?.session_persistence}
                onChange={(e) => setPersist(e.target.checked)}
              />
              Encrypted browser session (when a key is configured)
            </label>
          </div>}
          {!website && !adaptive && (
            <label className="check">
              <input
                type="checkbox"
                required
                checked={authorized}
                onChange={(e) => setAuthorized(e.target.checked)}
              />
              I authorize browser automation on this URL.
            </label>
          )}
          <div className="agent-submit-actions">
          <Button type="submit" disabled={busy || !config.data || unavailable}>
            <Play size={15} />
            Start agent task
          </Button>
          <Button type="button" variant="outline" disabled={busy || !config.data || unavailable || !website || objective.length < 8} onClick={event => {
            if (!event.currentTarget.form?.reportValidity()) return;
            const revision = formRevision.current;
            void run(async () => {
              const options = taskOptions();
              const plan = await api<Planning>("/agent/preview", token, "POST", {
                ...options, website_id: website,
              });
              if (formRevision.current !== revision) return;
              if (adaptive && (!plan.specification.adaptive ||
                  !matchesRequest(plan.specification.evaluator, objective, options.success_criteria, revisionOf))) {
                setPreview(null);
                throw new Error("The preview does not match the current objective. Refresh before starting.");
              }
              setPreview({plan, scope: previewScope});
            });
          }}>Preview task understanding</Button>
          </div>
          <p className="hint">Preview uses the selected saved target and current form values. Starting a task creates a fresh plan.
            {adaptive && " Review the conditions, preferences and requested fields before starting."}</p>
        </form>
        {preview?.scope === previewScope && !unavailable && <AgentPlan planning={preview.plan} />}
      </section>
      <div className="stats">
        {[
          ["Tasks", metrics.data?.tasks || 0],
          [
            "Job completion",
            metrics.data?.success_rate == null
              ? "—"
              : (metrics.data.success_rate * 100).toFixed(0) + "%",
          ],
          ["Average steps", (metrics.data?.average_steps || 0).toFixed(1)],
          ["Model tokens", metrics.data?.tokens || 0],
        ].map(([label, value]) => (
          <div className="stat" key={label}>
            <div>{label}</div>
            <strong>{value}</strong>
            <small>{label === "Job completion" ? "Finished jobs marked completed" : "Persisted agent execution data"}</small>
          </div>
        ))}
      </div>
      <section className="panel">
        <div className="panel-heading">
          <h2>Agent task history</h2>
        </div>
        {tasks.error ? (
          <p role="alert" className="error">
            {tasks.error.message}
          </p>
        ) : !tasks.data?.items.length ? (
          <Empty text="Your agent tasks and verified results will appear here." />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Objective</th>
                  <th>Mode</th>
                  <th>Job status</th>
                  <th>Objective outcome</th>
                  <th>Resource use</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {tasks.data.items.map((t) => (
                  <tr key={t.id}>
                    <td>
                      <strong>{displayText(t.objective)}</strong>
                      <small>{t.id.slice(0, 8)}</small>
                    </td>
                    <td>{t.mode}</td>
                    <td>
                      <Badge status={t.result.verification?.historical_unverified ? "unverified" : t.status} />
                    </td>
                    <td>{objectiveOutcome(t).replaceAll("_", " ")}
                      <small>{t.execution?.assessment?.runtime === "fixture" ? "Simulated" :
                        t.execution?.assessment?.runtime === "configured" ? "Configured environment" : "Environment unknown"}</small>
                    </td>
                    <td>{(t.prompt_tokens + t.completion_tokens).toLocaleString()} tokens
                      <small>{units(t.model_calls, "model call")} · {units(t.pages_visited, "page")}</small></td>
                    <td>
                      <Button id={"inspect-" + t.id} variant="ghost" onClick={() => {
                        returnTo.current = t.id;
                        setSelected(t.id);
                      }}>
                        Inspect task
                      </Button>
                      {revisionButton(t)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Pager page={page} total={tasks.data?.total || 0} setPage={setPage} />
      </section>
      <section className="panel form-panel">
        <h2>Reusable task memory</h2>
        <p className="hint">
          Successful, cited results are isolated to this workspace and target.
          The agent verifies historical hints against current pages.
        </p>
        {memories.data?.items.map((m) => (
          <details key={m.id}>
            <summary>{displayText(m.objective)}</summary>
            {m.content?.summary && <p>{displayText(m.content.summary)}</p>}
            {m.content?.claims?.map((item, i) => <p key={i}>{displayText(item.text)}</p>)}
            {!!m.content?.evidence?.length && <p>{units(m.content.evidence.length, "historical evidence record")}</p>}
            <Button
              variant="outline"
              disabled={busy}
              onClick={() =>
                run(() => api("/agent/memories/" + m.id, token, "DELETE"))
              }
            >
              Forget memory
            </Button>
          </details>
        ))}
        {!memories.data?.items.length && (
          <p>No successful task memories yet.</p>
        )}
      </section>
    </>
  );
}

export function AgentTaskActivity({ status }: { status?: Job["status"] }) {
  const label = status === undefined ? "Loading agent task…" : status === "running" ? "Thinking…" : null;
  return (
    <p className="agent-task-activity" role="status">
      {label && (
        <>
          <LoaderCircle size={16} className="spin" aria-hidden="true" />
          <span>{label}</span>
        </>
      )}
    </p>
  );
}

function AgentDetail({
  id,
  sites,
  token,
  run,
  busy,
  back,
}: {
  id: string;
  sites: Website[];
  token: string;
  run: Run;
  busy: boolean;
  back: () => void;
}) {
  const title = useRef<HTMLHeadingElement>(null);
  const task = useQuery({
    queryKey: ["agent-task", id, token],
    queryFn: ({signal}) => queryApi<Task>("/agent/tasks/" + id, token, signal),
  });
  useEffect(() => {
    if (!title.current) return;
    title.current.focus({preventScroll: true});
    window.scrollTo({top: 0, behavior: "instant"});
  }, [task.data?.id]);
  const historyPageSize = 100;
  const [history, setHistory] = useState<{ page: number; through: number } | null>(null);
  const historyPage = history?.page ?? 0;
  const steps = useQuery({
    queryKey: ["agent-steps", id, token],
    queryFn: ({signal}) =>
      queryApi<Collection<Step>>(`/agent/tasks/${id}/steps?limit=${historyPageSize}&newest_first=true`, token, signal),
  });
  const olderSteps = useQuery({
    queryKey: ["agent-steps", id, token, history],
    queryFn: ({signal}) => queryApi<Collection<Step>>(`/agent/tasks/${id}/steps?limit=${historyPageSize}&offset=${historyPage * historyPageSize}&newest_first=true&through_number=${history?.through}`, token, signal),
    enabled: history !== null,
  });
  const displayedSteps = historyPage ? olderSteps : steps;
  const events = useJobEvents(id, token, task.data?.status, ["agent-task", "agent-steps"], 100);
  const latest = steps.data?.items[0],
    pending = steps.data?.items.find(
      (s) => s.id === task.data?.pending_step_id && s.status === "waiting_user" && s.approved == null,
    );
  const live = latest?.outcome?.live_observation ?? latest?.observation;
  const capture = live?.screenshot_path;
  const previewUrl = live?.url;
  const denied = [task.error, steps.error, olderSteps.error].find(
    error => error instanceof ApiError && [401, 403, 404, 410].includes(error.status),
  );
  const unavailable = denied ?? (!task.data ? task.error : null);
  if (unavailable)
    return <>
      <Button variant="ghost" onClick={back}>All agent tasks</Button>
      <p className="error" role="alert">{displayText(unavailable.message)}</p>
      <Button variant="outline" onClick={() => {
        void task.refetch();
        if (steps.error) void steps.refetch();
        if (historyPage && olderSteps.error) void olderSteps.refetch();
      }}>Refresh task</Button>
    </>;
  const t = task.data;
  const shownStatus = t?.result.verification?.historical_unverified ? "unverified" : t?.status;
  const outcome = t ? objectiveOutcome(t) : "unresolved";
  const verified = confirmed(outcome);
  const details = t && (
    <>
      <section className="panel form-panel agent-operations">
        <div className="panel-heading">
          <div>
            <h2 ref={title} tabIndex={-1}>{displayText(t.objective)}</h2>
            <p>
              {t.mode} · {finished(t.status) ? "Recorded job" : "Live job status"} · {t.id}
              {t.depends_on && " · Requires job " + t.depends_on}
            </p>
          </div>
          <Badge status={shownStatus ?? t.status} />
        </div>
        {task.error && <p className="error" role="alert">Showing the last task update. Refresh before reviewing an action.</p>}
        {!finished(t.status) && (
          <div className="button-row">
              <JobPauseControl
                job={t}
                agent
                busy={busy}
                request={(action) => run(() => api(`/jobs/${id}/${action}`, token, "POST"))}
              />
              <Button
                variant="destructive"
                disabled={busy}
                onClick={() =>
                  run(() => api(`/jobs/${id}/cancel`, token, "POST"))
                }
              >
                Stop agent
              </Button>
          </div>
        )}
        <AgentResources task={t} steps={steps.data?.total}/>
        {t.execution && t.execution.strategy !== "general" && (
          <p className="hint">
            Workflow · {t.execution.strategy.replaceAll("_", " ")}
            {t.execution.entity && ` · ${displayText(t.execution.entity.replace(/^semantic:/, ""))}`}
            {t.execution.collection_kind && ` · Source catalog ${displayText(t.execution.collection_kind)}`}
          </p>
        )}
        {t.execution && ["research", "informational", "comparison"].includes(t.execution.strategy) && (
          <p className="hint" aria-live="polite">
            {t.execution.phase && `${t.execution.phase.replaceAll("_", " ")} · `}
            {units(t.execution.evidence_count, "source excerpt")} · {t.execution.verified_evidence_count ?? 0} verified
            {t.execution.requirement_coverage && ` · ${Object.values(t.execution.requirement_coverage).filter(Boolean).length}/${Object.keys(t.execution.requirement_coverage).length} requirements with candidate evidence`}
            {verified ? " · Completion verified" : finished(t.status) ? " · Completion unverified" : " · Answer verification pending"}
            {t.execution.page_relevance?.category && ` · Last page rated ${t.execution.page_relevance.category.replaceAll("_", " ")}`}
          </p>
        )}
        {t.execution && ["directory_collection", "table_extraction", "structured_discovery", "enumeration"].includes(t.execution.strategy) && (
          <p className="hint">
            {t.execution.unique_records}{t.execution.advertised_total != null ? ` of ${t.execution.advertised_total}` : ""} records read
            {` · ${t.execution.matched_records} matches · ${t.execution.evidence_count} citations`}
            {t.execution.directory_pages > 0 && ` · ${t.execution.directory_pages} batches`}
            {` · ${t.execution.recovery_actions ?? 0} recovery actions`}
          </p>
        )}
        {Boolean(t.execution?.prevented_repetitions) && <p className="hint">{t.execution?.prevented_repetitions} repeated actions or pages detected</p>}
        <nav className="agent-jumps" aria-label="Task sections">
          {t.execution?.assessment && <a href="#agent-verification">Verification</a>}
          {(verified || t.result.partial || t.result.verification || outcome === "verified_partial") &&
            <a href="#agent-results">Results</a>}
          <a href="#agent-plan">Plan</a>
          <a href="#agent-browser">Browser</a>
          <a href="#agent-actions">Actions</a>
        </nav>
        <JobFailure failure={t.failure} />
        {t.error_message && (
          <p className="error" role="alert">
            {displayText(t.error_message)}
          </p>
        )}
      </section>
      {pending && ["waiting_user", "paused", "running"].includes(t.status) &&
        <ActionReview key={pending.id} pending={pending} id={id} token={token} run={run}
          busy={busy || task.isError || steps.isError || steps.isFetching || task.isFetching}
          refresh={() => {void task.refetch(); void steps.refetch();}}/>}
      <DecisionRecord assessment={t.execution?.assessment} planning={t.planning} outcome={outcome} provider={t.execution?.provider}/>
      <AgentResults result={t.result} outcome={outcome} id={id} token={token} busy={busy || task.isError} run={run}/>
      <AgentPlan planning={t.planning} verified={verified}/>
      <div className="agent-grid" id="agent-browser" tabIndex={-1}>
        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>Browser preview</h2>
              <p className="url">
                {previewUrl ? displayedSource(previewUrl) : (finished(t.status) ? "No browser observation recorded" : "Waiting for browser")}
              </p>
            </div>
            <RefreshCw size={15} />
          </div>
          <BrowserPreview capture={capture} token={token} status={t.status}
            directory={["directory_collection", "table_extraction"].includes(t.execution?.strategy || "")} />
        </section>
        <section className="panel form-panel">
          <h2>Current decision</h2>
          <DecisionStatus status={shownStatus ?? t.status} decision={latest?.decision} verified={verified} />
          <h2 className="agent-subheading">Tabs and context</h2>
          {live?.tabs?.map((tab) => (
            <p className="hint url" key={tab.tab_id}>
              <strong>{tab.tab_id}</strong> {displayText(tab.purpose)}{tab.tab_id === live.tab_id && " (active)"}
              <br />
              {displayedSource(tab.url)}
            </p>
          ))}
          <details>
            <summary>Session memory</summary>
            {t.options.adaptive_experience === "record" && <p>This task requested an ordering comparison.
              Only a verified source can produce an episode or a review proposal.</p>}
            {t.options.adaptive_experience === "consult" && <p>Reviewed reading strategies enabled for this task.
              The task checks all facts against current evidence.</p>}
            <p>General memory reuse {t.options.memory_enabled == null ? "unknown" : t.options.memory_enabled ? "enabled for this task" : "off"}.</p>
            {t.planning?.strategy && <p>{units(t.planning.strategy.history_items, "historical hint")} at the last decision.
              Historical hints require fresh evidence.</p>}
            <p>Open Memory to inspect retained information, rate usefulness or remove a record.</p>
          </details>
          <SemanticObservation observation={live} />
        </section>
      </div>
      {t.website_id && t.website_id !== "workspace" && <section className="agent-history" aria-label="Site history and skill reviews">
        <h2>History for {displayText(sites.find(site => site.id === t.website_id)?.name || t.website_id)}</h2>
        <Experience key={"history-" + t.website_id} token={token} site={t.website_id}/>
        <SkillRegistry key={t.website_id} token={token} sites={sites} namespace={t.website_id}/>
      </section>}
      <section className="panel" id="agent-actions" tabIndex={-1}>
        <div className="panel-heading">
          <h2>Observed actions and verification</h2>
          <p className="hint">These metrics describe automated sessions only. Filter X-AdBot-Automation or the AdBotMonitor user agent in your site analytics to exclude this traffic from visitor reports.</p>
        </div>
        {displayedSteps.error && (
          <p role="alert" className="error">
            {displayedSteps.error.message}
          </p>
        )}
        <div className="button-row">
          <Button variant="outline" disabled={!history}
            onClick={() => setHistory(current => current && current.page > 1 ? { ...current, page: current.page - 1 } : null)}>Newer steps</Button>
          <span className="hint">Page {historyPage + 1} · {displayedSteps.data?.total ?? steps.data?.total ?? 0} recorded steps</span>
          <Button variant="outline" disabled={!latest || (historyPage + 1) * historyPageSize >= (displayedSteps.data?.total ?? 0)}
            onClick={() => {
              if (latest) setHistory(current => ({ page: (current?.page ?? 0) + 1, through: current?.through ?? latest.number }));
            }}>Older steps</Button>
        </div>
        <div className="event-list">
          {[...(displayedSteps.data?.items ?? [])].reverse().map((step) => (
            <div className="event" key={step.id}>
              <span className="step-number">{step.number}</span>
              <div>
                <strong>
                  {step.decision.decision || "Observe"}{" "}
                  <Badge status={step.status} />
                </strong>
                <p className="hint">{step.decision.reason && displayText(step.decision.reason)}</p>
                <small className="url">{displayedSource(step.observation.url)}</small>
                <PageChanges url={step.outcome.url_changed} content={step.outcome.content_changed} />
                <InteractionOutcome interaction={step.outcome.interaction} />
                <SemanticTrace semantic={step.outcome.semantic} interaction={step.outcome.interaction} resolution={step.outcome.trace?.find(s => s.phase === "resolution")} />
                {typeof step.outcome.error === "string" && <p className="error" role="status">{displayText(step.outcome.error)}</p>}
                {!!step.outcome.trace?.length && <details>
                  <summary>Interaction trace · automated session</summary>
                  <table className="interaction-trace"><thead><tr><th scope="col">Phase</th><th scope="col">Started (UTC)</th><th scope="col">Duration</th><th scope="col">Status</th></tr></thead>
                    <tbody>{step.outcome.trace.map((span, i) => <tr key={i}>
                      <td>{span.phase}</td><td>{typeof span.started_at === "number" && Number.isFinite(span.started_at)
                        ? new Date(span.started_at * 1000).toISOString().slice(11, 23) : "Unavailable"}</td>
                      <td>{typeof span.duration_ms === "number" && Number.isFinite(span.duration_ms)
                        ? `${Math.round(span.duration_ms)} ms` : "Unavailable"}</td><td>{span.status || "Unrecorded"}</td>
                    </tr>)}</tbody></table>
                </details>}
                {step.decision.subtask_id && <p>Subtask · {step.decision.subtask_id}</p>}
                {step.decision.expected_result && <p>Expected · {displayText(step.decision.expected_result)}</p>}
              </div>
            </div>
          ))}
        </div>
      </section>
      <section className="panel form-panel">
        <details>
          <summary>{finished(t.status) ? "Recorded execution events" : "Live execution events"}</summary>
          <pre className="agent-json">
            {events.map((e) => displayText(e.message)).join("\n")}
          </pre>
        </details>
      </section>
    </>
  );

  return (
    <>
      <Button variant="ghost" onClick={back}>
        <ArrowLeft size={15} />
        All agent tasks
      </Button>
      <AgentTaskActivity status={t?.status} />
      {details}
    </>
  );
}

// Mounted by pending step ID. A response drafted for one action must never
// travel to the next one when a live update replaces the pending step.
function ActionReview({pending, id, token, busy, run, refresh}: {
  pending: Step; id: string; token: string; busy: boolean; run: Run; refresh: () => void;
}) {
  const [answer, setAnswer] = useState("");
  const [answered, setAnswered] = useState(false);
  const decision = pending.decision;
  const target = pending.observation.elements?.find(item => item.element_id === decision.target?.element_id);
  const asks = decision.decision === "ASK_USER";
  const proposal = decision.text ?? decision.option ?? decision.key;
  const blocked = !decision.decision || (decision.target && !target) ||
    (proposal && displayText(proposal) !== proposal) || (decision.url && !sourceLink(decision.url));
  const submit = (approved: boolean) => run(async () => {
    try {
      await api(`/agent/tasks/${id}/review`, token, "POST", {step_id: pending.id, approved, answer});
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) {
        setAnswered(true);
        refresh();
      }
      throw error;
    }
  }, () => {setAnswered(true); setAnswer("");});
  return <section className="panel form-panel agent-operations review-panel" aria-label="Pending action">
    <h2>Action needs your review</h2>
    <p>Step {pending.number} · {decision.decision}
      {target && " · " + displayText(target.name)}
      {decision.tab_id && " · tab " + decision.tab_id}</p>
    {decision.reason && <p>{displayText(decision.reason)}</p>}
    {decision.url && <p>{displayedSource(decision.url)}</p>}
    {proposal && <p><strong>{displayText(proposal)}</strong></p>}
    {decision.checked != null && <p>{decision.checked ? "Check option" : "Uncheck option"}</p>}
    {decision.slider_value != null && <p>Set value to {decision.slider_value}</p>}
    {decision.expected_result && <p>Expected · {displayText(decision.expected_result)}</p>}
    {blocked && <p role="alert">This action could not be shown in full. Decline it to request a new plan.</p>}
    {answered ? <p role="status">Waiting for an updated review.</p> : <>
      <Field label="Reply or additional instruction">
        <textarea maxLength={4000} value={answer} onChange={e => setAnswer(e.target.value)} />
      </Field>
      <div className="button-row">
        <Button disabled={busy || Boolean(blocked) || (asks && !answer.trim())} onClick={() => submit(true)}>
          Approve and continue
        </Button>
        <Button variant="outline" disabled={busy} onClick={() => submit(false)}>Decline and replan</Button>
      </div>
    </>}
  </section>;
}
