// W8: Run history against the mocked service (DESIGN.md workspace-process 4.3). The mock
// answers in the service's words (completed, X-Next-Cursor) and filters by the query.
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { mockWorkspace, readExample } from "./mockApi";

const WEB = process.env.TWINFLOW_WEB ?? "http://127.0.0.1:5173";
const SHOTS = "test-results/workspace-process";

type Json = { [key: string]: any };
const SERVICE: Record<string, string> = {
  done: "completed",
  cancelled: "canceled",
};

async function mockHistory(page: Page) {
  const ws = readExample("workspace");
  const rows: Json[] = ws.runs.map((r: Json) => ({
    ...r,
    status: SERVICE[r.status] ?? r.status,
    reps: 30,
    seed: 7,
    whatif_id: r.whatif?.id ?? null,
  }));
  const queries: URLSearchParams[] = [];
  const cancelled: string[] = [];
  await mockWorkspace(page, {
    extra: async (route, method, path) => {
      const url = new URL(route.request().url());
      if (method === "GET" && path === "/jobs/facets") {
        await route.fulfill({
          json: {
            projects: [
              { id: "acme-blanket-orders", label: "Acme · Blanket orders" },
              { id: "acme-spring-routing", label: "Acme · Spring production" },
            ],
            as_of: ["2026-12-01", "2026-11-24", null],
            whatifs: [
              { id: "cfo-covered", label: "The bookkeeper covers the CFO" },
            ],
          },
        });
        return true;
      }
      if (method === "GET" && path === "/jobs") {
        const q = url.searchParams;
        // the nav count polls /jobs too, with no limit; keep this page's calls
        if (q.get("limit")) queries.push(q);
        const found = rows.filter(
          (r) =>
            (!q.get("request") || r.request === q.get("request")) &&
            (!q.get("status") || r.status === q.get("status")) &&
            (!q.get("whatif") ||
              (q.get("whatif") === "none"
                ? !r.whatif_id
                : r.whatif_id === q.get("whatif"))),
        );
        await route.fulfill({ json: found });
        return true;
      }
      const m = /^\/jobs\/([^/]+)\/cancel$/.exec(path);
      if (method === "POST" && m) {
        cancelled.push(m[1]);
        const row = rows.find((r) => r.id === m[1])!;
        row.status = "canceled";
        row.sentence = "Stopped before it finished.";
        await route.fulfill({ json: row });
        return true;
      }
      return false;
    },
  });
  return { queries, cancelled };
}

test("filter by question, pick 3, go to compare", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  const { queries } = await mockHistory(page);
  await page.goto(`${WEB}/?page=history`);
  await expect(
    page.getByRole("heading", { name: "Every run, and what it said." }),
  ).toBeVisible();
  const table = page.getByRole("table", { name: "Runs" });
  await expect(table.getByRole("row")).toHaveCount(10);
  await expect(
    page.getByRole("status").filter({ hasText: "9 runs" }),
  ).toBeVisible();

  // running, done and failed rows
  const running = table
    .getByRole("row")
    .filter({ hasText: "18 of 30 test runs done." });
  await expect(running.getByRole("progressbar")).toHaveAttribute(
    "aria-valuenow",
    "62",
  );
  await expect(running).toContainText("Running");
  await expect(running.getByRole("checkbox")).toBeDisabled();
  await expect(
    table.getByRole("row").filter({ hasText: "Use the standing price sheet" }),
  ).toContainText("Very likely better");
  const failed = table.getByRole("row").filter({ hasText: "Could not finish" });
  await expect(failed).toContainText("Did not finish");
  await failed.getByRole("button", { name: "Why" }).click();
  await expect(failed.getByRole("button", { name: "Why" })).toHaveAttribute(
    "aria-expanded",
    "true",
  );

  // filter in the URL
  await page
    .getByRole("group", { name: "Question" })
    .getByRole("button", { name: "Forecast" })
    .click();
  await expect(page).toHaveURL(/page=history&request=forecast/);
  await expect(table.getByRole("row")).toHaveCount(7);
  expect(queries.at(-1)?.get("request")).toBe("forecast");
  await page.getByRole("combobox", { name: "Status" }).selectOption("done");
  await expect(page).toHaveURL(/request=forecast&status=done/);
  expect(queries.at(-1)?.get("status")).toBe("completed");
  await expect(table.getByRole("row")).toHaveCount(6);

  // pick 3 and compare
  const pickRow = (text: string) =>
    table.getByRole("row").filter({ hasText: text }).getByRole("checkbox");
  await pickRow("From Dec 1 · The maker is 5 days slow").check();
  const bar = page.getByRole("region", { name: "Picked runs" });
  await expect(bar).toContainText("1 run picked");
  await expect(bar).toContainText("Pick one more.");
  await expect(
    bar.getByRole("button", { name: "Compare 1 run" }),
  ).toBeDisabled();
  await pickRow("From Dec 1 · The bookkeeper covers the CFO").check();
  await pickRow("7 of 9 open orders should finish on time.").check();
  await expect(bar).toContainText("3 runs picked");
  await expect(table.getByRole("row", { selected: true })).toHaveCount(3);
  await bar.getByRole("button", { name: "Compare 3 runs" }).click();
  await expect(page).toHaveURL(
    /page=compare&ids=r-0114,r-0113,r-0112&base=r-0112/,
  );
  expect(errors).toEqual([]);
});

