// W15 (TF-007 T-310 acceptance): the whole workspace process flow against the REAL service
// with the fake process port. Config: playwright.e2e.config.ts (own ports and folder).
// upload folder → fix → import → forecast, analysis, improve → each view → history → pick 3
// → compare → edit the setup (one number, save) → new run names the new setup → history.
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { fileURLToPath } from "node:url";

const WEB = process.env.TWINFLOW_WEB ?? "http://127.0.0.1:5291";
const FOLDER = fileURLToPath(new URL("./fixtures/project", import.meta.url));
const SHOTS = "test-results/workspace-process/e2e";
const FIXED =
  "job_id,step,left_hours,due_date\nBO-1048,Maker sends a price,6.2,2027-01-22\nBO-1044,Post the payment,2.6,2026-12-22\n";

async function axeClean(page: Page, where: string) {
  const axe = await new AxeBuilder({ page })
    .include("main")
    .withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"])
    .analyze();
  expect(
    axe.violations.map((v) => `${where} ${v.id}: ${v.nodes[0]?.target}`),
  ).toEqual([]);
}

/** The page's one main landmark (a view inside the workspace must not add a second). */
async function main(page: Page) {
  await expect(page.getByRole("main")).toHaveCount(1);
  return page.getByRole("main");
}

/** Four shots (1280 and 820, light and dark) and no sideways page scroll at 820. */
async function shoot(page: Page, name: string) {
  for (const width of [1280, 820]) {
    await page.setViewportSize({ width, height: 900 });
    for (const scheme of ["light", "dark"] as const) {
      await page.emulateMedia({ colorScheme: scheme });
      await page.waitForTimeout(250); // let colour transitions settle
      await page.screenshot({
        path: `${SHOTS}/${name}-${width}-${scheme}.png`,
        fullPage: true,
      });
    }
    // a failure names the deepest block that is wider than its box
    const scroll = await page.evaluate(() => {
      const de = document.documentElement;
      const path: string[] = [];
      let node: Element | undefined = document.body;
      while (node) {
        node = [...node.children].find(
          (k) =>
            k.scrollWidth > k.clientWidth + 1 &&
            getComputedStyle(k).overflowX === "visible",
        );
        if (node) path.push(`${node.tagName.toLowerCase()}.${node.className}`);
      }
      return { over: de.scrollWidth - de.clientWidth, path: path.slice(-3) };
    });
    // the sidebar is as tall as the window; its own items must scroll inside it
    const spills = await page.evaluate(() => {
      const bar = document.querySelector(".ws-sidebar");
      return (
        !!bar &&
        bar.scrollHeight > bar.clientHeight + 1 &&
        getComputedStyle(bar).overflowY === "visible"
      );
    });
    expect(spills, `${name}: the sidebar spills below the window`).toBe(false);
    expect(
      scroll.over,
      `${name} scrolls sideways at ${width}: ${scroll.path.join(" > ")}`,
    ).toBeLessThanOrEqual(0);
  }
  await page.emulateMedia({ colorScheme: "light" });
  await page.setViewportSize({ width: 1440, height: 1000 });
}

/** Run one question from the New run panel; returns the run id it opened. */
async function runQuestion(page: Page, project: string, question: RegExp) {
  await page.goto(`${WEB}/?page=new-run&project=${project}`);
  await page
    .getByRole("radiogroup", { name: "The question" })
    .getByRole("radio", { name: question })
    .check();
  const side = page.getByRole("complementary", { name: "Your run" });
  await side.getByRole("button", { name: "Run 1 run" }).click();
  await expect(side).toContainText("The run is done", { timeout: 60000 });
  await side.getByRole("link", { name: "Open" }).first().click();
  await expect(page).toHaveURL(/page=run-result&id=/);
  return new URL(page.url()).searchParams.get("id") ?? "";
}

