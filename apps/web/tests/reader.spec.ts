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
