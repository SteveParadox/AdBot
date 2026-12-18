/** Presentation of the worker's checked selection. Never rank or select offers on the client. */
type PriceLimit = { currency: string; amount: string; upper: string; strict: boolean };
type PurchaseCost = {
  amount: string | null; currency: string | null; status: "candidate" | "met" | "not_met" | "unknown";
  lower: string | null; lower_strict: boolean | null; upper: string | null; strict: boolean | null;
  freight: string | null; combined: boolean;
};
type SuitabilityCheck = { requirement: string; observed: string | null; status: "met" | "not_met" | "unknown" };
export type Product = {
  name: string; brand: string; model: string; retailer: string; price: string | null; currency: string | null;
  availability: string | null; source_id: string; evidence_id: string; last_verified: number;
  variant: Record<string, string>; specifications: Record<string, string>; within_budget: boolean | null;
  geographic_match: string; warranty: string | null; shipping: string | null; review_summary: Record<string, string>;
  extraction_method?: string; comparison_group?: string | null; comparable_sources?: number; budget_requested?: boolean;
  suitability?: { status: "met" | "not_met" | "unknown" | "not_requested"; requirements: SuitabilityCheck[]; workload_hints: SuitabilityCheck[]; score: number };
  offer_freshness?: "recent_observation" | "stale_or_unknown"; offer_observed_at?: number | null;
  purchase_cost?: PurchaseCost;
};
export type ShoppingReview = {
  unit: "products" | "offers" | "sellers"; minimum: number; maximum: number | null; verified: number;
  shortfall: number; evidence_ids: string[]; selected_total: PriceLimit | null;
  offer_conflicts?: Record<string, Record<string, string[]>>;
  price_conflicts?: Record<string, string[]>;
};
export type ResearchVerification = {
  basis: string; complete: boolean; outcome: string; missing?: string[]; shopping?: ShoppingReview;
};
export type Conflict = { reason: string; evidence: string[] };
export type OfferEvidence = {
  version: number; conflicts: Conflict[]; objective_checks?: {shopping?: ShoppingReview};
};
type Result = { verification?: ResearchVerification; evidence_graph?: OfferEvidence; quality?: string };

const reasons = new Map([
  ["different_value", "Different values"], ["opposite_polarity", "Opposite statements"],
  ["reported_disagreement", "Reported disagreement"], ["offer_price", "Conflicting price"],
  ["offer_availability", "Conflicting availability"], ["offer_condition", "Conflicting condition"],
  ["offer_shipping", "Conflicting delivery"], ["offer_brand", "Conflicting brand"],
  ["incomplete", "Conflict references unavailable"],
]);
export function conflictLabel(reason: string) {
  return reasons.get(reason) || "Conflicting evidence";
}

// An uncited offer can have counterevidence without appearing in the claim graph.
// Keep one explanation per field and union its original quote references.
export function disagreements(result: Result): Conflict[] {
  const graph = result.evidence_graph;
  const conflicts: Conflict[] = [];
  const incomplete = () => conflicts.push({reason: "incomplete", evidence: []});
  const references = (ids: string[]) => Array.isArray(ids) && ids.length && ids.every(id => typeof id === "string" && id);
  if (graph?.version === 1) {
    if (!Array.isArray(graph.conflicts)) incomplete();
    else for (const conflict of graph.conflicts) {
      if (typeof conflict?.reason === "string" && references(conflict.evidence)) conflicts.push(conflict);
      else incomplete();
    }
  }
  const receipt = result.verification?.shopping;
  function merge(id: string, field: string, citations: string[]) {
    if (!id || !field || !references(citations)) return incomplete();
    const reason = "offer_" + field;
    const index = conflicts.findIndex(item => item.reason === reason && item.evidence[0] === id);
    const evidence = [...new Set([id, ...(conflicts[index]?.evidence || []), ...citations])];
    conflicts[index < 0 ? conflicts.length : index] = {reason, evidence};
  }
  for (const [id, fields] of Object.entries(receipt?.offer_conflicts || {})) {
    if (!fields || !Object.keys(fields).length) incomplete();
    else for (const [field, ids] of Object.entries(fields)) merge(id, field, ids);
  }
  for (const [id, references] of Object.entries(receipt?.price_conflicts || {})) merge(id, "price", references);
  return conflicts;
}

// The service serializes up to six decimal places. Never round a strict price boundary.
function micros(amount?: string | null) {
  if (typeof amount !== "string" || !/^\d{1,18}(\.\d{1,6})?$/.test(amount)) return null;
  const [whole, fraction = ""] = amount.split(".");
  return BigInt(whole + fraction.padEnd(6, "0"));
}

function insideLimit(amount: bigint, cost: PurchaseCost | PriceLimit) {
  if ("lower" in cost && cost.lower != null) {
    const lower = micros(cost.lower);
    if (lower === null || typeof cost.lower_strict !== "boolean" ||
        (cost.lower_strict ? amount <= lower : amount < lower)) return false;
  }
  const upper = micros(cost.upper);
  return upper !== null && typeof cost.strict === "boolean" && (cost.strict ? amount < upper : amount <= upper);
}

// A shipping promotion alone does not establish the applicable delivery fee.
export function checkedAmount(item: Product) {
  const cost = item.purchase_cost;
  if (!cost || !["met", "not_met", "candidate"].includes(cost.status) || cost.currency !== item.currency) return null;
  const price = micros(item.price);
  const fee = micros(cost.freight ?? "0");
  const amount = micros(cost.amount);
  return price && fee !== null && amount === price + fee ? amount : null;
}

