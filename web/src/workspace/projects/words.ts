// The words of the Projects page that are put together from API fields (DESIGN.md
// workspace-process 4.1). Check words themselves ("is not a step", "Did you mean") always
// come from the server; this file only counts, places and joins them. Pure functions.
import type {
  ClientRef,
  Project,
  ProjectFile,
  ProjectIssue,
  ProjectRow,
} from "../api";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]; // prettier-ignore

/** "2026-12-01..." → "Dec 1". The date part only, so no time zone moves it. */
export function day(iso: string): string {
  const [, month, date] = iso.slice(0, 10).split("-").map(Number);
  return `${MONTHS[month - 1]} ${date}`;
}

/** "...T09:14:00" → "9:14 AM". */
export function clock(iso: string): string {
  const [h, m] = iso.slice(11, 16).split(":").map(Number);
  return `${((h + 11) % 12) + 1}:${String(m).padStart(2, "0")} ${h < 12 ? "AM" : "PM"}`;
}

const things = (n: number, what: string) =>
  `${n} ${n === 1 ? "thing" : "things"} ${what}`;

export function issueWhere(issue: ProjectIssue): { file: string; at: string } {
  const at =
    issue.row !== undefined
      ? [`row ${issue.row}`, issue.column ? `column "${issue.column}"` : ""]
          .filter(Boolean)
          .join(" · ")
      : (issue.path ?? "");
  return { file: issue.file, at };
}

/** How a screen reader hears one issue: "file, row, column: what is wrong. How to fix." */
export function issueSentence(issue: ProjectIssue): string {
  const { file, at } = issueWhere(issue);
  const where = [file, ...(at ? at.split(" · ") : [])].join(", ");
  return `${where}: ${issue.words} ${issue.fix}`;
}

/** Problems first, then things to know, in the server's order within each. */
export function sortIssues(issues: ProjectIssue[]): ProjectIssue[] {
  return [
    ...issues.filter((i) => i.level === "problem"),
    ...issues.filter((i) => i.level !== "problem"),
  ];
}

export function checkCount(issues: ProjectIssue[]): {
  lead: string;
  rest: string;
} {
  const problems = issues.filter((i) => i.level === "problem").length;
  const warnings = issues.length - problems;
  if (problems)
    return {
      lead: things(problems, "to fix"),
      rest: ` before you can import.${warnings ? ` ${things(warnings, "to know")}.` : ""}`,
    };
  return {
    lead: "Nothing to fix.",
    rest: warnings
      ? ` ${things(warnings, "to know")}. You can import now.`
      : "",
  };
}

export type Tone = "ok" | "risk" | "late" | "run" | "none";

export function fileCheck(
  file: ProjectFile,
  issues: ProjectIssue[],
  checking = false,
): { tone: Tone; word: string } {
  if (checking) return { tone: "run", word: "Checking" };
  const mine = issues.filter((i) => i.file === file.path);
  const problems = mine.filter((i) => i.level === "problem").length;
  const warnings = mine.length - problems;
  if (file.status === "problem")
    return { tone: "late", word: `${Math.max(problems, 1)} to fix` };
  if (file.status === "warn")
    return { tone: "none", word: `${Math.max(warnings, 1)} to know` };
  return { tone: "ok", word: "OK" };
}

/** The status pill of a project; `long` is the head's "2 things to fix". */
export function rowPill(
  row: Pick<ProjectRow, "status" | "problems">,
  long = false,
): { tone: Tone; word: string } {
  if (row.status === "checking") return { tone: "run", word: "Checking" };
  if (row.status === "empty") return { tone: "none", word: "No files" };
  if (row.status === "needs_fixes" || row.problems > 0)
    return {
      tone: "risk",
      word: long ? things(row.problems, "to fix") : `${row.problems} to fix`,
    };
  if (row.status === "imported") return { tone: "ok", word: "Imported" };
  return { tone: "ok", word: "Ready" };
}

export type ClientGroup = {
  client: ClientRef | null;
  label: string;
  rows: ProjectRow[];
};

