import { expect, test, type Page } from "@playwright/test";
import { defaults } from "../src/api";

function example() {
  const objective = "Find 100 eligible businesses and cite their sources.";
  return {
    id: "task-1", website_id: "site-1", job_type: "agent", status: "failed", pages_visited: 11,
    created_at: 1, started_at: 2, completed_at: 702, priority: 0, depends_on: null, objective,
    mode: "supervised", options: {max_steps: 100, max_tokens: 50000, success_criteria: [objective], memory_enabled: true},
    result: {partial: true, verification: {complete: false, missing_criteria: [objective]},
      structured_records: [{fields: {Name: "Sample firm"}, source_url: "https://source.test", step_id: 1}]},
    memory: {answers: ["private-answer"], internal: "private-memory"},
    pending_step_id: null, prompt_tokens: 8220, completion_tokens: 520, model_calls: 4, model_latency_ms: 5300,
    execution: {
      strategy: "structured_discovery", provider: "local", unique_records: 80, matched_records: 73, evidence_count: 73,
      directory_pages: 4, recovery_actions: 1, prevented_repetitions: 2, advertised_total: 120,
      assessment: {
        runtime: "fixture", outcome: "partial", model: "test-model",
        objective_outcome: {version: 1, unit: "records", outcome: "verified_partial", verified_count: 73,
          required_count: 100, missing: ["record_count"]},
        record_review: {outcome: "verified_partial", verified_count: 73, required_count: 100,
          duplicate_count: 2, missing: ["record_count", "duplicate_identity"]},
        effects: {confirmed: 0, uncertain: 0, blocked_duplicates: 1},
        review: {version: 2, mode: "paired", roles: ["analyst", "critic", "researcher"], used: 4,
          maximum: 12, reused: ["critic"], observations: 73, assertions: 3, findings: [], vetoes: 0},
      },
    },
    planning: {
      generation: 2, active_subtask: null, warnings: [], specification: {
        objective, instruction_clauses: [objective], constraints: [], success_criteria: [objective], output_format: "answer",
        ambiguities: [], quantity: {minimum: 100, maximum: null}, allowed_domains: ["source.test"],
        permissions: {form_input: false, read_search: true, downloads: false},
      },
      plan: {intent: {secondary_objectives: [], entities: [], optional_outcomes: [], ambiguities: []},
        subtasks: [{id: "check", description: "Check eligibility", dependencies: ["collect"], status: "blocked",
          attempts: 2, actions: 4, step_budget: 30, kind: "verify", outcome: "Insufficient records"}]},
      adaptation: {step: 11, steps_left: 3, strategy: "alternative_source", reason: "Coverage stalled", stagnation: 4},
      observed_progress: {step: 11, gains: ["observations"], stagnation: 2, coverage_stalls: 4,
        current: {observations: 73, criteria: 0, dependencies: 2, observed_records: 80, verified_records: 73}},
      replans: [{generation: 2, classification: "recoverable", reason: "Source changed", subtask_id: "check"}],
    },
    budget: {elapsed_seconds: 700, remaining_seconds: 0, remaining_pages: 20, remaining_tokens: 500,
      remaining_model_calls: 0, adaptive_tier: "complex"},
  };
}

