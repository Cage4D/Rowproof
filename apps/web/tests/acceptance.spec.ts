import { expect, test, type Page } from "@playwright/test";
const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true });
const investigate = (page: Page) => button(page, "Investigate").click();
const imported = async (page: Page) => {
  await button(page, "Preview table").click();
  await button(page, "Confirm and use table").click();
  await expect(page).toHaveURL(/check\?data=custom/);
  await investigate(page);
  await expect(page.locator(".statistics")).toBeVisible();
};
const noOverflow = async (page: Page) => {
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
};
test.beforeEach(async ({ page }) => {
  page.setDefaultTimeout(6500);
  page.on("pageerror", (error) => {
    throw error;
  });
});
test("direct editor, no inference on load, keyboard, scope recovery and source rows", async ({ page }) => {
  const posted: string[] = [];
  page.on("request", (r) => {
    if (r.method() === "POST") posted.push(r.url());
  });
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.goto("/check");
  const claim = page.getByRole("textbox", { name: "Claim", exact: true });
  await expect(claim).toHaveValue("America West had a lower delay rate than Alaska overall.");
  await expect(page.locator("#opening")).toHaveCount(0);
  expect(posted).toEqual([]);
  await claim.press("Control+Enter");
  await expect(page.locator(".qualification")).toBeInViewport();
  await expect(page.locator(".statistics")).toBeInViewport({ ratio: 1 });
  await button(page, "Equal mix").press("Enter");
  await expect(page.locator(".adjustment")).toContainText("+6.58 pp");
  await expect(page.locator(".adjustment")).toBeInViewport({ ratio: 1 });
  await page.reload();
  await expect(page.locator(".adjustment")).toContainText("Ranking reversed");
  await button(page, "Exclude Phoenix").click();
  await expect(page.locator(".adjustment")).toContainText("+5.08 pp");
  await page.locator(".adjustment .new-gap button").click();
  const dialog = page.getByRole("dialog");
  await dialog.getByText(/Excluded rows/).click();
  await expect(dialog).toContainText("Phoenix is left out");
  await page.keyboard.press("Escape");
  await expect(page.locator(".adjustment .new-gap button")).toBeFocused();
  await button(page, "Continue without Phoenix").click();
  await expect(page.locator(".prior")).toContainText("Changed filters");
  await page.locator(".limits > summary").click();
  await button(page, "Apply minimum").click();
  await expect(page.locator(".adjustment")).toContainText("10%");
  await expect(page.locator(".limits")).toContainText("70.00%");
  await expect(page.locator(".limits")).not.toContainText("Phoenix");
  await page.getByLabel("Minimum share (%)").fill("26");
  await button(page, "Apply minimum").click();
  await expect(page.getByRole("alert")).toBeVisible();
  await button(page, "Reset").click();
  await expect(page.locator(".statistics")).toContainText("+5.08 pp");
  await button(page, "Verify evidence").click();
  await expect(page.locator(".success")).toContainText("Verified");
});

test("simulated Nexus access denial explains the fallback and preserves evidence", async ({ page }) => {
  await page.route(/\/api\/v1\/runs\/[^/?]+$/, async (route) => {
    const response = await route.fetch();
    const run = await response.json();
    await route.fulfill({ response, json: {
      ...run, mode: "live", provider: { status: "degraded", reason: "provider_access_denied" },
    } });
  });
  await page.goto("/check");
  await investigate(page);
  await expect(page.getByText(/Fireworks denied access/)).toContainText("Rowproof used fixed rules.");
  await expect(page.locator(".statistics")).toContainText("10.89%");
  await button(page, "Verify evidence").click();
  await expect(page.locator(".success")).toContainText("Verified");
});

