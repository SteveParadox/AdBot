import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { ProductResults } from "./Research";
import { ClaimReview, ResearchSummary, type ResearchChecks } from "./ResearchChecks";
import { offerReview, type Product, type ShoppingReview } from "./offerReview";

const source = {id: "s", url: "https://example.test/item", retrieved_at: 742};
const base: Product = {
  name: "Desk lamp", model: "M-7", brand: "Light", retailer: "Supplier", geographic_match: "explicit",
  variant: {condition: "new"}, specifications: {}, review_summary: {}, shipping: null, warranty: null,
  source_id: "s", evidence_id: "offer", price: "40", currency: "GBP", availability: "In stock",
  offer_freshness: "recent_observation", offer_observed_at: source.retrieved_at, last_verified: source.retrieved_at, within_budget: true, budget_requested: true,
  suitability: {status: "met", requirements: [{requirement: "Condition", observed: "new", status: "met"}],
    workload_hints: [], score: 1},
};
const receipt: ShoppingReview = {
  unit: "products", minimum: 1, maximum: null, verified: 1, shortfall: 0, evidence_ids: ["offer"],
  offer_conflicts: {}, selected_total: null,
};
const proof = (shopping: ShoppingReview): ResearchChecks => ({
  verification: {basis: "cited_observations", complete: true, outcome: "verified_complete", missing: [], shopping},
});
const render = (items: Product[], result: ResearchChecks, confirmed = true) => renderToStaticMarkup(
  <ProductResults sources={[source]} review={offerReview(items, [source], result, confirmed)} />,
);

it.each(["availability", "price", "condition"])("excludes a disputed %s from positive labels even in details", field => {
  const evidence = ["offer", "contradiction"];
  const result = proof({...receipt, evidence_ids: [], verified: 0, shortfall: 1,
    offer_conflicts: {offer: {[field]: ["contradiction"]}}});
  Object.assign(result.verification!, {outcome: "unresolved", complete: false, missing: ["conflicting_evidence"]});
  const markup = render([base], result);
  expect(markup).toContain("Conflicting " + field);
  expect(markup).not.toMatch(/Within budget|requirements met|\(met\)|Selected at review/);
  if (field === "availability") expect(markup.split("</table>")[0]).not.toContain("In stock");
  // An uncited opposing observation still needs a readable label and both passages.
  const details = () => renderToStaticMarkup(<ClaimReview result={result} sources={[{...source, title: "Catalog"}]}
    evidence={evidence.map(id => ({id, source_id: "s", quote: "<script>" + id, location: "section"}))} />);
  expect(details()).toContain("Conflicting " + field);
  expect(details()).toContain("&lt;script&gt;contradiction");
  result.evidence_graph = {version: 1, claims: [], conflicts: [{reason: "offer_" + field, evidence}]};
  expect(details().match(/&lt;script&gt;contradiction/g)).toHaveLength(1);
  expect(renderToStaticMarkup(<ResearchSummary result={result} />)).toContain("1 unresolved disagreement");
});

it("binds a price interval to the counted witness and excludes the cheaper duplicate", () => {
  const priced: Product = {...base, within_budget: null, purchase_cost: {amount: "40", currency: "GBP", status: "met",
    lower: "20", lower_strict: true, upper: "40", strict: false, combined: false, freight: null}};
  const markup = render([{...priced, evidence_id: "other", name: "Alias"}, priced], proof(receipt));
  expect(markup).toContain("above GBP 20");
  expect(markup).toContain("at most GBP 40");
  expect(markup.match(/Within budget/g)).toHaveLength(1);
  expect(markup.match(/Selected at review/g)).toHaveLength(1);
  expect(markup).toContain("Outside selection");
});

const item: Product = {...base, within_budget: null, purchase_cost: {
  status: "candidate", amount: "41.25", currency: "GBP", upper: "83", strict: true,
  lower: null, lower_strict: null, combined: true, freight: "1.25",
}};
const second = {...item, name: "Garden lamp", evidence_id: "second"};
const basket = {...receipt, minimum: 2, evidence_ids: ["second", "offer"], verified: 2,
  selected_total: {amount: "82.50", currency: "GBP", upper: "83", strict: true}};

it("reports one budget comparison for the selected set, including known delivery", () => {
  const markup = render([item, second], proof(basket));
  expect(markup).toContain("Selected subtotal");
  expect(markup).toContain("GBP 82.50");
  expect(markup).toContain("under GBP 83");
  expect(markup).toContain("GBP 1.25 delivery");
  expect(markup).not.toMatch(/Budget fit unverified|Within budget/);
});

it("does not count a partial basket or an unknown fee as a complete order", () => {
  const partial = proof({...receipt, minimum: 2, shortfall: 1, selected_total: {...basket.selected_total, amount: "41.25"}});
  Object.assign(partial.verification!, {complete: false, outcome: "verified_partial", missing: ["purchase_count"]});
  const markup = render([item, {...second, purchase_cost: {...item.purchase_cost!, status: "unknown", amount: null, freight: null}}], partial);
  expect(markup).toContain("Partial subtotal");
  expect(markup).toContain("1 more needed");
  expect(markup).toContain("Cost unverified");
  expect(markup).not.toMatch(/Within budget|Selected subtotal/);
});

