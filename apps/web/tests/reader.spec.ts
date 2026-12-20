import { test, expect, type Page } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

async function enableControls(page: Page) {
  await page.route("**/api/v1/datasets", async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...await response.json(), live_available: true } });
  });
}

test("a simulated heading proposal is visible and reversible before a real calculation", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await enableControls(page);
  let calls = 0;
  await page.route("**/imports/*/suggest", async (route) => {
    calls++;
    expect(route.request().postDataJSON().send_headings_to_nexus).toBe(true);
    await route.fulfill({ json: {
      status: "validated", reason: null, columns: { group: "A", stratum: "B", events: "C", total: "D" },
      sent: [], trace: { returned: "test-only", duration_ms: 77 },
    } });
  });
  await page.goto("/");
  await page.getByRole("link", { name: "Try the dispatch log" }).click();
  await expect(page.getByLabel("CSV or TSV")).toHaveValue(/Logistics partner/);
  await page.getByRole("button", { name: "Preview table" }).click();
  await page.getByText("Ask Nexus about unfamiliar headings").click();
  await page.getByText("Preview the headings to send").click();
  await expect(page.locator("details").filter({ hasText: "Preview the headings" }).last()).not.toContainText("Swift");
  const send = page.getByRole("button", { name: "Send headings and suggest columns" });
  const events = page.getByLabel("Events", { exact: true });
  const original = await events.inputValue();
  expect(calls).toBe(0);
  await send.click();
  await expect(events).toHaveValue("C");
  await expect(page.getByText(/Nexus Auto · test-only/)).toBeVisible();
  const issues = await new AxeBuilder({ page }).withTags(["wcag2a","wcag2aa","wcag21aa"]).analyze();
  expect(issues.violations.map((v) => v.id)).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await page.getByRole("button", { name: "Restore my choices" }).click();
  await expect(events).toHaveValue(original);
  await send.click();
  await page.getByRole("button", { name: "Confirm and use table" }).click();
  await page.getByRole("button", { name: "Investigate", exact: true }).click();
  await expect(page.locator(".statistics")).toContainText("9.17%");
  await expect(page.locator(".statistics")).toContainText("17.50%");
  await expect(page.getByText("Ask Nexus to interpret this follow-up")).toHaveCount(0);
  expect(calls).toBe(2);
});

test("a fixed-rule demo permits a one-step opt-in for a public follow-up", async ({ page }) => {
  await enableControls(page);
  await page.goto("/");
  await page.getByRole("button", { name: "See the airline reversal" }).click();
  const opt = page.getByRole("checkbox", { name: /Ask Nexus to interpret/ });
  await expect(opt).not.toBeChecked();
  await opt.check();
  await page.getByLabel("What would you change?").fill("Exclude Seattle.");
  let seen = false;
  await page.route("**/runs/*/challenge", async (route) => {
    const body = route.request().postDataJSON();
    expect(body.mode).toBe("live");
    // Never spend credits for browser regression. Exercise the real fixed-rule endpoint instead.
    seen = true;
    await route.continue({ postData: JSON.stringify({ ...body, mode: "structured" }) });
  });
  await page.getByRole("button", { name: "Test objection" }).click();
  await expect(page.locator(".prior")).toContainText("Original investigation");
  await expect(page.locator(".claim")).toContainText("excluding Seattle");
  expect(seen).toBe(true);
});

test("reopening a confirmed table for a count edit keeps the source and rate", async ({ page }) => {
  await page.goto("/import?example=dispatch");
  const button = (name: string) => page.getByRole("button", { name, exact: true });
  await button("Preview table").click();
  for (const [name, letter] of Object.entries({ Group: "A", Category: "B", Events: "C", Total: "D" })) {
    await page.getByLabel(name, { exact: true }).selectOption(letter);
  }
  await button("Confirm and use table").click();
  await button("Investigate").click();
  await page.getByRole("link", { name: "Edit table" }).first().click();
  const area = page.getByLabel("CSV or TSV");
  await area.fill((await area.inputValue()).replace(",6,100", ",9,100"));
  await expect(area).toHaveValue(/,9,100/);
  await button("Preview table").click();
  await expect(page.getByLabel("Source note")).toHaveValue("Synthetic dispatch log for practice");
  await expect(page.getByLabel("Rate name")).toHaveValue("late delivery rate");
});

test("route and losing-direction drafts never offer a different comparison", async ({ page }) => {
  for (const [data, claim, reason] of [
    ["carriers", "Delta had a lower late-arrival rate than Southwest on flights from Atlanta to Denver.", "route or destination"],
    ["campaign", "Campaign B trailed Campaign A on conversion rates by at most 49 percentage points overall.", "higher or lower"],
  ]) {
    await page.goto("/check?data=" + data);
    await page.getByRole("textbox", { name: "Claim", exact: true }).fill(claim);
    await page.getByRole("button", { name: "Investigate", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Clarify the claim" })).toBeVisible();
    await expect(page.getByText(reason, { exact: false }).first()).toBeVisible();
    await expect(page.locator(".statistics")).toHaveCount(0);
    await expect(page.getByText("Selecting a reading starts", { exact: false })).toHaveCount(0);
  }
});

test("a parallel count warning requires an editor to settle the denominator", async ({ page }) => {
  await enableControls(page);
  await page.route("**/imports/*/suggest", (route) => route.fulfill({ json: {
    status: "validated", reason: "competing_counts", columns: { group: "A", stratum: "B", events: "C", total: null },
    sent: [], trace: { returned: "test-only", duration_ms: 1 },
  } }));
  await page.goto("/import");
  await page.getByLabel("CSV or TSV").fill("Team,Region,Incidents,Trips started,Trips completed\nEast,A,2,100,98\nEast,B,1,50,40\nWest,A,3,90,80\nWest,B,3,50,45");
  await page.getByRole("button", { name: "Preview table" }).click();
  await page.getByText("Ask Nexus about unfamiliar headings").click();
  await page.getByRole("button", { name: "Send headings and suggest columns" }).click();
  await expect(page.getByText(/Several columns count/)).toBeVisible();
  const confirm = page.getByRole("button", { name: "Confirm and use table" });
  await expect(confirm).toBeDisabled();
  await page.getByLabel("Total", { exact: true }).selectOption("D");
  await expect(confirm).toBeEnabled();
  await expect(page.locator(".rate-definition")).toContainText("Incidents divided by Trips started");
});
