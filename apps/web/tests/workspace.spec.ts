import { expect, test, type Page } from "@playwright/test";

const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true });
const checkWidth = async (page: Page) => {
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
};

test("home and about lead to the direct editor without starting an investigation", async ({ page }) => {
  const posts: string[] = [];
  page.on("request", (request) => {
    if (request.method() === "POST") posts.push(request.url());
  });
  await page.goto("/about");
  const home = page.getByRole("link", { name: "Rowproof home" });
  const headline = page.getByRole("heading", { name: "A headline can be true and still be misleading." });
  await expect(headline).toBeVisible();
  await home.click();
  await expect(page).toHaveURL("/");
  await expect(headline).toBeVisible();
  await button(page, "Menu").click();
  await page.getByRole("dialog").getByRole("link", { name: "Check a claim" }).click();
  await expect(page).toHaveURL("/check");
  await expect(page.getByRole("textbox", { name: "Claim", exact: true })).toBeVisible();
  await home.click();
  await expect(page).toHaveURL("/");
  await expect(headline).toBeVisible();
  expect(posts).toEqual([]);
});

test("landing, navigation, airline reversal, source, adjustments and checked export", async ({
  page,
  context,
}) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "A headline can be true and still be misleading." })).toBeVisible();
  await expect(page.locator("#opening")).toHaveCount(0);
  await button(page, "Menu").click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.locator("#start").getByRole("link", { name: "Launch dashboard" }).click();
  await expect(page.locator(".statistics")).toContainText("11,000");
  await button(page, "Collapse sidebar").click();
  await button(page, "Expand sidebar").click();
  await button(page, "Investigate").click();
  await expect(page.getByRole("heading", { name: "Supported overall." })).toBeVisible();
  await expect(page.locator(".qualification")).toContainText("all five airports");
  await button(page, "10.89%").click();
  await expect(page.getByRole("dialog")).toContainText("AW-PHX");
  await page.keyboard.press("Escape");
  await button(page, "Equal mix").click();
  await expect(page.locator(".adjustment")).toContainText("+6.58 pp");
  await button(page, "Exclude Phoenix").click();
  await expect(page.locator(".adjustment")).toContainText("+5.08 pp");
  await button(page, "Reset").click();
  await page.locator(".limits > summary").click();
  await button(page, "Apply minimum").click();
  await expect(page.locator(".adjustment")).toContainText("+4.66 pp");
  await page.getByRole("button", { name: /Smallest gap/ }).click();
  await expect(page.locator(".adjustment")).toContainText("Smallest gap");
  await expect(page.locator(".adjustment")).toContainText("+4.66 pp");
  await button(page, "Verify evidence").click();
  await expect(page.locator(".success")).toContainText("Verified");
  await button(page, "Review wording").click();
  await button(page, "Apply and recheck").click();
  await button(page, "Copy sourced sentence").click();
  await expect(button(page, "Copied")).toBeVisible();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toContain("Alaska");
  const download = page.waitForEvent("download");
  await page.getByText("Download evidence", { exact: true }).click();
  expect((await download).suggestedFilename()).toMatch(/\.zip$/);
  await page.reload();
  await expect(page.locator(".qualification")).toContainText("all five airports");
  await button(page, "Test objection").click();
  await expect(page.getByText("Original investigation")).toBeVisible();
  expect(errors).toEqual([]);
});

test("mobile import, preview, exact tie and replay", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await checkWidth(page);
  await page.locator("#start").getByRole("link", { name: "Launch dashboard" }).click();
  await button(page, "Open menu").click();
  await page.getByRole("dialog").getByText("Paste a table").click();
  await button(page, "Use synthetic example").click();
  await button(page, "Preview table").click();
  await expect(button(page, "Confirm and use table")).toBeEnabled();
  await checkWidth(page);
  await button(page, "Confirm and use table").click();
  await button(page, "Investigate").click();
  await expect(page.locator(".statistics")).toContainText("76.67%");
  await button(page, "Find tipping point").click();
  await page.getByRole("button", { name: /Jump to tie at 90.625%/ }).click();
  await expect(page.locator(".adjustment")).toContainText("0.00 pp");
  await checkWidth(page);
  await button(page, "Verify evidence").click();
  await expect(page.locator(".success")).toContainText("Verified");
});

test("invalid counts can be corrected without reloading", async ({ page }) => {
  await page.goto("/import");
  await button(page, "Use synthetic example").click();
  const area = page.getByLabel("CSV or TSV", { exact: true });
  const valid = await area.inputValue();
  await area.fill(valid.replace("2,20", "21,20"));
  await button(page, "Preview table").click();
  await button(page, "Confirm and use table").click();
  await expect(page.getByRole("alert")).toContainText("C3");
  await area.fill(valid);
  await button(page, "Preview table").click();
  await button(page, "Confirm and use table").click();
  await expect(page).toHaveURL(/check\?data=custom/);
});

test("choose an Excel sheet, skip totals and verify counts", async ({ page }) => {
  await page.goto("/import");
  await page.locator("input[type=file]").setInputFiles("../../examples/synthetic-messy.xlsx");
  await button(page, "Preview table").click();
  await page.getByRole("combobox", { name: "Sheet", exact: true }).selectOption("Results");
  await expect(page.getByLabel("Header row")).toHaveValue("3");
  await page.getByText("Labels, source and rows to skip").click();
  await page.getByLabel("Skip rows", { exact: true }).fill("9");
  await button(page, "Confirm and use table").click({ timeout: 5000 });
  await button(page, "Investigate").click();
  await expect(page.locator(".statistics")).toContainText("76.67%");
  await button(page, "Verify evidence").click();
  await expect(page.locator(".success")).toContainText("Verified");
});

test("clarification, keyboard submission and session history", async ({ page }) => {
  await page.goto("/check");
  const claim = page.getByRole("textbox", { name: "Claim" });
  await claim.fill("America West had fewer delays");
  await claim.press("Control+Enter");
  await expect(page.getByRole("heading", { name: "Clarify the claim" })).toBeVisible();
  await page.getByRole("button", { name: /rate/i }).first().click();
  await expect(page.locator(".statistics")).toContainText("10.89%");
  await page.getByRole("link", { name: "Investigations", exact: true }).click();
  await page.locator(".history-link").first().click();
  await expect(page.locator(".statistics")).toContainText("10.89%");
});

test("other samples and small screens stay usable", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 760 });
  for (const id of ["admissions", "carriers", "campaign"]) {
    await page.goto("/check?data=" + id);
    await checkWidth(page);
    await button(page, "Investigate").click();
    await expect(page.locator(".statistics")).toBeVisible();
    await checkWidth(page);
    await button(page, "Pooled mix").click();
    await expect(page.locator(".adjustment")).toBeVisible();
    await checkWidth(page);
  }
});
