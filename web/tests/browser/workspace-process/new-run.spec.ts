// W5, W6, W7, W17: the run panel against the mocked service (DESIGN.md workspace-process 4.2).
// The mock answers in the service's own words (completed, progress {done, of}); api.ts
// turns them into the API-NEEDS shape the screens read.
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page, type Route } from "@playwright/test";
import { mockWorkspace } from "./mockApi";

const WEB = process.env.TWINFLOW_WEB ?? "http://127.0.0.1:5173";
const SHOTS = "test-results/workspace-process";
const OPEN = `${WEB}/?page=new-run&project=acme-blanket-orders`;

type Json = { [key: string]: any };
const json = (route: Route, body: unknown, status = 200) =>
  route.fulfill({
    status,
    contentType: "application/json",
    body: JSON.stringify(body),
  });

/** Runs that go queued → running 18 of 30 → completed, one step per read. */
async function mockRuns(
  page: Page,
  options: { runReply?: (body: Json) => [unknown, number] | null } = {},
) {
  const sent: Json[] = [];
  const whatifs: Json[] = [];
  const conflicts: Json[] = [];
  const reads = new Map<string, number>();
  const jobs = new Map<string, Json>();
  const state = await mockWorkspace(page, {
    extra: async (route, method, path) => {
      const body = () => route.request().postDataJSON() as Json;
      if (method === "POST" && path.endsWith("/whatifs/conflicts")) {
        conflicts.push(body());
        await json(route, {
          conflicts: [
            {
              path: "lanes[engineer].people",
              label: "Engineers people",
              words:
                'Two changes set Engineers people. "Two engineers, not three" wins because it comes later in the list.',
              winner: "two-engineers",
            },
          ],
        });
        return true;
      }
      if (method === "POST" && path.endsWith("/whatifs")) {
        const made = body();
        whatifs.push(made);
        if (made.changes.some((c: Json) => c.value === 0.99))
          await json(
            route,
            {
              detail: "Some changes have values the setup cannot take.",
              issues: [
                {
                  path: "steps[quote].fpy",
                  words: "Quotes cannot be right 99% of the time here.",
                },
              ],
            },
            422,
          );
        else
          await json(
            route,
            {
              id: made.save ? "saved-1" : "unsaved-1",
              label: made.label,
              does: "2 numbers changed.",
              kind: "mixed",
              file: made.save ? "whatifs/saved-1.yaml" : null,
            },
            201,
          );
        return true;
      }
      if (method === "POST" && path.endsWith("/runs")) {
        const request = body();
        sent.push(request);
        const custom = options.runReply?.(request);
        if (custom) {
          await json(route, custom[0], custom[1]);
          return true;
        }
        const entries: (string | null)[] = request.stack
          ? [null, request.whatifs.filter(Boolean).join("+")]
          : request.whatifs;
        const made = entries.map((w, n) => {
          const job = {
            id: `j-${n}`,
            status: "queued",
            request: request.request,
            whatif: w ? { id: w, label: w } : null,
            reps: request.settings.runs,
            seed: request.settings.seed,
            progress: { done: 0, of: request.settings.runs, eta_seconds: null },
            problem: null,
          };
          jobs.set(job.id, job);
          return job;
        });
        await json(route, { group: "g-1", jobs: made }, 202);
        return true;
      }
      const m = /^\/jobs\/(j-\d+)$/.exec(path);
      if (method === "GET" && m) {
        const n = (reads.get(m[1]) ?? 0) + 1;
        reads.set(m[1], n);
        const job = { ...jobs.get(m[1]) };
        if (n === 1) {
          job.status = m[1] === "j-0" ? "running" : "queued";
          if (m[1] === "j-0")
            job.progress = { done: 18, of: 30, eta_seconds: 14 };
        } else if (n >= 2) {
          job.status = "completed";
          job.progress = { done: 30, of: 30, eta_seconds: 0 };
        }
        await json(route, job);
        return true;
      }
      return false;
    },
  });
  return { state, sent, whatifs, conflicts };
}

