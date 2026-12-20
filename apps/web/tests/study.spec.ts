import { expect, test, type Page } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { join } from "node:path";

// Rehearsals stay in the expiring preview. Never enroll a test session in the real study.
const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true });
async function inspect(page: Page, name: string) {
  await page.evaluate(async () => {
    await document.fonts.ready;
    window.scrollTo(0, 0);
  });
  const audit = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();
  expect(audit.violations.map((v) => [v.id, v.nodes.map((n) => n.target)])).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
  if (process.env.PW_STUDY_CAPTURES) {
    await page.screenshot({ path: join(process.env.PW_STUDY_CAPTURES, name + ".png"), fullPage: true });
  }
}
test("Study preview uses the structured engine, resumes and keeps test answers out of reports", async ({
  page,
}) => {
  const failures: string[] = [];
  page.on("pageerror", (e) => failures.push(e.message));
  page.on("console", (m) => {
    if (m.type() === "error") failures.push(m.text());
  });
  page.on("request", (request) => {
    if (request.method() === "POST" && !request.url().includes("?preview=true"))
      failures.push("Unexpected POST");
  });
  page.on("response", (r) => {
    if (r.status() >= 400) failures.push(String(r.status()));
  });
  await page.goto("/study");
  await expect(page.getByRole("heading", { name: "Which headline would you publish?" })).toBeVisible();
  await inspect(page, "start");
  await page.goto("/study/preview");
  await page.getByLabel("Usual tool").selectOption("calculator");
  await page.getByRole("checkbox").check();
  await button(page, "Continue").press("Enter");
  for (const order of [1, 2]) {
    await button(page, "Start task " + order).click();
    await expect(page.getByRole("timer")).toBeVisible();
    const name = await page.locator("main h1").innerText();
    const assisted = await page.getByText("Check with Rowproof").isVisible();
    await page.reload();
    await expect(page.locator("main h1")).toHaveText(name);
    await expect(page.getByRole("timer")).toBeVisible();
    if (assisted) {
      await expect(button(page, "Submit sentence")).toBeDisabled();
      await page.getByLabel("Paste this CSV only").fill("different");
      await expect(button(page, "Investigate")).toBeDisabled();
      await button(page, "Insert supplied CSV").click();
      await button(page, "Investigate").click();
      await expect(page.getByRole("region", { name: "Rowproof check" })).toContainText("Synthetic task-");
    } else {
      await expect(button(page, "Investigate")).toHaveCount(0);
    }
    await page.getByLabel("Can the draft run as written?").selectOption("revise");
    await page.locator("input[name=first]").fill("10.00");
    await page.locator("input[name=second]").fill("12.00");
    for (const i of [0, 1, 2]) await page.locator("select[name=lead" + i + "]").selectOption("tie");
    await page.locator("select[name=source]").selectOption("table");
    await expect(page.locator("form .study-note")).toContainText("10.00%");
    await inspect(page, assisted ? "assisted" : "unassisted");
    await button(page, "Submit sentence").click();
    await page.getByLabel("How confident").selectOption("3");
    await button(page, "Continue").click();
  }
  const again = page.getByLabel("Would you use Rowproof again to check a headline?");
  await expect(again).toHaveValue("");
  await again.selectOption("unsure");
  await inspect(page, "closing-feedback");
  await button(page, "Finish study").click();
  await expect(page.getByRole("heading", { name: "Thank you for taking part" })).toBeVisible();
  await button(page, "Withdraw and delete").click();
  await button(page, "Delete my study data").click();
  await expect(page.getByRole("heading", { name: "Study data deleted" })).toBeVisible();
  await page.goto("/study/results");
  await expect(page.getByRole("link", { name: "Download report" })).toBeVisible();
  const download = page.getByRole("link", { name: "Download report" });
  await download.hover();
  await expect(download).toHaveCSS("color", "rgb(255, 255, 255)");
  const [report] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("link", { name: "Download report" }).click(),
  ]);
  expect(report.suggestedFilename()).toMatch(/^rowproof-study-[a-f0-9]+\.json$/);
  await inspect(page, "results");
  expect(failures).toEqual([]);
});

test("Study layout fits touch devices and withdrawal works during a task", async ({ page }) => {
  for (const [width, height] of [
    [768, 1024],
    [390, 844],
  ]) {
    await page.setViewportSize({ width, height });
    await page.goto("/study/preview");
    await page.getByLabel("Usual tool").selectOption("spreadsheet");
    await inspect(page, width + "-preview");
    await page.getByRole("checkbox").check();
    await button(page, "Continue").click();
    await button(page, "Start task 1").click();
    await expect(page.getByRole("timer")).toBeVisible();
    await inspect(page, width + "-task");
    await button(page, "Withdraw and delete").click();
    await button(page, "Delete my study data").click();
    await expect(page.getByRole("heading", { name: "Study data deleted" })).toBeVisible();
  }
});
