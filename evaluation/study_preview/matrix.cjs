// Run only through matrix.py on its disposable loopback API.
const { stripVTControlCharacters } = require("node:util");
const { createRequire } = require("node:module");
const { join } = require("node:path");
const web = createRequire(join(__dirname, "../../apps/web/package.json"));
const { chromium, firefox, webkit, expect } = web("@playwright/test");
const { checkPreview, contextOptions, observe, origin, button, paths, devices, since } = require("./sessions.cjs");

async function airline(page, row, start) {
  await page.goto(origin + "/");
  const open = button(page, "See the airline reversal");
  await expect(open).toBeVisible();
  row.ready_ms = since(start);
  await open.click();
  await expect(page.locator(".qualification")).toContainText("all five airports");
  await expect(page.locator(".statistics")).toContainText("10.89%");
  await expect(page.locator(".statistics")).toContainText("13.27%");
  await expect(page.locator(".qualification")).toBeInViewport();
  row.reversal_ms = since(start);
  await button(page, "Equal mix").click();
  await expect(page.locator(".adjustment")).toContainText("+6.58 pp");
  await expect(page.locator(".adjustment")).toContainText("Ranking reversed");
  row.equal_mix_ms = since(start);
  await page.getByRole("link", { name: "Review correction" }).click();
  await button(page, "Review wording").click();
  await button(page, "Apply and recheck").first().click();
  const copy = page.locator(".checked-copy");
  await expect(copy).toContainText("Alaska had the lower rate at each");
  await expect(copy).toContainText("Source:");
  await expect(button(page, "Copy sourced sentence")).toBeEnabled();
  row.sourced_ms = since(start);
  await button(page, "Verify evidence").click();
  await expect(page.locator(".success")).toContainText("Verified");
  row.verified_ms = since(start);
}

async function campaign(page, row, start) {
  const preview = button(page, "Preview table");
  const confirm = button(page, "Confirm and use table");
  async function run() {
    await preview.click();
    await confirm.click();
    await button(page, "Investigate").click();
    await expect(page.locator(".statistics")).toBeVisible();
  }
  await page.goto(origin + "/import");
  await button(page, "Use synthetic example").click();
  await run();
  await expect(page.locator(".statistics")).toContainText("76.67%");
  await expect(page.locator(".statistics")).toContainText("28.33%");
  await button(page, "Equal mix").click();
  await expect(page.locator(".adjustment")).toContainText("50.00%");
  await expect(page.locator(".adjustment")).toContainText("55.00%");
  await expect(page.locator(".limits")).toContainText("constant");
  row.constant_ms = since(start);
  await page.getByText("Edit table", { exact: true }).click();
  const field = page.getByLabel("CSV or TSV");
  const csv = await field.inputValue();
  expect(csv).toContain('"New",2,20');
  await field.fill(csv.replace(",2,20", ",21,20"));
  await preview.click();
  const response = page.waitForResponse(r => r.request().method() === "POST" && r.url().includes("/api/v1/imports/"));
  await confirm.click();
  await expect(page.getByRole("alert")).toContainText("C3");
  const invalid = await response;
  expect(invalid.status()).toBe(422);
  row.rejected_ms = since(start);
  row.invalid_status = invalid.status();
  row.error_cell = "C3";
  await field.fill(csv.replace(",2,20", ",4,20"));
  await run();
  await expect(page.locator(".statistics")).toContainText("78.33%");
  await expect(page.locator(".limits > summary")).toContainText("+5.00 pp");
  await expect(page.locator(".limits")).not.toContainText("constant");
  row.corrected_ms = since(start);
}

async function product(browser, row) {
  const page = await browser.newPage(contextOptions(browser, row.width, row.height, row.path));
  page.setDefaultTimeout(10000);
  const errors = [];
  let expectedRejections = 0;
  page.on("pageerror", () => errors.push("browser error"));
  page.on("response", response => {
    if (response.status() < 400) return;
    if (row.path === "campaign" && response.status() === 422 && response.url().includes("/api/v1/imports/")) {
      expectedRejections++;
    } else errors.push("HTTP " + response.status());
  });
  await page.route("**/*", route => {
    const { origin: host, pathname } = new URL(route.request().url());
    if (host === origin && !pathname.startsWith("/api/v1/study")) return route.continue();
    errors.push("Unexpected request");
    return route.abort();
  });
  try {
    const start = performance.now();
    if (row.path === "airline") await airline(page, row, start);
    else await campaign(page, row, start);
    await observe(page, row);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
    expect(expectedRejections).toBe(row.path === "campaign" ? 1 : 0);
    expect(errors).toEqual([]);
  } finally {
    await page.close();
  }
}

async function main() {
  const engine = process.argv[3];
  const launcher = { chromium, firefox, webkit }[engine];
  const channel = engine === "chromium" ? process.env.PW_CHANNEL : undefined;
  const browser = await launcher.launch({ channel });
  try {
    for (const [width, height] of devices) {
      if (width !== Number(process.argv[4])) continue;
      for (const path of ["airline", "campaign", ...paths]) {
        const row = {
          engine, version: browser.version(), channel: channel || "playwright",
          playwright: web("@playwright/test/package.json").version,
          width, height, path, started_utc: new Date().toISOString(),
        };
        const start = performance.now();
        let session;
        try {
          if (paths.includes(path)) session = await checkPreview(browser, width, height, path, row);
          else await product(browser, row);
        } catch (err) {
          row.failure = stripVTControlCharacters(String(err.message)).split("\n").filter(Boolean)[0].slice(0, 180);
          console.error(engine, width, path, err);
        }
        row.elapsed_ms = since(start);
        console.error(engine, width, path, row.failure ? "FAIL" : "checked", row.elapsed_ms);
        // The private pipe carries only synthetic tasks for immediate grading in matrix.py.
        console.log(JSON.stringify({ row, session }));
      }
    }
  } finally {
    await browser.close();
  }
}
main().catch(err => {
  console.error(err);
  process.exitCode = 1;
});