test("upload, import, ask three questions, compare, change the setup, run again", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(`pageerror: ${error.message}`));
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(`console: ${message.text()}`);
  });

  // 1. Projects: upload the folder, fix the one problem, import
  await page.goto(`${WEB}/?page=projects`);
  await page.getByLabel("Choose a folder").setInputFiles(FOLDER);
  await expect(page).toHaveURL(/page=projects&id=/);
  const project = new URL(page.url()).searchParams.get("id") ?? "";
  const tree = page.getByRole("table", { name: "What is in the folder?" });
  const jobs = tree.getByRole("row", { name: /open-jobs\.csv/ });
  await expect(jobs).toContainText("1 to fix");
  await expect(page.getByText(/Fix 1 thing, then import/)).toBeVisible();
  await axeClean(page, "projects");
  await shoot(page, "projects");

  await page.getByLabel("Choose files").setInputFiles({
    name: "open-jobs.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(FIXED),
  });
  await expect(jobs).toContainText("OK");
  await expect(page.getByText("Ready to import.")).toBeVisible();
  await page.getByRole("button", { name: "Import", exact: true }).click();
  await expect(page.getByText(/Imported as Setup 1/)).toBeVisible();

  // 2. Three questions from the New run panel, each opens its view
  await page.goto(`${WEB}/?page=new-run&project=${project}`);
  await expect(
    page.getByRole("heading", { name: "What do you want to know?" }),
  ).toBeVisible();
  await axeClean(page, "new run");
  await shoot(page, "new-run");
  const forecast = await runQuestion(page, project, /When will it be done/);
  await expect(await main(page)).toContainText(/on time/);
  await axeClean(page, "forecast view");
  await shoot(page, "view-forecast");

  const analysis = await runQuestion(
    page,
    project,
    /Where do time and money go/,
  );
  await expect(await main(page)).toContainText(/cost/i);
  await axeClean(page, "analysis view");
  await shoot(page, "view-analysis");

  const improve = await runQuestion(page, project, /What should we change/);
  await expect(await main(page)).toContainText(/option|change/i);
  await axeClean(page, "improve view");
  await shoot(page, "view-improve");

  // 3. Run history shows the three; pick them and compare
  await page.goto(`${WEB}/?page=history`);
  const table = page.getByRole("table", { name: "Runs" });
  for (const id of [forecast, analysis, improve])
    await expect(table.locator(`[data-run="${id}"]`)).toBeVisible();
  await axeClean(page, "history");
  await shoot(page, "history");
  for (const id of [forecast, analysis, improve])
    await table.locator(`[data-run="${id}"]`).getByRole("checkbox").check();
  const bar = page.getByRole("region", { name: "Picked runs" });
  await bar.getByRole("button", { name: "Compare 3 runs" }).click();
  await expect(page).toHaveURL(/page=compare&ids=/);
  const side = page.getByRole("region", { name: "Runs side by side" });
  for (const name of ["Forecast", "Analysis", "Improve"])
    await expect(
      side.getByRole("columnheader", {
        name: new RegExp(`${name} · No change`),
      }),
    ).toBeVisible();
  await axeClean(page, "compare");
  await shoot(page, "compare");

  // 4. Edit the setup: one number, save as a new setup
  await page.goto(`${WEB}/?page=setup&project=${project}`);
  const people = page
    .getByRole("article")
    .first()
    .getByLabel("People", { exact: true });
  const before = await people.inputValue();
  await people.fill(String(Number(before) + 1));
  await expect(
    page.getByRole("region", { name: /^What changes in Setup/ }),
  ).toContainText(/People/);
  // replacing the people list (a setup table) shows in the same draft (D-191)
  const labor = page
    .getByRole("region", { name: /^Tables/ })
    .getByRole("listitem")
    .filter({ hasText: "labor.csv" });
  const chooser = page.waitForEvent("filechooser");
  await labor.getByRole("button", { name: "Replace labor.csv" }).click();
  await (
    await chooser
  ).setFiles({
    name: "labor.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(
      "person,lane,rate\nAna,order_desk,27\nBo,order_desk,27\nCy,order_desk,27\n",
    ),
  });
  await expect(
    page.getByRole("region", { name: /^What changes in Setup/ }),
  ).toContainText(/People: \d+ → 3/);
  await axeClean(page, "setup");
  await shoot(page, "setup");
  await page.getByRole("button", { name: "Save as Setup 2" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Saved as" }),
  ).toContainText("Setup 2");

  // 5. New run again: it names the new setup, and history shows it
  const again = await runQuestion(page, project, /When will it be done/);
  await expect(await main(page)).toContainText("Setup 2");
  await page.goto(`${WEB}/?page=history`);
  const row = page
    .getByRole("table", { name: "Runs" })
    .locator(`[data-run="${again}"]`);
  await expect(row).toBeVisible();

  // the setup file view and the client page are the last two screens
  await page.goto(`${WEB}/?page=setup&project=${project}&view=file`);
  await expect(page.getByRole("textbox").first()).toBeVisible();
  await axeClean(page, "setup file");
  await shoot(page, "setup-file");
  await page.goto(`${WEB}/?page=client&id=acme`);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await axeClean(page, "client");
  await shoot(page, "client");

  expect(errors).toEqual([]);
});