async function workspace(page: Page, overrides: Record<string, unknown> = {}) {
  const task: Record<string, any> = {...example(), ...overrides};
  const writes: {path: string; body?: unknown}[] = [];
  const reads: string[] = [];
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.addInitScript(() => sessionStorage.setItem("adbot-token", "fixture-workspace"));
  await page.route("**/api/**", async route => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path === "/api/events") return route.fulfill({status: 404});
    if (request.method() !== "GET") {
      writes.push({path, body: request.postData() ? request.postDataJSON() : undefined});
      if (path.endsWith("/pause")) task.status = "paused";
      if (path.endsWith("/resume")) task.status = "running";
      if (path.endsWith("/cancel")) task.status = "cancelled";
      if (path.endsWith("/review")) task.pending_step_id = null;
      return route.fulfill({json: path.endsWith("/preview") ? task.planning : task});
    }
    reads.push(path);
    let json: unknown = {items: [], total: 0};
    if (path.endsWith("/websites")) json = {items: [{id: "site-1", name: "Sample site",
      base_url: "https://source.test", allowed_domains: ["source.test"], configuration: defaults}], total: 1};
    if (path.endsWith("/agent/config")) json = {max_steps: 100, max_tokens: 50000, configured: true,
      provider: "local", model: "test-model", memory_enabled: true};
    if (path.endsWith("/agent/metrics")) json = {tasks: 1, success_rate: 1};
    if (path.endsWith("/agent/tasks")) json = {items: [task], total: 1};
    if (path.endsWith("/agent/tasks/task-1")) json = task;
    if (path.endsWith("/task-1/steps")) json = {items: [{
      id: task.pending_step_id ?? 7, number: 7, status: task.pending_step_id ? "waiting_user" : "succeeded",
      approved: null, user_answer: "private-input", observation: {url: "https://source.test/"},
      decision: {decision: task.pending_step_id ? "ASK_USER" : "OBSERVE", text: "Which region?",
        reason: "Scope needed", expected_result: "Region", internal: "private-decision"},
      outcome: {private: "private-outcome"},
    }], total: 7};
    if (path.endsWith("/experience")) json = {sample: 0, groups: []};
    await route.fulfill({json});
  });
  await page.goto("/?tab=agent");
  await expect(page.getByRole("button", {name: "Inspect task"})).toBeVisible();
  return {task, reads, writes, errors};
}

test("pending local review keeps the controls accessible before findings exist", async ({page}) => {
  const {errors} = await workspace(page, {status: "running", completed_at: null, result: {},
    execution: {strategy: "general", assessment: {runtime: "configured", outcome: "unresolved",
      review: {version: 2, mode: "pending", vetoes: 1}}}});
  await page.getByRole("button", {name: "Inspect task"}).click();
  await expect.poll(async () => errors.length || await page.getByRole("button", {name: "Stop agent"}).count()).toBeGreaterThan(0);
  expect(errors).toEqual([]);
  await expect(page.getByText("Evidence review pending")).toBeVisible();
  await expect(page.getByRole("button", {name: "Stop agent"})).toBeEnabled();
});

test("an unknown external effect overrides older completion flags and blocks a misleading export", async ({page}) => {
  const {writes} = await workspace(page, {status: "completed", result: {
    verification: {complete: true}, claims: [], artifact: {format: "csv", download_url: "/api/extraction/exports/task-1/download"}},
    execution: {strategy: "general", assessment: {runtime: "configured", outcome: "verified",
      effects: {confirmed: 1, uncertain: 1, blocked_duplicates: 2}, objective_outcome: {
        version: 1, outcome: "external_outcome_unknown", verified_count: 0, required_count: null, unit: "claims", missing: ["receipt"]}}}});
  await page.getByRole("button", {name: "Inspect task"}).click();
  await expect(page.getByRole("heading", {name: "Decision and verification"})).toBeVisible();
  await expect(page.getByRole("heading", {name: "Verified task result"})).toHaveCount(0);
  await expect(page.getByRole("button", {name: /Download verified/})).toHaveCount(0);
  await expect(page.getByText(/Check the site before retrying/)).toBeVisible();
  await expect(page.getByText(/2 duplicate actions blocked/)).toBeVisible();
  expect(writes).toEqual([]);
});

