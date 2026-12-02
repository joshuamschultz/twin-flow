// W9: Compare against the mocked service (DESIGN.md workspace-process 4.4). The mock
// answers in the service's words (status "completed") and moves the baseline it is given.
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { mockWorkspace, readExample } from "./mockApi";

const WEB = process.env.TWINFLOW_WEB ?? "http://127.0.0.1:5173";
const SHOTS = "test-results/workspace-process";

type Json = { [key: string]: any };

async function mockCompare(page: Page) {
  const ws = readExample("workspace");
  const bodies: Json[] = [];
  const submitted: Json[] = [];
  await mockWorkspace(page, {
    extra: async (route, method, path) => {
      if (method === "POST" && path === "/compare") {
        const body = route.request().postDataJSON() as Json;
        bodies.push(body);
        const runs = ws.compare.runs.filter((r: Json) =>
          body.ids.includes(r.id),
        );
        const baseline = body.baseline ?? ws.compare.baseline;
        const label = runs.find((r: Json) => r.id === baseline)?.label;
        await route.fulfill({
          json: {
            ...ws.compare,
            baseline,
            runs: runs.map((r: Json) => ({ ...r, status: "completed" })),
            headline:
              baseline === ws.compare.baseline
                ? ws.compare.headline
                : `Against "${label}": covering the CFO is still best.`,
            mismatches: ws.compare.mismatches
              .filter((m: Json) =>
                m.runs.every((r: string) => body.ids.includes(r)),
              )
              .map((m: Json) => ({
                ...m,
                rerun:
                  m.id === "state"
                    ? {
                        run: "r-0109",
                        body: {
                          request: "forecast",
                          state: "s-2026-12-01",
                          whatifs: [null],
                          settings: { runs: 30, seed: 7 },
                          request_key: "rerun-r-0109",
                        },
                      }
                    : null,
              })),
          },
        });
        return true;
      }
      if (method === "GET" && path === "/jobs/r-0112") {
        await route.fulfill({
          json: {
            ...ws.runs[5],
            status: "completed",
            reps: 30,
            progress: null,
          },
        });
        return true;
      }
      if (method === "GET" && path === "/jobs/r-0109") {
        await route.fulfill({
          json: {
            ...ws.runs[8],
            status: "completed",
            reps: 20,
            progress: null,
          },
        });
        return true;
      }
      if (method === "POST" && path === "/projects/acme-blanket-orders/runs") {
        submitted.push(route.request().postDataJSON());
        await route.fulfill({
          status: 202,
          json: {
            group: "g",
            jobs: [
              {
                id: "r-0120",
                status: "queued",
                reps: 30,
                progress: { done: 0, of: 30, eta_seconds: null },
              },
            ],
          },
        });
        return true;
      }
      return false;
    },
  });
  return { bodies, submitted };
}

const THREE = `${WEB}/?page=compare&ids=r-0112,r-0113,r-0114&base=r-0112`;

