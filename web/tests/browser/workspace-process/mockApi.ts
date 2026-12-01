// A mocked workspace service for the workspace-process browser specs (BUILD-PLAN W2..W4).
// It serves the two example JSON files from docs/design/workspace-process/ through
// page.route, keeps uploads and replaced files in memory, and re-runs a tiny "check" after
// each change, so a spec can upload, replace and re-check without the Python service.
// Other builders: call `mockWorkspace(page)` and add routes with `extra`.
import type { Page, Route } from "@playwright/test";
import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const DOCS = fileURLToPath(
  new URL("../../../../docs/design/workspace-process/", import.meta.url),
);
// The fixtures are loose JSON on purpose: specs reach into them freely.
type Json = { [key: string]: any };

const FIXTURES = fileURLToPath(new URL("./fixtures/", import.meta.url));
/** Chromium leaves file bytes out of a recorded multipart body; read the fixture instead. */
const fixtureText = (path: string) =>
  existsSync(FIXTURES + path) ? readFileSync(FIXTURES + path, "utf8") : "";

export const readExample = (name: "workspace" | "forecast"): Json =>
  JSON.parse(readFileSync(`${DOCS}example.${name}.json`, "utf8")) as Json;

export const ACME = { id: "acme", label: "Acme" };

/** ProjectRow[] from the example, with the client the canvas gives (API-NEEDS B.7). */
export function projectRows(): Json[] {
  return readExample("workspace").projects.map((row: Json) => ({
    ...row,
    client: ACME,
  }));
}

/** The open project of the example, filled to the full `Project` type of API-NEEDS B.1. */
export function exampleProject(): Json {
  const ws = readExample("workspace");
  const row = ws.projects.find((p: Json) => p.id === ws.project.id);
  const project = ws.project;
  return {
    ...row,
    ...project,
    client: ACME,
    unit: "order",
    units: "orders",
    imported: {
      ...project.imported,
      label: "Setup 3",
      scenario_id: "sc-acme-blanket-3",
    },
    changed_since_import: 5,
    next_setup: "Setup 4",
    files: project.files.map((f: Json) => ({ size: 1200, ...f })),
    issues: project.issues.map((issue: Json, n: number) =>
      n === 0
        ? {
            ...issue,
            peek: {
              columns: ["job_id", "step", "left_hours", "due_date", "won"],
              rows: [
                {
                  row: 6,
                  cells: [
                    "BO-1048",
                    "Maker sends a price",
                    "6.2",
                    "2027-01-22",
                    "",
                  ],
                },
                {
                  row: 7,
                  cells: [
                    "BO-1044",
                    "Post payment",
                    "2.6",
                    "2026-12-22",
                    "yes",
                  ],
                },
              ],
              bad_column: "step",
            },
          }
        : issue,
    ),
    whatifs: project.whatifs.map((w: Json) => ({
      file: `whatifs/${w.id}.yaml`,
      ...w,
    })),
    suggested: { runs: 30, seed: 7, horizon_days: 60, seconds_per_run: 1.3 },
  };
}

function kindOf(path: string): string {
  const name = path.split("/").pop() ?? path;
  if (path.startsWith("data/")) return "table";
  if (path.startsWith("whatifs/")) return "whatif";
  if (name === "process.json") return "canvas";
  if (name.startsWith("state")) return "state";
  if (/\.ya?ml$/.test(name)) return "config";
  return "other";
}

/** The tiny check: a table that names the step "Post payment" is a problem. */
function check(project: Json, texts: Map<string, string>) {
  const issues: Json[] = [];
  for (const file of project.files as Json[]) {
    const text = texts.get(file.path) ?? "";
    const lines = text.split(/\r?\n/);
    const at = lines.findIndex((line) => line.includes("Post payment"));
    if (file.kind === "table" && at > 0) {
      issues.push({
        level: "problem",
        file: file.path,
        row: at + 1,
        column: "step",
        words: '"Post payment" is not a step in this process.',
        fix: 'Did you mean "Post the payment"? Change the cell and replace the file.',
      });
      file.status = "problem";
    } else file.status = "ok";
  }
  project.issues = issues;
  project.problems = issues.length;
  project.warnings = 0;
  project.status = issues.length ? "needs_fixes" : "ready";
}

