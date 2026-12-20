// Scripted QA only. Run via run.py with its temporary, keyless server.
// No API for choosing a task order. Follow the preview's actual assignment.
const { createRequire } = require("node:module");
const { join } = require("node:path");
const { readFile } = require("node:fs/promises");
const { chromium, expect } = createRequire(join(__dirname, "../../apps/web/package.json"))(
  "@playwright/test",
);
const port = Number(process.argv[2]);
if (!Number.isInteger(port) || port < 1 || port > 65535) throw Error("Missing local port");
const origin = "http://127.0.0.1:" + port;
const button = (page, name) => page.getByRole("button", { name, exact: true });
const paths = ["insert", "csv-download", "reload", "repair-paste", "decimal-comma"];
const devices = [
  [1440, 900],
  [820, 1180],
  [390, 844],
];

// The two synthetic CSVs contain no quoting. Use counts shown in the browser,
// with no imports from the application, study keys or benchmark outputs.
function calculate(rows) {
  const groups = [...new Set(rows.map((r) => r[0]))];
  const categories = [...new Set(rows.map((r) => r[1]))];
  expect(groups).toHaveLength(2);
  expect(categories).toHaveLength(3);
  function percent(group, category) {
    const subset = rows.filter((r) => r[0] === group && (!category || r[1] === category));
    const sum = (column) => subset.reduce((total, r) => total + Number(r[column]), 0);
    return ((100 * sum(2)) / sum(3)).toFixed(2);
  }
  return {
    groups,
    categories,
    rates: groups.map((g) => percent(g)),
    breakdown: categories.map((c) => groups.map((g) => percent(g, c))),
  };
}

async function readCheck(page, expected, source) {
  const check = page.getByRole("region", { name: "Rowproof check" });
  await expect(check).toContainText(source);
  const table = await page.getByRole("table", { name: "Checked rates by category" })
    .locator("tr")
    .evaluateAll((rows) => rows.map((r) => Array.from(r.cells, (c) => c.textContent.trim())));
  expect(table[0][3]).toBe("Leader");
  const groups = table[0].slice(1, 3);
  const ratesFor = (category) => {
    const row = table.find((r) => r[0] === category);
    return groups.map((_, i) => row[i + 1].replace(/%$/, ""));
  };
  const shown = {
    groups,
    categories: expected.categories,
    rates: ratesFor("Overall"),
    breakdown: expected.categories.map(ratesFor),
  };
  expect(shown).toEqual(expected);
  return shown;
}

const since = (start) => Math.round(performance.now() - start);
async function task(page, order, path, measurement) {
  const start = performance.now();
  await button(page, "Start task " + order).click();
  await expect(page.getByRole("timer")).toBeVisible();
  const view = page.getByRole("table", { name: /Synthetic task-/ });
  const source = await view.getAttribute("aria-label");
  const code = source.match(/^Synthetic task-([ab])\.csv$/)[1].toUpperCase();
  measurement.table_ms = since(start);
  const first = page.locator("input[name=first]");
  if (path === "reload") {
    await first.fill("1.23");
    await page.reload();
    await expect(page.getByRole("timer")).toBeVisible();
    await expect(view).toHaveAttribute("aria-label", source);
    await expect(first).toHaveValue("");
    measurement.resumed = true;
  }
  const visible = await view
    .locator("tbody tr")
    .evaluateAll((rows) => rows.map((r) => Array.from(r.cells, (c) => c.textContent.trim())));
  const isAssisted = (await page.getByRole("heading", { name: "Check with Rowproof" }).count()) === 1;
  let csv;
  if (path === "csv-download" || path === "repair-paste") {
    const pending = page.waitForEvent("download");
    await page.getByRole("link", { name: source }).click();
    const file = await pending;
    csv = await readFile(await file.path(), "utf8");
    expect(
      csv
        .trim()
        .split(/\r?\n/)
        .slice(1)
        .map((row) => row.split(",")),
    ).toEqual(visible);
    measurement.download_matched = true;
  }
  const reference = calculate(visible);
  const submit = button(page, "Submit sentence");
  let values = reference;
  if (isAssisted) {
    await expect(submit).toBeDisabled();
    const input = page.getByLabel("Paste this CSV only");
    if (path === "repair-paste") {
      await input.fill(csv.trim().split("\n").slice(0, -1).join("\n"));
      await expect(page.getByRole("alert")).toContainText("differs");
      await expect(button(page, "Investigate")).toBeDisabled();
      measurement.truncation_blocked = true;
    }
    if (csv) await input.fill(csv);
    else await button(page, "Insert supplied CSV").click();
    const investigate = button(page, "Investigate");
    const checkStart = performance.now();
    if (path === "reload") {
      await investigate.press("Enter");
      measurement.activation = "keyboard";
    } else if (page.viewportSize().width < 1000) {
      await investigate.tap();
      measurement.activation = "touch";
    } else {
      await investigate.click();
      measurement.activation = "mouse";
    }
    await expect(page.getByRole("region", { name: "Rowproof check" })).toContainText(source);
    measurement.check_ms = since(checkStart);
    values = await readCheck(page, reference, source);
    measurement.rates_checked = 2 + 2 * values.breakdown.length;
  } else {
    await expect(button(page, "Investigate")).toHaveCount(0);
  }
  const { groups, categories, rates, breakdown } = values;
  const leaders = breakdown.map(([a, b]) =>
    Number(a) === Number(b) ? "tie" : Number(a) > Number(b) ? "a" : "b",
  );
  // Both drafts claim one named group leads in every category.
  const draft = await page.locator(".study-draft").innerText();
  expect(draft).toContain("in every");
  const subject = groups.findIndex((name) => draft.startsWith("“" + name + " had a higher"));
  expect(subject).toBeGreaterThanOrEqual(0);
  const holds = leaders.every((leader) => leader === ["a", "b"][subject]);
  await page.getByLabel("Can the draft run as written?").selectOption(holds ? "publish" : "revise");
  for (const [i, field] of [first, page.locator("input[name=second]")].entries()) {
    await field.pressSequentially(path === "decimal-comma" ? rates[i].replace(".", ",") : rates[i]);
  }
  for (const [i, leader] of leaders.entries())
    await page.locator("select[name=lead" + i + "]").selectOption(leader);
  await page.locator("select[name=source]").selectOption({ label: source });
  const sentence = page.locator("form .study-note");
  for (const [i, rate] of rates.entries()) await expect(sentence).toContainText(rate + "% for " + groups[i]);
  for (const [i, cat] of categories.entries()) {
    const label = leaders[i] === "tie" ? "a tie" : groups[leaders[i] === "a" ? 0 : 1] + " ahead";
    await expect(sentence).toContainText(label + " for " + cat);
  }
  await expect(sentence).toContainText(source);
  measurement.sentence_ms = since(start);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
  const posted = page.waitForRequest((r) => new URL(r.url()).pathname === "/api/v1/study/submit");
  await submit.click();
  await expect(page.getByRole("heading", { name: "Task ended" })).toBeVisible();
  measurement.end_ms = since(start);
  await button(page, "Continue").click(); // No confidence or assistance reports.
  return { task: code, tool: isAssisted ? "rowproof" : "calculator", body: (await posted).postDataJSON() };
}

