// W3: the words of the Projects page that the page puts together from the API fields.
import { describe, expect, it } from "vitest";
import ws from "../../../../docs/design/workspace-process/example.workspace.json";
import type { Project, ProjectIssue, ProjectRow } from "../api";
import {
  checkCount,
  fileCheck,
  groupByClient,
  headLine,
  importBar,
  issueSentence,
  issueWhere,
  rowPill,
} from "./words";

const project = (over: Partial<Project> = {}): Project =>
  ({
    ...ws.projects[0],
    ...ws.project,
    unit: "order",
    units: "orders",
    imported: {
      config_version: "c3",
      label: "Setup 3",
      at: "2026-12-01T09:14:00",
      scenario_id: "s3",
    },
    changed_since_import: 5,
    next_setup: "Setup 4",
    files: ws.project.files.map((f) => ({ size: 1, ...f })),
    whatifs: [],
    key_numbers: [],
    suggested: { runs: 30, seed: 7, horizon_days: 60, seconds_per_run: 1 },
    ...over,
  }) as Project;

const [tableIssue, dateIssue, yamlIssue] = ws.project.issues as ProjectIssue[];

describe("issue rows", () => {
  it("say where: file, row and column for a table", () => {
    expect(issueWhere(tableIssue)).toEqual({
      file: "data/open-jobs.xlsx",
      at: 'row 7 · column "step"',
    });
  });
  it("say where: file and the dotted path for a YAML file", () => {
    expect(issueWhere(yamlIssue)).toEqual({
      file: "twin.yaml",
      at: "resources.engineer.rate",
    });
  });
  it("say where: just the file when there is nothing more", () => {
    expect(
      issueWhere({ ...dateIssue, row: undefined, column: undefined }),
    ).toEqual({
      file: "data/calendar-exceptions.csv",
      at: "",
    });
  });
  it("read as one sentence: where, what is wrong, how to fix", () => {
    expect(issueSentence(tableIssue)).toBe(
      'data/open-jobs.xlsx, row 7, column "step": "Post payment" is not a step in this process. Did you mean "Post the payment"? Change the cell and replace the file.',
    );
  });
});

describe("check count line", () => {
  it("counts things to fix and things to know", () => {
    expect(checkCount(ws.project.issues as ProjectIssue[])).toEqual({
      lead: "2 things to fix",
      rest: " before you can import. 1 thing to know.",
    });
  });
  it("is singular for one", () => {
    expect(checkCount([tableIssue])).toEqual({
      lead: "1 thing to fix",
      rest: " before you can import.",
    });
  });
  it("says so when there is nothing to fix", () => {
    expect(checkCount([yamlIssue, yamlIssue])).toEqual({
      lead: "Nothing to fix.",
      rest: " 2 things to know. You can import now.",
    });
    expect(checkCount([])).toEqual({ lead: "Nothing to fix.", rest: "" });
  });
});

describe("file check pill", () => {
  const issues = ws.project.issues as ProjectIssue[];
  it.each([
    ["process.json", "ok", "OK"],
    ["twin.yaml", "none", "1 to know"],
    ["data/open-jobs.xlsx", "late", "1 to fix"],
  ])("%s → %s %s", (path, tone, word) => {
    const file = project().files.find((f) => f.path === path)!;
    expect(fileCheck(file, issues)).toEqual({ tone, word });
  });
  it("shows Checking while the server checks", () => {
    const file = project().files[0];
    expect(fileCheck(file, [], true)).toEqual({
      tone: "run",
      word: "Checking",
    });
  });
});

describe("project list and head", () => {
  it("pills: to fix, ready, imported, checking", () => {
    const row = ws.projects[0] as ProjectRow;
    expect(rowPill(row)).toEqual({ tone: "risk", word: "2 to fix" });
    expect(rowPill(row, true)).toEqual({
      tone: "risk",
      word: "2 things to fix",
    });
    expect(rowPill({ ...row, status: "ready", problems: 0 })).toEqual({
      tone: "ok",
      word: "Ready",
    });
    expect(rowPill({ ...row, status: "imported", problems: 0 })).toEqual({
      tone: "ok",
      word: "Imported",
    });
    expect(rowPill({ ...row, status: "checking" })).toEqual({
      tone: "run",
      word: "Checking",
    });
  });

  it("groups by client, with No client last", () => {
    const rows = [
      { ...ws.projects[0], client: { id: "acme", label: "Acme" } },
      { ...ws.projects[1], client: null },
      { ...ws.projects[2], client: { id: "acme", label: "Acme" } },
    ] as ProjectRow[];
    const groups = groupByClient(rows);
    expect(groups.map((g) => [g.label, g.rows.length])).toEqual([
      ["Acme", 2],
      ["No client", 1],
    ]);
    expect(groups[1].client).toBeNull();
  });

  it("head line: setup in use, when, files changed", () => {
    expect(headLine(project())).toBe(
      "In use now: Setup 3, imported Dec 1 at 9:14 AM. 5 files changed since then.",
    );
    expect(headLine(project({ changed_since_import: 1 }))).toBe(
      "In use now: Setup 3, imported Dec 1 at 9:14 AM. 1 file changed since then.",
    );
    expect(headLine(project({ changed_since_import: 0 }))).toBe(
      "In use now: Setup 3, imported Dec 1 at 9:14 AM. Nothing changed since then.",
    );
    expect(headLine(project({ imported: null }))).toBe(
      "Not imported yet. 10 files in the folder.",
    );
  });
});