type Part = { name: string; filename?: string; body: string };
function multipart(body: Buffer, contentType: string): Part[] {
  const boundary = /boundary=(.+)$/.exec(contentType)?.[1];
  if (!boundary) return [];
  return body
    .toString("latin1")
    .split(`--${boundary}`)
    .slice(1, -1)
    .map((chunk) => {
      const [head, ...rest] = chunk.replace(/^\r\n/, "").split("\r\n\r\n");
      return {
        name: /name="([^"]*)"/.exec(head)?.[1] ?? "",
        filename: /filename="([^"]*)"/.exec(head)?.[1],
        body: rest.join("\r\n\r\n").replace(/\r\n$/, ""),
      };
    });
}

export type MockState = {
  rows: Json[];
  projects: Map<string, Json>;
  texts: Map<string, Map<string, string>>;
  calls: { method: string; path: string }[];
};

const json = (route: Route, body: unknown, status = 200) =>
  route.fulfill({
    status,
    contentType: "application/json",
    body: JSON.stringify(body),
  });

/** Serve /api/** from memory. `extra` runs first; return true when it handled the call. */
export async function mockWorkspace(
  page: Page,
  options: {
    rows?: Json[];
    projects?: Json[];
    extra?: (route: Route, method: string, path: string) => Promise<boolean>;
  } = {},
): Promise<MockState> {
  const state: MockState = {
    rows: options.rows ?? projectRows(),
    projects: new Map(
      (options.projects ?? [exampleProject()]).map((p) => [p.id, p]),
    ),
    texts: new Map(),
    calls: [],
  };
  const ws = readExample("workspace");
  const syncRow = (project: Json) => {
    const row = Object.fromEntries(
      [
        "id",
        "label",
        "client",
        "process_type",
        "status",
        "problems",
        "warnings",
        "state_as_of",
        "runs",
        "last_run",
      ].map((k) => [k, project[k]]),
    );
    row.files = project.files.length;
    const at = state.rows.findIndex((r) => r.id === project.id);
    if (at < 0) state.rows.unshift(row);
    else state.rows[at] = row;
  };
  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const method = request.method();
    const path = url.pathname.replace(/^\/api\/workspace/, "");
    state.calls.push({ method, path });
    if (options.extra && (await options.extra(route, method, path))) return;
    let m: RegExpExecArray | null;
    if (method === "GET" && path === "/projects")
      return json(route, state.rows);
    if (method === "GET" && path === "/clients")
      return json(route, [{ ...ACME, projects: 7 }]);
    if (method === "POST" && path === "/projects") {
      const parts = multipart(
        request.postDataBuffer() ?? Buffer.from(""),
        request.headers()["content-type"] ?? "",
      );
      const archive = parts.find((p) => p.name === "archive");
      // A zip: the mock does not unzip; it stands for a folder with a setup and a map.
      const paths = archive
        ? ["zipped/twin.yaml", "zipped/process.json"]
        : parts.filter((p) => p.name === "paths").map((p) => p.body);
      const files = archive
        ? paths.map((path) => ({ name: "files", body: path }))
        : parts.filter((p) => p.name === "files");
      const name = parts.find((p) => p.name === "name")?.body || "";
      const root = paths[0]?.split("/")[0] ?? "project";
      const strip = (p: string) =>
        paths.every((q) => q.startsWith(`${root}/`))
          ? p.slice(root.length + 1)
          : p;
      const texts = new Map<string, string>();
      const project: Json = {
        id: `uploaded-${state.projects.size}`,
        label: name || root,
        client: null,
        process_type: "Front office",
        unit: "order",
        units: "orders",
        imported: null,
        changed_since_import: 0,
        next_setup: "Setup 1",
        state_as_of: "2026-12-01",
        runs: 0,
        last_run: null,
        files: paths.map((p, i) => {
          const body = files[i]?.body || fixtureText(p);
          texts.set(strip(p), body);
          return {
            path: strip(p),
            kind: kindOf(strip(p)),
            status: "ok",
            facts: `${body.split("\n").filter(Boolean).length} lines`,
            changed: false,
            size: body.length,
          };
        }),
        states: [],
        whatifs: [],
        key_numbers: [],
        suggested: ws.project.suggested ?? {
          runs: 30,
          seed: 7,
          horizon_days: 60,
          seconds_per_run: 1,
        },
      };
      check(project, texts);
      state.texts.set(project.id, texts);
      state.projects.set(project.id, project);
      syncRow(project);
      return json(route, project, 201);
    }
    if ((m = /^\/projects\/([^/]+)$/.exec(path)) && method === "GET") {
      const project = state.projects.get(decodeURIComponent(m[1]));
      return project
        ? json(route, project)
        : json(route, { detail: "There is no project with that name." }, 404);
    }
    if ((m = /^\/projects\/([^/]+)\/files\/(.+)$/.exec(path))) {
      const project = state.projects.get(decodeURIComponent(m[1]));
      const file = decodeURIComponent(m[2]);
      if (!project) return json(route, { detail: "No project." }, 404);
      if (method === "GET")
        return json(route, {
          kind: kindOf(file),
          columns: ["job_id", "step", "left_hours"],
          rows: [
            ["BO-1048", "Maker sends a price", 6.2],
            ["BO-1044", "Post payment", 2.6],
          ],
          total_rows: 9,
          text: /\.(ya?ml|json)$/.test(file)
            ? (state.texts.get(project.id)?.get(file) ?? "process: blanket")
            : undefined,
        });
      if (method === "PUT") {
        const text = request.postData() ?? "";
        const texts = state.texts.get(project.id) ?? new Map();
        texts.set(file, text);
        state.texts.set(project.id, texts);
        const old = (project.files as Json[]).find((f) => f.path === file);
        const entry = {
          path: file,
          kind: kindOf(file),
          status: "ok",
          facts: text
            ? `${text.split("\n").filter(Boolean).length - 1} rows`
            : "New file",
          changed: true,
          size: text.length,
        };
        if (old) Object.assign(old, entry);
        else project.files.push(entry);
        project.changed_since_import = (project.files as Json[]).filter(
          (f) => f.changed,
        ).length;
        check(project, texts);
        syncRow(project);
        return json(route, project);
      }
    }
    if ((m = /^\/projects\/([^/]+)\/import$/.exec(path)) && method === "POST") {
      const project = state.projects.get(decodeURIComponent(m[1]));
      if (!project) return json(route, { detail: "No project." }, 404);
      if (project.problems)
        return json(
          route,
          { detail: "Fix first.", issues: project.issues },
          409,
        );
      const n = Number(/(\d+)$/.exec(project.imported?.label ?? "")?.[1] ?? 0);
      project.imported = {
        config_version: `c${n + 1}`,
        label: `Setup ${n + 1}`,
        at: "2026-12-01T11:00:00",
        scenario_id: `sc-${project.id}-${n + 1}`,
      };
      project.status = "imported";
      project.next_setup = `Setup ${n + 2}`;
      project.changed_since_import = 0;
      for (const f of project.files as Json[]) f.changed = false;
      syncRow(project);
      return json(route, project);
    }
    if (method === "GET" && path === "/jobs") return json(route, ws.runs);
    if (method === "GET") return json(route, []);
    return json(route, {});
  });
  return state;
}

const REPORT = fileURLToPath(
  new URL("../../../../docs/design/process-report/", import.meta.url),
);

/** The served portfolio: the CLI file plus the client block on each row (API-NEEDS B.7). */
export function servedPortfolio(): Json {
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
