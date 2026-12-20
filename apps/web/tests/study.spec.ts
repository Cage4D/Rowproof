import { expect, test, type Page } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { readFile } from "node:fs/promises";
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
  await expect(page.getByText("Practice only. This preview saves no study results.")).toBeVisible();
  await expect(page.getByRole("link", { name: "join the recorded study" })).toHaveAttribute("href", "/study");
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
    const choice = page.getByLabel("Can the draft run as written?");
    if (assisted) {
      await expect(button(page, "Submit sentence")).toBeDisabled();
      await choice.selectOption("publish");
      await page.getByLabel("Paste this CSV only").fill("different");
      await expect(button(page, "Investigate")).toBeDisabled();
      await button(page, "Insert supplied CSV").click();
      await button(page, "Investigate").click();
      await expect(page.getByRole("region", { name: "Rowproof check" })).toContainText("Synthetic task-");
    } else {
      await expect(button(page, "Investigate")).toHaveCount(0);
    }
    if (assisted) {
      const check = page.getByRole("region", { name: "Rowproof check" });
      const publish = await check.getByRole("heading", { name: "Publish as written" }).isVisible();
      await expect(choice).toHaveValue("publish");
      if (publish) {
        await expect(page.getByRole("alert")).toHaveCount(0);
        await choice.selectOption("revise");
      }
      await expect(page.getByRole("alert")).toContainText("conflicts");
      await expect(button(page, "Submit sentence")).toBeDisabled();
      await page.getByLabel(/I reviewed the evidence/).check();
      await expect(button(page, "Submit sentence")).toBeEnabled();
      await choice.selectOption(publish ? "publish" : "revise");
      await expect(page.getByRole("alert")).toHaveCount(0);
      await choice.selectOption(publish ? "revise" : "publish");
      await expect(button(page, "Submit sentence")).toBeDisabled();
      await choice.selectOption(publish ? "publish" : "revise");
      await button(page, "Apply rates and source").click();
      const rates = page.getByRole("table", { name: "Checked rates by category" });
      const cells = rates.getByRole("row", { name: /Overall/ }).locator("td");
      for (const [i, field] of ["first", "second"].entries()) {
        await expect(page.locator("input[name=" + field + "]")).toHaveValue(
          (await cells.nth(i).innerText()).replace("%", ""),
        );
      }
      await expect(page.locator("select[name=source]")).toHaveValue("table");
      await expect(page.locator("select[name=lead0]")).toHaveValue("");
      await inspect(page, "review");
    } else {
      await choice.selectOption("revise");
      await expect(button(page, "Apply rates and source")).toHaveCount(0);
    }
    await page.locator("input[name=first]").fill("10.00");
    await page.locator("input[name=second]").fill("12.00");
    for (const i of [0, 1, 2]) await page.locator("select[name=lead" + i + "]").selectOption("tie");
    const source = page.getByLabel("Source for the numbers");
    const submit = button(page, "Submit sentence");
    const warning = page.locator("#study-answer-warning");
    const confirm = page.getByLabel(/I reviewed these differences/);
    await source.selectOption("draft");
    await expect(warning).toContainText("headline does not show the counts");
    await expect(submit).toBeDisabled();
    await confirm.check();
    await expect(submit).toBeEnabled();
    await source.selectOption("none");
    await expect(confirm).not.toBeChecked();
    await expect(warning).toContainText("no source");
    await expect(submit).toBeDisabled();
    await page.getByRole("button", { name: /^Cite task-[a-d]\.csv$/ }).click();
    await expect(source).toHaveValue("table");
    await expect(page.locator("form .study-note")).toContainText("10.00%");
    await expect(page.locator("form .study-note")).toContainText("Synthetic task-");
    await inspect(page, assisted ? "assisted" : "unassisted");
    if (assisted) {
      await expect(warning).toContainText("Overall row");
      await expect(warning).toContainText("Check who leads");
      await expect(submit).toBeDisabled();
      await button(page, "Restore rates and source").click();
      await expect(warning).not.toContainText("Overall row");
      await expect(submit).toBeDisabled();
      await expect(page.locator(".study-basis")).toHaveCount(3);
      const rows = page.getByRole("table", { name: "Checked rates by category" }).locator("tbody tr");
      for (const i of [0,1,2]) {
        const cells = await rows.nth(i+1).locator("td").allInnerTexts();
        for (const rate of cells.slice(0,2)) await expect(page.locator(".study-basis").nth(i)).toContainText(rate);
        await page.locator("select[name=lead"+i+"]").selectOption({label:cells[2]});
      }
      await expect(warning).toHaveCount(0);
      await expect(submit).toBeEnabled();
      await page.locator("input[name=first]").fill("10.00");
      await confirm.check();
      await expect(submit).toBeEnabled();
      await page.locator("input[name=first]").fill("11.00");
      await expect(confirm).not.toBeChecked();
      await expect(submit).toBeDisabled();
      await button(page, "Restore rates and source").click();
      await expect(warning).toHaveCount(0);
    } else {
      // Citation help is identical. The calculator arm gets no computed answers.
      await expect(page.locator(".study-basis")).toHaveCount(0);
      await expect(warning).toHaveCount(0);
      await expect(submit).toBeEnabled();
      await source.selectOption("draft");
      await confirm.check();
    }
    const answer = page.waitForRequest(r => new URL(r.url()).pathname === "/api/v1/study/submit");
    await submit.click();
    expect((await answer).postDataJSON().source).toBe(assisted ? "table" : "draft");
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
  const results = page.waitForResponse("**/api/v1/study/results");
  await page.goto("/study/results");
  await expect(page.getByRole("link", { name: "Download report" })).toBeVisible();
  await expect(page.getByText("Study results", { exact: true })).toBeVisible();
  await expect(page.getByRole("table")).toHaveCount(1);
  const runs = page.getByRole("rowgroup", { name: "Playwright" });
  await expect(runs).toContainText("60 automated browser sessions");
  await expect(runs.getByRole("row", { name: /Correct and sourced/ }).locator("td")).toHaveText(["60 / 60", "60 / 60"]);
  await expect(runs.getByRole("row", { name: /Misleading drafts approved/ }).locator("td")).toHaveText(["0 / 30", "0 / 30"]);
  await expect(runs.getByRole("row", { name: /Median through submission/ }).locator("td")).toHaveText(["181.5 ms", "435.5 ms"]);
  const runFile = page.waitForEvent("download");
  await page.getByRole("link", { name: "Download 60 browser sessions" }).click();
  const browserData = JSON.parse(await readFile(await (await runFile).path(), "utf8"));
  expect(browserData.automated).toBe(true);
  expect(browserData.runs).toHaveLength(60);
  expect(JSON.stringify(browserData)).not.toMatch(/"(expected|code|decision|body|participants)"/);
  const download = page.getByRole("link", { name: "Download report" });
  await download.hover();
  await expect(download).toHaveCSS("color", "rgb(255, 255, 255)");
  const [report] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("link", { name: "Download report" }).click(),
  ]);
  expect(report.suggestedFilename()).toMatch(/^rowproof-study-[a-f0-9]+\.json$/);
  const exported = JSON.parse(await readFile(await report.path(), "utf8"));
  const { previous_builds, ...current } = await (await results).json();
  const selected = previous_builds.length ? await page.getByRole("combobox").inputValue() : current.build;
  expect(exported).toEqual([current, ...previous_builds].find((item) => item.build === selected));
  await inspect(page, "results");
  expect(failures).toEqual([]);
});