function contextOptions(browser, width, height, path) {
  return {
    viewport: { width, height },
    hasTouch: width < 1000,
    isMobile: browser.browserType().name() === "firefox" ? undefined : width < 1000,
    locale: path === "decimal-comma" ? "de-DE" : "en-GB",
    serviceWorkers: "block",
  };
}

async function observe(page, measurement) {
  measurement.environment = await page.evaluate(() => ({
    language: navigator.language,
    user_agent: navigator.userAgent,
    touch_points: navigator.maxTouchPoints,
    pixel_ratio: devicePixelRatio,
    viewport: [innerWidth, innerHeight],
  }));
}

async function checkPreview(browser, width, height, path, measurement = {}) {
  const page = await browser.newPage(contextOptions(browser, width, height, path));
  page.setDefaultTimeout(10000);
  const errors = [],
    actions = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("response", (r) => {
    if (r.status() >= 400) errors.push("HTTP " + r.status());
  });
  await page.route("**/*", (route) => {
    const req = route.request();
    const { origin: host, pathname, search } = new URL(req.url());
    const preview = pathname.startsWith("/api/v1/study") && search === "?preview=true";
    const allowed =
      req.method() === "GET" ? !pathname.startsWith("/api/") || preview : req.method() === "POST" && preview;
    if (host !== origin || !allowed) {
      errors.push("Blocked unexpected request " + pathname);
      return route.abort();
    }
    if (req.method() === "POST") actions.push(pathname.split("/").at(-1));
    return route.continue();
  });
  try {
    const start = performance.now();
    await page.goto(origin + "/study/preview");
    const ack = page.getByLabel("I understand this is a preview.");
    await expect(ack).toBeVisible();
    measurement.ready_ms = since(start);
    await observe(page, measurement);
    await page.getByLabel("Usual tool").selectOption("calculator");
    await ack.check();
    await button(page, "Continue").click();
    const tasks = [];
    measurement.steps = [];
    for (const order of [1, 2]) {
      const step = {};
      measurement.steps.push(step);
      tasks.push(await task(page, order, path, step));
    }
    await expect(page.getByRole("heading", { name: "Optional closing questions" })).toBeVisible();
    await button(page, "Finish study").click(); // Skip opinions and the optional comprehension question.
    await expect(page.getByText("Your preview is excluded from the study.")).toBeVisible();
    await button(page, "Clear preview").click();
    await expect(page.getByRole("heading", { name: "Study data deleted" })).toBeVisible();
    await page.reload();
    await expect(ack).toBeVisible();
    expect(actions).toEqual([
      "enroll",
      ...tasks.flatMap((t) =>
        t.tool === "rowproof" ? ["start", "assist", "submit", "reflect"] : ["start", "submit", "reflect"],
      ),
      "finish",
      "withdraw",
    ]);
    expect(errors).toEqual([]);
    measurement.posts = actions.length;
    measurement.cleared = true;
    return { width, height, path, tasks };
  } finally {
    await page.close();
  }
}

async function main() {
  const browser = await chromium.launch({ channel: process.env.PW_CHANNEL || undefined });
  const sessions = [];
  try {
    for (const [width, height] of devices) {
      for (const path of paths) {
        console.error("Automated preview", width, path);
        sessions.push(await checkPreview(browser, width, height, path));
      }
    }
    // run.py regrades the synthetic submissions in memory and publishes aggregate checks only.
    console.log(JSON.stringify({ browser: browser.version(), sessions }));
  } finally {
    await browser.close();
  }
}
module.exports = { checkPreview, contextOptions, observe, origin, button, paths, devices, since };
if (require.main === module) main().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
