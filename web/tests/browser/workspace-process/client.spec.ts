// W22: one client's portfolio (DESIGN.md workspace-process 4.7): open it, run the out of
// date again, the totals refresh when the runs are done. Opening never starts a run.
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Route } from "@playwright/test";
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

/** The served portfolio: the CLI file plus the client block on each row (API-NEEDS B.7). */
function served(): Json {
  const m: Json = JSON.parse(
    readFileSync(`${REPORT}example.portfolio.json`, "utf8"),
  );
  const { processes: rows, ...client } = readExample("workspace").client;
  m.client = { ...client, missing: 0 };
  m.refresh = null;
  m.processes = m.processes.map((p: Json) => ({
    ...p,
    project: rows[p.id].project,
    run_id: rows[p.id].run_id,
    run_at: rows[p.id].run_at,
    setup_label: rows[p.id].setup,
    stale: rows[p.id].stale,
  }));
  m.changes = m.changes.map((c: Json) => ({
    ...c,
    run_id: rows[c.process].run_id,
    stale: Boolean(rows[c.process].stale),
  }));
  return m;
}

/** The same client after the two out-of-date processes ran again. */
function refreshed(): Json {
  const m = served();
  m.client.stale = 0;
  m.totals.cost_per_month = 51_200;
  for (const p of m.processes) p.stale = null;
  for (const c of m.changes) c.stale = false;
  return m;
}

const json = (route: Route, body: unknown, status = 200) =>
  route.fulfill({
    status,
    contentType: "application/json",
    body: JSON.stringify(body),
  });

function runJob(id: string, project: string, status: string): Json {
  return {
    id,
    group: "g-refresh-1",
    project,
    project_label: project,
    domain: "process",
    request: "improve",
    state_as_of: null,
    whatif: null,
    config_version: "c3",
    status,
    progress: status === "running" ? { done: 9, of: 30, eta_seconds: 4 } : null,
    created_at: "2026-12-01T11:00:00",
    finished_at: status === "completed" ? "2026-12-01T11:01:00" : null,
    sentence: "",
    level: null,
    problem: null,
    runs: 30,
    seed: 7,
    result: null,
  };
}

