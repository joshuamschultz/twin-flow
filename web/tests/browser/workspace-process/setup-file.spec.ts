// W20: the file view of the same draft: marks, line messages, form locked on a parse error
// (DESIGN.md workspace-process 4.6 "File view", D-190).
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { exampleProject, mockWorkspace } from "./mockApi";
import { SPRING, mockSetup, springProject } from "./mockSetup";

const WEB = process.env.TWINFLOW_WEB ?? "http://127.0.0.1:5173";
const SHOTS = "test-results/workspace-process";
const FORM = `${WEB}/?page=setup&project=${SPRING}`;

async function open(page: Page, url = FORM) {
  const mock = mockSetup();
  await mockWorkspace(page, {
    projects: [exampleProject(), springProject()],
    extra: mock.handle,
  });
  await page.goto(url);
  await expect(
    page.getByText("You are editing a copy of Setup 3."),
  ).toBeVisible();
  return mock;
}

const changes = (page: Page) =>
  page.getByRole("region", { name: /^What changes in Setup/ });
const box = (page: Page) => page.getByLabel("twin.yaml, the text");

test("a form change shows marked in the file", async ({ page }) => {
  await open(page);
  await page
    .getByRole("article", { name: "Coiler setters" })
    .getByLabel("People")
    .fill("3");
  await expect(changes(page)).toContainText("People: 2 → 3");
  await page.getByRole("button", { name: "Edit the file" }).click();
  await expect(page).toHaveURL(/view=file/);
  await expect(page.getByRole("tab", { name: "twin.yaml" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  const marked = page.getByRole("region", {
    name: "twin.yaml with changes marked",
  });
  const line = marked.locator(".cl.add");
  await expect(line).toHaveCount(1);
  await expect(line).toContainText("lanes[setter].people: 3");
  await expect(line).toContainText("new line");
  await expect(line.locator(".no")).toHaveText("2");

  const axe = await new AxeBuilder({ page })
    .include("main")
    .withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"])
    .analyze();
  expect(axe.violations.map((v) => `${v.id}: ${v.nodes[0]?.target}`)).toEqual(
    [],
  );
});

test("edit the text, the form shows it", async ({ page }) => {
  const mock = await open(page, `${FORM}&view=file`);
  await page.getByRole("button", { name: "Plain" }).click();
  await expect(box(page)).toContainText("resources[coiler].mtbf_hours: 120");
  const text = await box(page).inputValue();
  await box(page).fill(
    text.replace(
      "resources[coiler].mtbf_hours: 120",
      "resources[coiler].mtbf_hours: 90",
    ),
  );
  await expect(changes(page)).toContainText(
    "Breaks down about every: 120 → 90 running hours",
  );
  expect(mock.puts.some((p) => p.files?.["twin.yaml"])).toBe(true);

  await page.getByRole("button", { name: "Form" }).click();
  const coilers = page.getByRole("article", { name: "Coilers" });
  await expect(coilers.getByLabel("Breaks down about every")).toHaveValue("90");
  await expect(coilers.getByText("was 120")).toBeVisible();
});

test("a line the form cannot read locks the form and names the line", async ({
  page,
}) => {
  await open(page, `${FORM}&view=file`);
  await page.getByRole("button", { name: "Plain" }).click();
  const text = await box(page).inputValue();
  const lines = text.split("\n");
  lines[3] = "oops";
  await box(page).fill(lines.join("\n"));

  await expect(
    page.getByText("Fix line 4 first. The form cannot read the file."),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Form" })).toBeDisabled();
  await expect(page.locator(".ws-se-msg")).toContainText(
    "Line 4: twin.yaml cannot be read: line 4 has no value.",
  );
  await expect(
    page.getByRole("button", { name: "Save as Setup 4" }),
  ).toBeDisabled();

  // keyboard only: the check jumps to the line
  const jump = page
    .getByRole("region", { name: "Check" })
    .getByRole("button", { name: /Files · twin\.yaml line 4/ });
  await jump.focus();
  await page.keyboard.press("Enter");
  await expect(box(page)).toBeFocused();

  lines[3] = text.split("\n")[3];
  await box(page).fill(lines.join("\n"));
  await expect(page.getByRole("button", { name: "Form" })).toBeEnabled();
  await expect(page.getByText("Fix line 4 first.")).toHaveCount(0);
});

test("the file tabs move with arrow keys", async ({ page }) => {
  await open(page, `${FORM}&view=file`);
  await page.getByRole("tab", { name: "twin.yaml" }).focus();
  await page.keyboard.press("ArrowRight");
  const defaults = page.getByRole("tab", { name: "process-defaults.yaml" });
  await expect(defaults).toBeFocused();
  await expect(defaults).toHaveAttribute("aria-selected", "true");
  await expect(
    page.getByRole("heading", { name: "process-defaults.yaml" }),
  ).toBeVisible();
});

for (const width of [1280, 820])
  for (const scheme of ["light", "dark"] as const)
    test(`file screenshot ${width} ${scheme}, no sideways scroll`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height: 1000 });
      await page.emulateMedia({ colorScheme: scheme });
      await open(page);
      await page
        .getByRole("article", { name: "Coiler setters" })
        .getByLabel("People")
        .fill("3");
      await page
        .getByRole("article", { name: "Furnace operator" })
        .getByLabel("Share of the week on this work")
        .fill("120%");
      await expect(changes(page).getByRole("listitem")).toHaveCount(2);
      await page.getByRole("button", { name: "Edit the file" }).click();
      await expect(page.locator(".ws-code .cl.err")).toHaveCount(1);
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= window.innerWidth,
        ),
      ).toBe(true);
      await page.screenshot({
        path: `${SHOTS}/setup-file-${width}-${scheme}.png`,
        fullPage: true,
      });
    });
