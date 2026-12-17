import { expect, test } from "@playwright/test";

test("a skill approval binds the reviewed version and refreshes on a stale decision", async ({page}) => {
  const version = {
    id: "r1", skill_id: "skill-1", website_id: "site-1", source_job_id: "job-1", state: "candidate",
    evidence_ids: ["capture-1"], uses: 0, last_action: "", reviewed_at: null, created_at: 1,
    version: 5, revision: 1, engine: "capture-matrix-v1", permission: "verified_output_only",
    capability: "structured_records", budget: {rows: 100}, digest: "e".repeat(64),
    compatible: true, fields: ["Name", "<script>"], operations: ["deduplicate"], fixture_count: 5, failed_fixtures: 0,
  };
  const reviews: unknown[] = [];
  await page.route("**/api/skills/v1**", async route => {
    const request = route.request();
    if (request.method() === "GET") return route.fulfill({json: {items: [version], total: 1}});
    expect(new URL(request.url()).pathname).toBe("/api/skills/v1/r1/review");
    reviews.push(request.postDataJSON());
    version.revision++;
    if (reviews.length === 1) {
      version.digest = "f".repeat(64);
      return route.fulfill({status: 409, json: {detail: "Refresh required"}});
    }
    version.state = "active";
    return route.fulfill({json: version});
  });
  await page.goto("/");
  await page.getByLabel("Workspace API key").fill("e2e-local-key-000000000000000000000000");
  await page.getByRole("button", { name: "Connect workspace" }).click();
  await page.getByRole("button", { name: "Memory", exact: true }).click();
  await page.getByText("Review reusable skills").click();
  const details = page.locator(".skill-version");
  await details.locator("summary").click();
  await details.getByRole("button", {name: "Approve v5", exact: true}).click();
  expect(reviews).toHaveLength(0);
  await details.getByRole("button", {name: "Confirm approval of v5"}).click();
  await expect(page.getByText("Refresh required")).toBeVisible();
  await expect(details.locator("code")).toHaveText("f".repeat(64));
  await details.locator("summary").click();
  await details.getByRole("button", {name: "Approve v5", exact: true}).click();
  await details.getByRole("button", {name: "Confirm approval of v5"}).click();
  await expect(details.locator("summary")).toContainText("active");
  expect(reviews).toEqual([
    {action: "approve", digest: "e".repeat(64), revision: 1},
    {action: "approve", digest: "f".repeat(64), revision: 2},
  ]);
});

test("claim review resolves both conflicting passages once, without making raw evidence clickable", async ({page}) => {
  const root = "/api/research/v1";
  const evidence = [
    {id: "q1", source_id: "s1", quote: "Height was 10 m.", location: "section 1"},
    {id: "q2", source_id: "s2", quote: "Height was 11 m.", location: "section 2"},
  ];
  let requests = 0;
  await page.setViewportSize({width: 390, height: 844});
  await page.addInitScript(() => sessionStorage.setItem("adbot-token", "fixture-workspace-token"));
  await page.route(`**${root}/**`, route => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/providers")) return route.fulfill({json: {enabled: true, model_configured: true, providers: []}});
    if (path.endsWith("/conversations")) return route.fulfill({json: {items: [{id: "c", title: "Study results"}], total: 1}});
    if (path.endsWith("/evidence")) {
      requests++;
      return route.fulfill({json: {items: evidence, total: 2}});
    }
    if (!path.endsWith("/conversations/c")) return route.fulfill({status: 404});
    return route.fulfill({json: {id: "c", total: 1, messages: [{
      id: "t", status: "completed", question: {question: "How tall was it?"}, mode: "fact_check",
      result: {answer: "Sources disagree.", quality: "partial",
        sources: evidence.map(item => ({id: item.source_id, title: item.source_id,
          domain: "example.test", url: "https://example.test/" + item.source_id, retrieved_at: 1760000000})),
        evidence_graph: {version: 1, claims: [], conflicts: [{reason: "different_value", evidence: ["q1", "q2"]}]},
      },
    }]}});
  });
  await page.goto("/research");
  await page.getByRole("button", {name: "Study results"}).click();
  await expect(page.getByText(/1 unresolved disagreement/)).toBeVisible();
  const sources = page.getByText("Sources and evidence (2)");
  await sources.click();
  const review = page.getByRole("region", {name: "Claim review"});
  await review.getByText(/Source 2 · s2/).click();
  await expect(review.getByText("Height was 11 m.")).toBeVisible();
  await expect(review.getByRole("link")).toHaveCount(0);
  await sources.click();
  await sources.click();
  await expect(review.getByText("Different values")).toBeVisible();
  expect(requests).toBe(1);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});
