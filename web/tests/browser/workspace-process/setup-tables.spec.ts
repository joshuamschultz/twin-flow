// W21: tables in the setup editor: replace, add, blank template (DESIGN.md 4.6, D-191).
import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { exampleProject, mockWorkspace } from "./mockApi";
import { SPRING, mockSetup, springProject } from "./mockSetup";

const WEB = process.env.TWINFLOW_WEB ?? "http://127.0.0.1:5173";
const OPEN = `${WEB}/?page=setup&project=${SPRING}`;

async function open(page: Page) {
  const mock = mockSetup();
  const state = await mockWorkspace(page, {
    projects: [exampleProject(), springProject()],
    extra: mock.handle,
  });
  await page.goto(OPEN);
  await expect(
    page.getByText("You are editing a copy of Setup 3."),
  ).toBeVisible();
  return { mock, state };
}

const tables = (page: Page) => page.getByRole("region", { name: /^Tables/ });

test("replace the people list: the draft shows the change; it is setup", async ({
  page,
}) => {
  const { state } = await open(page);
  const labor = tables(page)
    .getByRole("listitem")
    .filter({ hasText: "labor.csv" });
  await expect(labor).toContainText("Part of the setup");
  await expect(labor).toContainText(
    "6 rows. Sets the numbers for Order desk and Inspector.",
  );
  await expect(
    tables(page).getByRole("listitem").filter({ hasText: "open-jobs.xlsx" }),
  ).toContainText("Where things stand");
  await expect(tables(page)).toContainText(
    "A table that is part of the setup makes Setup 4 when you replace it.",
  );

  const chooser = page.waitForEvent("filechooser");
  await labor.getByRole("button", { name: "Replace labor.csv" }).click();
  await (
    await chooser
  ).setFiles({
    name: "labor.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(
      "person,lane,rate\nAna,order_desk,27\nBo,order_desk,27\n",
    ),
  });

  const changes = page.getByRole("region", { name: "What changes in Setup 4" });
  await expect(changes).toContainText("Order desk");
  await expect(changes).toContainText("People: 1 → 2");
  const desk = page.getByRole("article", { name: "Order desk" });
  await expect(desk.getByLabel("People")).toHaveValue("2");
  await expect(desk.getByText("was 1")).toBeVisible();
  expect(state.calls).toContainEqual({
    method: "PUT",
    path: `/projects/${SPRING}/files/data/labor.csv`,
  });
  await expect(
    page.getByRole("button", { name: "Save as Setup 4" }),
  ).toBeEnabled();
});

test("add a table: blank template and upload", async ({ page }) => {
  const { state } = await open(page);
  const add = tables(page).getByRole("button", { name: "Add a table" });
  await add.focus();
  await page.keyboard.press("Enter");
  await expect(add).toHaveAttribute("aria-expanded", "true");
  const helper = tables(page)
    .getByRole("listitem")
    .filter({ hasText: "Helper list" });
  await expect(helper).toContainText("Part of the setup");

  const download = page.waitForEvent("download");
  await helper
    .getByRole("link", { name: "Blank template for the helper list" })
    .click();
  const file = await download;
  expect(file.suggestedFilename()).toBe("resources.csv");
  expect(readFileSync(await file.path(), "utf8").split("\n")[0]).toMatch(
    /^resource_id,kind,people,rate,/,
  );

  const chooser = page.waitForEvent("filechooser");
  await helper.getByRole("button", { name: "Add the helper list" }).click();
  await (
    await chooser
  ).setFiles({
    name: "resources.csv",
    mimeType: "text/csv",
    buffer: Buffer.from("resource_id,kind\nbot,agent\n"),
  });
  await expect
    .poll(() =>
      state.calls.some(
        (c) =>
          c.method === "PUT" && c.path.endsWith("/files/data/resources.csv"),
      ),
    )
    .toBe(true);
});
