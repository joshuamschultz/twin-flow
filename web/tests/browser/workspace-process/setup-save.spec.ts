// W19: save with a note, the earlier setups, see what changed, start from an older one, and
// a newer setup saved by someone else (DESIGN.md workspace-process 4.6, D-189).
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { exampleProject, mockWorkspace } from "./mockApi";
import { SPRING, mockSetup, springProject } from "./mockSetup";

const WEB = process.env.TWINFLOW_WEB ?? "http://127.0.0.1:5173";
const OPEN = `${WEB}/?page=setup&project=${SPRING}`;

async function open(page: Page) {
  const mock = mockSetup();
  await mockWorkspace(page, {
    projects: [exampleProject(), springProject()],
    extra: mock.handle,
  });
  await page.goto(OPEN);
  await expect(
    page.getByText("You are editing a copy of Setup 3."),
  ).toBeVisible();
  return mock;
}

const changes = (page: Page) =>
  page.getByRole("region", { name: /^What changes in Setup/ });
const versions = (page: Page) =>
  page.getByRole("region", { name: "Earlier setups" });
const people = (page: Page) =>
  page.getByRole("article", { name: "Coiler setters" }).getByLabel("People");

test("save makes Setup 4; the old runs still say Setup 3", async ({ page }) => {
  const mock = await open(page);
  const list = versions(page).getByRole("listitem");
  await expect(list.first()).toContainText("Setup 3");
  await expect(list.first()).toContainText("In use");
  await expect(list.first()).toContainText(
    "Nov 30 · Second coiler added · 5 runs",
  );

  await people(page).fill("3");
  await expect(changes(page)).toContainText("People: 2 → 3");
  await page
    .getByLabel("What changed, and why (optional)")
    .fill("Third setter");
  await page.getByRole("button", { name: "Save as Setup 4" }).click();

  const saved = page.getByRole("status").filter({ hasText: "Saved as" });
  await expect(saved).toContainText(
    "Saved as Setup 4. Your 5 earlier runs still use Setup 3.",
  );
  expect(mock.saves).toEqual([{ based_on: "c3", note: "Third setter" }]);
  await expect(list.first()).toContainText("Setup 4");
  await expect(list.first()).toContainText("In use");
  await expect(list.first()).toContainText("Third setter · 0 runs");
  await expect(list.nth(1)).toContainText("Setup 3");
  await expect(list.nth(1)).toContainText("5 runs");
  await expect(list.nth(1)).not.toContainText("In use");
  await expect(
    page.getByText("You are editing a copy of Setup 4. Saving makes Setup 5."),
  ).toBeVisible();
  await expect(changes(page)).toContainText("Nothing changed yet.");
  await expect(people(page)).toHaveValue("3");

  const axe = await new AxeBuilder({ page })
    .include("main")
    .withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"])
    .analyze();
  expect(axe.violations.map((v) => v.id)).toEqual([]);

  await saved.getByRole("button", { name: "Run the last forecast again on Setup 4" }).click(); // prettier-ignore
  await expect(page).toHaveURL(new RegExp(`page=new-run&project=${SPRING}`));
});

test("see what changed, start from an older one, throw the draft away", async ({
  page,
}) => {
  await open(page);
  const two = versions(page)
    .getByRole("listitem")
    .filter({ hasText: "Setup 2" });
  await two
    .getByRole("button", { name: "See what changed in Setup 2" })
    .click();
  await expect(two).toContainText("Cost per hour: $31 → $34");
  await expect(
    two.getByRole("button", { name: "See what changed in Setup 2" }),
  ).toHaveAttribute("aria-expanded", "true");

  await two.getByRole("button", { name: "Start from Setup 2" }).click();
  await expect(changes(page)).toContainText("Cost per hour: $34 → $31");
  await expect(
    page.getByRole("button", { name: "Save as Setup 4" }),
  ).toBeEnabled();

  await page.getByRole("button", { name: "Throw away the draft" }).click();
  await expect(changes(page)).toContainText("Nothing changed yet.");
  await expect(
    page.getByRole("button", { name: "Throw away the draft" }),
  ).toBeDisabled();
});

test("a newer setup saved meanwhile: see it, keep my changes, save as Setup 5", async ({
  page,
}) => {
  const mock = await open(page);
  await people(page).fill("3");
  await expect(changes(page)).toContainText("People: 2 → 3");
  mock.saveNewer();
  await page.getByRole("button", { name: "Save as Setup 4" }).click();

  const alert = page.getByRole("alert").filter({ hasText: "another person" });
  await expect(alert).toContainText(
    "Setup 4 was saved by another person. See what changed, then keep or drop your changes.",
  );
  await alert.getByRole("button", { name: "See what changed" }).click();
  await expect(alert).toContainText("Cost per hour: $34 → $36");

  await alert.getByRole("button", { name: "Keep my changes" }).click();
  await expect(
    page.getByText("You are editing a copy of Setup 4. Saving makes Setup 5."),
  ).toBeVisible();
  await expect(changes(page)).toContainText("People: 2 → 3");
  await page.getByRole("button", { name: "Save as Setup 5" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Saved as" }),
  ).toContainText("Saved as Setup 5.");
  expect(mock.saves.map((s) => s.based_on)).toEqual(["c3", "c4"]);
});

test("a newer setup saved meanwhile: drop my changes", async ({ page }) => {
  const mock = await open(page);
  await people(page).fill("3");
  await expect(changes(page)).toContainText("People: 2 → 3");
  mock.saveNewer();
  await page.getByRole("button", { name: "Save as Setup 4" }).click();
  const alert = page.getByRole("alert").filter({ hasText: "another person" });
  await alert.getByRole("button", { name: "Drop my changes" }).click();
  await expect(alert).toHaveCount(0);
  await expect(changes(page)).toContainText("Nothing changed yet.");
  await expect(
    page.getByText("You are editing a copy of Setup 4."),
  ).toBeVisible();
});
