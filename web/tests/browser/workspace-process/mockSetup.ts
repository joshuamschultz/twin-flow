// A mocked setup editor service (API-NEEDS B.6) for the setup*.spec.ts browser tests.
// It starts from the `setup` of example.workspace.json with no draft, keeps form edits,
// file texts and table replaces in memory, and answers like src/twinflow/application/
// process_setup.py: a GET gives the draft, PUT always answers 200 with problems in
// `issues`, save is 409 on problems or when a newer setup was saved.
import type { Route } from "@playwright/test";
import { showValue, unitSuffix } from "../../../src/workspace/setup/parse";
import { exampleProject, readExample } from "./mockApi";

type Json = { [key: string]: any };

export const SPRING = "acme-spring-routing";

/** The spring project, for mockWorkspace's `projects` (back links, file replaces). */
export function springProject(): Json {
  return {
    ...exampleProject(),
    id: SPRING,
    label: "Acme · Spring production",
    imported: {
      config_version: "c3",
      label: "Setup 3",
      at: "2026-11-30T15:40:00",
      scenario_id: "sc-spring-3",
    },
  };
}

const json = (route: Route, body: unknown, status = 200) =>
  route.fulfill({
    status,
    contentType: "application/json",
    body: JSON.stringify(body),
  });

const words = (value: unknown, unit: string) =>
  Array.isArray(value)
    ? value.map((v) => showValue(v, unit)).join("-")
    : showValue(value, unit);

export type SetupMock = {
  edits: Map<string, unknown>;
  /** The draft holds a file text the form cannot read: the line it names. */
  badLine: number | null;
  /** Another person saves Setup 4 before ours. */
  newer: boolean;
  versions: Json[];
  saves: Json[];
  puts: Json[];
  /** A file text the form cannot read, kept as typed. */
  fileText?: string;
  /** Another person saves Setup 4 now. */
  saveNewer: () => void;
  handle: (route: Route, method: string, path: string) => Promise<boolean>;
};

/** The setup in use: the example with its draft taken out. */
function baseSetup(): Json {
  const setup = readExample("workspace").setup;
  for (const group of setup.groups)
    for (const item of group.items)
      for (const field of item.fields) {
        if ("was" in field) field.value = field.was;
        delete field.was;
        delete field.problem;
      }
  for (const step of setup.steps)
    if (step.who_was) {
      step.who = step.who_was;
      delete step.who_was;
    }
  return setup;
}

