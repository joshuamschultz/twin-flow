// W10: one run opens the view for its question (DESIGN.md workspace-process 4.5).
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page, type Route } from "@playwright/test";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { mockWorkspace, readExample } from "./mockApi";

const WEB = process.env.TWINFLOW_WEB ?? "http://127.0.0.1:5173";
const SHOTS = "test-results/workspace-process";
// The fixtures are loose JSON on purpose.
type Json = { [key: string]: any };

const REPORT = fileURLToPath(
  new URL("../../../../docs/design/process-report/", import.meta.url),
);
const improve = (): Json =>
  JSON.parse(readFileSync(`${REPORT}example.process-results.json`, "utf8"));

/** The approved example cut down to today, as an Analysis run (API-NEEDS A.1). */
function analysis(): Json {
  const m = improve();
  m.request = "analysis";
  m.scenarios = m.scenarios.filter((s: Json) => s.kind === "today");
  m.verdict = {
    ...m.verdict,
    kind: "only_today",
    scenario: null,
    headline: "One order costs $650 and takes 59 working days.",
    not_picked: [],
  };
  m.break_even = [];
  if (m.volume_sweep)
    m.volume_sweep.scenarios = m.volume_sweep.scenarios.filter(
      (s: Json) => s.scenario === "today",
    );
  return m;
}

function job(id: string, request: string, result: Json | null): Json {
  return {
    id,
    group: null,
    project: "acme-blanket-orders",
    project_label: "Acme · Blanket orders",
    domain: "process",
    request,
    state_as_of: request === "forecast" ? "2026-12-01" : null,
    whatif: null,
    config_version: "c3",
    status: result ? "completed" : "running",
    progress: result ? null : { done: 18, of: 30, eta_seconds: 9 },
    created_at: "2026-12-01T10:00:00",
    finished_at: result ? "2026-12-01T10:01:00" : null,
    sentence: result ? "" : "18 of 30 test runs done.",
    level: null,
    problem: null,
    runs: 30,
    seed: 7,
    result,
  };
}

const json = (route: Route, body: unknown, status = 200) =>
  route.fulfill({
    status,
    contentType: "application/json",
    body: JSON.stringify(body),
  });

async function serveRuns(page: Page, runs: Record<string, () => Json>) {
  const calls: string[] = [];
  await mockWorkspace(page, {
    extra: async (route, method, path) => {
      const m = /^\/jobs\/([^/]+)$/.exec(path);
      if (method === "GET" && m && runs[m[1]]) {
        calls.push(m[1]);
        await json(route, runs[m[1]]());
        return true;
      }
      return false;
    },
  });
  return calls;
}

async function expectClean(page: Page, errors: string[]) {
  const axe = await new AxeBuilder({ page })
    .include("main")
    .withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"])
    .analyze();
  expect(axe.violations.map((v) => `${v.id}: ${v.nodes[0]?.target}`)).toEqual(
    [],
  );
  expect(errors).toEqual([]);
}

function watchErrors(page: Page): string[] {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  return errors;
}

test("a forecast run draws the run header and the forecast view", async ({
  page,
}) => {
  const errors = watchErrors(page);
  await serveRuns(page, {
    "r-0116": () => job("r-0116", "forecast", readExample("forecast")),
  });
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto(`${WEB}/?page=run-result&id=r-0116`);
  const run = page.getByRole("region", { name: "One run" });
  await expect(
    run.getByRole("heading", {
      level: 1,
      name: "7 of 9 open orders should finish on time.",
    }),
  ).toBeVisible();
  const head = run.locator(".ws-runhead");
  await expect(head).toContainText("Forecast");
  await expect(head).toContainText("Acme · Blanket orders");
  await expect(head).toContainText("Setup 3");
  await expect(head).toContainText("From Dec 1, 2026");
  await expect(head).toContainText("What-if none");
  await expect(head).toContainText("30 test runs");
  await expect(
    head.getByRole("link", { name: "← Run history" }),
  ).toHaveAttribute("href", "?page=history");
  await expect(head.getByRole("link", { name: "Export HTML" })).toHaveAttribute(
    "href",
    "/api/workspace/jobs/r-0116/export",
  );
  await expect(
    head.getByRole("link", { name: "Compare with…" }),
  ).toHaveAttribute("href", "?page=history&project=acme-blanket-orders");
  await expect(
    head.getByRole("link", { name: "Run again with a change" }),
  ).toHaveAttribute("href", "?page=new-run&project=acme-blanket-orders");
  for (const scheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme: scheme });
    await page.waitForTimeout(300); // let colour transitions settle
    await page.screenshot({
      path: `${SHOTS}/run-forecast-1280-${scheme}.png`,
      fullPage: true,
    });
  }
  await page.setViewportSize({ width: 820, height: 900 });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  for (const scheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme: scheme });
    await page.waitForTimeout(300); // let colour transitions settle
    await page.screenshot({
      path: `${SHOTS}/run-forecast-820-${scheme}.png`,
      fullPage: true,
    });
  }
  await expectClean(page, errors);
});

test("an analysis run draws the analysis view", async ({ page }) => {
  const errors = watchErrors(page);
  await serveRuns(page, { "r-a": () => job("r-a", "analysis", analysis()) });
  await page.goto(`${WEB}/?page=run-result&id=r-a`);
  const run = page.getByRole("region", { name: "One run" });
  await expect(
    run.getByRole("heading", {
      level: 1,
      name: "One order costs $650 and takes 59 working days.",
    }),
  ).toBeVisible();
  await expect(run.locator(".ws-runhead")).toContainText("Analysis");
  await expect(run.locator(".ws-runhead")).toContainText("A normal month");
  await expectClean(page, errors);
});

test("an improve run draws the improve view and opens its builder", async ({
  page,
}) => {
  const errors = watchErrors(page);
  await serveRuns(page, { "r-i": () => job("r-i", "improve", improve()) });
  await page.goto(`${WEB}/?page=run-result&id=r-i`);
  const run = page.getByRole("region", { name: "One run" });
  await expect(
    run.getByRole("heading", {
      level: 1,
      name: "Use the standing price sheet.",
    }),
  ).toBeVisible();
  const head = run.locator(".ws-runhead");
  await expect(head).toContainText("Improve");
  await expect(
    head.getByRole("button", { name: "Run again with a change" }),
  ).toBeVisible();
  await expectClean(page, errors);
});

test("a running run shows its progress and opens when it is done", async ({
  page,
}) => {
  const errors = watchErrors(page);
  let polls = 0;
  const calls = await serveRuns(page, {
    "r-run": () =>
      ++polls < 3
        ? job("r-run", "forecast", null)
        : job("r-run", "forecast", readExample("forecast")),
  });
  await page.goto(`${WEB}/?page=run-result&id=r-run`);
  const run = page.getByRole("region", { name: "One run" });
  await expect(run.getByRole("status")).toContainText(
    "18 of 30 test runs done.",
  );
  await expect(
    run.getByRole("progressbar", { name: "Test runs done" }),
  ).toHaveAttribute("aria-valuenow", "18");
  await expect(run.locator(".ws-runhead")).toContainText("Running");
  await expect(
    run.getByRole("heading", {
      level: 1,
      name: "7 of 9 open orders should finish on time.",
    }),
  ).toBeVisible({ timeout: 10_000 });
  expect(calls.length).toBeGreaterThanOrEqual(3);
  await expectClean(page, errors);
});
