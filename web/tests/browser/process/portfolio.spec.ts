// The portfolio page on the same template (TF-007 T-292).
import { expect, test } from "@playwright/test";
import { axe, openOffline, portfolio, watchErrors } from "./fill";

test("the portfolio renders every section with no console error", async ({
  page,
}) => {
  const errors = watchErrors(page);
  await openOffline(page, portfolio(), "portfolio.html");
  await expect(page.locator(".tf-hero h1")).toHaveText(
    "Start with three changes.",
  );
  await expect(
    page.getByTestId("change-rank").locator(".tfp-pf-row"),
  ).toHaveCount(5);
  await expect(
    page.getByTestId("process-costs").locator(".tfp-pr-row"),
  ).toHaveCount(7);
  await expect(
    page.locator('.tfp-pr-row[data-process="changeover"]'),
  ).toContainText("not counted");
  await expect(page.getByTestId("role-hours")).toContainText("88% busy");
  await expect(page.locator(".tfp-problems")).toContainText(
    "1 of 7 processes could not run",
  );
  await expect(
    page
      .getByTestId("change-rank")
      .getByRole("link", { name: "Open the process page" })
      .first(),
  ).toHaveAttribute("href", "order-entry/twin/process-report.html");
  expect(errors).toEqual([]);
});

test("no change beats today: the rank shows an empty state", async ({
  page,
}) => {
  const m = portfolio() as any;
  m.changes = [];
  m.totals.top_n = 0;
  m.totals.gain_per_month_top = 0;
  m.totals.gain_per_month_all = 0;
  m.headline = "Keep what you do today. No change beats it in any process.";
  await openOffline(page, m, "portfolio-none.html");
  await expect(page.locator("#changes .tf-empty")).toBeVisible();
});

for (const scheme of ["light", "dark"] as const) {
  test(`portfolio axe is clean in ${scheme}`, async ({ page }) => {
    await page.emulateMedia({ colorScheme: scheme });
    await openOffline(page, portfolio(), `portfolio-axe-${scheme}.html`);
    expect(await axe(page)).toEqual([]);
  });
}
