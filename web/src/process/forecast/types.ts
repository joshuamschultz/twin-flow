// The forecast run (workspace-process/API-NEEDS.md A.1, A.2). Written by hand because the
// generated `types.ts` still has the older scenario-based `Forecast` and no `inputs`.
// Replace with the generated types once results.schema.json carries A.2.
import type { Kind, Takeaway } from "../types";

export type Stat = { mean: number; low: number; high: number };

export type Inputs = {
  project: { id: string; label: string };
  config: {
    version: string;
    digest: string;
    imported_at: string;
    label: string;
    words: string;
  };
  state: null | {
    id: string;
    as_of: string;
    open_jobs: number;
    out: { who: string; label: string; from: string; to: string }[];
    down: { who: string; label: string; from: string; to: string }[];
    words: string;
  };
  whatif: null | {
    id: string;
    label: string;
    does: string;
    changes: { path: string; label: string; from: string; to: string }[];
  };
  settings: { runs: number; seed: number; horizon_days: number };
};

export type ForecastJob = {
  id: string;
  label: string;
  step: string;
  step_label: string;
  lane: string;
  lane_label: string;
  waiting_outside: boolean;
  won: boolean | null;
  due: string | null;
  priority: number;
  left_hours: number;
  finish: { p50: string; p90: string };
  late_chance: number | null;
  days_late: { p50: number; p90: number };
  status: "late" | "at_risk" | "on_time" | "no_due_date" | "not_done";
  reason: string;
};

export type ForecastLane = {
  id: string;
  label: string;
  kind: Kind;
  backlog_hours: number;
  hours_per_week: number;
  weeks_of_work: number;
  jobs_waiting: number;
  out: { from: string; to: string }[];
  status: "ok" | "over";
  words: string;
};

export type ForecastWhatIf = {
  whatif: string;
  label: string;
  does: string;
  run_id: string | null;
  on_time_count: number | null;
  vs_this: null | {
    on_time_count: number;
    likely_late: number;
    clears_days: number;
  };
  sentence: string;
  tone: "good" | "bad" | "same" | "none";
};

export type Forecast = {
  as_of: string;
  horizon_end: string;
  headline: string;
  sentence: string;
  on_time: { count: Stat; of: number; with_due_date: number; pct: Stat };
  late: {
    likely: number;
    at_risk: number;
    worst_job: string | null;
    worst_days: number;
  };
  clears: {
    p50: string | null;
    p90: string | null;
    working_days_p50: number | null;
    working_days_p90: number | null;
    inside_horizon: boolean;
    words: string;
  };
  first_action: null | {
    title: string;
    body: string;
    lane?: string;
    jobs: string[];
    whatif?: string;
  };
  jobs: ForecastJob[];
  burn: { date: string; open: Stat }[];
  lanes: ForecastLane[];
  waiting_outside: { jobs: number; words: string };
  takeaways: { jobs: Takeaway; clears: Takeaway; lanes: Takeaway };
  what_ifs: ForecastWhatIf[];
  previous: null | {
    run_id: string;
    as_of: string;
    on_time_count: number;
    of: number;
    words: string;
  };
  vs_no_change: null | {
    run_id: string;
    on_time_count: number;
    likely_late: number;
    clears_days: number;
    words: string;
  };
};

export type ForecastCaution = {
  id: string;
  tone: "warn" | "info";
  title: string;
  body: string;
  section: string;
};

/** process-results.json for a `forecast` run. */
export type ForecastResults = {
  view: "process";
  schema_version: 1;
  request: "forecast";
  about: {
    title: string;
    client: string;
    process: { id: string; name: string; unit: string; units: string };
    made_at: string;
    status: "complete" | "incomplete";
    seed: number;
    runs: number;
    horizon_days: number;
    twinflow_version: string;
    method: string[];
  };
  inputs?: Inputs;
  forecast: Forecast | null;
  cautions: ForecastCaution[];
  agent_summary: string[];
  warnings: string[];
  problems: { scenario?: string; words: string; fix?: string }[];
};