function consistentCosts(selected: Product[], total: PriceLimit | null) {
  let sum = 0n;
  for (const item of selected) {
    const price = micros(item.price);
    if (!price || !item.currency || item.within_budget === false) return false;
    const cost = item.purchase_cost;
    if (!cost) {
      if (total || (item.budget_requested && item.within_budget !== true)) return false;
      continue;
    }
    const amount = checkedAmount(item);
    if (amount === null) return false;
    if (total) {
      if (!cost.combined || cost.status !== "candidate" || cost.currency !== total.currency ||
          cost.upper !== total.upper || cost.strict !== total.strict) return false;
      sum += amount;
    } else if (cost.combined || cost.status !== "met" || (item.budget_requested && !insideLimit(amount, cost))) return false;
  }
  return !total || (sum > 0n && sum === micros(total.amount) && insideLimit(sum, total));
}

// These two projections of one receipt must agree, including conflict IDs.
// Ignore JSON key order. The deepest fields are arrays of opposing quote IDs.
function sameReceipt(a: unknown, b: unknown, depth = 0): boolean {
  if (a === b) return true;
  if (!a || !b || typeof a !== "object" || typeof b !== "object" ||
      Array.isArray(a) !== Array.isArray(b) || depth > 4) return false;
  const entries = Object.entries(a);
  return entries.length === Object.keys(b).length && entries.every(([key, value]) =>
    Object.hasOwn(b, key) && sameReceipt(value, (b as Record<string, unknown>)[key], depth + 1));
}

function reviewedSelection(result: Result, conflicts: Conflict[]) {
  const {verification: verdict, evidence_graph: graph} = result;
  const receipt = verdict?.shopping;
  if (!receipt || verdict?.basis !== "cited_observations" || !Array.isArray(verdict.missing) ||
      verdict.missing.includes("purchase_scope") || conflicts.some(item => !item.evidence.length)) return;
  if (graph && (graph.version !== 1 || ("objective_checks" in graph &&
      !sameReceipt(receipt, graph.objective_checks?.shopping)))) return;
  if (result.quality && result.quality !== (verdict.complete ? "complete" : "partial")) return;
  if (!["verified_complete", "verified_partial", "unresolved", "insufficient_evidence"].includes(verdict.outcome) ||
      verdict.complete !== (verdict.outcome === "verified_complete")) return;
  if (verdict.complete && (receipt.shortfall || conflicts.length || verdict.missing.length)) return;
  if (!["products", "offers", "sellers"].includes(receipt.unit) ||
      !Number.isSafeInteger(receipt.minimum) || receipt.minimum < 1 ||
      !Array.isArray(receipt.evidence_ids) || receipt.evidence_ids.length !== receipt.verified ||
      new Set(receipt.evidence_ids).size !== receipt.verified ||
      receipt.shortfall !== Math.max(receipt.minimum - receipt.verified, 0)) return;
  if (receipt.maximum != null && (!Number.isSafeInteger(receipt.maximum) ||
      receipt.maximum < Math.max(receipt.verified, receipt.minimum))) return;
  return receipt;
}

function consistentObservation(product: Product) {
  const {suitability, variant, availability, last_verified, offer_observed_at} = product;
  if (!suitability || !Array.isArray(suitability.requirements)) return false;
  // Only explicit requirements gate the selection. Workload hints are estimates.
  const requirements = suitability.requirements;
  return suitability.status === (requirements.length ? "met" : "not_requested") &&
    requirements.every(check => check?.status === "met") &&
    variant && typeof variant === "object" && !Array.isArray(variant) &&
    !["Sold out", "Discontinued", "Out of stock"].includes(availability || "") &&
    product.offer_freshness === "recent_observation" &&
    validTimestamp(last_verified) && validTimestamp(offer_observed_at) && offer_observed_at <= last_verified;
}

export function offerReview(products: Product[], sources: {id: string; retrieved_at: number}[], result: Result, confirmed: boolean) {
  const conflicts = disagreements(result);
  const receipt = confirmed ? reviewedSelection(result, conflicts) : undefined;
  const rows = products.map(product => {
    const disputes = conflicts.filter(conflict => conflict.evidence.includes(product.evidence_id));
    return {product, disputes};
  });
  const chosen = new Set(receipt?.evidence_ids);
  const selection = rows.filter(({product}) => chosen.has(product.evidence_id));
  // A partial result can retain individually selected witnesses. Never promote a
  // duplicate, a stale observation, a missing source or a disputed offer.
  const valid = receipt &&
    selection.length === chosen.size && new Set(selection.map(row => row.product.evidence_id)).size === chosen.size &&
    selection.every(({product, disputes}) =>
      !disputes.length && product.evidence_id && product.source_id && consistentObservation(product) &&
      sources.filter(source => source.id === product.source_id).length === 1 &&
      sources.some(source => source.id === product.source_id && source.retrieved_at === product.last_verified)) &&
    consistentCosts(selection.map(row => row.product), receipt.selected_total);
  return {
    selection: valid ? receipt : undefined,
    rows: rows.map(row => ({...row, selected: !!valid && chosen.has(row.product.evidence_id)})),
  };
}

export function validTimestamp(seconds: unknown): seconds is number {
  return typeof seconds === "number" && seconds > 0 && Number.isFinite(new Date(seconds * 1000).valueOf());
}

export function priceLimits(cost: PurchaseCost | PriceLimit) {
  if (!cost.currency) return "";
  const lower = "lower" in cost && cost.lower ? (cost.lower_strict ? "above " : "at least ") + cost.currency + " " + cost.lower : "";
  const upper = cost.upper ? (cost.strict ? (lower ? "below " : "under ") : "at most ") + cost.currency + " " + cost.upper : "";
  return [lower, upper].filter(Boolean).join(" and ");
}
