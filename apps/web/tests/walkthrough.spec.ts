import { test, expect, type Page } from "@playwright/test";
import { performance } from "node:perf_hooks";
import { mkdirSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { execFileSync } from "node:child_process";

const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true });
const evidence = process.env.EVIDENCE_DIR;

for (const [width, height] of [
  [1440, 900],
  [390, 844],
]) {
  test("fresh session walkthrough " + width + "x" + height, async ({ page, context }, info) => {
    const out = evidence ? resolve(evidence, String(width)) : info.outputPath("walkthrough");
    mkdirSync(out, { recursive: true });
    await page.setViewportSize({ width, height });
    await context.grantPermissions(["clipboard-read", "clipboard-write"]);
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("console", (msg) => {
      if (msg.type() === "error") errors.push(msg.text());
    });
    page.on("response", (r) => {
      if (r.status() >= 400) errors.push(r.status() + " " + new URL(r.url()).pathname.split("/")[1]);
    });
    const times: Record<string, number> = {};
    const start = performance.now();
    function mark(name: string) {
      times[name] = Math.round(performance.now() - start);
    }
    async function capture(name: string) {
      await page.evaluate(() => document.fonts.ready);
      expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
      await page.screenshot({ path: join(out, name + ".png") });
    }
    async function copyAndProve(name: string) {
      await button(page, "Review wording").click();
      await button(page, "Apply and recheck").first().click();
      await button(page, "Copy sourced sentence").click();
      await expect(button(page, "Copied")).toBeVisible();
      const text = await page.evaluate(() => navigator.clipboard.readText());
      expect(text.length).toBeGreaterThan(70);
      if (name === "airlines") expect(text).toContain("Alaska");
      writeFileSync(join(out, name + ".txt"), text + "\n");
      await button(page, "Verify evidence").click();
      await expect(page.locator(".success")).toContainText("Verified");
      const save = page.waitForEvent("download");
      await page.getByText("Download evidence", { exact: true }).click();
      const archive = join(out, name + ".zip");
      await (await save).saveAs(archive);
      if (evidence) {
        const proof = execFileSync("uv", ["run", "python", "scripts/check_demo_bundle.py", archive], {
          cwd: resolve("../.."),
          encoding: "utf8",
        });
        expect(proof).toContain("edited count rejected");
        writeFileSync(join(out, name + "-verification.txt"), proof);
      }
    }
    await page.goto("/check");
    await expect(page.getByRole("textbox", { name: "Claim", exact: true })).toBeVisible();
    mark("editor");
    await capture("editor");
    await button(page, "Investigate").click();
    await expect(page.locator(".qualification")).toContainText("all five airports");
    await expect(page.locator(".statistics")).toContainText("10.89%");
    await expect(page.locator(".statistics")).toContainText("13.27%");
    mark("observed");
    await capture("observed");
    await button(page, "Equal mix").click();
    await expect(page.locator(".adjustment")).toContainText("+6.58 pp");
    await expect(page.locator(".adjustment")).toBeInViewport({ ratio: 1 });
    mark("equal");
    await capture("equal");
    await button(page, "Exclude Phoenix").click();
    await expect(page.locator(".adjustment")).toContainText("+5.08 pp");
    await button(page, "Reset").click();
    await page.locator(".limits > summary").click();
    await button(page, "10% minimum").click();
    await expect(page.locator(".adjustment")).toContainText("+4.66 pp");
    await expect(page.locator(".adjustment")).toContainText("+9.23 pp");
    mark("exclusionResetAndFloor");
    await copyAndProve("airlines");
    mark("airlineProof");
    await page.locator(".app-bar").getByText("Paste a table").click();
    await button(page, "Use synthetic example").click();
    await button(page, "Preview table").click();
    await button(page, "Confirm and use table").click();
    await button(page, "Investigate").click();
    await expect(page.locator(".statistics")).toContainText("76.67%");
    await button(page, "Find tipping point").click();
    await page.getByRole("button", { name: /Jump to tie at 90.625%/ }).click();
    await expect(page.locator(".new-gap")).toContainText("0.00 pp");
    mark("importAndTie");
    await copyAndProve("custom");
    mark("customProof");
    await page.getByText("Edit table", { exact: true }).click();
    const input = page.getByLabel("CSV or TSV");
    await input.fill((await input.inputValue()).replace(",2,20", ",4,20"));
    await button(page, "Preview table").click();
    await button(page, "Confirm and use table").click();
    await button(page, "Investigate").click();
    await expect(page.locator(".statistics")).toContainText("78.33%");
    await expect(page.locator(".limits > summary")).toContainText("+5.00 pp");
    mark("edit");
    writeFileSync(
      join(out, "timing.json"),
      JSON.stringify({ width, height, automated: true, elapsedMs: times, errors }, null, 2) + "\n",
    );
    expect(errors).toEqual([]);
  });
}