test("open a client, run the out of date again, the totals refresh", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  let done = false;
  const polls: Record<string, number> = {};
  const refreshBodies: unknown[] = [];
  const state = await mockWorkspace(page, {
    extra: async (route, method, path) => {
      if (method === "GET" && path === "/clients/acme/portfolio") {
        await json(route, done ? refreshed() : served());
        return true;
      }
      if (method === "POST" && path === "/clients/acme/refresh") {
        refreshBodies.push(route.request().postDataJSON());
        await json(
          route,
          {
            group: "g-refresh-1",
            jobs: [
              runJob("r-201", "acme-spring-routing", "queued"),
              runJob("r-202", "acme-invoicing", "queued"),
            ],
          },
          202,
        );
        return true;
      }
      const m = /^\/jobs\/(r-20[12])$/.exec(path);
      if (method === "GET" && m) {
        polls[m[1]] = (polls[m[1]] ?? 0) + 1;
        // r-201 finishes on its second look, r-202 on its fourth.
        const finished = polls[m[1]] >= (m[1] === "r-201" ? 2 : 4);
        if (polls["r-201"] >= 2 && polls["r-202"] >= 4) done = true;
        await json(
          route,
          runJob(
            m[1],
            m[1] === "r-201" ? "acme-spring-routing" : "acme-invoicing",
            finished ? "completed" : "running",
          ),
        );
        return true;
      }
      return false;
    },
  });
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto(`${WEB}/?page=client&id=acme`);
  const client = page.getByRole("region", { name: "Client portfolio" });
  await expect(
    client.getByRole("heading", {
      level: 1,
      name: "Start with three changes.",
    }),
  ).toBeVisible();

  // the header
  const head = client.locator(".ws-clienthead");
  await expect(head).toContainText("Client");
  await expect(head).toContainText("Acme");
  await expect(head).toContainText("7 processes");
  await expect(head).toContainText("6 counted");
  await expect(head).toContainText("1 could not run");
  await expect(head.locator('[data-fact="stale"]')).toHaveText("2 out of date");
  await expect(head.getByRole("link", { name: "← Projects" })).toHaveAttribute(
    "href",
    "?page=projects",
  );

  // rows: stale reason, links into projects and runs
  await expect(client).toContainText(
    "Out of date. The setup changed on Nov 30. This run used Setup 2.",
  );
  await expect(
    client.getByRole("link", { name: "Spring production routing" }).first(),
  ).toHaveAttribute("href", "?page=projects&id=acme-spring-routing");
  await expect(
    client.getByRole("link", { name: "Open the run" }).first(),
  ).toHaveAttribute("href", /\?page=run-result&id=r-0\d+/);
  await expect(client).toContainText("$53,050 a month");

  // opening the page never runs anything
  expect(
    state.calls.filter((c) => c.method === "POST" && /refresh/.test(c.path)),
  ).toEqual([]);

  for (const scheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme: scheme });
    await page.waitForTimeout(300); // let colour transitions settle
    await page.screenshot({
      path: `${SHOTS}/client-1280-${scheme}.png`,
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
      path: `${SHOTS}/client-820-${scheme}.png`,
      fullPage: true,
    });
  }
  await page.emulateMedia({ colorScheme: "light" });
  await page.setViewportSize({ width: 1280, height: 900 });

  const axe = await new AxeBuilder({ page })
    .include("main")
    .withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"])
    .analyze();
  expect(axe.violations.map((v) => `${v.id}: ${v.nodes[0]?.target}`)).toEqual(
    [],
  );

  // run the out of date again
  await head
    .getByRole("button", { name: "Run the 2 out of date again" })
    .click();
  expect(refreshBodies).toEqual([{ only: "stale" }]);
  await expect(head.getByRole("status")).toContainText(/Running \d of 2/);
  await expect(
    head.getByRole("progressbar", { name: "Runs done" }),
  ).toHaveAttribute("aria-valuemax", "2");

  // when both are done the totals are read again
  await expect(client).toContainText("$51,200 a month", { timeout: 15_000 });
  await expect(head.locator('[data-fact="stale"]')).toHaveCount(0);
  await expect(client).not.toContainText("Out of date.");
  await expect(
    head.getByRole("button", { name: "Run all 7 again" }),
  ).toBeVisible();
  expect(errors).toEqual([]);
});

test("a process that is out of date runs again from its row", async ({
  page,
}) => {
  const submitted: { project: string; body: Json }[] = [];
  await mockWorkspace(page, {
    extra: async (route, method, path) => {
      if (method === "GET" && path === "/clients/acme/portfolio") {
        await json(route, served());
        return true;
      }
      const m = /^\/projects\/([^/]+)\/runs$/.exec(path);
      if (method === "POST" && m) {
        submitted.push({
          project: m[1],
          body: route.request().postDataJSON(),
        });
        await json(
          route,
          { group: "g-1", jobs: [runJob("r-301", m[1], "queued")] },
          202,
        );
        return true;
      }
      if (method === "GET" && path === "/jobs/r-301") {
        await json(route, runJob("r-301", "acme-invoicing", "running"));
        return true;
      }
      return false;
    },
  });
  await page.goto(`${WEB}/?page=client&id=acme`);
  const client = page.getByRole("region", { name: "Client portfolio" });
  await client.getByRole("button", { name: "Run again" }).first().click();
  await expect(
    client.locator(".ws-clienthead").getByRole("status"),
  ).toContainText("Running 0 of 1");
  expect(submitted).toHaveLength(1);
  expect(submitted[0].body).toMatchObject({
    request: "improve",
    state: null,
    whatifs: [null],
  });
});
