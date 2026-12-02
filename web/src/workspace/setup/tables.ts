// The tables a reader can add from the setup editor, and their blank templates
// (DESIGN.md workspace-process 4.6 "Tables", D-191). B.6 has no template route, so the
// header rows mirror `src/twinflow/process/tables.py`; tables.test.ts fails if a column
// here is not a column there.

export type TableKindName =
  "open_jobs" | "labor" | "resources" | "calendar_exceptions";

export type AddableTable = {
  table: TableKindName;
  label: string;
  path: string;
  feeds: "setup" | "state";
  columns: string[];
};

export const ADDABLE_TABLES: AddableTable[] = [
  {
    table: "open_jobs",
    label: "Open work",
    path: "data/open-jobs.csv",
    feeds: "state",
    columns: ["job_id", "step", "left_hours", "done_share", "due_date", "priority", "won", "qty"], // prettier-ignore
  },
  {
    table: "labor",
    label: "People list",
    path: "data/labor.csv",
    feeds: "setup",
    columns: ["person", "lane", "rate", "hours_per_week", "days_per_week", "available", "start_date", "end_date"], // prettier-ignore
  },
  {
    table: "resources",
    label: "Helper list",
    path: "data/resources.csv",
    feeds: "setup",
    columns: ["resource_id", "kind", "people", "rate", "hours_per_week", "available", "cost_per_run", "platform_month", "error_rate", "price_per_hour", "price_per_job", "turnaround", "handoff_hours"], // prettier-ignore
  },
  {
    table: "calendar_exceptions",
    label: "Days off",
    path: "data/calendar-exceptions.csv",
    feeds: "state",
    columns: ["who", "who_kind", "from", "to", "reason"],
  },
];

/** The tag word on a table row: setup tables make a new setup, the others a new date. */
export const FEEDS_WORDS = {
  setup: "Part of the setup",
  state: "Where things stand",
} as const;

/** A blank template: the header row only, as a CSV data URL to download. */
export function templateHref(table: AddableTable): string {
  return `data:text/csv;charset=utf-8,${encodeURIComponent(`${table.columns.join(",")}\n`)}`;
}

export const fileName = (path: string) => path.split("/").pop() ?? path;