it("withholds strong labels for stale, unrelated, incomplete or conflicting receipts", () => {
  const graphOnly = {...proof(receipt), evidence_graph: {version: 1, claims: [],
    conflicts: [{reason: "offer_condition", evidence: ["offer", "q"]}]}};
  for (const markup of [
    render([base], {}), render([base], proof(receipt), false),
    render([base], {verification: {...proof(receipt).verification!, outcome: "failed", complete: false}}),
    render([base], {verification: {...proof(receipt).verification!, missing: ["purchase_scope"]}}),
    render([{...base, source_id: "missing"}], proof(receipt)),
    render([{...base, offer_freshness: "stale_or_unknown"}], proof(receipt)),
    render([base], proof({...receipt, evidence_ids: ["other"]})),
    render([base], proof({...receipt, evidence_ids: ["offer", "offer"], verified: 2})),
    render([base], graphOnly), render([item], proof(basket)),
    render([item, second], proof({...basket, selected_total: {...basket.selected_total, currency: "CAD"}})),
    render([item, second], proof({...basket, selected_total: {...basket.selected_total, amount: "82.49"}})),
  ]) {
    expect(markup).toContain(base.name);
    expect(markup).not.toMatch(/Within budget|requirements met|Selected at review|Selected subtotal/);
  }
});

it("withholds malformed selections and exact boundaries contradicted by the prices", () => {
  const priced: Product = {...base, within_budget: null, purchase_cost: {amount: "40", currency: "GBP",
    status: "met", lower: "20", lower_strict: false, upper: "40", strict: true, combined: false, freight: null}};
  const missing = {...receipt, verified: 0, evidence_ids: undefined, shortfall: 1} as unknown as ShoppingReview;
  for (const markup of [render([priced], proof(receipt)), render([base], proof(missing)),
    render([base, base], proof(receipt)), render([base], proof({...receipt, minimum: 2}))]) {
    expect(markup).toContain("Selection unverified");
    expect(markup).not.toMatch(/Within budget|Selected at review|requirements met/);
  }
});

it("preserves free delivery and the original decimal precision without a currency conversion", () => {
  const priced: Product = {...base, price: "999999999999.999999", within_budget: null,
    purchase_cost: {amount: "999999999999.999999", currency: "GBP", status: "met", lower: "999999999999.999998",
      lower_strict: true, upper: "1000000000000", strict: true, combined: false, freight: "0"}};
  const markup = render([priced], proof(receipt));
  expect(markup).toContain("Within budget");
  expect(markup).toContain("GBP 0 delivery");
  expect(markup).toContain("999999999999.999999");
});

it("keeps untrusted retailer values as text separate from typed observations", () => {
  const markup = render([{...base, brand: "Observed", specifications: {Brand: "<b>Other</b>"}}], proof(receipt));
  expect(markup).toContain("<dd>Observed</dd>");
  expect(markup).toContain("&lt;b&gt;Other&lt;/b&gt;");
  expect(markup).not.toContain("<b>Other</b>");
});

it("shows an unverified shipping fee instead of repeating a conditional retailer promotion", () => {
  const conditional: Product = {...item, shipping: "Free shipping",
    purchase_cost: {...item.purchase_cost!, amount: null, freight: null, status: "unknown"}};
  const card = render([conditional], proof(receipt)).split("</table>")[1];
  expect(card).toContain("Delivery fee unverified");
  expect(card).not.toContain("Free shipping");
});

it.each(["Sold out", "Out of stock", "Discontinued"])("rejects a selected %s offer", availability => {
  const markup = render([{...item, availability}, second], proof(basket));
  expect(markup).toContain(availability);
  expect(markup).not.toMatch(/Selected at review|Selected subtotal|requirements met/);
});

it("never treats matching empty timestamps as a reviewed observation", () => {
  const damaged = {...item, last_verified: null, offer_observed_at: null} as unknown as Product;
  const unknown = {...source, retrieved_at: null} as unknown as typeof source;
  const result = proof({...receipt, selected_total: {...basket.selected_total, amount: "41.25"}});
  const markup = renderToStaticMarkup(<ProductResults sources={[unknown]} review={offerReview([damaged], [unknown], result, true)} />);
  expect(markup).not.toMatch(/1970|Selected at review|Selected subtotal/);
});

it("requires the same witnesses and order costs in the verdict and evidence graph", () => {
  const result = proof(basket);
  const graph = {version: 1, claims: [], conflicts: [], objective_checks: {shopping: {...basket}}};
  result.evidence_graph = graph;
  expect(render([item, second], result)).toContain("Selected subtotal");
  for (const changed of [{verified: 0}, {evidence_ids: ["third", "second"]},
    {selected_total: {...basket.selected_total, amount: "82.49"}}]) {
    graph.objective_checks.shopping = {...basket, ...changed};
    expect(render([item, second], result)).not.toMatch(/Selected at review|Selected subtotal/);
  }
});

it("retains the comparison and source panel with broken conflict references", () => {
  const result: ResearchChecks = {...proof(receipt), evidence_graph: {
    version: 1, claims: [], conflicts: [{reason: "offer_condition", evidence: null as unknown as string[]}]}};
  const markup = render([base], result);
  expect(markup).toContain("Selection unverified");
  expect(renderToStaticMarkup(<ClaimReview result={result} evidence={[]} sources={[]} />)).toContain("unavailable");
});

it("retains the list without endorsements when a saved variant is missing", () => {
  const markup = render([{...item, variant: null} as unknown as Product, second], proof(basket));
  expect(markup).toContain(item.name);
  expect(markup).not.toMatch(/Selected at review|Selected subtotal|requirements met/);
});

it("withholds selection if recorded requirements conflict or the observation postdates retrieval", () => {
  const check = base.suitability!.requirements[0];
  const inconsistent = {...base.suitability!, requirements: [{...check, status: "unknown" as const}]};
  for (const product of [{...base, suitability: inconsistent}, {...base, offer_observed_at: source.retrieved_at + 1}]) {
    expect(render([product], proof(receipt))).toContain("Selection unverified");
  }
  const hints = {...base.suitability!, workload_hints: [{...check, status: "unknown" as const}]};
  expect(render([{...base, suitability: hints}], proof(receipt))).toContain("Selected at review");
});
