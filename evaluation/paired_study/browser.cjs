// Synthetic preview only. No task key, participant traffic or provider access.
const { readFile } = require("node:fs/promises");
const { stripVTControlCharacters } = require("node:util");
const { chromium, firefox, webkit, expect } = require("../../apps/web/node_modules/@playwright/test");
const { origin, button, contextOptions, since } = require("../study_preview/sessions.cjs");
const [engine, path, sizes] = process.argv.slice(3);

function calculate(rows, draft) {
  const groups = [...new Set(rows.map((r) => r[0]))];
  const categories = [...new Set(rows.map((r) => r[1]))];
  const rates = groups.map((group) => {
    const cells = rows.filter((r) => r[0] === group);
    const total = (col) => cells.reduce((n, r) => n + Number(r[col]), 0);
    return ((100 * total(2)) / total(3)).toFixed(2);
  });
  const leaders = categories.map((name) => {
    const [a, b] = groups.map((g) => rows.find((r) => r[0] === g && r[1] === name));
    const difference = a[2] * b[3] - b[2] * a[3];
    return difference > 0 ? groups[0] : difference < 0 ? groups[1] : "Tie";
  });
  const subject = groups.find((g) => draft.startsWith("“" + g + " had a higher"));
  if (!subject || !draft.includes("in every")) throw Error("Unrecognized draft");
  return { rates, leaders, decision: leaders.every((g) => g === subject) ? "publish" : "revise" };
}

async function task(page, order, record) {
  const start = performance.now();
  await button(page, "Start task " + order).click();
  await expect(page.getByRole("timer")).toBeVisible();
  const table = page.getByRole("table", { name: /Synthetic task-/ });
  const source = await table.getAttribute("aria-label");
  record.code = source.match(/task-([a-d])\.csv/)[1].toUpperCase();
  const first = page.locator('input[name="first"]');
  if (path === "reload") {
    await first.fill("1.23");
    await page.reload();
    await expect(page.getByRole("timer")).toBeVisible();
    await expect(table).toHaveAttribute("aria-label", source);
    await expect(first).toHaveValue("");
  }
  const rows = await table
    .locator("tbody tr")
    .evaluateAll((trs) => trs.map((tr) => Array.from(tr.cells, (c) => c.innerText.trim())));
  const draft = await page.locator(".study-draft").innerText();
  const assisted = (await page.getByRole("heading", { name: "Check with Rowproof" }).count()) === 1;
  record.tool = assisted ? "rowproof" : "usual";
  let csv;
  if (path === "csv-download" || path === "repair-paste") {
    const event = page.waitForEvent("download");
    await page.getByRole("link", { name: source }).click();
    csv = await readFile(await (await event).path(), "utf8");
    expect(
      csv
        .trim()
        .split(/\r?\n/)
        .slice(1)
        .map((r) => r.split(",")),
    ).toEqual(rows);
  }
  const choice = page.locator('select[name="decision"]');
  const sourceField = page.locator('select[name="source"]');
  let leaders;
  if (assisted) {
    const text = page.getByLabel("Paste this CSV only");
    const investigate = button(page, "Investigate");
    if (path === "repair-paste") {
      await text.fill(csv.trim().split("\n").slice(0, -1).join("\n"));
      await expect(investigate).toBeDisabled();
      await expect(page.getByRole("alert")).toContainText("differs");
    }
    if (csv) await text.fill(csv);
    else await button(page, "Insert supplied CSV").click();
    if (path === "reload") await investigate.press("Enter");
    else if (page.viewportSize().width < 1000) await investigate.tap();
    else await investigate.click();
    const check = page.getByRole("region", { name: "Rowproof check" });
    await expect(check).toContainText(source);
    const heading = await check.getByRole("heading").innerText();
    if (!["Publish as written", "Revise before publishing"].includes(heading))
      throw Error("Missing recommendation");
    await choice.selectOption(heading === "Publish as written" ? "publish" : "revise");
    await button(page, "Apply rates and source").click();
    const shown = await page
      .getByRole("table", { name: "Checked rates by category" })
      .locator("tbody tr")
      .evaluateAll((trs) => trs.map((tr) => [tr.cells[0].innerText, tr.cells[3].innerText]));
    leaders = rows.slice(0, 3).map((r) => shown.find((c) => c[0] === r[1])[1]);
  } else {
    const answer = calculate(rows, draft);
    await choice.selectOption(answer.decision);
    for (const [i, field] of [first, page.locator('input[name="second"]')].entries()) {
      const rate = answer.rates[i];
      await field.pressSequentially(path === "decimal-comma" ? rate.replace(".", ",") : rate);
    }
    leaders = answer.leaders;
    await sourceField.selectOption("table");
  }
  for (const [i, leader] of leaders.entries())
    await page.locator('select[name="lead' + i + '"]').selectOption({ label: leader });
  await expect(page.locator("form .study-note")).toContainText(source);
  record.sentence_ms = since(start);
  const posted = page.waitForRequest((r) => new URL(r.url()).pathname === "/api/v1/study/submit");
  await button(page, "Submit sentence").click();
  await expect(page.getByRole("heading", { name: "Task ended" })).toBeVisible();
  record.end_ms = since(start);
  record.body = (await posted).postDataJSON();
  await button(page, "Continue").click();
}

async function session(browser, width, height) {
  const page = await browser.newPage(contextOptions(browser, width, height, path));
  page.setDefaultTimeout(8000);
  const errors = [];
  const row = { width, height, version: browser.version(), started: new Date().toISOString(), steps: [] };
  page.on("pageerror", () => errors.push("Page error"));
  page.on("response", (r) => {
    if (r.status() >= 400) errors.push("HTTP " + r.status());
  });
  await page.route("**/*", (route) => {
    const { origin: host, pathname, search } = new URL(route.request().url());
    const preview = pathname.startsWith("/api/v1/study") && search === "?preview=true";
    if (host === origin && (preview || (route.request().method() === "GET" && !pathname.startsWith("/api/"))))
      return route.continue();
    errors.push("Unexpected destination");
    return route.abort();
  });
  try {
    await page.goto(origin + "/study/preview");
    await page.getByLabel("Usual tool").selectOption("calculator");
    await page.getByRole("checkbox").check();
    await button(page, "Continue").click();
    for (const order of [1, 2]) {
      const step = {};
      row.steps.push(step);
      await task(page, order, step);
    }
    await button(page, "Finish study").click();
    await button(page, "Clear preview").click();
    await expect(page.getByRole("heading", { name: "Study data deleted" })).toBeVisible();
    row.cleared = true;
    expect(errors).toEqual([]);
  } catch (error) {
    row.failure = stripVTControlCharacters(error.message).split("\n")[0].slice(0, 150);
    console.error(engine, path, width, stripVTControlCharacters(error.message).slice(0, 370));
  } finally {
    await page.close();
  }
  console.log(JSON.stringify(row));
}

(async () => {
  const browser = await { chromium, firefox, webkit }[engine].launch({
    channel: engine === "chromium" ? "chrome" : undefined,
  });
  try {
    for (const [w, h] of JSON.parse(sizes)) await session(browser, w, h);
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