test("clarification cannot attribute a verdict to a rejected draft, edit supersedes old wording", async ({
  page,
}) => {
  await page.goto("/check");
  const rejected = "America West did not have a lower delay rate than Alaska overall.";
  await page.getByRole("textbox", { name: "Claim", exact: true }).fill(rejected);
  await investigate(page);
  await expect(page.getByRole("heading", { name: "Clarify the claim" })).toBeVisible();
  await page
    .getByRole("button", { name: /lower.*rate/i })
    .first()
    .click();
  await expect(page.locator(".claim")).not.toContainText("did not");
  await expect(page.locator(".statistics")).toBeVisible();
  expect(await page.evaluate(() => JSON.stringify([history.state, sessionStorage, localStorage]))).not.toContain(
    rejected,
  );
  await page.locator(".draft summary").click();
  await expect(page.locator(".draft")).toContainText(rejected);
  const url = page.url();
  await button(page, "Verify evidence").click();
  await expect(page.locator(".success")).toContainText("Verified");
  await button(page, "Review wording").click();
  await button(page, "Apply and recheck").first().click();
  await expect(button(page, "Copy sourced sentence")).toBeEnabled();
  await expect(page.locator(".success")).toHaveCount(0);
  await expect(page.locator(".results")).toContainText("Not yet verified");
  await page.getByText("Edit claim", { exact: true }).click();
  await page
    .getByRole("textbox", { name: "Claim", exact: true })
    .fill("America West had a 20% lower delay rate than Alaska overall.");
  await investigate(page);
  await expect(page.locator(".results h2")).toContainText("Not supported");
  await expect(page.locator(".results")).toContainText("17.92");
  await page.goto(url);
  await expect(page.getByText("Open latest edit")).toBeVisible();
  await expect(button(page, "Review wording")).toHaveCount(0);
});
test("structured admission bounds lose the witness when the floor rises", async ({ page }) => {
  await page.goto("/check?data=admissions");
  await button(page, "Build a comparison").click();
  await page.getByLabel("First group").selectOption("Male");
  await investigate(page);
  await expect(page.getByRole("alert")).toContainText("different groups");
  await page.getByLabel("Compared with").selectOption("Female");
  await page.getByRole("combobox", { name: "Direction", exact: true }).selectOption("gt");
  await page.getByRole("combobox", { name: "Scope", exact: true }).selectOption("exists_shared");
  await page.getByLabel(/Minimum per/).fill("5");
  await investigate(page);
  await expect(page.locator(".results h2")).toContainText("Yes");
  await page.locator(".limits > summary").click();
  await expect(page.locator(".limits")).toContainText("+1.60 pp");
  await button(page, "Apply minimum").click();
  await expect(page.locator(".adjustment")).toContainText("No allowed mix");
  await expect(page.locator(".adjustment")).toContainText("0.63 pp");
  await button(page, "Verify evidence").click();
  await expect(page.locator(".success")).toBeVisible();
});

test("synthetic paste persists, supports named exclusions and edits, rejects 21/20 and deletes", async ({
  page,
}) => {
  await page.goto("/import");
  await button(page, "Use synthetic example").click();
  await imported(page);
  const original = page.url();
  await expect(page.locator(".statistics")).toContainText("76.67%");
  await expect(page.locator(".statistics")).toContainText("28.33%");
  await expect(page.locator(".credit")).toContainText("Synthetic");
  await button(page, "Equal mix").click();
  await expect(page.locator(".adjustment")).toContainText("50.00%");
  await expect(page.locator(".adjustment")).toContainText("55.00%");
  await expect(page.locator(".limits")).toContainText("constant");
  await button(page, "Exclude New").click();
  await expect(page.locator(".adjustment")).toContainText("Without New");
  await expect(page.locator(".adjustment")).toContainText("5.00 pp");
  await page.reload();
  await expect(page.locator(".adjustment")).toContainText("Without New");
  await button(page, "Reset").click();
  await page.getByText("Edit table", { exact: true }).click();
  const input = page.getByLabel("CSV or TSV");
  const csv = await input.inputValue();
  expect(csv).toContain('"New",2,20');
  await input.fill(csv.replace(",2,20", ",21,20"));
  await button(page, "Preview table").click();
  await button(page, "Confirm and use table").click();
  await expect(page.getByRole("alert")).toContainText("C3");
  await input.fill(csv.replace(",2,20", ",4,20"));
  await imported(page);
  await expect(page.locator(".statistics")).toContainText("78.33%");
  await expect(page.locator(".limits > summary")).toContainText("+5.00 pp");
  await expect(page.locator(".limits")).not.toContainText("constant");
  const revised = page.url();
  await page.goto(original);
  await expect(page.locator(".warn").first()).toContainText("read-only", { ignoreCase: true });
  await page.goto(revised);
  await page.reload();
  await page.getByText("Edit claim", { exact: true }).click();
  await expect(page.getByRole("textbox", { name: "Claim", exact: true })).toHaveValue(/A had a higher/);
  await page.goto(revised);
  page.once("dialog", (d) => d.accept());
  await button(page, "Delete table").click();
  await expect(page).toHaveURL(/\/import$/);
  await page.goto(revised);
  await expect(page.getByRole("alert")).toContainText(/No such|deleted|expired/);
});

