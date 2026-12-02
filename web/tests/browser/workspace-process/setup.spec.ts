// W18: the setup editor form against a mocked service (DESIGN.md workspace-process 4.6).
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { exampleProject, mockWorkspace } from "./mockApi";
import { SPRING, mockSetup, springProject } from "./mockSetup";

const WEB = process.env.TWINFLOW_WEB ?? "http://127.0.0.1:5173";
const SHOTS = "test-results/workspace-process";
const OPEN = `${WEB}/?page=setup&project=${SPRING}`;

async function open(page: Page, url = OPEN) {
  const mock = mockSetup();
  await mockWorkspace(page, {
    projects: [exampleProject(), springProject()],
    extra: mock.handle,
  });
  await page.goto(url);
  await expect(
    page.getByRole("heading", { name: "Change how the work runs.", level: 1 }),
  ).toBeVisible();
  return mock;
}

const card = (page: Page, name: string) =>
  page.getByRole("article", { name, exact: true });
const changes = (page: Page) =>
  page.getByRole("region", { name: /^What changes in Setup/ });

async function axe(page: Page) {
  const found = await new AxeBuilder({ page })
    .include("main")
    .withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"])
    .analyze();
  return found.violations.map((v) => `${v.id}: ${v.nodes[0]?.target}`);
}

