// W4: FolderDrop and FilePreview against the mocked service (DESIGN.md workspace-process 4.1).
import { expect, test } from "@playwright/test";
import { fileURLToPath } from "node:url";
import { mockWorkspace } from "./mockApi";

const WEB = process.env.TWINFLOW_WEB ?? "http://127.0.0.1:5173";
const FOLDER = fileURLToPath(new URL("./fixtures/project", import.meta.url));
const FIXED =
  "job_id,step,left_hours,due_date\nBO-1044,Post the payment,2.6,2026-12-22\n";

test("upload the example folder, replace one table, see NEW, re-check", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  const state = await mockWorkspace(page);
  await page.goto(`${WEB}/?page=projects`);

  await page.getByLabel("Choose a folder").setInputFiles(FOLDER);
  await expect(page).toHaveURL(/page=projects&id=uploaded-1/);
  const tree = page.getByRole("table", { name: "What is in the folder?" });
  const files = tree.getByRole("row").filter({ hasText: /\.(ya?ml|json|csv)/ });
  await expect(files).toHaveCount(6);
  const jobs = tree.getByRole("row", { name: /open-jobs\.csv/ });
  await expect(jobs).toContainText("1 to fix");
  await expect(jobs).not.toContainText("NEW");
  await expect(page.getByText("Fix 1 thing, then import.")).toBeVisible();
  const upload = state.calls.find(
    (c) => c.method === "POST" && c.path === "/projects",
  );
  expect(upload).toBeTruthy();

  // drop-in replace: the same name replaces the file in the tree, asks nothing
  await page.getByLabel("Choose files").setInputFiles({
    name: "open-jobs.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(FIXED),
  });
  await expect(jobs).toContainText("NEW");
  await expect(jobs).toContainText("OK");
  expect(state.calls).toContainEqual({
    method: "PUT",
    path: "/projects/uploaded-1/files/data/open-jobs.csv",
  });
  const check = page.getByRole("region", { name: "What do I need to fix?" });
  await expect(check).toContainText("Nothing to fix.");
  await expect(page.getByText("Ready to import.")).toBeVisible();
  expect(errors).toEqual([]);
});

test("a dropped new table goes to data/ and shows NEW", async ({ page }) => {
  const state = await mockWorkspace(page);
  await page.goto(`${WEB}/?page=projects&id=acme-blanket-orders`);
  const zone = page.getByRole("region", { name: "Add files" });
  const drop = await page.evaluateHandle(() => {
    const data = new DataTransfer();
    data.items.add(
      new File(["job_id,step\nBO-1,Post the payment\n"], "late-orders.csv", {
        type: "text/csv",
      }),
    );
    return data;
  });
  await zone.dispatchEvent("dragover", { dataTransfer: drop });
  await zone.dispatchEvent("drop", { dataTransfer: drop });
  const row = page
    .getByRole("table", { name: "What is in the folder?" })
    .getByRole("row", { name: /late-orders\.csv/ });
  await expect(row).toContainText("NEW");
  expect(state.calls).toContainEqual({
    method: "PUT",
    path: "/projects/acme-blanket-orders/files/data/late-orders.csv",
  });
});

test("a zip makes a project; the drop zone opens from the keyboard", async ({
  page,
}) => {
  const state = await mockWorkspace(page);
  await page.goto(`${WEB}/?page=projects&id=acme-blanket-orders`);
  const choose = page.getByLabel("Choose files");
  await choose.focus();
  const [chooser] = await Promise.all([
    page.waitForEvent("filechooser"),
    page.keyboard.press("Enter"),
  ]);
  await chooser.setFiles({
    name: "acme.zip",
    mimeType: "application/zip",
    buffer: Buffer.from("PK\u0003\u0004"),
  });
  await expect(page).toHaveURL(/page=projects&id=uploaded-1/);
  expect(
    state.calls.filter((c) => c.method === "POST" && c.path === "/projects"),
  ).toHaveLength(1);
});

test("a row opens a read-only preview", async ({ page }) => {
  await mockWorkspace(page);
  await page.goto(`${WEB}/?page=projects&id=acme-blanket-orders`);
  await page.getByRole("button", { name: "Preview labor.csv" }).click();
  const dialog = page.getByRole("dialog", { name: "data/labor.csv" });
  await expect(dialog).toContainText("Maker sends a price");
  await expect(dialog).toContainText("First 2 of 9 rows");
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await page.getByRole("button", { name: "Preview twin.yaml" }).click();
  await expect(page.getByRole("dialog", { name: "twin.yaml" })).toContainText(
    "process: blanket",
  );
});

test("no projects: an empty state and the drop zone", async ({ page }) => {
  await mockWorkspace(page, { rows: [], projects: [] });
  await page.goto(`${WEB}/?page=projects`);
  await expect(page.getByText("No projects yet.")).toBeVisible();
  await expect(page.getByText("Drop a folder or a zip here")).toBeVisible();
  await page.getByRole("button", { name: "New project" }).focus();
});
