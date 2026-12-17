import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { DecisionRecord } from "./DecisionRecord";

it("distinguishes review dissent, measured routing and fixture results", () => {
  const html = renderToStaticMarkup(<DecisionRecord assessment={{
    runtime: "fixture", outcome: "partial", model: "<script>ignored</script>",
    routing: { source: "evaluated", mode: "fixture", revision: 3, samples: 25, verified: 23 },
    review: { mode: "paired", observations: 2, assertions: 1, used: 2, maximum: 8, vetoes: 1,
      findings: [{ role: "critic", claim: 1, problem: "conflicting_observation", evidence: ["dom-4"] }] },
  }} />);
  expect(html).toContain("Fixture environment · partial");
  expect(html).toContain("conflicting observation · dom-4");
  expect(html).toContain("23 of 25 tasks verified");
  expect(html).not.toContain("<script>");
});

it("surfaces the need to reconcile an interrupted action and handles older APIs", () => {
  expect(renderToStaticMarkup(<DecisionRecord />)).toBe("");
  expect(renderToStaticMarkup(<DecisionRecord assessment={{ runtime: "configured", outcome: "unverified_effect" }}/>))
    .toContain("Check the site before retrying");
});
