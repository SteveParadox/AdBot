import { test, expect } from "@playwright/test";
test("administrator saves custom user agent and duplicates reusable profile",async({page,request})=>{
 const key="e2e-local-key-000000000000000000000000";
 await page.goto("/");await page.getByLabel("Workspace API key").fill(key);
 await page.getByRole("button",{name:"Connect workspace"}).click();
 await page.getByRole("button",{name:"Content",exact:true}).click();
 await page.getByText("Identity settings and network diagnostics",{exact:true}).click();
 await expect(page.getByRole("heading",{name:"User-Agent management"})).toBeVisible();
 await page.getByLabel("Global User-Agent",{exact:true}).fill("Adbot-Compatibility-Test/7 (approved)");
 await page.getByRole("button",{name:"Duplicate profile"}).first().click();
 await page.getByRole("button",{name:"Save User-Agent settings"}).click();
 await expect(page.getByText("User-Agent configuration saved",{exact:true})).toBeVisible();
 const response=await request.get("/api/admin/user-agents",{headers:{Authorization:"Bearer "+key}});
 const config=await response.json();expect(config.global_value).toBe("Adbot-Compatibility-Test/7 (approved)");
 expect(config.profiles.length).toBe(2);
 await page.getByRole("button",{name:"Restore global default"}).click();
 await page.getByRole("button",{name:"Save User-Agent settings"}).click();
 await expect(page.getByLabel("Global User-Agent",{exact:true})).toHaveValue("");
});

// The request fixture can already be closed when a test times out. Give
// teardown its own context and leave the original failing action in the trace.
const identityTest = test.extend<{ restoreIdentity: void }>({
  restoreIdentity: [async ({ playwright, baseURL }, use) => {
    const admin = await playwright.request.newContext({
      baseURL,
      extraHTTPHeaders: { Authorization: "Bearer e2e-local-key-000000000000000000000000" },
    });
    const path = "/api/admin/user-agents";
    try {
      const initial = await (await admin.get(path, { failOnStatusCode: true })).json();
      await use();
      const latest = await (await admin.get(path, { failOnStatusCode: true })).json();
      if (latest.revision !== initial.revision) {
        await admin.post(path, {
          data: { revision: latest.revision, global_value: initial.global_value,
            profiles: initial.profiles, services: initial.services },
          failOnStatusCode: true,
        });
      }
    } finally {
      await admin.dispose();
    }
  }, { auto: true }],
});

identityTest.use({ trace: process.env.ADBOT_EDITOR_TRACE === "1" ? "on" : "retain-on-failure" });
identityTest("weighted identity editor preserves partial JSON and comma-separated typing", async ({page, request}) => {
  const key = "e2e-local-key-000000000000000000000000";
  const headers = {Authorization: "Bearer " + key};
  await test.step("Edit compatible clients in the protected default profile", async () => {
    await page.goto("/");
    await page.getByLabel("Workspace API key").fill(key);
    await page.getByRole("button", {name: "Connect workspace"}).click();
    await page.getByRole("button", {name: "Content", exact: true}).click();
    await page.getByText("Identity settings and network diagnostics", {exact: true}).click();
    const profile = page.locator("fieldset").filter({hasText: "Protected default"});
    const clients = profile.getByLabel("Compatible clients (comma separated)");
    await clients.fill("chromium");
    await clients.press("End");
    await clients.pressSequentially(",firefox");
    await expect(clients).toHaveValue("chromium,firefox");
  });
  const browser = page.locator("fieldset").filter({has: page.getByRole("combobox", {name: "browser rotation", exact: true})});
  const weights = browser.getByLabel("Profile weights JSON");
  const save = page.getByRole("button", {name: "Save User-Agent settings"});
  await test.step("Choose weighted browser rotation and validate incomplete input", async () => {
    const rotation = browser.getByRole("combobox", {name: "browser rotation", exact: true});
    await expect(rotation).toBeEnabled();
    await rotation.selectOption("weighted");
    await browser.getByLabel("Rotation profile IDs (comma separated)").fill("app-default");
    await weights.fill("{");
    await expect(weights).toHaveValue("{");
    await save.click();
    await expect(page.getByRole("alert")).toBeVisible();
  });
  await test.step("Complete the JSON and verify persisted weights and clients", async () => {
    await weights.fill('{"app-default":');
    await weights.press("End");
    await weights.pressSequentially("3}");
    await expect(weights).toHaveValue('{"app-default":3}');
    await save.click();
    await expect(page.getByText("User-Agent configuration saved", {exact: true})).toBeVisible();
    const saved = await (await request.get("/api/admin/user-agents", {headers})).json();
    expect(saved.services.browser.weights).toEqual({"app-default": 3});
    expect(saved.profiles[0].clients).toEqual(["chromium", "firefox"]);
  });
});
