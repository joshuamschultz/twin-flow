// The setup editor's pure parts (DESIGN.md workspace-process 4.6, API-NEEDS B.6).
// `normalizeSetup` takes what the service (or the design example) sends and gives one
// `SetupModel` shape; the rest decide how fields, cards, file lines and the save look.
// No field list lives here: every label, unit and value comes from the model.
import type { Field, Issue, SetupKind, SetupModel } from "../api";
import { parseValue } from "./parse";

type Json = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any

export type FieldState = "plain" | "changed" | "problem" | "locked";

/** Locked beats a problem beats a change. */
export function fieldState(field: Field): FieldState {
  if (field.locked) return "locked";
  if (field.problem) return "problem";
  if (field.was !== undefined && field.was !== null) return "changed";
  return "plain";
}

/** The card's left edge: orange with a problem, azure with a change (locked fields too:
 *  a replaced table changes them). */
export function cardState(fields: Field[]): "" | "touched" | "broken" {
  if (fields.some((f) => fieldState(f) === "problem")) return "broken";
  if (fields.some(hasWas)) return "touched";
  return "";
}

export const hasWas = (field: Field) =>
  field.was !== undefined && field.was !== null;

/** "3 steps" → "Does 3 steps"; the service may send either. */
export const usedBy = (words: string) =>
  /^does /i.test(words) ? words : `Does ${words}`;

/** The kinds each group can add, when the service does not say. */
const ADDS: Record<string, SetupKind[]> = {
  roles: ["staff"],
  machines: ["machine"],
  helpers: ["agent", "outsourced", "overseas", "system"],
};

const asShare = (value: unknown) => {
  if (typeof value === "number") return value;
  const parsed = parseValue(String(value ?? ""), "share");
  return parsed.ok ? parsed.value : 0;
};

const choice = (c: unknown) =>
  typeof c === "string"
    ? { id: c, label: c }
    : (c as { id: string; label: string });

/** Every item the model names, by label: the roles, machines and helpers. */
function items(groups: Json[]) {
  return groups.flatMap((g) =>
    (g.items ?? []).map((i: Json) => ({
      id: String(i.id),
      label: String(i.label),
      kind: String(i.kind),
      group: String(g.id),
    })),
  );
}

/** The example's `yaml.lines` ([sign, text]) → a file with marks, as the service sends. */
function fileFromLines(file: string, lines: [string, string][]) {
  const text: string[] = [];
  const marks: SetupModel["files"][number]["marks"] = [];
  for (const [sign, line] of lines) {
    if (sign === "-") {
      marks.push({ line: text.length, sign: "-", text: line });
      continue;
    }
    text.push(line);
    if (sign === "+" || sign === "!") marks.push({ line: text.length, sign });
  }
  return { path: file, text: text.join("\n"), marks };
}

/** What the service or the example sends → one `SetupModel`. Differences are listed in
 *  the report: plain choice words, `fpy` as "96%", `yaml.lines` in place of `files`,
 *  `used_by` without "Does", no `can_add` or `can_use`, `based_on.runs` only in `versions`. */
export function normalizeSetup(raw: Json): SetupModel {
  const groups: Json[] = raw.groups ?? [];
  const all = items(groups);
  const roles = all.filter((i) => i.group === "roles");
  const versions: Json[] = raw.versions ?? [];
  const runs =
    raw.based_on?.runs ??
    versions.find((v) => v.version === raw.based_on?.version)?.runs ??
    0;
  return {
    ...(raw as SetupModel),
    based_on: { ...raw.based_on, runs },
    has_draft: raw.has_draft ?? (raw.diff ?? []).length > 0,
    parse_ok: raw.parse_ok ?? true,
    groups: groups.map((g) => ({
      ...g,
      can_add: g.can_add ?? ADDS[g.id] ?? [],
      items: (g.items ?? []).map((item: Json) => ({
        ...item,
        fields: (item.fields ?? []).map((f: Json) =>
          f.unit === "choice" || f.choices
            ? {
                ...f,
                choices: (f.choices ?? roles.map((r) => r.label)).map(choice),
              }
            : f,
        ),
      })),
    })) as SetupModel["groups"],
    steps: (raw.steps ?? []).map((s: Json) => ({
      ...s,
      fpy: asShare(s.fpy),
      can_use:
        s.can_use ?? all.map(({ id, label, kind }) => ({ id, label, kind })),
    })),
    settings: raw.settings ?? [],
    tables: raw.tables ?? [],
    diff: raw.diff ?? [],
    issues: raw.issues ?? [],
    files:
      raw.files ??
      (raw.yaml ? [fileFromLines(raw.yaml.file, raw.yaml.lines)] : []),
  };
}

export type FileRow = {
  no: number | null;
  sign: " " | "+" | "−" | "!";
  kind: "" | "add" | "del" | "err";
  text: string;
};

/** One file's text and marks → the rows of the marked view. A `-` mark at line L is shown
 *  after line L, with its old text and no number. A `+` mark is new text. A line to fix
 *  (a `!` mark, or a problem in `issues`) gets `!`, which wins over `+`. */
export function fileRows(
  text: string,
  marks: SetupModel["files"][number]["marks"],
  issues: Issue[],
): FileRow[] {
  const lines = text.split("\n");
  const bad = new Set([
    ...issues.filter((i) => i.level === "problem").map((i) => i.line),
    ...marks.filter((m) => m.sign === "!").map((m) => m.line),
  ]);
  const changed = new Set(
    marks.filter((m) => m.sign === "+").map((m) => m.line),
  );
  const removed = (after: number): FileRow[] =>
    marks
      .filter((m) => m.sign === "-" && Math.max(m.line, 0) === after)
      .map((m) => ({ no: null, sign: "−", kind: "del", text: m.text ?? "" }));
  const rows: FileRow[] = [...removed(0)];
  lines.forEach((line, i) => {
    const no = i + 1;
    if (bad.has(no)) rows.push({ no, sign: "!", kind: "err", text: line });
    else if (changed.has(no))
      rows.push({ no, sign: "+", kind: "add", text: line });
    else rows.push({ no, sign: " ", kind: "", text: line });
    rows.push(...removed(no));
  });
  return rows;
}

const plural = (n: number, one: string, many = `${one}s`) =>
  `${n} ${n === 1 ? one : many}`;

export const problems = (model: SetupModel) =>
  model.issues.filter((i) => i.level === "problem");

/** Whether `Save as Setup 4` is on, and the line under it. */
export function saveState(model: SetupModel): { can: boolean; words: string } {
  const keep = `${model.based_on.label} and its ${plural(model.based_on.runs, "run")} stay as they are.`;
  const fix = problems(model).length;
  if (fix)
    return {
      can: false,
      words: `Fix ${plural(fix, "thing")} to save. ${keep}`,
    };
  if (!model.has_draft) return { can: false, words: "Change something first." };
  return { can: true, words: keep };
}

/** The line the form cannot read: the first file problem, else the first problem. */
export function firstParseLine(model: SetupModel): number {
  const found = problems(model);
  return (found.find((i) => i.group === "Files") ?? found[0])?.line ?? 1;
}

/** "4 changes · 1 to fix" for the bottom bar. */
export function draftCount(model: SetupModel): string {
  const fix = problems(model).length;
  return [
    plural(model.diff.length, "change"),
    ...(fix ? [`${fix} to fix`] : []),
  ].join(" · ");
}

export { plural };
