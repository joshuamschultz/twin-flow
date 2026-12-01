// Fills the committed process template the way Python will (replace the data
// placeholder), so the browser tests run without Python.
import AxeBuilder from "@axe-core/playwright";
import { expect, type Page } from "@playwright/test";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const web = fileURLToPath(new URL("../../../", import.meta.url));
export const TEMPLATE = join(
  web,
  "../src/twinflow/process/assets/process.template.html",
);
const EXAMPLES = join(web, "../docs/design/process-report");
export const MOCKUPS = join(EXAMPLES, "mockups");

export function example(name: string): Record<string, unknown> {
  return JSON.parse(readFileSync(join(EXAMPLES, name), "utf8")) as Record<
    string,
    unknown
  >;
}

export const results = () => example("example.process-results.json");
export const forecast = () =>
  JSON.parse(
    readFileSync(
      join(web, "../docs/design/workspace-process/example.forecast.json"),
      "utf8",
    ),
  ) as Record<string, any>;

/** The approved example cut down to today, as an Analysis run (API-NEEDS A.1). */
export function analysis(): Record<string, any> {
  const m = results() as Record<string, any>;
  m.request = "analysis";
  m.scenarios = m.scenarios.filter((s: any) => s.kind === "today");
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
      (s: any) => s.scenario === "today",
    );
  return m;
}
export const portfolio = () => example("example.portfolio.json");

export function filledHtml(model: unknown): string {
  const json = JSON.stringify(model)
    .replaceAll("</", "<\\/")
    .replaceAll(" ", "\\u2028")
    .replaceAll(" ", "\\u2029");
  return readFileSync(TEMPLATE, "utf8").replace(
    "/*__TWINFLOW_DATA__*/",
    () => json,
  );
}

export function fillTemplate(model: unknown, name: string): string {
  const out = join(web, "test-results/process", name);
  mkdirSync(dirname(out), { recursive: true });
  writeFileSync(out, filledHtml(model));
  return out;
}

/** Collects console errors and page errors for the test to check at the end. */
export function watchErrors(page: Page): string[] {
  const errors: string[] = [];
  page.on("console", (m) => {
    if (m.type() === "error") errors.push(m.text());
  });
  page.on("pageerror", (e) => errors.push(e.message));
  return errors;
}

/** Opens a model from disk with the network blocked, as the offline file is used. */
export async function openOffline(
  page: Page,
  model: unknown,
  name: string,
  hash = "",
) {
  await page.context().route("**", (route) => {
    const url = route.request().url();
    return url.startsWith("file:") || url.startsWith("data:")
      ? route.continue()
      : route.abort();
  });
  const file = fillTemplate(model, name);
  await page.goto(pathToFileURL(file).href + hash);
  await expect(page.locator(".tf-hero h1")).toBeVisible();
}

export const ORIGIN = "http://twinflow.test";

/** Serves the filled template from a fake origin, as `twinflow process serve` will, with
 *  the two live calls answered by the handlers given. */
export async function openServed(
  page: Page,
  model: unknown,
  api: {
    meta?: unknown;
    run?: (body: unknown) => { status: number; body: unknown };
  },
) {
  const html = filledHtml(model);
  await page.route(`${ORIGIN}/**`, async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname === "/api/process/meta") {
      if (api.meta === undefined)
        return route.fulfill({ status: 404, body: "" });
      return route.fulfill({ json: api.meta });
    }
    if (url.pathname === "/api/process/run" && api.run) {
      const out = api.run(route.request().postDataJSON());
      return route.fulfill({ status: out.status, json: out.body });
    }
    return route.fulfill({ contentType: "text/html", body: html });
  });
  await page.goto(`${ORIGIN}/`);
  await expect(page.locator(".tf-hero h1")).toBeVisible();
}

export async function axe(page: Page, include?: string) {
  let builder = new AxeBuilder({ page }).withTags([
    "wcag2a",
    "wcag2aa",
    "wcag21aa",
    "wcag22aa",
  ]);
  if (include) builder = builder.include(include);
  const result = await builder.analyze();
  return result.violations.map(
    (v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`,
  );
}
