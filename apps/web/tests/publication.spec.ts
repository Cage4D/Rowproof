import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { writeFileSync } from "node:fs";
import { join } from "node:path";

const out = process.env.REVIEW_DIR;
const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true });

async function inspect(page: Page, name: string) {
  const width = page.viewportSize()!.width;
  await page.evaluate(async () => { await document.fonts.ready; });
  if (out) await page.screenshot({ path: join(out, String(width), name + ".png") });
  expect.soft(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), name).toBeLessThanOrEqual(0);
  const audit = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
  const issues = audit.violations.map((v) => [v.id, v.nodes.map((n) => [n.target, n.failureSummary])]);
  if (out) writeFileSync(join(out, String(width), name + ".json"), JSON.stringify(issues, null, 2));
  expect.soft(issues, name).toEqual([]);
}

for (const [width, height] of [[1280, 720], [820, 1100], [390, 844]]) {
  test.describe("Publication at " + width, () => {
    test.use({ viewport: {width, height}, hasTouch: width < 1000, deviceScaleFactor: process.env.THUMBNAILS ? 0.5 : 1 });
    test("airline headline through checked wording", async ({ page }) => {
      test.setTimeout(90000);
      const requests: string[] = [];
      page.on("request", (r) => { if (r.method() === "POST") requests.push(r.postData() ?? ""); });
      await page.goto("/");
      const launch = button(page, "See the airline reversal");
      await expect(launch).toBeInViewport();
      expect(requests).toEqual([]);
      await inspect(page, "landing");
      await launch.click();
      await expect(page.locator(".qualification")).toContainText("all five airports");
      expect(requests.map((r) => JSON.parse(r).mode)).toEqual(["structured"]);
      await inspect(page, "original");
      await button(page, "Equal mix").click();
      await expect(page.locator(".adjustment")).toContainText("Ranking reversed");
      await expect(page.locator(".adjustment")).toContainText("+6.58 pp");
      const phoenix = page.locator(".share-row").filter({hasText: "Phoenix"});
      await expect(phoenix).toContainText("72.73%");
      await expect(phoenix).toContainText("20.00%");
      await page.locator(".plot").scrollIntoViewIfNeeded();
      await inspect(page, "weights");
      await phoenix.locator("button").first().click();
      await expect(page.getByRole("dialog")).toContainText("AW-PHX");
      await inspect(page, "inspector");
      await page.keyboard.press("Escape");
      await page.getByRole("link", {name:"Review correction"}).click();
      await button(page,"Review wording").click();
      await button(page,"Apply and recheck").first().click();
      await expect(page.locator(".checked-copy")).toContainText("Alaska");
      await inspect(page, "checked");
      await button(page,"Verify evidence").click();
      await expect(page.locator(".success")).toContainText("Verified");
    });

    test("download and import an independent historical spreadsheet", async ({page}) => {
      test.setTimeout(90000);
      await page.goto("/import");
      await expect(button(page, "Preview table")).toBeDisabled();
      await inspect(page, "upload");
      await page.getByText(/Need a template/).click();
      const download = page.waitForEvent("download");
      await page.getByRole("link", { name:"Download the Excel workbook" }).click();
      const file = await download;
      expect(file.suggestedFilename()).toBe("passengers.xlsx");
      await page.getByLabel("Open file").setInputFiles({ name:file.suggestedFilename(),
        mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        buffer: await (await import("node:fs/promises")).readFile(await file.path()) });
      await button(page,"Preview table").click();
      await expect(button(page, "Confirm and use table")).toBeEnabled();
      await page.getByLabel("Rate name").fill("survival rate");
      await page.getByLabel("Category name").fill("ticket class");
      await page.getByLabel("Source note").fill("R datasets, Titanic, 1912");
      await inspect(page,"columns");
      await button(page, "Confirm and use table").click();
      await button(page, "Investigate").click();
      await expect(page.locator(".statistics")).toContainText("52.29%");
      await expect(page.locator(".statistics")).toContainText("36.62%");
      await inspect(page,"passengers");
      await button(page,"Verify evidence").click();
      await expect(page.locator(".success")).toContainText("Verified");
      page.on("dialog", d => d.accept());
      await button(page, "Delete table").click();
      await expect(page).toHaveURL(/\/import$/);
    });

    test("navigation and supporting pages", async ({page}) => {
      test.setTimeout(90000);
      for (const path of ["dashboard", "check", "datasets", "history", "method", "guide", "evidence", "study", "study/results"]) {
        await page.goto("/" + path);
        await expect(page.locator("main :is(h1, h2)").first()).toBeVisible();
        await inspect(page, path.replace("/", "-"));
      }
    });
  });
}

test("animated mix moves the signed gap and weights together, reduced motion skips both", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.goto("/");
  await button(page, "See the airline reversal").click();
  await expect(page.locator(".qualification")).toContainText("all five airports");
  await page.locator(".scenario-controls").getByRole("button", { name: "Equal mix" }).click();
  await expect(page.locator(".moving-gap")).toBeInViewport();
  await expect(page.locator(".share-bar").first()).toBeInViewport();
  const chart = page.locator(".plot");
  const animations = await chart.evaluate((element) => element.getAnimations({subtree:true}).map(a => (a as CSSAnimation).animationName));
  expect(animations.filter(name => name === "gap-shift")).toHaveLength(1);
  expect(animations.filter(name => name === "weight-shift")).toHaveLength(10);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await button(page,"Pooled mix").click();
  await expect(page.locator(".adjustment")).toContainText("Pooled mix");
  expect(await chart.evaluate(el => el.getAnimations({subtree:true}).length)).toBe(0);
});
