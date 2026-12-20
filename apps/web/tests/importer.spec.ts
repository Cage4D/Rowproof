import { expect, test, type Page } from "@playwright/test";
import { readFile } from "node:fs/promises";

const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true });
const field = (page: Page, name: string) => page.getByLabel(name, { exact: true });

async function confirm(page: Page) {
  const response = page.waitForResponse((r) => r.url().endsWith("/snapshot") && r.request().method() === "POST");
  await button(page, "Confirm and use table").click();
  const saved = await response;
  expect(saved.status()).toBe(201);
  await expect(page).toHaveURL(/check\?data=custom/);
  return saved.json();
}

test("an invalid replacement keeps the pasted draft, source and manual column choices", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/import");
  const text = "Team,Region,Customers,Orders\nA,East,11,10\nA,West,4,10\nB,East,3,10\nB,West,4,10";
  const area = field(page, "CSV or TSV");
  await area.fill(text);
  await field(page, "Open file").setInputFiles({ name: "empty.csv", mimeType: "text/csv", buffer: Buffer.alloc(0) });
  await expect(page.getByRole("alert")).toContainText("draft is unchanged");
  await expect(area).toHaveValue(text);
  await button(page, "Preview table").click();
  await expect(button(page, "Confirm and use table")).toBeDisabled();
  await field(page, "Events").selectOption("C");
  await field(page, "Total").selectOption("D");
  await expect(page.locator(".rate-definition")).toContainText("Customers divided by Orders");
  await field(page, "Rate name").fill("customer rate");
  await field(page, "Source note").fill("Synthetic office sample");
  await button(page, "Confirm and use table").click();
  await expect(page.getByRole("alert")).toContainText("C2");
  await button(page, "Edit line 2").click();
  await expect(area).toBeFocused();
  expect(await area.evaluate((el: HTMLTextAreaElement) => el.value.slice(el.selectionStart, el.selectionEnd))).toBe("A,East,11,10");
  await area.fill(text.replace("11,10", "9,10"));
  await button(page, "Preview table").click();
  await expect(field(page, "Events")).toHaveValue("C");
  await expect(field(page, "Total")).toHaveValue("D");
  await expect(field(page, "Rate name")).toHaveValue("customer rate");
  await expect(field(page, "Source note")).toHaveValue("Synthetic office sample");
  const saved = await confirm(page);
  expect(saved.imported.cells.r01.events).toBe("C2");
  expect(saved.preview[0].events).toBe(9);
});

test("replacing the example keeps its source out of an unrelated comparison", async ({ page }) => {
  await page.goto("/import");
  await button(page, "Use synthetic example").click();
  await button(page, "Preview table").click();
  await expect(field(page, "Source note")).toHaveValue("Synthetic practice data");
  await field(page, "Rate name").fill("practice rate");
  await field(page, "CSV or TSV").fill("group,stratum,events,total\nEast,Q1,8,25\nWest,Q1,4,20\nEast,Q2,5,20\nWest,Q2,8,20");
  await button(page, "Preview table").click();
  await expect(field(page, "Source note")).toHaveValue("User-supplied table");
  await expect(field(page, "Rate name")).toHaveValue("event rate");
});

test("missing totals remain visible at the edge of the mobile preview", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/import");
  await field(page, "CSV or TSV").fill("group,stratum,events,total\nEast,Q1,8,\nWest,Q1,4,20\nEast,Q2,5,20\nWest,Q2,8,20");
  await button(page, "Preview table").click();
  await expect(page.getByText(/Check the event and total counts in D2/)).toBeVisible();
  await expect(page.locator("td[title='D2']")).toHaveText("—");
});

test("historical workbook stays local until preview, with editable definitions and source", async ({ page }) => {
  const posts: string[] = [];
  page.on("request", (request) => {
    if (request.method() === "POST") posts.push(new URL(request.url()).pathname);
  });
  await page.goto("/import");
  await button(page, "Try passenger workbook").click();
  await expect(page.locator(".drop-zone")).toContainText("passengers.xlsx");
  await expect(field(page, "CSV or TSV")).toHaveCount(0);
  expect(posts).toEqual([]);
  await button(page, "Preview table").click();
  await expect(page.getByRole("heading", { name: "Check the columns" })).toBeFocused();
  await expect(field(page, "Sheet")).toHaveValue("Titanic passengers");
  await expect(field(page, "Rate name")).toHaveValue("survival rate");
  await expect(field(page, "Category name")).toHaveValue("ticket class");
  await expect(field(page, "Source note")).toHaveValue(/Titanic/);
  await page.getByText("Labels, source and rows to skip").click();
  await expect(field(page, "Preferred direction")).toHaveValue("higher");
  await expect(field(page, "Event name")).toHaveValue("survivors");
  await expect(field(page, "Total name")).toHaveValue("passengers");
  expect(posts).toEqual(["/api/v1/imports"]);
  const saved = await confirm(page);
  expect(saved.dataset.origin).toBe("user_supplied");
  expect(saved.dataset.source_period).toBe("1912");
  await button(page, "Investigate").click();
  await expect(page.locator(".statistics")).toContainText("36.62%");
  await expect(page.locator(".statistics")).toContainText("52.29%");
  await button(page, "Verify evidence").click();
  await expect(page.locator(".success")).toContainText("Verified");
  await page.getByText("Edit table", { exact: true }).click();
  await button(page, "Preview table").click();
  await page.getByText("Labels, source and rows to skip").click();
  await expect(field(page, "Preferred direction")).toHaveValue("higher");
  await expect(field(page, "Group name")).toHaveValue("age group");
});

