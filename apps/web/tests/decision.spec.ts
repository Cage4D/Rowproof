import { expect, test } from "@playwright/test";
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";

// Cumulative wall time includes navigation and rendering. It excludes human reading time.
for (const [width, height] of [[1440, 900], [390, 844]]) {
  test("fresh headline to rechecked copy at " + width, async ({ page, baseURL }) => {
    test.setTimeout(100000);
    await page.setViewportSize({ width, height });
    await page.emulateMedia({ reducedMotion: "no-preference" });
    const times: Record<string, number> = {};
    const start = performance.now();
    const elapsed = () => Math.round(performance.now() - start);
    const button = (name: string) => page.getByRole("button", { name, exact: true });
    await page.goto("/");
    const launch = button("See the airline reversal");
    await expect(launch).toBeInViewport();
    times.interactive = elapsed();
    await launch.click();
    await expect(page.locator(".qualification")).toContainText("all five airports");
    await expect(page.locator(".statistics")).toContainText("10.89%");
    await expect(page.locator(".qualification")).toBeInViewport();
    times.revelation = elapsed();
    await button("Equal mix").click();
    await expect(page.locator(".new-gap")).toContainText("+6.58 pp");
    await expect(page.locator(".new-gap")).toBeInViewport();
    await page.locator(".plot").evaluate(async el => {
      await Promise.all(el.getAnimations({ subtree: true }).map(animation => animation.finished));
    });
    times.mixSettled = elapsed();
    await page.getByRole("link", { name: "Review correction" }).click();
    await button("Review wording").click();
    await button("Apply and recheck").first().click();
    await expect(page.locator(".checked-copy")).toContainText("Alaska had the lower rate at each");
    await expect(page.locator(".checked-copy")).toContainText("Source:");
    await expect(button("Copy sourced sentence")).toBeEnabled();
    times.sourced = elapsed();
    if (process.env.EVIDENCE_DIR) {
      const dir = join(process.env.EVIDENCE_DIR, String(width));
      mkdirSync(dir, { recursive: true });
      const data = { automated: true, origin: new URL(baseURL!).origin, width, height,
        mode: "structured", motion: true, elapsedMs: times };
      writeFileSync(join(dir, "decision.json"), JSON.stringify(data, null, 2) + "\n");
    }
    expect(times.revelation).toBeLessThan(30000);
    expect(times.sourced).toBeLessThan(90000);
  });
}