test("job history separates objective outcomes and exposes only public diagnostics on mobile", async ({page}) => {
  await page.setViewportSize({width: 390, height: 844});
  const {reads, writes, errors} = await workspace(page);
  await expect(page.getByText("Verified success")).toHaveCount(0);
  await page.getByRole("button", {name: "Inspect task"}).click();
  await expect(page.getByRole("heading", {name: "Partial task result"})).toBeVisible();
  await expect(page.getByText("Sample firm")).toBeVisible();
  await expect(page.getByText(/73 of 100 records verified/)).toBeVisible();
  await expect(page.getByText(/Coverage stalled/)).toBeVisible();
  await expect(page.getByText("Session memory")).toBeVisible();
  await page.getByText("Session memory").click();
  await expect(page.locator("body")).not.toContainText("private-");
  await expect(page.getByText(/critic.*checkpoint/i)).toBeVisible();
  expect(reads.filter(path => path.endsWith("/tasks/task-1"))).toHaveLength(1);
  expect(writes).toEqual([]);
  expect(errors).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});

test("changing a target revokes its confirmation and token limits reach preview and submit", async ({page}) => {
  const {writes} = await workspace(page);
  await page.getByLabel("Natural-language objective").fill(example().objective);
  const target = page.getByLabel("Task starting URL");
  const approval = page.getByLabel("I authorize browser automation on this URL.");
  await target.fill("https://first.test");
  await approval.check();
  await target.fill("https://second.test");
  await expect(approval).not.toBeChecked();
  await page.getByRole("button", {name: "Start agent task"}).click();
  expect(writes).toEqual([]);
  await page.getByLabel("Agent target").selectOption("site-1");
  const limit = page.getByLabel("Maximum model tokens");
  const preview = page.getByRole("button", {name: "Preview task understanding"});
  await limit.fill("50001");
  await preview.click();
  await limit.fill("1999");
  await page.getByRole("button", {name: "Start agent task"}).click();
  expect(writes).toEqual([]);
  await limit.fill("2500");
  await preview.click();
  await expect(page.getByText(/Record target · minimum 100/)).toBeVisible();
  await page.getByRole("button", {name: "Start agent task"}).click();
  await expect(page.getByRole("heading", {name: example().objective})).toBeVisible();
  expect(writes.map(item => item.path)).toEqual(["/api/agent/preview", "/api/agent/tasks"]);
  for (const {body} of writes) expect(body).toMatchObject({
    max_tokens: 2500, website_id: "site-1", allow_form_input: false, mode: "supervised",
  });
});

test("blank token limit preserves the automatic budget, with a fresh preview on edits", async ({page}) => {
  const {writes} = await workspace(page);
  await page.getByLabel("Agent target").selectOption("site-1");
  await page.getByLabel("Natural-language objective").fill(example().objective);
  const submitted = Promise.withResolvers<void>();
  const changed = Promise.withResolvers<void>();
  await page.route("**/api/agent/preview", async route => {
    submitted.resolve();
    await changed.promise;
    return route.fulfill({json: example().planning});
  });
  await page.getByRole("button", {name: "Preview task understanding"}).click();
  await submitted.promise;
  await page.getByLabel("Maximum agent steps").fill("10");
  changed.resolve();
  const start = page.getByRole("button", {name: "Start agent task"});
  await expect(start).toBeEnabled();
  await expect(page.getByRole("region", {name: "Task plan"})).toHaveCount(0);
  await start.click();
  await expect.poll(() => writes.length).toBe(1);
  expect(writes[0].body).toMatchObject({max_steps: 10});
  expect(writes[0].body).not.toHaveProperty("max_tokens");
});

test("a stale review refreshes without resending or forwarding the old reply", async ({page}) => {
  const {task, writes} = await workspace(page, {status: "waiting_user", result: {}, pending_step_id: 31, completed_at: null});
  await page.getByRole("button", {name: "Inspect task"}).click();
  const reply = page.getByLabel("Reply or additional instruction");
  const approve = page.getByRole("button", {name: "Approve and continue"});
  await expect(approve).toBeDisabled();
  await reply.fill("Old scope");
  await page.route("**/api/agent/tasks/task-1/review", route => {
    expect(route.request().postDataJSON()).toEqual({step_id: 31, approved: true, answer: "Old scope"});
    task.pending_step_id = 32;
    return route.fulfill({status: 409, json: {detail: "Stale review"}});
  }, {times: 1});
  await approve.click();
  await expect(page.getByText("Stale review")).toBeVisible();
  await expect(reply).toHaveValue("");
  await expect(approve).toBeDisabled();
  await page.getByRole("button", {name: "Decline and replan"}).click();
  await expect(reply).toHaveCount(0);
  expect(writes).toEqual([{path: "/api/agent/tasks/task-1/review", body: {step_id: 32, approved: false, answer: ""}}]);
});