test("drop a workbook, review formula totals and recover the same sheet after preview expiry", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/import");
  const bytes = Array.from(await readFile("../../examples/synthetic-messy.xlsx"));
  const dataTransfer = await page.evaluateHandle((data) => {
    const transfer = new DataTransfer();
    transfer.items.add(new File([new Uint8Array(data)], "monthly.xlsx"));
    return transfer;
  }, bytes);
  await page.locator(".drop-zone").dispatchEvent("drop", { dataTransfer });
  await expect(page.locator(".drop-zone")).toContainText("monthly.xlsx");
  const opening = page.waitForResponse((r) => r.url().endsWith("/imports"));
  await button(page, "Preview table").click();
  const { import_id: id } = await (await opening).json();
  await expect(page.getByText(/This sheet may contain notes/)).toBeVisible();
  await field(page, "Sheet").selectOption("Results");
  await expect(field(page, "Header row")).toHaveValue("3");
  await expect(page.getByText(/Check all 5 columns/)).toBeVisible();
  const region = page.getByRole("region", { name: "Spreadsheet preview" });
  const row = region.getByRole("rowheader", { name: "3" });
  const start = await row.boundingBox();
  expect(await region.evaluate((el) => { el.scrollLeft = el.scrollWidth; return el.scrollLeft; })).toBeGreaterThan(0);
  expect((await row.boundingBox())?.x).toBe(start?.x);
  await expect(page.getByText(/Rows above row 3 will be left out/)).toBeVisible();
  await expect(page.getByText(/B9, D9 contain formulas/)).toBeVisible();
  await page.getByText("Labels, source and rows to skip").click();
  await field(page, "Skip rows").fill("9e0");
  await button(page, "Confirm and use table").click();
  await expect(page.getByRole("alert")).toContainText("Skip rows by entering row numbers");
  await field(page, "Skip rows").fill("");
  await button(page, "Skip row 9").click();
  await expect(page.getByText(/Rows to leave out/)).toContainText("9");
  await button(page, "Restore row 9").click();
  await expect(page.getByText(/Rows to leave out/)).toHaveCount(0);
  await button(page, "Skip row 9").click();
  await field(page, "Source note").fill("Synthetic report");
  expect((await page.request.delete("/api/v1/imports/" + id)).status()).toBe(204);
  await button(page, "Confirm and use table").click();
  await expect(page.getByRole("alert")).toContainText("no longer open");
  await button(page, "Preview again").click();
  await expect(field(page, "Sheet")).toHaveValue("Results");
  await expect(field(page, "Source note")).toHaveValue("Synthetic report");
  await expect(page.getByText(/Rows to leave out/)).toContainText("9");
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  const saved = await confirm(page);
  expect(saved.imported.rows_left_out).toEqual([9]);
  expect(saved.imported.sheet).toBe("Results");
  await button(page, "Investigate").click();
  await expect(page.locator(".statistics")).toContainText("76.67%");
});

test("a shared row cannot carry over the old source with different headings or identities", async ({ page }) => {
  const original = "Logistics partner,Service zone,Past promised window,Parcels handed over";
  for (const header of [original, "group,stratum,events,total"]) {
    await page.goto("/import?example=dispatch");
    await button(page, "Preview table").click();
    await field(page, "Group").selectOption("A");
    await field(page, "Category").selectOption("B");
    await field(page, "Events").selectOption("C");
    await field(page, "Total").selectOption("D");
    await expect(field(page, "Source note")).toHaveValue("Synthetic dispatch log for practice");
    await field(page, "CSV or TSV").fill(header + "\nSwift,Central,6,100\nSwift,South,12,38\nEagle,Central,35,100\nEagle,South,1,2");
    await button(page, "Preview table").click();
    await expect(field(page, "Source note")).toHaveValue("User-supplied table");
    await expect(field(page, "Rate name")).toHaveValue("event rate");
    if (header !== original) {
      await confirm(page);
      await button(page, "Investigate").click();
      await expect(page.locator(".claim")).not.toContainText("late delivery");
      await expect(page.locator(".statistics")).toContainText("13.04%");
    }
  }
});
