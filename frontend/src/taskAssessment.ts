// Public projections only. The worker owns the verdict and the private receipts.
// Preserve compatibility with older snapshots, but never upgrade a checkpoint,
// a model answer or a job status to objective success.
const verdicts = ["verified_complete", "verified_partial", "insufficient_evidence",
  "unresolved", "unresolved_conflict", "blocked_by_authorization", "failed", "external_outcome_unknown"] as const;
type Verdict = typeof verdicts[number];
type Counts = {
  outcome: Verdict; verified_count: number; required_count: number | null; missing: string[];
};
type Routing =
  | {source: "capability"; eligible_deployments: number; local_only: boolean}
  | {source: "evaluated"; mode: string; revision: number; samples: number; verified: number;
      complexity?: string; p95_ms?: number; mean_cost_microusd?: number | null};

export type Review = {version?: number; vetoes: number} & (
  | { mode: "pending" }
  | { mode: "paired" | "inline"; assertions: number; observations: number;
      roles?: string[]; disputed?: boolean; used?: number; maximum?: number; reused?: string[];
      findings: {claim: number; role: string; problem: string; evidence: string[]}[] }
);

export type Assessment = {
  runtime: "fixture" | "configured" | "unknown";
  outcome: "verified" | "partial" | "unresolved" | "failed" | "cancelled" | "unverified_effect";
  objective_outcome?: (Counts & {version: number; unit: "claims" | "records"}) | null;
  record_review?: (Counts & {duplicate_count: number}) | null;
  effects?: {confirmed: number; uncertain: number; blocked_duplicates: number};
  model?: string | null;
  routing?: Routing | null;
  review?: Review | null;
};

type Task = {
  status: string;
  result: {partial?: boolean; verification?: {complete: boolean; historical_unverified?: boolean}};
  execution?: {assessment?: Assessment};
};

export type Outcome = Verdict | Assessment["outcome"] | "historical_unverified" | "review_pending";

export const confirmed = (outcome: Outcome) => outcome === "verified_complete" || outcome === "verified";

function consistent(counts: Counts) {
  const {required_count, verified_count} = counts;
  return Number.isSafeInteger(verified_count) && verified_count >= 0 &&
    (required_count === null || (Number.isSafeInteger(required_count) && required_count > 0 && verified_count >= required_count)) &&
    Array.isArray(counts.missing) && !counts.missing.length;
}

export function objectiveOutcome({ status, result, execution }: Task): Outcome {
  const assessment = execution?.assessment;
  const receipt = assessment?.objective_outcome;
  const review = assessment?.review;
  if (assessment?.effects?.uncertain || assessment?.outcome === "unverified_effect" ||
      receipt?.outcome === "external_outcome_unknown") return "external_outcome_unknown";
  if (result.verification?.historical_unverified) return "historical_unverified";
  if (receipt && (receipt.version !== 1 || !verdicts.includes(receipt.outcome))) return "unresolved";
  if (receipt && receipt.outcome !== "verified_complete") return receipt.outcome;
  if (review?.mode === "pending") return "review_pending";
  if (review?.disputed || review?.vetoes || review?.findings?.length) return "unresolved";
  if (result.partial) return "partial";
  if (status === "failed" || status === "cancelled") return status;
  if (status !== "completed" || result.verification?.complete !== true ||
      (assessment && assessment.outcome !== "verified")) return "unresolved";
  const records = assessment?.record_review;
  if (records && (records.outcome !== "verified_complete" || records.duplicate_count !== 0 || !consistent(records))) return "unresolved";
  if (!receipt) return "verified"; // Legacy server with its own completion checks.
  return consistent(receipt) ? "verified_complete" : "unresolved";
}
