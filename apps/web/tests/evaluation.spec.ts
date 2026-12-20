import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { join } from "node:path";

for (const width of [1440, 390]) {
  test(`inspect gains, misses and required stops, recalculate without inference at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    const sent: string[] = [];
    page.on("request", (req) => {
      if (req.method() === "POST" && req.url().includes("/api/v1/")) sent.push(req.postData() ?? "");
    });
    await page.goto("/method#testing");
    await page.getByRole("link", { name: "Inspect all 24 reader comparisons" }).click();
    await expect(page.getByRole("heading", { name: "When did Nexus help?" })).toBeVisible();
    await page.getByText("Earlier four-way tests", { exact: false }).click();
    const task = page.getByLabel("Recorded task");
    await expect(task.locator("option")).toHaveCount(10);
    await expect(page.locator(".trial-grid")).toContainText("Rowproof + Nexus");
    await expect(page.locator(".trial-case")).toContainText("Q23");
    await task.selectOption("Q28");
    await expect(page.locator(".comparison")).toContainText("Grading the headings alone");
    await expect(page.locator(".trial-case .reader-miss")).toHaveCount(2);
    await page.getByText("First responses, timing and estimated cost").click();
    await expect(page.locator(".trial-stats")).toContainText("$0.0100");
    await page.getByRole("button", { name: /First test/ }).click();
    await expect(task.locator("option")).toHaveCount(20);
    await expect(page.locator(".trial-grid")).toContainText("15/20");
    await expect(page.locator(".trial-case")).toContainText("Q08");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    await page.getByText("Earlier reader comparison", { exact: false }).click();
    const filter = page.getByLabel("Filter cases");
    const choose = page.getByLabel("Choose a case");
    await expect(choose.locator("option")).toHaveCount(24);
    await expect(page.locator(".reader-browser .reader-question")).toContainText("Seattle");
    const nexus = page.locator(".reader-case > .reader-pair .reader-response").filter({ hasText: "Nexus Auto" });
    await expect(nexus).toContainText("Matched after selection");
    await expect(nexus).toContainText("934 tokens");
    await page.getByText("Compare the revised readers on R08").click();
    await expect(page.locator(".reader-update .reader-response").first()).toContainText("excluding Seattle");
    await page.getByText("Compare the revised readers on R08").click();
    const output = process.env.EVIDENCE_DIR;
    if (output) await page.screenshot({ path: join(output, String(width), "comparison.png"), fullPage: true });
    await filter.selectOption("missed");
    await expect(choose.locator("option")).toHaveCount(5);
    await expect(page.locator(".reader-browser .reader-miss")).toHaveCount(2);
    await page.getByRole("button", { name: "Next", exact: true }).click();
    await expect(choose).toHaveValue("R09");
    await page.reload();
    await expect(choose).toHaveValue("R09");
    await filter.selectOption("stop");
    await expect(choose.locator("option")).toHaveCount(8);
    await expect(page.getByText("Recalculate reference plan")).toHaveCount(0);
    await filter.selectOption("helped");
    await expect(choose.locator("option")).toHaveCount(5);
    await choose.selectOption("R08");
    await page.getByText("Scoring, model calls and limitations").click();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    const issues = await new AxeBuilder({ page }).analyze();
    expect(issues.violations.map((v) => [v.id, v.nodes.map((n) => n.target)])).toEqual([]);
    expect(sent).toHaveLength(0);
    await page.getByRole("button", { name: "Recalculate reference plan" }).click();
    await expect(page).toHaveURL(/\/runs\//);
    await expect(page.getByText("Calculation and model details")).toBeAttached();
    expect(sent).toHaveLength(1);
    expect(JSON.parse(sent[0])).toMatchObject({
      dataset_id: "airlines", mode: "structured", interpret_with_nexus: false,
      plan: { filters: [{ values: ["LAX", "PHX", "SAN", "SFO"] }] },
    });
  });
}
