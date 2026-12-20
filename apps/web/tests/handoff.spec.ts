import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { execFileSync } from "node:child_process";
import { mkdirSync } from "node:fs";
import { join } from "node:path";

const out = process.env.HANDOFF_DIR;
if (out) mkdirSync(out, { recursive: true });
test("a second editor can check and reject a changed archive with no network", async ({
  page,
  browser,
}, info) => {
  test.setTimeout(135000);
  await page.goto("/");
  await page.getByRole("button", { name: "See the airline reversal" }).click();
  await page.getByRole("button", { name: "Review wording" }).click();
  await page.getByRole("button", { name: "Apply and recheck" }).first().click();
  await expect(page.locator(".checked-copy")).toBeVisible();
  const source = join(out ?? info.outputDir, "desk.zip");
  const download = page.waitForEvent("download");
  await page.getByText("Download evidence", { exact: true }).click();
  await (await download).saveAs(source);
  const changed = info.outputPath("changed.zip");
  execFileSync("python3", [
    "-c",
    `
import sys, hashlib, zipfile
with zipfile.ZipFile(sys.argv[1]) as z:
    files = {n:z.read(n) for n in z.namelist()}
csv = next(n for n in files if n.endswith('data.csv'))
checks = next(n for n in files if n.endswith('checksums.sha256'))
old = files[csv]
files[csv] = old.replace(b'4840', b'4841')
assert old != files[csv]
files[checks] = files[checks].replace(hashlib.sha256(old).hexdigest().encode(), hashlib.sha256(files[csv]).hexdigest().encode())
with zipfile.ZipFile(sys.argv[2], 'w', zipfile.ZIP_DEFLATED) as z:
    for n, b in files.items(): z.writestr(n,b)
`,
    source,
    changed,
  ]);
  const ctx = await browser.newContext({ ignoreHTTPSErrors: !!process.env.PW_LOCAL_TLS });
  const second = await ctx.newPage();
  second.on("pageerror", (e) => console.log(e.message));
  second.on("console", (m) => {
    if (m.type() === "error") console.log(m.text().slice(0, 400));
  });
  await second.goto(new URL("/verify", page.url()).href);
  await expect(second.locator(".ready")).toBeVisible({ timeout: 90000 });
  await ctx.setOffline(true);
  const urls: string[] = [];
  ctx.on("request", (r) => urls.push(r.url()));
  const choose = second.getByLabel("Evidence ZIP");
  await choose.setInputFiles(source);
  await expect(second.locator(".verified")).toContainText("2 checked clauses");
  await expect(second.locator("dl code")).toHaveCount(3);
  await expect(second.locator("blockquote")).toContainText("Alaska");
  if (out) await second.screenshot({ path: join(out, "offline.png"), fullPage: true });
  for (const width of [1440, 390]) {
    await second.setViewportSize({ width, height: 844 });
    expect(
      await second.evaluate(() => document.documentElement.scrollWidth - innerWidth),
    ).toBeLessThanOrEqual(0);
    const axe = await new AxeBuilder({ page: second }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
    expect(axe.violations.map((v) => v.id)).toEqual([]);
  }
  await choose.setInputFiles(changed);
  await expect(second.locator(".problem")).toContainText("Evidence mismatch");
  await expect(second.locator(".verified")).toHaveCount(0);
  if (out) await second.screenshot({ path: join(out, "rejected.png"), fullPage: true });
  await choose.setInputFiles({
    name: "bad.zip",
    mimeType: "application/zip",
    buffer: Buffer.from("not zip"),
  });
  await expect(second.locator(".problem")).toContainText("Couldn’t verify");
  await choose.setInputFiles(source);
  await expect(second.locator(".verified")).toBeVisible();
  expect(urls).toEqual([]);
  await ctx.close();
});

for (const [id, description] of [
  ["airlines", "reversal"],
  ["carriers", "stable comparison"],
  ["custom", "private spreadsheet"],
]) {
  test("editorial PDF and wording review for " + description, async ({ page }, info) => {
    test.setTimeout(60000);
    if (id === "custom") {
      await page.goto("/import");
      await page.getByRole("button", { name: "Use synthetic example" }).click();
      await page.getByRole("button", { name: "Preview table" }).click();
      await page.getByRole("button", { name: "Confirm and use table" }).click();
      await page.getByRole("button", { name: "Investigate", exact: true }).click();
    } else {
      await page.goto("/");
      await page
        .getByRole("button", {
          name: id === "airlines" ? "See the airline reversal" : "Compare Delta and Southwest",
        })
        .click();
    }
    if (id === "carriers") {
      await expect(page.locator(".statistics")).toContainText("12.21%");
      await expect(page.locator(".statistics")).toContainText("31.46%");
      await expect(page.locator(".results h2")).toContainText("Supported");
      await expect(page.locator(".qualification")).toContainText("all 8 selected airports");
    } else {
      await page.locator(".scenario-controls").getByRole("button", { name: "Equal mix" }).click();
      await expect(page.locator(".adjustment")).toContainText("Equal mix");
    }
    await page.getByRole("link", { name: "Review correction" }).click();
    await page.getByRole("button", { name: "Review wording" }).click();
    await expect(page.locator(".copy-compare").first()).toContainText("Original comparison");
    await expect(page.getByRole("button", { name: "Download PDF" })).toHaveCount(0);
    await page.getByRole("button", { name: "Apply and recheck" }).first().click();
    await expect(page.locator(".copy-compare").first()).toContainText("Checked revision");
    if (id === "airlines") await expect(page.locator(".copy-compare ins").first()).toBeVisible();
    const save = page.waitForEvent("download");
    await page.getByRole("button", { name: "Download PDF" }).click();
    const file = await save;
    const pdf = join(out ?? info.outputDir, id + ".pdf");
    await file.saveAs(pdf);
    expect(file.suggestedFilename()).toBe("rowproof-report.pdf");
    const data = await (await import("node:fs/promises")).readFile(pdf);
    expect(data.subarray(0, 4).toString()).toBe("%PDF");
    expect(data.toString("latin1")).toMatch(/\/Count 1\b/);
    if (out) {
      const text = execFileSync("pdftotext", [pdf, "-"], { encoding: "utf8" }).replace(/\s+/g, " ");
      expect(text).toContain("CHECKED WORDING");
      expect(text).toContain("userowproof.xyz/verify");
      if (id === "carriers") expect(text).toContain("31.46%");
      if (id === "airlines") expect(text).toContain("+6.58 pp");
      if (id === "custom") expect(text).toContain("Synthetic practice data");
      const zipped = page.waitForEvent("download");
      await page.getByRole("link", { name: "Save evidence ZIP" }).click();
      const filename = join(out, id + ".zip");
      await (await zipped).saveAs(filename);
      const ids = execFileSync(
        "python3",
        [
          "-c",
          `
import sys,zipfile,json
with zipfile.ZipFile(sys.argv[1]) as z:
    m=json.loads(z.read(next(n for n in z.namelist() if n.endswith("manifest.json"))))
    print(m["computation_digest"][:16],m["analysis_digest"][:16],m["editorial_digest"][:16])`,
          filename,
        ],
        { encoding: "utf8" },
      )
        .trim()
        .split(" ");
      for (const digest of ids) expect(text).toContain(digest);
    }
    for (const width of [1440, 390]) {
      await page.setViewportSize({ width, height: 900 });
      await page.locator("#wording").evaluate((el) => el.scrollIntoView());
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth - innerWidth),
      ).toBeLessThanOrEqual(0);
      if (out) await page.screenshot({ path: join(out, id + width + ".png") });
    }
  });
}