test("waiting, pause, resume and cancellation controls remain bound to this job", async ({page}) => {
  const {writes} = await workspace(page, {status: "waiting_user", result: {}, pending_step_id: 41, completed_at: null});
  await page.getByRole("button", {name: "Inspect task"}).click();
  await page.getByLabel("Reply or additional instruction").fill("Northern region");
  for (const name of ["Approve and continue", "Pause agent", "Resume agent", "Stop agent"]) {
    await page.getByRole("button", {name}).click();
  }
  await expect(page.getByRole("button", {name: "Stop agent"})).toHaveCount(0);
  expect(writes[0]).toEqual({path: "/api/agent/tasks/task-1/review",
    body: {step_id: 41, approved: true, answer: "Northern region"}});
  expect(writes.slice(1).map(item => item.path)).toEqual(["pause", "resume", "cancel"].map(action => "/api/jobs/task-1/" + action));
});

test("history and rollback are explicitly opened and constrained to the task site", async ({page}) => {
  const {reads} = await workspace(page);
  const requests: string[] = [];
  const reviews: unknown[] = [];
  const skill = {id: "version-2", skill_id: "mapping", state: "superseded", revision: 8, version: 2,
    digest: "a".repeat(64), source_job_id: "source-task", website_id: "site-1", evidence_ids: ["q1"], uses: 2,
    engine: "capture-matrix-v1", permission: "verified_output_only", capability: "structured_records", budget: {rows: 50},
    reviewed_at: 1, compatible: true, fields: ["Company"], operations: ["validate"], fixture_count: 5, failed_fixtures: 0};
  await page.route("**/api/memory/v1/experience**", route => {
    requests.push(new URL(route.request().url()).searchParams.get("namespace") || "");
    return route.fulfill({json: {sample: 0, groups: []}});
  });
  await page.route("**/api/skills/v1**", route => {
    const request = route.request();
    if (request.method() === "GET") {
      requests.push(new URL(request.url()).searchParams.get("website_id") || "");
      return route.fulfill({json: {items: [skill], total: 1}});
    }
    expect(new URL(request.url()).pathname).toBe("/api/skills/v1/version-2/review");
    reviews.push(request.postDataJSON());
    skill.state = "active";
    return route.fulfill({json: skill});
  });
  await page.getByRole("button", {name: "Inspect task"}).click();
  const scope = page.getByRole("region", {name: "Site history and skill reviews"});
  await expect(scope).toBeVisible();
  expect(requests).toEqual([]);
  await scope.getByText("Past outcomes and recurring failures").click();
  await expect(scope.getByText(/Sample of 0/)).toBeVisible();
  await scope.getByText("Review reusable skills").click();
  await scope.locator(".skill-version summary").click();
  await scope.getByRole("button", {name: "Roll back to v2"}).click();
  expect(reviews).toEqual([]);
  await scope.getByRole("button", {name: "Confirm rollback to v2"}).click();
  await expect(scope.getByText("Skill v2 is active.")).toBeVisible();
  expect(reviews).toEqual([{action: "rollback", revision: 8, digest: skill.digest}]);
  expect(requests).toEqual(["site-1", "site-1", "site-1"]);
  expect(reads.filter(path => path.endsWith("/tasks/task-1"))).toHaveLength(1);
});