test("Report opens on available scores, keeps zeroes and never pools versions", async ({ page }) => {
  const small = {
    build: "aaaaaaaaaaaaaaaa", participants: 1, attempted_both: 1, minimum_cell_size: 5,
    usual: { attempts: 1 }, rowproof: { attempts: 1 }, correct_both: null,
    paired_usual_minus_rowproof_seconds: null, feedback: {}, scope: "Test fixture",
  };
  const condition = {
    attempts: 5, submitted: 5, decisions: 3, qualifications: 2, correct: 0,
    active: 0, timeouts: 0, assistance_reported: 1, median_correct_seconds: null,
  };
  const earlier = {
    ...small, build: "bbbbbbbbbbbbbbbb", participants: 5, attempted_both: 5, correct_both: 0,
    usual: condition, rowproof: { ...condition, correct: 2 },
  };
  const older = { ...earlier, build: "cccccccccccccccc", rowproof: { ...condition, correct: 5, median_correct_seconds: 31 } };
  await page.route("**/api/v1/study/results", route =>
    route.fulfill({ json: { ...small, previous_builds: [earlier, older] } }));
  await page.goto("/study/results");
  const picker = page.getByRole("combobox", { name: /Enrollment build/ });
  await expect(picker).toHaveValue(earlier.build);
  await expect(page.getByText("11 recorded sessions")).toBeVisible();
  const study = page.getByRole("rowgroup", { name: "Editor study" });
  await expect(study.locator("tr").filter({ hasText: "Attempts" }).locator("td")).toHaveText(["5", "5"]);
  await expect(study.getByRole("row", { name: /Correct and sourced/ }).locator("td")).toHaveText(["0 / 5", "2 / 5"]);
  await expect(page.getByRole("row", { name: /Median correct time/ }).locator("td")).toHaveText(["No correct answers", "Too few correct"]);
  await picker.selectOption(small.build);
  await page.reload();
  await expect(picker).toHaveValue(small.build);
  await expect(study.locator("tr:has(td)")).toHaveCount(1);
  await expect(page.getByRole("rowgroup", { name: "Playwright" })).toContainText("60 automated browser sessions");
  await expect(study.locator("td")).toHaveText(["1", "1"]);
  await expect(page.getByText(/For privacy, each tool needs 5 attempts/)).toBeVisible();
  await picker.selectOption(older.build);
  await expect(page.locator("table")).toContainText("31 s");
  const pending = page.waitForEvent("download");
  await page.getByRole("link", { name: "Download report" }).click();
  expect(JSON.parse(await readFile(await (await pending).path(), "utf8"))).toEqual(older);
  await page.goto("/study/results?build=expired");
  await expect(page.getByText(/requested build is unavailable/)).toBeVisible();
  await expect(picker).toHaveValue(earlier.build);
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
