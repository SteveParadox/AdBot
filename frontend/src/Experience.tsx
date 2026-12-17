import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "./api";

type Strategy = {
  strategy: string; version: number | null; tasks: number; worker_verified: number; failed: number; partial: number;
  helpful: number; unhelpful: number; review_recommended: boolean; input_tokens: number; output_tokens: number;
  model_calls: number; model_ms: number; successful_steps: number; failed_steps: number; verification_failures: number;
};

type Group = {
  route: string; tier: string; tasks: number; verified: number; partial: number; after_replan: number;
  worker_verified?: number; strategies?: Strategy[];
  model_calls: number; tokens: number; retries: number; provider_failures: number;
  failures: Record<string, number>; suggestions: { failure: string; proposal: string }[];
};

export function StrategyHistory({ rows }: { rows?: Strategy[] }) {
  if (!rows?.length) return null;
  return <details>
    <summary>Historical strategy outcomes</summary>
    <p>Task difficulty can vary across these groups. Review flagged versions in the skill registry.</p>
    <ul>{rows.map(row => <li key={row.strategy + row.version}>
      <strong>{row.strategy.replaceAll("_", " ")}{row.version !== null && " v" + row.version}</strong>
      <p>{row.worker_verified}/{row.tasks} verified by worker receipt · {row.partial} partial · {row.failed} failed</p>
      {row.strategy === "legacy" ? <p>Worker receipts and step details are unavailable for these earlier tasks.</p> : <>
        <p>{row.successful_steps} successful steps · {row.failed_steps} failed steps · {row.verification_failures} failed completion checks</p>
        <p>{row.model_calls} model calls · {row.input_tokens.toLocaleString()} input tokens · {row.output_tokens.toLocaleString()} output tokens · {row.model_ms.toLocaleString()} ms</p>
      </>}
      <p>{row.helpful} helpful ratings · {row.unhelpful} unhelpful ratings</p>
      {row.review_recommended && <p role="status">Review recommended after repeated failures or negative feedback. No automatic changes were made.</p>}
    </li>)}</ul>
  </details>;
}

export function Experience({ token, site }: { token: string; site: string }) {
  const [open, setOpen] = useState(false);
  const history = useQuery({
    queryKey: ["experience", token, site], enabled: open, staleTime: 0,
    queryFn: ({signal}) => api<{sample: number; groups: Group[]}>(
      "/memory/v1/experience?namespace=" + encodeURIComponent(site), token, "GET", undefined, undefined, signal,
    ),
  });
  return <details className="panel" onToggle={event => setOpen(event.currentTarget.open)}>
    <summary>Past outcomes and recurring failures</summary>
    {history.isLoading && <p role="status">Loading outcomes…</p>}
    {history.error && <p role="alert">{history.error.message}</p>}
    {history.data && <>
      <p>Sample of {history.data.sample} recent retained tasks on this site. Suggestions require evaluation and review.</p>
      {history.data.groups.map(group => <article key={group.route + group.tier}>
        <strong>{group.route.replaceAll("_", " ")} · {group.tier}</strong>
        <p>{group.verified} reported complete out of {group.tasks} · {group.partial} partial · {group.after_replan} reported complete after replanning
          {group.worker_verified !== undefined && <> · {group.worker_verified} confirmed by worker receipts</>}</p>
        <p>{group.model_calls} model calls · {group.tokens.toLocaleString()} tokens · {group.retries} retries · {group.provider_failures} provider failures</p>
        <StrategyHistory rows={group.strategies}/>
        {Object.entries(group.failures).map(([failure, count]) => {
          const suggestion = group.suggestions.find(item => item.failure === failure);
          return <p key={failure}>{failure.replaceAll("_", " ")} ({count})
            {suggestion && <> · Unreviewed suggestion · {suggestion.proposal}</>}</p>;
        })}
      </article>)}
    </>}
  </details>;
}