test("run, see progress, open the result", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  const { sent } = await mockRuns(page);
  await page.goto(OPEN);
  await expect(
    page.getByRole("heading", { name: "What do you want to know?" }),
  ).toBeVisible();
  const question = page.getByRole("radiogroup", { name: "The question" });
  await expect(
    question.getByRole("radio", { name: /When will it be done/ }),
  ).toBeChecked();
  const start = page.getByRole("radiogroup", { name: "Start from" });
  await expect(start.getByRole("radio", { name: /Dec 1, 2026/ })).toBeChecked();
  await expect(
    start.getByRole("radio", { name: /A normal month/ }),
  ).toBeDisabled();

  await page
    .getByRole("checkbox", { name: /The bookkeeper covers the CFO/ })
    .check();
  const side = page.getByRole("complementary", { name: "Your run" });
  await expect(side).toContainText("2 runs will start");
  await expect(side).toContainText(
    "About 40 seconds. You can leave this page.",
  );
  await side.getByRole("button", { name: "Run 2 runs" }).click();

  await expect(side).toContainText("Running 1 of 2");
  await expect(side.getByRole("progressbar")).toHaveAttribute(
    "aria-valuenow",
    "60",
  );
  await expect(side).toContainText(
    "18 of 30 test runs · about 15 seconds left",
  );
  await expect(side).toContainText("All 2 runs done");
  expect(sent[0]).toMatchObject({
    request: "forecast",
    state: "s-2026-12-01",
    whatifs: [null, "cfo-covered"],
    settings: { runs: 30, seed: 7, horizon_days: 60 },
  });
  expect(sent[0].stack).toBeUndefined();
  await expect(side.getByRole("link", { name: "Open" })).toHaveCount(2);
  await side.getByRole("button", { name: "Compare all 2" }).isVisible();
  await side.getByRole("button", { name: "Open the forecast" }).click();
  await expect(page).toHaveURL(/page=run-result&id=j-0/);
  expect(errors).toEqual([]);
});

test("analysis starts from a normal month; forecast cannot", async ({
  page,
}) => {
  const { sent } = await mockRuns(page);
  await page.goto(OPEN);
  await page.getByRole("radio", { name: /Where do time and money go/ }).check();
  const start = page.getByRole("radiogroup", { name: "Start from" });
  await expect(
    start.getByRole("radio", { name: /A normal month/ }),
  ).toBeChecked();
  await expect(page.getByText("30 test runs · seed 7")).toBeVisible();
  await page.getByRole("button", { name: "Run 1 run" }).click();
  await expect(page.getByText("The run is done")).toBeVisible();
  expect(sent[0]).toMatchObject({
    request: "analysis",
    state: null,
    whatifs: [null],
    settings: { runs: 30, seed: 7 },
  });
});

test("change a number: it runs unsaved, saves, and 422 words show by the field", async ({
  page,
}) => {
  const { sent, whatifs } = await mockRuns(page);
  await page.goto(OPEN);
  await page.getByText("Change a number").click();
  const engineers = page.getByRole("textbox", {
    name: "New value for Engineers, people",
  });
  await engineers.fill("2");
  await expect(engineers).toHaveClass(/changed/);
  const fpy = page.getByRole("textbox", {
    name: "New value for Add design and shipping, quote, right the first time",
  });
  await fpy.fill("120%");
  await expect(
    page.getByText("Right the first time must be between 0% and 100%."),
  ).toBeVisible();
  await fpy.fill("92%");
  const draft = page.getByRole("checkbox", {
    name: /Engineers 2, Add design and shipping, quote 92%/,
  });
  await expect(draft).toBeChecked();
  await expect(page.getByText("New, not saved")).toBeVisible();
  await expect(page.getByText("2 numbers changed below.")).toBeVisible();
  await page.getByRole("button", { name: "Run 2 runs" }).click();
  await expect(page.getByText("All 2 runs done")).toBeVisible();
  expect(whatifs[0]).toEqual({
    label: "Engineers 2, Add design and shipping, quote 92%",
    changes: [
      { path: "lanes[engineer].people", value: 2 },
      { path: "steps[quote].fpy", value: 0.92 },
    ],
    save: false,
  });
  expect(sent[0].whatifs).toEqual([null, "unsaved-1"]);

  await page.reload();
  await page.getByText("Change a number").click();
  await fpy.fill("99%");
  await page
    .getByRole("textbox", { name: "Name this change" })
    .fill("Better quotes");
  await page.getByRole("button", { name: "Save as a what-if" }).click();
  await expect(
    page.getByText("Quotes cannot be right 99% of the time here."),
  ).toBeVisible();
  await expect(fpy).toHaveAttribute("aria-invalid", "true");
  await fpy.fill("95%");
  await page.getByRole("button", { name: "Save as a what-if" }).click();
  await expect(
    page.getByRole("checkbox", { name: /Better quotes/ }),
  ).toBeChecked();
  await expect(page.getByText("New, not saved")).toHaveCount(0);
  expect(whatifs.at(-1)).toMatchObject({ label: "Better quotes", save: true });
});