export function mockSetup(): SetupMock {
  const base = baseSetup();
  const example = readExample("workspace").setup;
  const mock: SetupMock = {
    edits: new Map(),
    badLine: null,
    newer: false,
    versions: example.versions.map((v: Json) => ({ ...v })),
    saves: [],
    puts: [],
    handle: async () => false,
    saveNewer: () => undefined,
  };
  const fields = (): Json[] =>
    base.groups.flatMap((g: Json) =>
      g.items.flatMap((i: Json) =>
        i.fields.map((f: Json) => ({ ...f, item: i.label })),
      ),
    );
  /** The file text: one `path: value` line per field, the way the fake writes it. */
  const text = (values: (f: Json) => unknown) =>
    [
      "canvas: process.json",
      ...fields().map((f) => `${f.path}: ${JSON.stringify(values(f))}`),
    ].join("\n");
  const lineOf = (path: string) =>
    2 + fields().findIndex((f: Json) => f.path === path);
  const current = () => mock.versions.find((v) => v.current);

  const model = (): Json => {
    const setup = JSON.parse(JSON.stringify(base));
    const diff: Json[] = [];
    const issues: Json[] = [];
    const marks: Json[] = [];
    for (const group of setup.groups)
      for (const item of group.items)
        for (const field of item.fields) {
          if (!mock.edits.has(field.path)) continue;
          const value = mock.edits.get(field.path);
          const line = lineOf(field.path);
          const bad =
            field.unit === "share" && typeof value === "number" && value > 1;
          field.was = field.value;
          field.value = value;
          marks.push({ line: line, sign: bad ? "!" : "+" });
          diff.push({
            path: field.path,
            group: item.label,
            words: `${field.label}: ${words(field.was, field.unit)} → ${words(value, field.unit)}${unitSuffix(field.unit) ? ` ${unitSuffix(field.unit)}` : ""}`,
            file: "twin.yaml",
            line,
            ...(bad ? { problem: true } : {}),
          });
          if (bad) {
            field.problem =
              "The share of the week must be between 0% and 100%.";
            issues.push({
              level: "problem",
              group: item.label,
              file: "twin.yaml",
              line,
              path: field.path,
              words: field.problem,
              fix: `You typed ${showValue(value, "share")}. Did you mean 100%?`,
            });
          }
        }
    for (const step of setup.steps) {
      const path = `steps[${step.id}].who`;
      step.can_use = fields()
        .map((f) => f.item)
        .filter((v, i, all) => all.indexOf(v) === i)
        .map((label) => {
          const item = setup.groups
            .flatMap((g: Json) => g.items)
            .find((i: Json) => i.label === label);
          return { id: item.id, label, kind: item.kind };
        });
      if (!mock.edits.has(path)) continue;
      const pick = step.can_use.find(
        (c: Json) => c.id === mock.edits.get(path),
      );
      step.who_was = step.who;
      step.who = pick.label;
      diff.push({
        path,
        group: step.label,
        words: `Done by: ${step.who_was} → ${step.who}`,
        file: "twin.yaml",
        line: 1,
      });
    }
    if (mock.badLine)
      issues.push({
        level: "problem",
        group: "Files",
        file: "twin.yaml",
        line: mock.badLine,
        path: "twin.yaml",
        words: `twin.yaml cannot be read: line ${mock.badLine} has no value.`,
        fix: "Fix the line it names, or undo the change.",
      });
    const parse_ok = !mock.badLine;
    const has_draft = mock.edits.size > 0 || !parse_ok;
    const newest = current()!;
    return {
      project: {
        id: SPRING,
        label: "Acme · Spring production",
        unit: "work order",
      },
      based_on: { ...newest },
      next_label: `Setup ${mock.versions.length + 1}`,
      has_draft,
      parse_ok,
      groups: parse_ok ? setup.groups : [],
      steps: parse_ok ? setup.steps : [],
      steps_total: setup.steps_total,
      settings: [
        { path: "settings.runs", label: "Test runs", value: 30, unit: "count" },
      ],
      tables: setup.tables,
      diff: has_draft ? diff : [],
      issues,
      files: [
        {
          path: "twin.yaml",
          text:
            mock.fileText ??
            text((f) =>
              mock.edits.has(f.path) ? mock.edits.get(f.path) : f.value,
            ),
          marks: has_draft ? marks : [],
        },
        {
          path: "process-defaults.yaml",
          text: "staff:\n  hours_per_week: 40",
          marks: [],
        },
      ],
    };
  };

  /** Read a whole twin.yaml text back into edits, as the file view sends it. */
  const readText = (body: string) => {
    mock.fileText = body;
    mock.badLine = null;
    const lines = body.split("\n");
    for (const [at, line] of lines.entries()) {
      if (!line.trim() || line.startsWith("canvas:")) continue;
      const m = /^(\S+): (.+)$/.exec(line);
      if (!m) {
        mock.badLine = at + 1;
        return;
      }
      const field = fields().find((f) => f.path === m[1]);
      if (!field) continue;
      let value: unknown;
      try {
        value = JSON.parse(m[2]);
      } catch {
        mock.badLine = at + 1;
        return;
      }
      if (JSON.stringify(value) !== JSON.stringify(field.value))
        mock.edits.set(field.path, value);
      else mock.edits.delete(field.path);
    }
    mock.fileText = undefined;
  };

  mock.handle = async (route, method, path) => {
    const prefix = `/projects/${SPRING}`;
    if (method === "PUT" && path === `${prefix}/files/data/labor.csv`) {
      // The people list is setup (D-191): the draft shows its numbers change.
      mock.edits.set("lanes[order_desk].people", 2);
      return false; // mockWorkspace keeps the file and answers with the project
    }
    if (!path.startsWith(`${prefix}/setup`)) return false;
    const rest = path.slice(prefix.length);
    const body = route.request().postDataJSON?.() as Json | null;
    if (method === "GET" && rest === "/setup") {
      await json(route, model());
      return true;
    }
    if (method === "PUT" && rest === "/setup/draft") {
      mock.puts.push(body ?? {});
      for (const p of body?.undo ?? []) mock.edits.delete(p);
      for (const c of body?.changes ?? []) mock.edits.set(c.path, c.value);
      for (const a of body?.add ?? []) mock.edits.set(`resources[${a.id}]`, a);
      if (body?.files?.["twin.yaml"] !== undefined)
        readText(body.files["twin.yaml"]);
      await json(route, model());
      return true;
    }
    if (method === "DELETE" && rest === "/setup/draft") {
      mock.edits.clear();
      mock.badLine = null;
      await json(route, model());
      return true;
    }
    if (method === "GET" && rest === "/setup/versions") {
      await json(route, mock.versions);
      return true;
    }
    let m: RegExpExecArray | null;
    if (
      method === "GET" &&
      (m = /^\/setup\/versions\/([^/]+)\/diff$/.exec(rest))
    ) {
      const version = decodeURIComponent(m[1]);
      await json(route, [
        {
          path: "lanes[setter].rate",
          group: "Coiler setters",
          words:
            version === "c4"
              ? "Cost per hour: $34 → $36"
              : "Cost per hour: $31 → $34",
          file: "twin.yaml",
          line: 3,
        },
      ]);
      return true;
    }
    if (method === "POST" && /^\/setup\/draft\/from\/[^/]+$/.test(rest)) {
      mock.edits.clear();
      mock.edits.set("lanes[setter].rate", 31);
      await json(route, model());
      return true;
    }
    if (method === "POST" && rest === "/setup/save") {
      mock.saves.push(body ?? {});
      const draft = model();
      if (body?.based_on !== current()!.version) {
        await json(
          route,
          {
            detail:
              "Setup 4 was saved by another person. See what changed, then keep or drop your changes.",
          },
          409,
        );
        return true;
      }
      const problems = draft.issues.filter((i: Json) => i.level === "problem");
      if (problems.length) {
        await json(
          route,
          {
            detail: "Fix the problems in the draft first, then save.",
            issues: problems,
          },
          409,
        );
        return true;
      }
      const n = mock.versions.length + 1;
      for (const v of mock.versions) delete v.current;
      mock.versions.unshift({
        version: `c${n}`,
        label: `Setup ${n}`,
        saved_at: `2026-12-01T1${n}:00:00`,
        note: body?.note ?? "",
        runs: 0,
        current: true,
      });
      for (const [p, value] of mock.edits)
        for (const f of base.groups.flatMap((g: Json) =>
          g.items.flatMap((i: Json) => i.fields),
        ))
          if (f.path === p) f.value = value;
      mock.edits.clear();
      await json(route, {
        ...springProject(),
        imported: {
          config_version: `c${n}`,
          label: `Setup ${n}`,
          at: "2026-12-01T11:00:00",
          scenario_id: null,
        },
        next_setup: `Setup ${n + 1}`,
      });
      return true;
    }
    return false;
  };

  mock.saveNewer = () => {
    mock.newer = true;
    for (const v of mock.versions) delete v.current;
    mock.versions.unshift({
      version: "c4",
      label: "Setup 4",
      saved_at: "2026-12-01T10:00:00",
      note: "Pay rise",
      runs: 0,
      current: true,
    });
  };
  return mock;
}