test("edit 3 numbers, see the change list, undo one", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  const mock = await open(page);
  await expect(
    page.getByText("You are editing a copy of Setup 3."),
  ).toBeVisible();
  await expect(changes(page)).toContainText("Nothing changed yet.");

  // fields drawn from the model, in their units
  const setters = card(page, "Coiler setters");
  await expect(setters).toContainText("Your people");
  await expect(setters).toContainText("Does 3 steps");
  await expect(setters.getByLabel("Share of the week on this work")).toHaveValue("100%"); // prettier-ignore
  await expect(setters.getByLabel(/^Cost per hour/)).toHaveValue("$34");
  await expect(setters.getByText("Guess")).toBeVisible();
  await expect(card(page, "Order desk")).toContainText(
    "These numbers come from data/labor.csv. Replace the table to change them.",
  );
  await expect(card(page, "Order desk").getByLabel("People")).toBeDisabled();

  await setters.getByLabel("People").fill("3");
  await card(page, "Coilers").getByLabel("Breaks down about every").fill("90");
  await card(page, "Furnace operator")
    .getByLabel("Share of the week on this work")
    .fill("120%");

  const rows = changes(page).getByRole("listitem");
  await expect(rows).toHaveCount(3);
  await expect(changes(page)).toContainText("3 changes from Setup 3.");
  for (const [thing, words] of [
    ["Coiler setters", "People: 2 → 3"],
    ["Coilers", "Breaks down about every: 120 → 90 running hours"],
    ["Furnace operator", "Share of the week on this work: 60% → 120%"],
  ])
    await expect(rows.filter({ hasText: words })).toContainText(thing);
  expect(mock.puts.length).toBeLessThan(4); // one PUT per pause, not per key

  // changed and problem states
  await expect(setters.getByText("was 2")).toBeVisible();
  await expect(setters).toHaveClass(/touched/);
  const furnace = card(page, "Furnace operator");
  await expect(furnace).toHaveClass(/broken/);
  await expect(
    furnace.getByText("The share of the week must be between 0% and 100%."),
  ).toBeVisible();
  const check = page.getByRole("region", { name: "Check" });
  await expect(check).toContainText("1 thing to fix before you can save.");
  const save = page.getByRole("button", { name: "Save as Setup 4" });
  await expect(save).toBeDisabled();
  await expect(page.locator("#se-save-words")).toHaveText(
    "Fix 1 thing to save. Setup 3 and its 5 runs stay as they are.",
  );

  // undo one
  await changes(page)
    .getByRole("button", { name: /^Undo Furnace operator:/ })
    .click();
  await expect(rows).toHaveCount(2);
  await expect(furnace).not.toHaveClass(/broken/);
  await expect(furnace.getByLabel("Share of the week on this work")).toHaveValue("60%"); // prettier-ignore
  await expect(save).toBeEnabled();
  expect(mock.puts.at(-1)).toEqual({
    undo: ["lanes[furnace_operator].available"],
  });

  expect(await axe(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("money and shares take either way of typing; a slip says how", async ({
  page,
}) => {
  const mock = await open(page);
  const setters = card(page, "Coiler setters");
  const rate = setters.getByLabel(/^Cost per hour/);
  await rate.fill("36");
  await rate.blur();
  await expect(rate).toHaveValue("$36");
  await expect(setters.getByText("Guess")).toHaveCount(0); // set by the reader now
  const share = setters.getByLabel("Share of the week on this work");
  await share.fill("0.5");
  await share.blur();
  await expect(share).toHaveValue("50%");
  await share.fill("half");
  await expect(setters.getByText("Type a share, like 85% or 0.85.")).toBeVisible(); // prettier-ignore
  await expect(share).toHaveAttribute("aria-invalid", "true");
  const sent = mock.puts.flatMap((p) => p.changes ?? []);
  expect(sent).toContainEqual({ path: "lanes[setter].rate", value: 36 });
  expect(sent).toContainEqual({ path: "lanes[setter].available", value: 0.5 });
  expect(sent.some((c) => c.value === "half")).toBe(false);
});

test("ranges and step rows", async ({ page }) => {
  const mock = await open(page);
  const coilers = card(page, "Coilers");
  await coilers.getByLabel("Minutes to change over, likely").fill("45");
  await expect(changes(page)).toContainText("Minutes to change over: 25-40-75 → 25-45-75 minutes"); // prettier-ignore
  expect(mock.puts.flatMap((p) => p.changes ?? [])).toContainEqual({
    path: "resources[coiler].setup_minutes",
    value: [25, 45, 75],
  });

  const steps = page.getByRole("region", { name: /^Steps/ });
  await expect(steps).toContainText(
    "To add, remove or reorder steps, edit the process map.",
  );
  const enter = steps.getByRole("group", { name: "Enter the work order" });
  await enter
    .getByLabel("Enter the work order: who does it")
    .selectOption({ label: "Order agent (AI agent)" });
  await expect(changes(page)).toContainText(
    "Done by: Order desk → Order agent",
  );
  await expect(enter.getByText("was Order desk")).toBeVisible();
  await expect(enter).toHaveClass(/touched/);
  await expect(
    steps.getByRole("group", { name: "Coil the springs" }),
  ).toContainText("With Coiler setters · batch of 500");
  await expect(
    enter.getByLabel("Enter the work order: right first time"),
  ).toHaveValue("96%");

  await steps.getByRole("button", { name: "Show all 9 steps" }).click();
  await steps.getByLabel("Find a step").fill("heat");
  await expect(steps.getByRole("group")).toHaveCount(1);
});

test("keyboard only: jump to a group, change a number, undo it", async ({
  page,
}) => {
  await open(page);
  await page.getByRole("button", { name: "Machines", exact: true }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Machines · 1" })).toBeFocused(); // prettier-ignore
  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", { name: "Add a machine" })).toBeFocused(); // prettier-ignore
  await page.keyboard.press("Tab");
  await expect(card(page, "Coilers").getByLabel("Machines")).toBeFocused();
  await page.keyboard.press("ControlOrMeta+a");
  await page.keyboard.type("3");
  await page.keyboard.press("Tab");
  await expect(changes(page)).toContainText("Machines: 2 → 3");
  const undo = changes(page).getByRole("button", { name: /^Undo Coilers:/ });
  await undo.focus();
  await page.keyboard.press("Enter");
  await expect(changes(page)).toContainText("Nothing changed yet.");
});

test("add a helper from the group line", async ({ page }) => {
  const mock = await open(page);
  await page.getByRole("button", { name: "Add a helper" }).click();
  const form = page.getByRole("form", { name: "Add a helper" });
  await form.getByLabel("Overseas team").check();
  await form.getByLabel("Name").fill("Manila team");
  await form.getByRole("button", { name: "Add", exact: true }).click();
  await expect
    .poll(() => mock.puts.at(-1))
    .toEqual({
      add: [{ kind: "overseas", id: "manila_team", label: "Manila team" }],
    });
});

test("the check jumps to the field", async ({ page }) => {
  await open(page);
  await card(page, "Furnace operator")
    .getByLabel("Share of the week on this work")
    .fill("1.2");
  const check = page.getByRole("region", { name: "Check" });
  await check.getByRole("button", { name: /Furnace operator · twin\.yaml line/ }).click(); // prettier-ignore
  await expect(
    card(page, "Furnace operator").getByLabel("Share of the week on this work"),
  ).toBeFocused();
});

for (const width of [1280, 820])
  for (const scheme of ["light", "dark"] as const)
    test(`form screenshot ${width} ${scheme}, no sideways scroll`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height: 1000 });
      await page.emulateMedia({ colorScheme: scheme });
      await open(page);
      await card(page, "Coiler setters").getByLabel("People").fill("3");
      await card(page, "Coilers").getByLabel("Breaks down about every").fill("90"); // prettier-ignore
      await card(page, "Furnace operator").getByLabel("Share of the week on this work").fill("120%"); // prettier-ignore
      await expect(changes(page).getByRole("listitem")).toHaveCount(3);
      await page.locator("body").click({ position: { x: 1, y: 1 } });
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= window.innerWidth,
        ),
      ).toBe(true);
      await page.screenshot({
        path: `${SHOTS}/setup-editor-${width}-${scheme}.png`,
        fullPage: true,
      });
    });
