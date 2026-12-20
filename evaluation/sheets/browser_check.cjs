// Exercise the revised fixed reader through the actual editor. This is a regression
// check on known tasks. The key is only used after the app returns its decision.
const { createRequire } = require("node:module");
const { join } = require("node:path");
const { chromium, expect } = createRequire(join(__dirname, "../../apps/web/package.json"))("@playwright/test");
const suite = require("./tasks.json");
const labels = require("./author.json");
const expected = require("./regression.json").results.fixed;
const origin = "http://127.0.0.1:8383";

async function check(browser, task) {
  const page = await browser.newPage({viewport: {width: 390, height: 844}, reducedMotion: "reduce"});
  const button = name => page.getByRole("button", {name, exact: true});
  const consent = [];
  try {
    await page.route("**/*", route => {
      const request = route.request();
      const url = new URL(request.url());
      if (url.origin !== origin) return route.abort();
      if (url.pathname.endsWith("/match")) {
        consent.push(request.postDataJSON().send_question_to_nexus);
        if (consent.at(-1) !== false) return route.abort();
      }
      return route.continue();
    });
    await page.goto(origin + "/evaluation?sheet=" + task.id);
    await page.getByRole("link", {name: new RegExp("Try " + task.id)}).click();
    await expect(page.getByLabel("CSV or TSV")).toHaveValue(task.csv.trimEnd());
    await button("Preview table").click();
    await expect(page.getByLabel("Which rate do you want to compare?")).toHaveValue(task.question);
    await expect(button("Ask Nexus if needed")).toHaveCount(0);
    const response = page.waitForResponse(r => r.url().endsWith("/match"));
    await button("Try fixed rules").click();
    const {columns, status, trace, sent, preview, reason} = await (await response).json();
    await expect(page.locator(".rate-question")).toContainText("No model request");
    expect([status, trace, sent, consent]).toEqual(["rules", null, [], [false]]);
    const complete = expected.completed.includes(task.id);
    const confirm = button("Confirm and use table");
    if (complete) {
      expect(columns).toEqual(labels[task.id].mapping);
      expect(preview).toHaveLength(2);
      await expect(confirm).toBeEnabled();
      await confirm.click();
      await button("Investigate").click();
      for (const row of preview) {
        await expect(page.locator(".statistics")).toContainText(row.events + " / " + row.total);
      }
      await button("Verify evidence").click();
      await expect(page.locator(".success")).toContainText("Verified", {timeout:15000});
    } else {
      expect(preview).toHaveLength(0);
      await expect(confirm).toBeDisabled();
    }
    return {id: task.id, action: complete ? "verified" : "paused", reason, columns, preview};
  } finally {
    await page.close();
  }
}

async function main() {
  const browser = await chromium.launch({channel: process.env.PW_CHANNEL || undefined});
  const records = [];
  try {
    for (const task of suite) {
      records.push(await check(browser, task));
      console.error(task.id, records.at(-1).action);
    }
  } finally {
    await browser.close();
  }
  console.log(JSON.stringify({mode:"local browser regression", browser:browser.version(),
    viewport:"390x844", modelCalls:0, records}, null, 2));
}
main().catch(error => { console.error(error); process.exitCode = 1; });