test("unsent draft preview requires the captured identity, contact and source, with no automatic requests", async ({page}) => {
  const rows = Array.from({length: 4}, (_, i) => ({
    identity: "Company " + i, fields: {"Public email": "office-" + i + "@source.test"},
    source_url: "https://source.test/directory", step_id: i + 1,
  }));
  const drafts = rows.map((row, i) => ({
    identity: row.identity, contact: i === 1 ? "unbound@source.test" : row.fields["Public email"],
    evidence_id: "capture-" + row.step_id, status: "draft",
    body: "Draft for record " + i + " <b>Plain text</b>",
  }));
  const {writes, reads} = await workspace(page, {
    status: "completed",
    execution: {strategy: "general", assessment: {runtime: "fixture", outcome: "verified",
      objective_outcome: {version: 1, outcome: "verified_complete", unit: "records", verified_count: 4, required_count: 4, missing: []}}},
    result: {
      verification: {complete: true},
      evidence: rows.map((row, i) => ({id: "capture-" + row.step_id, step_id: row.step_id,
        quote: row.identity + " | " + row.fields["Public email"], url: i === 2 ? "https://other.test" : row.source_url})),
      report: {version: 1, requested: 4, qualifying: 4, duplicates: 0, disputed: 0, sources: 1, drafts},
      structured_records: rows,
    },
  });
  await page.getByRole("button", {name: "Inspect task"}).click();
  const summary = page.getByText("Preview unsent drafts (4)");
  await expect(summary).toBeVisible();
  await expect(page.locator("body")).not.toContainText("Draft for record");
  const before = reads.slice();
  await summary.click();
  await expect(page.getByText("Draft for record 0 <b>Plain text</b>")).toBeVisible();
  await expect(page.getByText("Draft evidence unavailable.")).toHaveCount(2);
  await expect(page.locator("body")).not.toContainText(/Draft for record [123]|unbound@/);
  await expect(page.getByRole("button", {name: /send/i})).toHaveCount(0);
  await expect(page.locator('a[href^="mailto:"]')).toHaveCount(0);
  expect(writes).toEqual([]);
  expect(reads).toEqual(before);
});

test("retry after a lost submission response keeps the same target and idempotency key", async ({page}) => {
  await workspace(page);
  let targets = 0;
  const keys = new Set<string>();
  let submitted = 0;
  await page.route("**/api/websites", route => {
    targets++;
    return route.fulfill({json: {id: "site-1"}});
  });
  await page.route("**/api/agent/tasks", route => {
    const request = route.request();
    const key = request.headers()["idempotency-key"];
    expect(key).toBeTruthy();
    keys.add(key);
    expect(request.postDataJSON().website_id).toBe("site-1");
    return ++submitted === 1 ? route.abort("connectionclosed") : route.fulfill({json: example()});
  });
  await page.getByLabel("Natural-language objective").fill(example().objective);
  await page.getByLabel("Task starting URL").fill("https://source.test");
  await page.getByLabel("I authorize browser automation on this URL.").check();
  const start = page.getByRole("button", {name: "Start agent task"});
  await start.click();
  await expect(page.getByRole("alert").filter({hasText: /fetch/i})).toBeVisible();
  await start.click();
  await expect(page.getByRole("heading", {name: example().objective})).toBeVisible();
  expect(submitted).toBe(2);
  expect(targets).toBe(1);
  expect(keys.size).toBe(1);
});

test("a revoked task read hides cached task details and approvals", async ({page}) => {
  await workspace(page, {status: "waiting_user", result: {}, pending_step_id: 41, completed_at: null});
  await page.getByRole("button", {name: "Inspect task"}).click();
  await expect(page.getByLabel("Reply or additional instruction")).toBeVisible();
  await page.route("**/api/agent/tasks/task-1", route =>
    route.fulfill({status: 403, json: {detail: "Task permission revoked"}}));
  await page.getByRole("button", {name: "Refresh workspace"}).click();
  await expect(page.getByText("Task permission revoked").first()).toBeVisible();
  await expect(page.getByRole("heading", {name: example().objective})).toHaveCount(0);
  await expect(page.getByLabel("Reply or additional instruction")).toHaveCount(0);
});
