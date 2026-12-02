// The forecast view on the built template, offline (TF-007 T-303 W12, W14).
import { expect, test, type Page } from "@playwright/test";
import { axe, filledHtml, forecast, openOffline, watchErrors } from "./fill";

const SECTIONS = [
  "forecast",
  "orders",
  "backlog",
  "roles",
  "whatifs",
  "details",
];

async function noSideScroll(page: Page) {
  return page.evaluate(
    () => document.documentElement.scrollWidth <= window.innerWidth + 1,
  );
}

test("the exported forecast has no network URL and asks for nothing", async ({
  page,
}) => {
  const html = filledHtml(forecast());
  expect(html).not.toMatch(/(?:src|href)\s*=\s*["']?https?:/i);
  const asked: string[] = [];
  page.on("request", (r) => {
    if (!/^(file|data|blob):/.test(r.url())) asked.push(r.url());
  });
  await openOffline(page, forecast(), "forecast-net.html");
  await expect(page.locator("#details")).toBeVisible();
  expect(asked).toEqual([]);
});

test("every forecast section renders with no console error", async ({
  page,
}) => {
  const errors = watchErrors(page);
  await openOffline(page, forecast(), "forecast.html");
  await expect(page.locator(".tf-hero h1")).toHaveText(
    "7 of 9 open orders should finish on time.",
  );
  for (const id of SECTIONS) await expect(page.locator(`#${id}`)).toBeVisible();
  await expect(page.getByTestId("hero-figures")).toContainText("Feb 9");
  await expect(page.locator("[data-caution]")).toHaveCount(3);
  await expect(page.locator(".tfp-tl-row")).toHaveCount(9);
  await expect(page.locator(".tfp-tl-row").first()).toContainText("Late · 86%");
  await expect(page.locator(".tfp-burn svg")).toBeVisible();
  await expect(page.getByTestId("backlog-bars").locator(".tfp-ln")).toHaveCount(
    3,
  );
  await expect(
    page.getByTestId("what-ifs").locator(".tfp-wi-card"),
  ).toHaveCount(3);
  await expect(page.getByTestId("run-facts")).toContainText("Setup 3");
  // Offline there are no link targets, so no Open, Compare or Run it buttons.
  await expect(page.locator("#whatifs a.tf-btn")).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("late and at risk filters the rows and is kept in the URL", async ({
  page,
}) => {
  await openOffline(page, forecast(), "forecast-filter.html");
  await page.getByRole("button", { name: "Late and at risk" }).click();
  await expect(page.locator(".tfp-tl-row")).toHaveCount(4);
  expect(page.url()).toContain("rows=risk");
  await page.getByRole("button", { name: "All 9" }).click();
  await expect(page.locator(".tfp-tl-row")).toHaveCount(9);
});

test("show as table works for the timeline, burn-down and backlog bars", async ({
  page,
}) => {
  await openOffline(page, forecast(), "forecast-table.html");
  for (const id of ["orders", "backlog", "roles"]) {
    const sec = page.locator(`#${id}`);
    await sec.getByRole("button", { name: "Show as table" }).first().click();
    await expect(sec.locator(".tf-chart table").first()).toBeVisible();
    await expect(
      sec.getByRole("button", { name: "Show as chart" }).first(),
    ).toBeVisible();
  }
  await expect(page.locator("#orders .tf-chart table tbody tr")).toHaveCount(9);
  await expect(page.locator("#backlog .tf-chart table tbody tr")).toHaveCount(
    11,
  );
});

test("the finish table sorts by due date", async ({ page }) => {
  await openOffline(page, forecast(), "forecast-sort.html");
  const table = page.locator("#orders > .tf-card").last();
  await table.getByRole("button", { name: "Due", exact: true }).click();
  await expect(table.locator("tbody tr").first()).toHaveAttribute(
    "data-job",
    "BO-1041",
  );
});

test("states: no due dates and backlog not gone come from the data", async ({
  page,
}) => {
  const m = forecast();
  const f = m.forecast;
  f.headline =
    "Your open orders have no due dates. Here is when each one will be done.";
  f.on_time.with_due_date = 0;
  f.late = { likely: 0, at_risk: 0, worst_job: null, worst_days: 0 };
  f.clears = { ...f.clears, p50: null, p90: null, inside_horizon: false };
  for (const j of f.jobs) {
    j.due = null;
    j.late_chance = null;
    j.status = "no_due_date";
  }
  await openOffline(page, m, "forecast-nodue.html");
  await expect(page.locator(".tf-hero h1")).toHaveText(f.headline);
  await expect(page.getByTestId("hero-figures")).toContainText("After Feb 23");
  await expect(page.locator(".tfp-tl-row").first()).toContainText(
    "No due date",
  );
});

for (const width of [1280, 820])
  for (const scheme of ["light", "dark"] as const)
    test(`forecast axe is clean, no side scroll at ${width} ${scheme}`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height: 1000 });
      await page.emulateMedia({ colorScheme: scheme });
      await openOffline(
        page,
        forecast(),
        `forecast-axe-${width}-${scheme}.html`,
      );
      expect(await noSideScroll(page)).toBe(true);
      expect(await axe(page)).toEqual([]);
    });
