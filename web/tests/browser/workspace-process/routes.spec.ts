// W1: the TWIN nav group and its routes (DESIGN.md workspace-process section 3).
import { expect, test } from "@playwright/test";
import { exampleProject, mockWorkspace, servedPortfolio } from "./mockApi";
import { mockSetup, SPRING, springProject } from "./mockSetup";

const WEB = process.env.TWINFLOW_WEB ?? "http://127.0.0.1:5173";

// page URL, the region the page renders, the nav item that lights up
const ROUTES: [string, string, string][] = [
  ["?page=projects", "Projects", "Projects"],
  ["?page=new-run&project=acme-blanket-orders", "New run", "New run"],
  ["?page=history", "Run history", "Run history"],
  ["?page=compare&ids=r-0112,r-0113&base=r-0112", "Compare", "Compare"],
  ["?page=run-result&id=r-0116", "One run", "Run history"],
  [`?page=setup&project=${SPRING}`, "Setup editor", "Projects"],
  ["?page=client&id=acme", "Client portfolio", "Projects"],
];

test.beforeEach(async ({ page }) => {
  const setup = mockSetup();
  await mockWorkspace(page, {
    projects: [exampleProject(), springProject()],
    extra: async (route, method, path) => {
      if (method === "GET" && path === "/clients/acme/portfolio") {
        await route.fulfill({ json: servedPortfolio() });
        return true;
      }
      return setup.handle(route, method, path);
    },
  });
});

for (const [url, region, nav] of ROUTES)
  test(`${url} renders and lights up ${nav}`, async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await page.goto(`${WEB}/${url}`);
    await expect(page.getByRole("region", { name: region })).toBeVisible();
    const twin = page.getByRole("navigation", { name: "Twin" });
    await expect(
      twin.getByRole("button", { name: new RegExp(`^${nav}`) }),
    ).toHaveAttribute("aria-current", "page");
    await expect(twin.locator('[aria-current="page"]')).toHaveCount(1);
    expect(errors).toEqual([]);
  });

test("the TWIN group comes first, in the order people work", async ({
  page,
}) => {
  await page.goto(WEB);
  const twin = page.getByRole("navigation", { name: "Twin" });
  await expect(twin.getByRole("button")).toHaveText([
    "Projects",
    "New run",
    /^Run history/,
    "Compare",
  ]);
  await expect(
    page.getByRole("button", { name: "Experiments", exact: true }),
  ).toHaveCount(0);
  await expect(
    page
      .getByRole("navigation", { name: "Decisions" })
      .getByRole("button", { name: "Project checks", exact: true }),
  ).toBeVisible();
});

test("nav buttons and the back button move between pages", async ({ page }) => {
  await page.goto(`${WEB}/?page=projects`);
  const twin = page.getByRole("navigation", { name: "Twin" });
  await twin.getByRole("button", { name: /Run history/ }).click();
  await expect(page).toHaveURL(/\?page=history$/);
  await expect(page.getByRole("region", { name: "Run history" })).toBeVisible();
  await page.goBack();
  await expect(page).toHaveURL(/\?page=projects$/);
  await expect(page.getByRole("region", { name: "Projects" })).toBeVisible();
});

test("the old Experiments URL goes to Run history", async ({ page }) => {
  await page.goto(`${WEB}/?page=experiments`);
  await expect(page).toHaveURL(/\?page=history$/);
  await expect(page.getByRole("region", { name: "Run history" })).toBeVisible();
});

test("the sidebar is an icon rail under 1100 on TWIN pages", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1080, height: 900 });
  await page.goto(`${WEB}/?page=projects`);
  const width = async () =>
    (await page.locator(".ws-sidebar").boundingBox())?.width ?? 0;
  expect(await width()).toBe(72);
  await page.setViewportSize({ width: 1280, height: 900 });
  expect(await width()).toBeGreaterThan(200);
});
