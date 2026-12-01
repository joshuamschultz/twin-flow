// Run history: filters in the URL, the pick bar and the row words (DESIGN.md
// workspace-process 4.3). Pure functions.
import type { RunRow } from "../api";
import { day } from "../projects/words";
import type { HistoryFilters } from "../routes";

export const FILTERS = [
  "project",
  "request",
  "as_of",
  "whatif",
  "status",
] as const;
export const MAX_COMPARE = 6;

export function filtersFromParams(
  params: Record<string, string | undefined>,
): HistoryFilters {
  const found: HistoryFilters = {};
  for (const name of FILTERS) if (params[name]) found[name] = params[name];
  return found;
}

/** "" (Any) removes the filter. */
export function setFilter(
  filters: HistoryFilters,
  name: (typeof FILTERS)[number],
  value: string,
): HistoryFilters {
  const { [name]: _old, ...rest } = filters;
  return value ? { ...rest, [name]: value } : rest;
}

const runs = (n: number) => (n === 1 ? "1 run" : `${n} runs`);
export const countWords = runs;

export function pickBar(n: number) {
  return {
    title: `${runs(n)} picked`,
    button: `Compare ${runs(n)}`,
    can: n >= 2 && n <= MAX_COMPARE,
    hint:
      n < 2
        ? "Pick one more."
        : n > MAX_COMPARE
          ? `Compare shows up to ${MAX_COMPARE} runs.`
          : "",
  };
}

export const canPick = (row: RunRow) => row.status === "done";

export const togglePick = (picked: string[], id: string) =>
  picked.includes(id) ? picked.filter((p) => p !== id) : [...picked, id];

export const changeLabel = (row: RunRow) => row.whatif?.label ?? "No change";

export function fromLine(row: RunRow): string {
  const start = row.state_as_of
    ? `From ${day(row.state_as_of)}`
    : "A normal month";
  return `${start} · ${changeLabel(row)}`;
}

export const needsPolling = (rows: RunRow[]) =>
  rows.some((r) => r.status === "running" || r.status === "queued");