test("compare 3 runs and switch the compare-with run", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  const { bodies } = await mockCompare(page);
  await page.goto(THREE);
  await expect(
    page.getByRole("heading", {
      level: 1,
      name: "Covering the CFO is the best of these: 8 of 9 orders on time.",
    }),
  ).toBeVisible();
  await expect(
    page.getByText("COMPARE · 3 RUNS · Acme · Blanket orders"),
  ).toBeVisible();
  expect(bodies[0]).toEqual({
    ids: ["r-0112", "r-0113", "r-0114"],
    baseline: "r-0112",
  });

  const table = page.getByRole("region", { name: "Runs side by side" });
  const row = (name: string) =>
    table.getByRole("row", { name: new RegExp(`^${name}`) });
  await expect(
    table.getByRole("columnheader", { name: /No change/ }),
  ).toContainText("Compare with this");
  await expect(row("Open orders done on time")).toContainText("8 of 9");
  await expect(row("Open orders done on time")).toContainText("1 more");
  await expect(row("Open orders done on time")).toContainText("2 fewer");
  await expect(row("Backlog gone, likely")).toContainText("Feb 17");
  await expect(row("Backlog gone, likely")).toContainText("6 days later");
  await expect(row("Most work waiting on one role")).toContainText(
    "1.2 weeks less",
  );
  await expect(row("Cost of one order")).toContainText(
    "A forecast does not work out cost. Run an analysis to see it.",
  );
  await expect(row("Cost of one order")).toContainText("Not in this run");

  // bars, with a table to read them as
  const bars = page.getByRole("img", { name: /Open orders done on time/ });
  await expect(bars).toBeVisible();
  await page.getByRole("button", { name: "Show as table" }).first().click();
  await expect(
    page.getByRole("table", { name: "Open orders done on time" }),
  ).toBeVisible();

  // the job grid: only forecasts
  await expect(
    page.getByRole("heading", { name: "Which orders change?" }),
  ).toBeVisible();
  await expect(
    page.getByRole("region", { name: "Order by order" }),
  ).toContainText("BO-1044");

  // switch the compare-with run: one call, every pill moves
  await page
    .getByRole("combobox", { name: "Compare with" })
    .selectOption("r-0113");
  await expect(page).toHaveURL(/base=r-0113/);
  await expect(
    page.getByRole("heading", {
      level: 1,
      name: 'Against "The bookkeeper covers the CFO": covering the CFO is still best.',
    }),
  ).toBeVisible();
  expect(bodies.at(-1)).toEqual({
    ids: ["r-0112", "r-0113", "r-0114"],
    baseline: "r-0113",
  });
  await expect(row("Open orders done on time")).toContainText("3 fewer");
  await expect(
    table.getByRole("columnheader", { name: /bookkeeper/ }),
  ).toContainText("Compare with this");
  expect(errors).toEqual([]);
});

test("a run that is not like-for-like gets a card, a flag and a fix", async ({
  page,
}) => {
  const { submitted } = await mockCompare(page);
  await page.goto(
    `${WEB}/?page=compare&ids=r-0112,r-0113,r-0114,r-0109&base=r-0112`,
  );
  await expect(page.getByText("BEFORE YOU COMPARE · 3")).toBeVisible();
  await expect(
    page.getByText("One run starts from older numbers."),
  ).toBeVisible();
  const table = page.getByRole("region", { name: "Runs side by side" });
  await expect(
    table.getByRole("columnheader", { name: /No change, last week/ }),
  ).toContainText("Not a like-for-like run");
  await page.getByRole("button", { name: "Run it again from Dec 1" }).click();
  await expect(page).toHaveURL(/ids=r-0112,r-0113,r-0114,r-0120/);
  expect(submitted[0]).toMatchObject({
    state: "s-2026-12-01",
    whatifs: [null],
  });
});

test("one run is not enough to compare", async ({ page }) => {
  await mockCompare(page);
  await page.goto(`${WEB}/?page=compare&ids=r-0112`);
  await expect(page.getByText("Add one more run to compare.")).toBeVisible();
  await page.goto(`${WEB}/?page=compare`);
  await expect(
    page.getByText("Tick two or more runs in Run history."),
  ).toBeVisible();
});

test("axe clean", async ({ page }) => {
  await mockCompare(page);
  await page.goto(
    `${WEB}/?page=compare&ids=r-0112,r-0113,r-0114,r-0109&base=r-0112`,
  );
  await expect(page.getByText("Which orders change?")).toBeVisible();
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
      await mockCompare(page);
      await page.setViewportSize({ width, height: 1000 });
      await page.emulateMedia({ colorScheme: scheme });
      await page.goto(
        `${WEB}/?page=compare&ids=r-0112,r-0113,r-0114,r-0109&base=r-0112`,
      );
      await expect(page.getByText("Which orders change?")).toBeVisible();
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= window.innerWidth,
        ),
      ).toBe(true);
      await page.screenshot({
        path: `${SHOTS}/compare-${width}-${scheme}.png`,
        fullPage: true,
      });
    });
