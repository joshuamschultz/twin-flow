// Live mode with the two API calls mocked (the real server is T-291).
import { expect, test } from "@playwright/test";
import { axe, example, openServed, results, watchErrors } from "./fill";

const meta = () => example("example.live-meta.json");
const runResponse = () =>
  (example("example.live-run.json") as { response: unknown }).response;

test("no meta answer means static mode: no builder button", async ({
  page,
}) => {
  await openServed(page, results(), {});
  await expect(
    page.getByRole("button", { name: "Try your own mix" }),
  ).toHaveCount(0);
  await expect(page.locator(".tfp-live")).toHaveCount(0);
});

test("the builder runs a mix that joins the page, and the hero stays", async ({
  page,
}) => {
  const errors = watchErrors(page);
  let sent: any = null;
  await openServed(page, results(), {
    meta: meta(),
    run: (body) => {
      sent = body;
      return { status: 200, body: runResponse() };
    },
  });
  await expect(page.locator(".tfp-live")).toBeVisible();
  await page.getByRole("button", { name: "Try your own mix" }).click();
  const builder = page.getByRole("complementary", { name: "Try your own mix" });
  await expect(builder).toBeVisible();
  await expect(
    builder.getByRole("heading", { name: "Try your own mix" }),
  ).toBeFocused();
  await expect(builder.getByLabel("Start from")).toHaveValue("L1");
  await builder
    .getByLabel("Who does: Invoice, full prepay under 10k")
    .selectOption("overseas_team");
  await expect(builder).toContainText("1 change not run yet.");
  await builder.getByRole("button", { name: "Run" }).click();
  await expect(page.getByTestId("run-result")).toContainText(
    "It beats the pick",
  );
  expect(sent).toMatchObject({
    based_on: "L1",
    assign: { invoice: "overseas_team" },
    include: ["break_even"],
  });
  // The mix is everywhere, marked Yours, and selected.
  await expect(page.getByLabel("Compare today with")).toHaveValue("custom-1");
  await expect(page.locator('.tfp-opt[data-option="custom-1"]')).toContainText(
    "Yours",
  );
  await expect(page.locator('.tfp-mark[data-option="custom-1"]')).toBeVisible();
  await expect(page.locator("#who th.tfp-sel")).toContainText("My mix 1");
  await expect(page.getByTestId("yours-note")).toContainText(
    'Your mix "My mix 1" beats this pick.',
  );
  await expect(page.locator(".tf-hero h1")).toHaveText(
    "Use the standing price sheet.",
  );
  // Escape closes the builder and focus goes back to the button.
  await page.keyboard.press("Escape");
  await expect(builder).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Try your own mix" }),
  ).toBeFocused();
  expect(errors).toEqual([]);
});

test("a 422 shows the first issue and keeps the page", async ({ page }) => {
  await openServed(page, results(), {
    meta: meta(),
    run: () => ({
      status: 422,
      body: {
        issues: [
          {
            path: "assign.label",
            step: "label",
            words: "The AI agent cannot do hands-on work.",
          },
        ],
      },
    }),
  });
  await page.getByRole("button", { name: "Try your own mix" }).click();
  await page.getByRole("button", { name: "Run" }).click();
  await expect(page.getByRole("alert")).toHaveText(
    "The AI agent cannot do hands-on work.",
  );
  await expect(page.locator(".tfp-opt")).toHaveCount(4);
});

test("a server error says the run did not finish", async ({ page }) => {
  await openServed(page, results(), {
    meta: meta(),
    run: () => ({ status: 500, body: {} }),
  });
  await page.getByRole("button", { name: "Try your own mix" }).click();
  await page.getByRole("button", { name: "Run" }).click();
  await expect(page.getByRole("alert")).toHaveText(
    "The run did not finish. Nothing changed. Try again.",
  );
});

for (const scheme of ["light", "dark"] as const) {
  test(`axe is clean with the builder open in ${scheme}`, async ({ page }) => {
    await page.emulateMedia({ colorScheme: scheme });
    await openServed(page, results(), {
      meta: meta(),
      run: () => ({ status: 200, body: runResponse() }),
    });
    await page.getByRole("button", { name: "Try your own mix" }).click();
    await page.getByRole("button", { name: "Run" }).click();
    await expect(page.getByTestId("run-result")).toBeVisible();
    expect(await axe(page)).toEqual([]);
  });
}
