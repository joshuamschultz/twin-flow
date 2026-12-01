// The static process page on the built template filled with the example (TF-007 T-290).
import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { axe, openOffline, results, TEMPLATE, watchErrors } from "./fill";

const SECTIONS = [
  "decision",
  "money",
  "options",
  "steps",
  "who",
  "errors",
  "volume",
  "details",
];

test("the template has no network URL and one data placeholder", () => {
  const html = readFileSync(TEMPLATE, "utf8");
  expect(html.split("/*__TWINFLOW_DATA__*/").length - 1).toBe(1);
  expect(html).not.toMatch(/(?:src|href)\s*=\s*["']?https?:/i);
});

test("every section renders with no console error, offline", async ({
  page,
}) => {
  const errors = watchErrors(page);
  await openOffline(page, results(), "process.html");
  await expect(page.locator(".tf-hero h1")).toHaveText(
    "Use the standing price sheet.",
  );
  for (const id of SECTIONS) await expect(page.locator(`#${id}`)).toBeVisible();
  await expect(page.getByTestId("hero-figures")).toContainText("$110");
  await expect(page.locator("[data-caution]")).toHaveCount(3);
  await expect(
    page.getByTestId("cost-bars").locator(".tfp-cb-row"),
  ).toHaveCount(12);
  await expect(page.getByTestId("option-list").locator(".tfp-opt")).toHaveCount(
    4,
  );
  await expect(page.getByTestId("step-table").locator("tbody tr")).toHaveCount(
    19,
  );
  await expect(
    page.getByTestId("break-even").locator(".tfp-be-row"),
  ).not.toHaveCount(0);
  await expect(page.getByTestId("busy-strip")).toContainText("Full");
  await expect(page.getByTestId("assumptions")).toContainText("Orders a month");
  expect(errors).toEqual([]);
});

test("the picker, a chart mark and a list row all set the same option", async ({
  page,
}) => {
  await openOffline(page, results(), "process-select.html");
  const picker = page.getByLabel("Compare today with");
  await expect(picker).toHaveValue("L1");
  await picker.selectOption("overseas-paperwork");
  await expect(
    page.locator('.tfp-opt[data-option="overseas-paperwork"]'),
  ).toHaveAttribute("aria-pressed", "true");
  await expect(
    page.locator("#money").getByRole("group", { name: "Show" }),
  ).toContainText("Overseas team does the order paperwork");
  expect(page.url()).toContain("with=overseas-paperwork");

  await page
    .locator('.tfp-mark[data-option="agents-per-canvas"] .tfp-ring')
    .click();
  await expect(picker).toHaveValue("agents-per-canvas");
  await expect(page.locator("#who th.tfp-sel")).toContainText("AI agent");

  await page.locator('.tfp-opt[data-option="L1"]').click();
  await expect(picker).toHaveValue("L1");
  // The hero never follows the selection.
  await expect(page.locator(".tf-hero h1")).toHaveText(
    "Use the standing price sheet.",
  );
});

test("keyboard: Enter on a chart mark selects it", async ({ page }) => {
  await openOffline(page, results(), "process-keys.html");
  const mark = page.locator('.tfp-mark[data-option="outside-bookkeeper"]');
  await mark.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByLabel("Compare today with")).toHaveValue(
    "outside-bookkeeper",
  );
});

test("a shared link opens on the same option; an unknown id falls back to the pick", async ({
  page,
}) => {
  await openOffline(
    page,
    results(),
    "process-hash.html",
    "#with=outside-bookkeeper",
  );
  await expect(page.getByLabel("Compare today with")).toHaveValue(
    "outside-bookkeeper",
  );
  await openOffline(page, results(), "process-hash2.html", "#with=nope");
  await expect(page.getByLabel("Compare today with")).toHaveValue("L1");
});

test("the step table sorts by any column and back to process order", async ({
  page,
}) => {
  await openOffline(page, results(), "process-sort.html");
  const table = page.getByTestId("step-table");
  const share = table.locator("th", { hasText: "Share of all the time" });
  await expect(share).toHaveAttribute("aria-sort", "descending");
  const cost = table.locator("th", { hasText: "Cost per order" });
  await cost.getByRole("button").click();
  await expect(cost).toHaveAttribute("aria-sort", "descending");
  await expect(table.locator("tbody tr").first()).toContainText("$88");
  await cost.getByRole("button").click();
  await expect(cost).toHaveAttribute("aria-sort", "ascending");
  await table.getByRole("button", { name: /^Step/ }).click();
  await expect(table.locator("tr.tfp-phase").first()).toBeVisible();
});

test("the Today / option switch redraws money and steps", async ({ page }) => {
  await openOffline(page, results(), "process-show.html");
  const add = page.locator('#money .tfp-cb-row[data-step="quote"] .tfp-val');
  await expect(add).toHaveText("$88");
  await page
    .locator("#money")
    .getByRole("group", { name: "Show" })
    .getByRole("button", { name: "Today" })
    .click();
  await expect(add).toHaveText("$175");
  // Steps shares the switch.
  await expect(
    page
      .locator("#steps")
      .getByRole("group", { name: "Show" })
      .getByRole("button", { name: "Today" }),
  ).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator("#steps .tfp-d")).toHaveCount(0);
});

for (const scheme of ["light", "dark"] as const) {
  test(`axe is clean in ${scheme}`, async ({ page }) => {
    await page.emulateMedia({ colorScheme: scheme });
    await openOffline(page, results(), `process-axe-${scheme}.html`);
    expect(await axe(page)).toEqual([]);
  });
}

test("states: keep today, only today, no sweep, failed option", async ({
  page,
}) => {
  const errors = watchErrors(page);
  const keep = results() as any;
  keep.verdict = {
    ...keep.verdict,
    kind: "keep_today",
    scenario: null,
    headline: "Keep what you do today. No option beats it.",
  };
  keep.scenarios.forEach(
    (s: any) => (s.tags = s.tags.filter((t: string) => t !== "pick")),
  );
  keep.volume_sweep = null;
  keep.scenarios.push({
    id: "broken",
    label: "Broken mix",
    kind: "mix",
    one_line: "x",
    does: [],
    owner: null,
    start_week: null,
    status: "failed",
    tags: [],
    problem: "A step points at a person who does not exist.",
  });
  await openOffline(page, keep, "process-keep.html");
  await expect(page.locator(".tf-hero h1")).toHaveText(
    "Keep what you do today. No option beats it.",
  );
  await expect(
    page.getByRole("complementary", { name: "Why not the others" }),
  ).toBeVisible();
  await expect(page.locator("#volume")).toContainText(
    "This run did not test other volumes.",
  );
  await expect(page.getByTestId("option-list")).toContainText("Could not run.");
  await expect(page.locator(".tfp-problems")).toContainText(
    "1 option could not run.",
  );

  const only = results() as any;
  only.scenarios = only.scenarios.slice(0, 1);
  only.break_even = [];
  only.verdict = {
    ...only.verdict,
    kind: "only_today",
    scenario: null,
    not_picked: [],
    headline: "This is what Blanket orders costs today.",
  };
  await openOffline(page, only, "process-only.html");
  await expect(page.getByLabel("Compare today with")).toHaveCount(0);
  await expect(page.locator(".tfp-side")).toContainText(
    "twinflow process init",
  );
  await expect(page.locator("#options .tf-empty")).toBeVisible();
  await expect(page.locator("#errors .tf-empty")).toBeVisible();
  expect(errors).toEqual([]);
});