/** Projects grouped by the canvas `client`, in first-seen order; "No client" last. */
export function groupByClient(rows: ProjectRow[]): ClientGroup[] {
  const groups = new Map<string, ClientGroup>();
  for (const row of rows) {
    const key = row.client?.id ?? "";
    const group = groups.get(key) ?? {
      client: row.client ?? null,
      label: row.client?.label ?? "No client",
      rows: [],
    };
    group.rows.push(row);
    groups.set(key, group);
  }
  return [...groups.values()].sort(
    (a, b) => Number(a.client === null) - Number(b.client === null),
  );
}

export function rowFacts(row: ProjectRow): string {
  const start = row.state_as_of
    ? `Numbers as of ${day(row.state_as_of)}`
    : "No open work loaded";
  return `${start} · ${row.runs} ${row.runs === 1 ? "run" : "runs"}`;
}

export function headLine(project: Project): string {
  if (!project.imported) {
    const n = project.files.length;
    return `Not imported yet. ${n} ${n === 1 ? "file" : "files"} in the folder.`;
  }
  const { label, at } = project.imported;
  const n = project.changed_since_import;
  const since = n
    ? `${n} ${n === 1 ? "file" : "files"} changed since then.`
    : "Nothing changed since then.";
  return `In use now: ${label}, imported ${day(at)} at ${clock(at)}. ${since}`;
}

/** The label the next import makes, from the one in use ("Setup 3" → "Setup 4"). */
export function nextSetupLabel(project: Project): string {
  const n = Number(/(\d+)\s*$/.exec(project.imported?.label ?? "")?.[1] ?? 0);
  return `Setup ${n + 1}`;
}

/** True when only state and table files changed: an import makes no new setup. */
export function onlyNumbersChanged(project: Project): boolean {
  const changed = project.files.filter((f) => f.changed);
  return (
    !!project.imported &&
    changed.length > 0 &&
    changed.every((f) => f.kind === "state" || f.kind === "table")
  );
}

export type ImportPhase = "idle" | "importing" | "imported" | "failed";
export type ImportBarState = {
  sentence: string;
  hint: string;
  canImport: boolean;
  newRun: boolean;
};

/** The import bar, by project status and what the page is doing (DESIGN.md 4.1). */
export function importBar(
  project: Project,
  phase: ImportPhase,
  failure: ProjectIssue[] = [],
  labelBefore?: string,
): ImportBarState {
  const inUse = project.imported?.label;
  const numbersFor = project.state_as_of ? day(project.state_as_of) : "";
  if (phase === "failed" && failure.length) {
    const first = sortIssues(failure)[0];
    return {
      sentence: first.words,
      hint: first.fix,
      canImport: false,
      newRun: false,
    };
  }
  if (phase === "imported" && inUse) {
    if (labelBefore === inUse)
      return {
        sentence: `New numbers for ${numbersFor}. ${inUse} is unchanged.`,
        hint: "Runs you make now start from these numbers.",
        canImport: false,
        newRun: true,
      };
    return {
      sentence: `Imported as ${inUse}.`,
      hint: labelBefore
        ? `Runs you already made keep ${labelBefore}.`
        : `Runs you make now use ${inUse}.`,
      canImport: false,
      newRun: true,
    };
  }
  if (project.status === "empty" || !project.files.length)
    return {
      sentence: "Drop a folder to start.",
      hint: "The check runs as soon as the files are in.",
      canImport: false,
      newRun: false,
    };
  if (project.status === "checking")
    return {
      sentence: "Checking the files.",
      hint: "Import opens when the check is done.",
      canImport: false,
      newRun: false,
    };
  if (
    project.status === "imported" &&
    !project.changed_since_import &&
    inUse &&
    phase === "idle"
  )
    return {
      sentence: `Imported as ${inUse}.`,
      hint: `Runs you make now use ${inUse}.`,
      canImport: false,
      newRun: true,
    };
  const hint = onlyNumbersChanged(project)
    ? `New numbers for ${numbersFor}. ${inUse} is unchanged.`
    : inUse
      ? `Import makes ${nextSetupLabel(project)}. Runs you already made keep ${inUse}.`
      : `Import makes ${nextSetupLabel(project)}.`;
  if (phase === "importing")
    return { sentence: "Importing.", hint, canImport: false, newRun: false };
  if (project.problems > 0)
    return {
      sentence:
        `Fix ${things(project.problems, "")}`.replace(/ $/, "") +
        ", then import.",
      hint,
      canImport: false,
      newRun: false,
    };
  return { sentence: "Ready to import.", hint, canImport: true, newRun: false };
}
