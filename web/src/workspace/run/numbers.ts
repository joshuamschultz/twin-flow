// The number editor's values and words (DESIGN.md workspace-process 4.2, NumberEditor).
// Pure: a typed "Try" value → a number in the setup's unit, or the words of what is wrong.
import type { KeyNumber } from "../api";

type Value = KeyNumber["value"];
export type Parsed = { value: Value } | { error: string } | null;

const cap = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);
const trim = (n: number) => String(Math.round(n * 1000) / 1000);

function formatOne(row: KeyNumber, n: number): string {
  if (row.unit === "share") return `${trim(n * 100)}%`;
  if (row.unit === "dollars") return `$${trim(n)}`;
  return trim(n);
}

export function formatValue(row: KeyNumber, value: Value): string {
  return Array.isArray(value)
    ? value.map((n) => formatOne(row, n)).join(" / ")
    : formatOne(row, value);
}

function readOne(row: KeyNumber, text: string): number {
  const clean = text.replace(/[$,\s]/g, "");
  if (row.unit !== "share") return clean === "" ? NaN : Number(clean);
  const percent = clean.endsWith("%");
  const n = Number(clean.replace(/%$/, ""));
  if (clean === "" || Number.isNaN(n)) return NaN;
  return percent || n > 1 ? Math.round(n * 10) / 1000 : n;
}

function range(row: KeyNumber): { min: number; max?: number } {
  return {
    min: row.min ?? 0,
    max: row.max ?? (row.unit === "share" ? 1 : undefined),
  };
}

/** The typed text → a value, the words of what is wrong, or null (empty: "same"). */
export function parseTry(row: KeyNumber, text: string): Parsed {
  if (!text.trim()) return null;
  const what = cap(row.what);
  if (Array.isArray(row.value)) {
    const parts = text.split(/[/,]|\s+/).filter(Boolean);
    const values = parts.map((p) => readOne(row, p));
    const ok =
      values.length === 3 &&
      values.every((n) => !Number.isNaN(n) && n >= range(row).min) &&
      values[0] <= values[1] &&
      values[1] <= values[2];
    return ok
      ? { value: values as [number, number, number] }
      : {
          error: `Give low / likely / high, each one at least the one before, like ${formatValue(row, row.value)}.`,
        };
  }
  const n = readOne(row, text);
  if (Number.isNaN(n))
    return {
      error: `${what} needs a number, like ${formatValue(row, row.value)}.`,
    };
  const { min, max } = range(row);
  if (max !== undefined && (n < min || n > max))
    return {
      error: `${what} must be between ${formatOne(row, min)} and ${formatOne(row, max)}.`,
    };
  if (n < min)
    return { error: `${what} cannot be below ${formatOne(row, min)}.` };
  return { value: n };
}

const same = (a: Value, b: Value) => JSON.stringify(a) === JSON.stringify(b);

/** Good edits that change a number, as the what-if's `{path, value}` list. */
export function editsToChanges(
  rows: KeyNumber[],
  edits: Record<string, string>,
): { path: string; value: Value }[] {
  return rows.flatMap((row) => {
    const parsed = parseTry(row, edits[row.path] ?? "");
    return parsed && "value" in parsed && !same(parsed.value, row.value)
      ? [{ path: row.path, value: parsed.value }]
      : [];
  });
}

/** A first name for the change: what changed, and to what. */
export function draftName(
  rows: KeyNumber[],
  edits: Record<string, string>,
): string {
  const changes = editsToChanges(rows, edits);
  return changes
    .map(({ path, value }) => {
      const row = rows.find((r) => r.path === path)!;
      return `${row.label} ${formatValue(row, value)}`;
    })
    .join(", ");
}

/** The 422 issues of POST /whatifs, by field path ("" for ones with no field). */
export function issuesByPath(
  issues: { path?: string; words?: string }[],
): Record<string, string> {
  const found: Record<string, string> = {};
  for (const issue of issues)
    if (issue.words) found[issue.path ?? ""] ??= issue.words;
  return found;
}

export function matchRow(row: KeyNumber, query: string): boolean {
  const q = query.trim().toLowerCase();
  return !q || `${row.label} ${row.what} ${row.path}`.toLowerCase().includes(q);
}