test("run the ticked changes together: stack, order and the conflict words", async ({
  page,
}) => {
  const { sent, conflicts } = await mockRuns(page);
  await page.goto(OPEN);
  await page
    .getByRole("checkbox", { name: /The bookkeeper covers the CFO/ })
    .check();
  await page
    .getByRole("checkbox", { name: /Two engineers, not three/ })
    .check();
  const stack = page.getByRole("switch", {
    name: "Run the ticked changes together as one run",
  });
  await expect(stack).toHaveAttribute("aria-checked", "false");
  await stack.click();
  await expect(stack).toHaveAttribute("aria-checked", "true");
  await expect(
    page.getByText(
      'Two changes set Engineers people. "Two engineers, not three" wins because it comes later in the list.',
    ),
  ).toBeVisible();
  expect(conflicts.at(-1)).toEqual({
    whatifs: ["cfo-covered", "two-engineers"],
  });
  const side = page.getByRole("complementary", { name: "Your run" });
  await expect(side).toContainText("2 runs will start");
  await expect(side).toContainText(
    "2 changes together: The bookkeeper covers the CFO + Two engineers, not three",
  );
  // move "Two engineers" up: it now goes first
  await page
    .getByRole("button", { name: "Move Two engineers, not three up" })
    .click();
  await expect(side).toContainText(
    "2 changes together: Two engineers, not three + The bookkeeper covers the CFO",
  );
  await side.getByRole("button", { name: "Run 2 runs" }).click();
  await expect(side).toContainText("All 2 runs done");
  expect(sent[0]).toMatchObject({
    whatifs: [null, "two-engineers", "cfo-covered"],
    stack: true,
  });
});

test("a run group past the job limit says why", async ({ page }) => {
  await mockRuns(page, {
    runReply: () => [
      { detail: "12 runs are waiting already. Start fewer at once." },
      409,
    ],
  });
  await page.goto(OPEN);
  await page.getByRole("button", { name: "Run 1 run" }).click();
  await expect(page.getByRole("alert")).toContainText(
    "12 runs are waiting already. Start fewer at once.",
  );
});

test("axe clean", async ({ page }) => {
  await mockRuns(page);
  await page.goto(OPEN);
  await page.getByText("Change a number").click();
  await page.getByText("More settings").click();
  await expect(page.getByText("Show all 10 numbers")).toBeVisible();
  const axe = await new AxeBuilder({ page })
    .include("main")
    .withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"])
    .analyze();
  expect(axe.violations.map((v) => `${v.id}: ${v.nodes[0]?.target}`)).toEqual(
    [],
  );
});

for (const width of [1280, 820])
  for (const scheme of ["light", "dark"] as const)
    test(`screenshot ${width} ${scheme}, no sideways scroll`, async ({
      page,
    }) => {
      await mockRuns(page);
      await page.setViewportSize({ width, height: 1000 });
      await page.emulateMedia({ colorScheme: scheme });
      await page.goto(OPEN);
      await page
        .getByRole("checkbox", { name: /The bookkeeper covers the CFO/ })
        .check();
      await page.getByText("Change a number").click();
      await page
        .getByRole("textbox", { name: "New value for Engineers, people" })
        .fill("2");
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= window.innerWidth,
        ),
      ).toBe(true);
      await page.screenshot({
        path: `${SHOTS}/new-run-${width}-${scheme}.png`,
        fullPage: true,
      });
    });