test("exact path crossing, pooled and custom targets with validation and refresh", async ({ page }) => {
  await page.goto("/check?data=campaign");
  await investigate(page);
  await button(page, "Find tipping point").click();
  await expect(page.locator(".adjustment")).toContainText("29/32");
  const range = page.getByRole("slider");
  await range.fill("90.624");
  await button(page, "Apply position").click();
  await expect(page.locator(".adjustment")).toContainText("Campaign B has the lower");
  await page.getByRole("button", { name: /Jump to tie/ }).click();
  await expect(page.locator(".adjustment")).toContainText("groups tie");
  await range.fill("90.626");
  await button(page, "Apply position").click();
  await expect(page.locator(".adjustment")).toContainText("Campaign A has the lower");
  await page.getByLabel("Shared target").selectOption("pooled");
  await button(page, "Apply position").click();
  await expect(page.locator(".adjustment")).toContainText("Towards pooled");
  await page.locator(".limits > summary").click();
  await page.getByText("Set custom weights").click();
  const weights = page.locator(".limits details input");
  await weights.first().fill("60");
  await button(page, "Apply weights").click();
  await expect(page.getByRole("alert")).toContainText("100");
  await weights.last().fill("40");
  await button(page, "Apply weights").click();
  await expect(page.locator(".adjustment")).toContainText("Custom mix");
  await page.getByLabel("Shared target").selectOption("custom");
  await button(page, "Apply position").click();
  await expect(page.locator(".adjustment")).toContainText("Towards custom");
  await page.reload();
  await expect(page.locator(".adjustment")).toContainText("Towards custom");
  await button(page, "Verify evidence").click();
  await expect(page.locator(".success")).toBeVisible();
});
test("reordered spreadsheet, cells and duplicate mapping, narrow viewport", async ({ page }) => {
  await page.setViewportSize({ width: 640, height: 360 });
  await page.goto("/import");
  await page.locator("input[type=file]").setInputFiles("../../examples/synthetic-reordered.csv");
  await button(page, "Preview table").click();
  const group = page.getByLabel("Group", { exact: true });
  await expect(group).toHaveValue("E");
  await group.selectOption("B");
  await button(page, "Confirm and use table").click();
  await expect(page.getByRole("alert")).toContainText("different column");
  await group.selectOption("E");
  await page.getByLabel("Rate name").fill("conversion rate");
  await button(page, "Confirm and use table").click();
  await investigate(page);
  await button(page, "76.67%").click();
  await expect(page.getByRole("dialog")).toContainText("D2");
  await page.keyboard.press("Escape");
  await noOverflow(page);
});
test("TSV, long labels, reversed group order, count-only reset and polling fallback", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.addInitScript(() => Object.defineProperty(window, "EventSource", { value: undefined }));
  await page.goto("/import");
  const name = "Southern and Eastern Account Managers";
  const content =
    "group\tstratum\tevents\ttotal\n" +
    name +
    "\tRural\t20\t30\n" +
    name +
    "\tCity\t2\t10\nNorth\tRural\t10\t20\nNorth\tCity\t12\t30";
  await page.getByLabel("CSV or TSV").fill(content);
  await button(page, "Preview table").click();
  await button(page, "Confirm and use table").click();
  await button(page, "Build a comparison").click();
  await page.getByLabel("First group").selectOption(name);
  await page.getByLabel("Compared with").selectOption("North");
  await page.getByRole("combobox", { name: "Measure", exact: true }).selectOption("event_count");
  await investigate(page);
  await expect(page.locator(".statistics")).toContainText(name);
  await noOverflow(page);
  await button(page, "Explore why").click();
  await button(page, "Exclude Rural").click();
  await expect(page.locator(".adjustment")).toContainText("Without Rural");
  await button(page, "Reset").click();
  await expect(page.locator(".adjustment")).toHaveCount(0);
  await noOverflow(page);
});