test("the URL sets the filters, and Stop cancels a running run", async ({
  page,
}) => {
  const { cancelled, queries } = await mockHistory(page);
  await page.goto(`${WEB}/?page=history&whatif=none&request=improve`);
  await expect(page.getByRole("combobox", { name: "What-if" })).toHaveValue(
    "none",
  );
  await expect(
    page
      .getByRole("group", { name: "Question" })
      .getByRole("button", { name: "Improve" }),
  ).toHaveAttribute("aria-pressed", "true");
  expect(queries.at(-1)?.get("whatif")).toBe("none");
  await page.goto(`${WEB}/?page=history`);
  const before = queries.length;
  await expect
    .poll(() => queries.length, { timeout: 6000 })
    .toBeGreaterThan(before + 1);
  await page.getByRole("button", { name: "Stop" }).click();
  await expect(page.getByText("Stopped before it finished.")).toBeVisible();
  expect(cancelled).toEqual(["r-0117"]);
});

test("filters that match nothing say so", async ({ page }) => {
  await mockHistory(page);
  await page.goto(`${WEB}/?page=history&whatif=cfo-covered&request=analysis`);
  await expect(page.getByText("No runs match.")).toBeVisible();
  await page.getByRole("button", { name: "Clear the filters." }).click();
  await expect(page).toHaveURL(/\?page=history$/);
});

test("axe clean", async ({ page }) => {
  await mockHistory(page);
  await page.goto(`${WEB}/?page=history`);
  await page
    .getByRole("row")
    .filter({ hasText: "7 of 9 open orders" })
    .getByRole("checkbox")
    .check();
  await expect(page.getByRole("region", { name: "Picked runs" })).toBeVisible();
  const axe = await new AxeBuilder({ page })
    .include("main")
    .withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"])
    .analyze();
  expect(axe.violations.map((v) => `${v.id}: ${v.nodes[0]?.target}`)).toEqual(
    [],
  );
});

for (const width of [1280, 820])
  for (const scheme of ["light", "dark"] as const)
    test(`screenshot ${width} ${scheme}, no sideways scroll`, async ({
      page,
    }) => {
      await mockHistory(page);
      await page.setViewportSize({ width, height: 1000 });
      await page.emulateMedia({ colorScheme: scheme });
      await page.goto(`${WEB}/?page=history`);
      for (const text of [
        "From Dec 1 · The maker is 5 days slow",
        "From Dec 1 · The bookkeeper covers the CFO",
        "7 of 9 open orders should finish on time.",
      ])
        await page
          .getByRole("row")
          .filter({ hasText: text })
          .getByRole("checkbox")
          .check();
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= window.innerWidth,
        ),
      ).toBe(true);
      await page.screenshot({
        path: `${SHOTS}/history-${width}-${scheme}.png`,
        fullPage: true,
      });
    });