describe("import bar state table (DESIGN 4.1)", () => {
  const ready = project({ status: "ready", problems: 0 });
  const onlyNumbers = project({
    status: "ready",
    problems: 0,
    files: project().files.map((f) => ({
      ...f,
      changed: f.kind === "state" || f.kind === "table",
    })),
  });
  const setupChanged = project({
    status: "ready",
    problems: 0,
    files: project().files.map((f) => ({ ...f, changed: f.kind === "config" })),
  });
  it.each([
    [
      "things to fix",
      { ...setupChanged, status: "needs_fixes", problems: 2 },
      "idle",
      {
        sentence: "Fix 2 things, then import.",
        hint: "Import makes Setup 4. Runs you already made keep Setup 3.",
        canImport: false,
        newRun: false,
      },
    ],
    [
      "one thing to fix",
      { ...setupChanged, status: "needs_fixes", problems: 1 },
      "idle",
      {
        sentence: "Fix 1 thing, then import.",
        hint: "Import makes Setup 4. Runs you already made keep Setup 3.",
        canImport: false,
        newRun: false,
      },
    ],
    [
      "things to fix, only numbers changed",
      project(),
      "idle",
      {
        sentence: "Fix 2 things, then import.",
        hint: "New numbers for Dec 1. Setup 3 is unchanged.",
        canImport: false,
        newRun: false,
      },
    ],
    [
      "clean, setup changed",
      setupChanged,
      "idle",
      {
        sentence: "Ready to import.",
        hint: "Import makes Setup 4. Runs you already made keep Setup 3.",
        canImport: true,
        newRun: false,
      },
    ],
    [
      "clean, only numbers changed",
      onlyNumbers,
      "idle",
      {
        sentence: "Ready to import.",
        hint: "New numbers for Dec 1. Setup 3 is unchanged.",
        canImport: true,
        newRun: false,
      },
    ],
    [
      "clean, never imported",
      project({
        status: "ready",
        problems: 0,
        imported: null,
        next_setup: "Setup 1",
      }),
      "idle",
      {
        sentence: "Ready to import.",
        hint: "Import makes Setup 1.",
        canImport: true,
        newRun: false,
      },
    ],
    [
      "the next setup label is the server's (setups saved in the editor count)",
      { ...setupChanged, next_setup: "Setup 6" },
      "idle",
      {
        sentence: "Ready to import.",
        hint: "Import makes Setup 6. Runs you already made keep Setup 3.",
        canImport: true,
        newRun: false,
      },
    ],
    [
      "checking",
      project({ status: "checking" }),
      "idle",
      {
        sentence: "Checking the files.",
        hint: "Import opens when the check is done.",
        canImport: false,
        newRun: false,
      },
    ],
    [
      "importing",
      setupChanged,
      "importing",
      {
        sentence: "Importing.",
        hint: "Import makes Setup 4. Runs you already made keep Setup 3.",
        canImport: false,
        newRun: false,
      },
    ],
    [
      "imported, nothing changed since",
      project({ status: "imported", problems: 0, changed_since_import: 0 }),
      "idle",
      {
        sentence: "Imported as Setup 3.",
        hint: "Runs you make now use Setup 3.",
        canImport: false,
        newRun: true,
      },
    ],
    [
      "empty",
      project({ status: "empty", files: [] }),
      "idle",
      {
        sentence: "Drop a folder to start.",
        hint: "The check runs as soon as the files are in.",
        canImport: false,
        newRun: false,
      },
    ],
  ] as const)("%s", (_name, p, phase, expected) => {
    expect(importBar(p, phase)).toEqual(expected);
  });

  it("failed: the first problem and its fix; files untouched", () => {
    expect(importBar(ready, "failed", [tableIssue])).toEqual({
      sentence: tableIssue.words,
      hint: tableIssue.fix,
      canImport: false,
      newRun: false,
    });
  });

  it("imported with only new numbers says the setup is unchanged", () => {
    const after = project({
      status: "imported",
      problems: 0,
      changed_since_import: 0,
    });
    expect(importBar(after, "imported", [], "Setup 3")).toEqual({
      sentence: "New numbers for Dec 1. Setup 3 is unchanged.",
      hint: "Runs you make now start from these numbers.",
      canImport: false,
      newRun: true,
    });
    expect(importBar(after, "imported", [], "Setup 2")).toEqual({
      sentence: "Imported as Setup 3.",
      hint: "Runs you already made keep Setup 2.",
      canImport: false,
      newRun: true,
    });
  });
});
