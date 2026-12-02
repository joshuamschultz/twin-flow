// The analysis view on the built template (TF-007 T-310 W13, W14): today only.
import { expect, test } from "@playwright/test";
import { analysis, axe, filledHtml, openOffline, watchErrors } from "./fill";

test("analysis has no picker and no Today/option toggles", async ({ page }) => {
  const errors = watchErrors(page);
  await openOffline(page, analysis(), "analysis.html");
  await expect(page.locator(".tf-hero h1")).toHaveText(
    "One order costs $650 and takes 59 working days.",
  );
  await expect(page.getByLabel("Compare today with")).toHaveCount(0);
  await expect(page.getByRole("group", { name: "Show" })).toHaveCount(0);
  for (const id of ["answer", "money", "steps", "who", "volume", "details"])
    await expect(page.locator(`#${id}`)).toBeVisible();
  await expect(page.locator("#options")).toHaveCount(0);
  await expect(page.locator("[data-where]")).toHaveCount(3);
  await expect(page.getByTestId("busy-strip")).toBeVisible();
  await expect(page.locator("#volume svg").first()).toBeVisible();
  expect(errors).toEqual([]);
});

test("the exported analysis has no network URL", () => {
  expect(filledHtml(analysis())).not.toMatch(
    /(?:src|href)\s*=\s*["']?https?:/i,
  );
});

for (const scheme of ["light", "dark"] as const)
  test(`analysis axe is clean in ${scheme}`, async ({ page }) => {
    await page.emulateMedia({ colorScheme: scheme });
    await openOffline(page, analysis(), `analysis-axe-${scheme}.html`);
    expect(await axe(page)).toEqual([]);
  });
