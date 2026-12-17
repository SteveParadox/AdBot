import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "./api";

type Group = {
  route: string; tier: string; tasks: number; verified: number; partial: number; after_replan: number;
  model_calls: number; tokens: number; retries: number; provider_failures: number;
  failures: Record<string, number>; suggestions: { failure: string; proposal: string }[];
};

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
        <p>{group.verified} verified out of {group.tasks} · {group.partial} partial · {group.after_replan} verified after replanning</p>
        <p>{group.model_calls} model calls · {group.tokens.toLocaleString()} tokens · {group.retries} retries · {group.provider_failures} provider failures</p>
        {Object.entries(group.failures).map(([failure, count]) => {
          const suggestion = group.suggestions.find(item => item.failure === failure);
          return <p key={failure}>{failure.replaceAll("_", " ")} ({count})
            {suggestion && <> · Unreviewed suggestion · {suggestion.proposal}</>}</p>;
        })}
      </article>)}
    </>}
  </details>;
}
