// The portfolio page on the same template (TF-007 T-292).
import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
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

test("a served portfolio keeps working offline: stale words, no client buttons", async ({
  page,
}) => {
  const errors = watchErrors(page);
  const m = portfolio() as any;
  const client = JSON.parse(
    readFileSync(
      new URL(
        "../../../../docs/design/workspace-process/example.workspace.json",
        import.meta.url,
      ),
      "utf8",
    ),
  ).client;
  for (const p of m.processes) {
    const r = client.processes[p.id];
    if (!r) continue;
    Object.assign(p, {
      project: r.project,
      run_id: r.run_id,
      run_at: r.run_at,
      setup_label: r.setup,
      stale: r.stale,
    });
  }
  for (const c of m.changes)
    c.stale = Boolean(client.processes[c.process]?.stale);
  await openOffline(page, m, "portfolio-client.html");
  await expect(
    page.locator('.tfp-pr-row[data-process="spring-production"]'),
  ).toContainText("Out of date. The setup changed on Nov 30.");
  await expect(page.getByTestId("change-rank")).toContainText("Out of date");
  await expect(page.getByRole("button", { name: "Run again" })).toHaveCount(0);
  await expect(
    page
      .getByTestId("change-rank")
      .getByRole("link", { name: "Open the process page" })
      .first(),
  ).toHaveAttribute("href", "order-entry/twin/process-report.html");
  expect(await axe(page)).toEqual([]);
  expect(errors).toEqual([]);
});
