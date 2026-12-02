// W3: the Projects page against the mocked service (DESIGN.md workspace-process 4.1).
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { exampleProject, mockWorkspace, projectRows } from "./mockApi";

const WEB = process.env.TWINFLOW_WEB ?? "http://127.0.0.1:5173";
const SHOTS = "test-results/workspace-process";
const OPEN = `${WEB}/?page=projects&id=acme-blanket-orders`;

test("the problems state matches the mock", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await mockWorkspace(page);
  await page.goto(OPEN);
  await expect(
    page.getByRole("heading", { name: "Your data, in one folder.", level: 1 }),
  ).toBeVisible();

  // the list, grouped by client
  const list = page.getByRole("region", { name: "Project list" });
  await expect(list.getByText("Acme · 7 processes")).toBeVisible();
  await expect(list.getByText("3 shown")).toBeVisible();
  const cards = list.getByRole("link", { name: /^Acme · / });
  await expect(cards).toHaveCount(3);
  await expect(cards.first()).toHaveAttribute("aria-current", "page");
  await expect(cards.first()).toContainText("2 to fix");
  await expect(cards.first()).toContainText("Numbers as of Dec 1 · 8 runs");
  await expect(cards.nth(2)).toContainText("No open work loaded · 2 runs");

  // the head
  const head = page.getByRole("region", { name: "Acme · Blanket orders" });
  await expect(head).toContainText(
    "In use now: Setup 3, imported Dec 1 at 9:14 AM. 5 files changed since then.",
  );
  await expect(head).toContainText("2 things to fix");

  // the file tree
  const tree = page.getByRole("table", { name: "What is in the folder?" });
  await expect(
    tree.getByRole("row").filter({ hasText: /\.(ya?ml|json|csv|xlsx)/ }),
  ).toHaveCount(10);
  const jobs = tree.getByRole("row", { name: /open-jobs\.xlsx/ });
  await expect(jobs).toContainText("NEW");
  await expect(jobs).toContainText("9 rows · sheet Open");
  await expect(jobs).toContainText("Table");
  await expect(jobs).toContainText("1 to fix");
  await expect(tree.getByRole("row", { name: /twin\.yaml/ })).toContainText(
    "1 to know",
  );

  // the check results: problems first, each one where / what / how
  const check = page.getByRole("region", { name: "What do I need to fix?" });
  await expect(check).toContainText(
    "2 things to fix before you can import. 1 thing to know.",
  );
  const issues = check.getByRole("listitem");
  await expect(issues).toHaveCount(3);
  await expect(issues.first()).toContainText('row 7 · column "step"');
  await expect(issues.first()).toContainText(
    '"Post payment" is not a step in this process.',
  );
  await expect(
    issues.first().getByRole("cell", { name: "Post payment" }),
  ).toHaveClass(/bad/);
  await expect(issues.last()).toContainText("resources.engineer.rate");

  // the import bar
  const bar = page.getByRole("region", { name: "Import" });
  await expect(bar).toContainText("Fix 2 things, then import.");
  await expect(bar.getByRole("button", { name: "Import" })).toBeDisabled();
  await expect(
    bar.getByRole("link", { name: "Download the folder" }),
  ).toHaveAttribute(
    "href",
    "/api/workspace/projects/acme-blanket-orders/download",
  );

  const axe = await new AxeBuilder({ page })
    .include("main")
    .withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"])
    .analyze();
  expect(axe.violations.map((v) => `${v.id}: ${v.nodes[0]?.target}`)).toEqual(
    [],
  );
  expect(errors).toEqual([]);
});

test("links go to the setup, the client and a new run", async ({ page }) => {
  await mockWorkspace(page);
  await page.goto(OPEN);
  await page.getByRole("button", { name: "Edit the setup" }).click();
  await expect(page).toHaveURL(/page=setup&project=acme-blanket-orders/);
  await page.goBack();
  await page.getByRole("link", { name: "See all of Acme together" }).click();
  await expect(page).toHaveURL(/page=client&id=acme/);
  await page.goBack();
  await page.getByRole("link", { name: /Acme · Spring production/ }).click();
  await expect(page).toHaveURL(/page=projects&id=acme-spring-routing/);
});

test("a clean project imports and offers a new run", async ({ page }) => {
  const clean = {
    ...exampleProject(),
    status: "ready",
    problems: 0,
    warnings: 0,
    issues: [],
    files: exampleProject().files.map((f: { kind: string }) => ({
      ...f,
      status: "ok",
      changed: f.kind === "config",
    })),
  };
  await mockWorkspace(page, { projects: [clean] });
  await page.goto(OPEN);
  const bar = page.getByRole("region", { name: "Import" });
  await expect(bar).toContainText("Ready to import.");
  await expect(bar).toContainText(
    "Import makes Setup 4. Runs you already made keep Setup 3.",
  );
  await bar.getByRole("button", { name: "Import" }).click();
  await expect(bar).toContainText("Imported as Setup 4.");
  await bar.getByRole("button", { name: "New run" }).click();
  await expect(page).toHaveURL(/page=new-run&project=acme-blanket-orders/);
});

test("check again reads the project again", async ({ page }) => {
  const state = await mockWorkspace(page);
  await page.goto(OPEN);
  await expect(page.getByText("Fix 2 things, then import.")).toBeVisible();
  const reads = () =>
    state.calls.filter((c) => c.path === "/projects/acme-blanket-orders")
      .length;
  const before = reads();
  await page.getByRole("button", { name: "Check again" }).click();
  await expect.poll(reads).toBeGreaterThan(before);
});

for (const width of [1280, 820])
  for (const scheme of ["light", "dark"] as const)
    test(`screenshot ${width} ${scheme}, no sideways scroll`, async ({
      page,
    }) => {
      await mockWorkspace(page, { rows: projectRows() });
      await page.setViewportSize({ width, height: 1000 });
      await page.emulateMedia({ colorScheme: scheme });
      await page.goto(OPEN);
      await expect(page.getByText("Fix 2 things, then import.")).toBeVisible();
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= window.innerWidth,
        ),
      ).toBe(true);
      await page.screenshot({
        path: `${SHOTS}/projects-${width}-${scheme}.png`,
        fullPage: true,
      });
    });