test("preview grammar, select a filter, inspect a trace, and recover from invalid input", async ({ page }) => {
  await page.goto("/check");
  const claim = page.getByRole("textbox", { name: "Claim", exact: true });
  await claim.fill("Who had fewer delays?");
  await button(page, "Preview interpretation").click();
  await expect(page.locator(".editor")).toContainText(/number or the rate/);
  await claim.fill("America West had a lower delay rate than Alaska overall.");
  await button(page, "Preview interpretation").click();
  await expect(page.getByLabel("First group")).toHaveValue("America West");
  await page.getByText("Included airports", { exact: false }).click();
  await page.getByLabel("Phoenix").uncheck();
  await investigate(page);
  await expect(page.locator(".statistics")).toContainText("+5.08 pp");
  await expect(page.locator(".results h2")).toContainText("Not supported");
  await page.getByText("Calculation and model details").click();
  await expect(page.locator(".support")).toContainText("Fixed rules");
});

test("cancel an unresolved claim, edit, and recover from clipboard denial", async ({ page }) => {
  await page.addInitScript(() =>
    Object.defineProperty(navigator, "clipboard", {
      value: {
        writeText: async () => {
          throw new Error("blocked");
        },
      },
    }),
  );
  await page.goto("/check");
  const claim = page.getByRole("textbox", { name: "Claim", exact: true });
  await claim.fill("Who had fewer delays?");
  await investigate(page);
  await button(page, "Cancel").click();
  await expect(page.getByRole("heading", { name: "Investigation cancelled" })).toBeVisible();
  await page.getByText("Edit claim", { exact: true }).click();
  await expect(claim).toHaveValue("Who had fewer delays?");
  await claim.fill("America West had a lower delay rate than Alaska overall.");
  await investigate(page);
  await button(page, "Review wording").click();
  await button(page, "Apply and recheck").first().click();
  await button(page, "Copy sourced sentence").click();
  await expect(page.locator("textarea[readonly]")).toHaveValue(/Alaska/);
});

test("simulated expiration message allows a fresh check", async ({ page }) => {
  await page.route("**/api/v1/runs/expired", (route) =>
    route.fulfill({ status: 410, json: { error: { code: "expired", message: "This investigation expired." } } }),
  );
  await page.goto("/runs/expired");
  await expect(page.getByRole("alert")).toContainText("expired");
  await page.getByText("Start a new check").click();
  await investigate(page);
  await expect(page.locator(".statistics")).toContainText("10.89%");
});

test("a duplicate submit creates one run and a new browser session cannot read it", async ({
  page,
  browser,
  baseURL,
}) => {
  let starts = 0;
  page.on("request", (r) => {
    if (r.method() === "POST" && r.url().endsWith("/api/v1/runs")) starts++;
  });
  await page.goto("/check");
  await button(page, "Investigate").dblclick();
  await expect(page.locator(".statistics")).toBeVisible();
  expect(starts).toBe(1);
  const isolated = await browser.newContext({ baseURL, ignoreHTTPSErrors: !!process.env.PW_LOCAL_TLS });
  try {
    const response = await isolated.request.get("/api/v1" + new URL(page.url()).pathname);
    expect(response.status()).toBe(404);
  } finally {
    await isolated.close();
  }
});

test("pending adjustments cannot verify or download the previous view", async ({ page }) => {
  await page.goto("/check");
  await investigate(page);
  await expect(page.locator(".statistics")).toBeVisible();
  let finish!: () => void;
  const gate = new Promise<void>((allow) => {
    finish = allow;
  });
  await page.route("**/scenarios", async (route) => {
    const result = await route.fetch();
    await gate;
    await route.fulfill({ response: result });
  });
  await button(page, "Equal mix").click();
  try {
    await expect(button(page, "Verify evidence")).toBeDisabled();
    await expect(page.getByRole("link", { name: "Download evidence", exact: true })).toHaveCount(0);
  } finally {
    finish();
  }
  await expect(page.locator(".adjustment")).toContainText("+6.58 pp");
  await button(page, "Verify evidence").click();
  await expect(page.locator(".success")).toContainText("Verified");
});
