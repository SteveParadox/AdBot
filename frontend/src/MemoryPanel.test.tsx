import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import MemoryPanel from "./MemoryPanel";

it("distinguishes subjects with identical values before a user rates or deletes a memory", () => {
  const client = new QueryClient();
  const items = ["West Dyno", "West Dyno Annex", "<Untrusted>", ""].map((subject, index) => ({
    id: String(index), subject, content: "Output rating: 50 kW", revision: 1, state: "active",
    category: "semantic", kind: "research", confidence: 0.65, created_at: 1, last_accessed_at: null,
    expires_at: Date.now() / 1000 + 3600, usefulness: 0,
  }));
  client.setQueryData(["memory", "test", "workspace", "", "", 0], { items });
  client.setQueryData(["memory-stats", "test"], { records: 4, content_bytes: 320, operator_enabled: true });
  client.setQueryData(["memory-policy", "test"], { enabled: true, retention_days: 1 });
  const html = renderToStaticMarkup(<QueryClientProvider client={client}>
    <MemoryPanel token="test" sites={[]} />
  </QueryClientProvider>);
  client.clear();

  const cards = html.match(/<article\b[^>]*>.*?<\/article>/gs) ?? [];
  expect(cards).toHaveLength(4);
  ["West Dyno", "West Dyno Annex", "&lt;Untrusted&gt;"].forEach((name, index) => {
    const card = cards[index];
    expect(card).toContain('aria-label="Memory for ' + name + '"');
    expect(card).toContain("<bdi>" + name + "</bdi>");
    expect(card).toContain("Output rating: 50 kW");
    expect(card).toContain("Helpful");
    expect(card).toContain("Delete");
  });
  expect(cards[3]).not.toContain("Memory for");
  expect(html).not.toContain("<Untrusted>");
});
