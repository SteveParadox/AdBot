import { expect, test } from "@playwright/test";

test("a disputed offer is keyboard-accessible and links uncited counterevidence to the source", async ({page}) => {
  await page.setViewportSize({width: 390, height: 844});
  await page.addInitScript(() => sessionStorage.setItem("adbot-token", crypto.randomUUID()));
  const root = "/api/research/v1";
  const source = {id: "s", title: "Lamp details", domain: "example.test", url: "https://example.test/item", retrieved_at: 771};
  const evidence = [
    {id: "offer", source_id: "s", quote: "GBP 50", location: "Product offer"},
    {id: "q", source_id: "s", quote: "GBP 54 <button>Buy now</button>", location: "Description"},
  ];
  let reads = 0;
  await page.route("**" + root + "/**", route => {
    expect(route.request().method()).toBe("GET");
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/providers")) return route.fulfill({json: {enabled: true, providers: [], model_configured: false}});
    if (path.endsWith("/conversations")) return route.fulfill({json: {items: [{id: "c", title: "Lamp search"}], total: 1}});
    if (path.endsWith("/evidence")) {
      reads++;
      return route.fulfill({json: {items: evidence, total: evidence.length}});
    }
    if (!path.endsWith("/conversations/c")) return route.fulfill({status: 404});
    return route.fulfill({json: {id: "c", total: 1, messages: [{
      id: "t", status: "completed", mode: "shopping", question: {question: "Find a lamp under £51."},
      result: {quality: "partial", sources: [source], products: [{
        name: "Desk lamp", retailer: "Market", price: "50", currency: "GBP", availability: "In stock",
        evidence_id: "offer", source_id: "s", last_verified: 771, offer_freshness: "recent_observation",
        variant: {}, specifications: {}, review_summary: {}, budget_requested: true, within_budget: true,
      }], verification: {basis: "cited_observations", complete: false, outcome: "unresolved",
        missing: ["conflicting_evidence", "purchase_count"],
        shopping: {unit: "products", verified: 0, minimum: 1, shortfall: 1, evidence_ids: [],
          selected_total: null, offer_conflicts: {offer: {price: ["q"]}}}},
        evidence_graph: {version: 1, claims: [], conflicts: []}},
    }]}});
  });
  await page.goto("/research");
  await page.getByRole("button", {name: "Lamp search"}).click();
  const region = page.getByRole("region", {name: "Product comparison"});
  await expect(region.getByRole("row", {name: /Desk lamp/})).toContainText("Conflicting price");
  await expect(region).not.toContainText("Within budget");
  await expect(region).toContainText("1 more needed");
  const scroll = region.getByRole("group", {name: /Offer table/});
  await scroll.focus();
  await page.keyboard.press("ArrowRight");
  await expect.poll(() => scroll.evaluate(node => node.scrollLeft)).toBeGreaterThan(0);
  await expect(scroll).toBeFocused();
  expect(reads).toBe(0);
  await page.getByText("Sources and evidence (1)").click();
  const review = page.getByRole("region", {name: "Claim review"});
  await review.getByText(/Source 1 · Lamp details · Description/).click();
  await expect(review.getByText(evidence[1].quote)).toBeVisible();
  await expect(review.getByRole("button", {name: "Buy now"})).toHaveCount(0);
  await expect(review.getByRole("link")).toHaveCount(0);
  expect(reads).toBe(1);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});
