import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { join } from "node:path";

for (const width of [1440, 390]) {
  test("two denominators change the leader through to a verified correction at " + width, async ({page}) => {
    test.setTimeout(80000);
    await page.setViewportSize({width, height: 900});
    const button = (name: string) => page.getByRole("button", {name, exact: true});
    const requests: boolean[] = [];
    await page.route("**/imports/*/match", async route => {
      const send = route.request().postDataJSON().send_question_to_nexus;
      requests.push(send);
      if (send) return route.abort();
      await route.continue();
    });
    await page.goto("/");
    await page.getByRole("link", {name: "Try two return rates"}).click();
    await button("Preview table").click();
    await expect(page.locator(".rate-question")).toContainText("Same sheet");
    await button("Try fixed rules").click();
    await expect(page.locator(".formula")).toContainText("Parcels sent");
    await expect(page.locator(".formula")).toContainText("8.00%");
    await expect(page.locator(".formula")).toContainText("10.00%");
    await button("Only delivered parcels").click();
    await expect(button("Confirm and use table")).toBeDisabled();
    if (await button("Use exact headings").count()) await button("Use exact headings").click();
    await button("Try fixed rules").click();
    await expect(page.locator(".changed-leader")).toHaveText("The higher rate shifts from Pine to Cedar.");
    await expect(page.locator(".formula").last()).toContainText("16.00%");
    await expect(page.locator(".formula").last()).toContainText("11.11%");
    await expect(page.getByLabel("Total", {exact:true})).toHaveValue("D");
    expect(requests).toEqual([false,false]);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    const issues = await new AxeBuilder({page}).withTags(["wcag2a","wcag2aa","wcag21aa"]).analyze();
    expect(issues.violations.map(v => [v.id, v.nodes.map(n => n.target)])).toEqual([]);
    if (process.env.EVIDENCE_DIR) await page.locator(".rate-question").screenshot({path:join(process.env.EVIDENCE_DIR,String(width),"rates.png")});
    await button("Confirm and use table").click();
    await button("Investigate").click();
    await expect(page.locator(".statistics")).toContainText("16.00%");
    await expect(page.locator(".statistics")).toContainText("11.11%");
    await page.getByRole("link", {name:"Review correction"}).click();
    await button("Review wording").click();
    await button("Apply and recheck").first().click();
    await expect(page.locator(".checked-copy")).toContainText("Synthetic parcel returns");
    await expect(page.locator(".checked-copy")).toContainText(/parcels delivered/i);
    await button("Verify evidence").click();
    await expect(page.locator(".success")).toContainText("Verified", {timeout:15000});
  });
}

test("simulated clarification, model attribution, manual edits and replacement", async ({page}) => {
  await page.route("**/api/v1/datasets", async route => {
    const response = await route.fetch();
    await route.fulfill({response, json:{...await response.json(), live_available:true}});
  });
  const button = (name: string) => page.getByRole("button", {name, exact:true});
  let calls = 0;
  await page.route("**/imports/*/match", async route => {
    const input = route.request().postDataJSON();
    if (!input.send_question_to_nexus) return route.continue();
    const fixed = {group:null, stratum:null, events:null, total:null};
    calls++;
    await route.fulfill({json:{status:"validated", fixed, sent:[], trace:{returned:"simulated",duration_ms:511,status:"validated"},
      ...calls === 1 ? {columns:fixed,preview:[],reason:"total"} : {columns:{group:"A",stratum:"B",events:"E",total:"D"},reason:null,
        preview:[{group:"Cedar",events:16,total:100},{group:"Pine",events:20,total:180}]}}});
  });
  await page.goto("/import?example=returns");
  await button("Preview table").click();
  await button("Only delivered parcels").click();
  await page.getByText("Preview what Nexus can see").click();
  await expect(page.locator(".rate-question details")).not.toContainText("Pine");
  await button("Try fixed rules").click();
  await expect(page.locator(".rate-question")).toContainText("No model request");
  expect(calls).toBe(0);
  const ask = button("Ask Nexus if needed");
  await ask.click();
  await expect(page.locator(".rate-question")).toContainText("Out of which population?");
  await expect(button("Confirm and use table")).toBeDisabled();
  await page.getByLabel("Which rate do you want to compare?").fill("Which courier has the most returns per parcel received, by area?");
  await ask.click();
  await expect(page.locator(".rate-question")).toContainText("simulated · 511 ms");
  await expect(ask).toBeDisabled();
  await page.getByLabel("Total",{exact:true}).selectOption("C");
  await expect(page.locator(".formula")).toHaveCount(0);
  await expect(page.getByLabel("Rate name")).toHaveValue("event rate");
  await expect(page.locator(".mapping")).not.toContainText("Nexus");
  await page.getByLabel("CSV or TSV").fill("Team,Region,Clicks,Visits\nA,X,1,2\nA,Y,1,7\nB,X,1,3\nB,Y,5,7");
  await button("Preview table").click();
  await page.getByText("Match columns to a question").click();
  await expect(page.getByLabel("Which rate do you want to compare?")).toHaveValue("");
  await expect(page.locator(".rate-question")).not.toContainText("Cedar");
  expect(calls).toBe(2);
});

test("a simulated population conflict keeps confirmation locked until the editor chooses", async ({page}) => {
  await page.setViewportSize({width:390,height:844});
  await page.route("**/api/v1/datasets", async route => {
    const response = await route.fetch();
    await route.fulfill({response, json:{...await response.json(), live_available:true}});
  });
  let calls = 0;
  await page.route("**/imports/*/match", async route => {
    calls++;
    await route.fulfill({json:{status:"validated",reason:"total",sent:[],eligible_totals:["C","D"],
      fixed:{group:null,stratum:null,events:null,total:null},columns:{group:"A",stratum:"B",events:"E",total:null},
      trace:{returned:"simulated",duration_ms:713,status:"validated"},preview:[]}});
  });
  const button = (name:string) => page.getByRole("button",{name,exact:true});
  await page.goto("/import?sheet=S13");
  await button("Preview table").click();
  await button("Ask Nexus if needed").click();
  await expect(page.locator(".base-choice")).toContainText("Completed orders out of what?");
  await expect(button("Confirm and use table")).toBeDisabled();
  await expect(button("Ask Nexus if needed")).toBeDisabled();
  await button("Use Visitors").click();
  await expect(page.getByLabel("Total",{exact:true})).toHaveValue("C");
  await button("Use Checkout starts").click();
  await expect(page.getByLabel("Total",{exact:true})).toHaveValue("D");
  await expect(page.getByLabel("Rate name")).toHaveValue("rate of completed orders among checkout starts");
  await button("Confirm and use table").click();
  await button("Investigate").click();
  await expect(page.locator(".statistics")).toContainText("75.00%");
  await expect(page.locator(".statistics")).toContainText("63.31%");
  expect(calls).toBe(1);
});
