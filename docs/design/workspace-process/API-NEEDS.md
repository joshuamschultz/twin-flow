# Workspace process screens: what the API and the results contract must give

For T-305, T-306, T-307, T-308 (Python) and T-310 (web). Two parts: additions to the results
contract (`docs/design/process-report/DATA-CONTRACT.md`), and the fields each screen needs from
`/api/workspace`. Examples: `example.forecast.json`, `example.workspace.json`.

All rules of DATA-CONTRACT.md section 0 hold: plain sentences are built in Python, ids are
machine names, `label` is the plain name, adding a field is not breaking. Dates are
`YYYY-MM-DD`. Times are ISO local. Days are working days.

## A. Additions to DATA-CONTRACT.md

### A.1 Top level of `process-results.json`

| Field | Type | Meaning |
|---|---|---|
| `request` | `"forecast" \| "analysis" \| "improve"` | Which view to draw. Old files without it are `improve` |
| `inputs` | `Inputs` | The three things the run was made from. Drawn by `RunHeader` and Details |
| `forecast` | `Forecast \| null` | Filled when `request` is `forecast`. Else `null` |

For a `forecast` run, `verdict`, `scenarios`, `break_even`, `volume_sweep` and `assumptions` may
be empty or `null`. `cautions[].section` gains the ids `"forecast" | "orders" | "backlog" |
"roles" | "whatifs"`.

For an `analysis` run, `scenarios` holds only `today`, `verdict.kind` is `only_today`, and
`verdict.headline` is the analysis sentence ("One order costs $650 and takes 59 working days.").
Add `takeaways.analysis: {top_cost: Takeaway, longest_wait: Takeaway, busiest: Takeaway}` for
the hero side card, each with `section` to jump to.

```ts
type Inputs = {
  project: { id: string; label: string };
  config: { version: string; digest: string; imported_at: string; label: string; words: string };
  state: null | {
    id: string; as_of: string; open_jobs: number;
    out: { who: string; label: string; from: string; to: string }[];
    down: { who: string; label: string; from: string; to: string }[];
    words: string;                 // "9 open orders. The CFO is out Dec 8 to 12."
  };                               // null = "A normal month"
  whatif: null | { id: string; label: string; does: string; changes: { path: string; label: string; from: string; to: string }[] };
  settings: { runs: number; seed: number; horizon_days: number };
};
```

### A.2 The `forecast` block (REQ-264, T-301, T-303)

```ts
type Forecast = {
  as_of: string;
  horizon_end: string;                 // last date simulated; the right edge of every date axis
  headline: string;                    // hero h1
  sentence: string;                    // hero lede
  on_time: { count: Stat; of: number; with_due_date: number; pct: Stat };
  late: { likely: number; at_risk: number; worst_job: string | null; worst_days: number };
  clears: { p50: string | null; p90: string | null; working_days_p50: number | null;
            working_days_p90: number | null; inside_horizon: boolean; words: string };
  first_action: null | { title: string; body: string; lane?: string; jobs: string[]; whatif?: string };
  jobs: ForecastJob[];                 // highest late_chance first
  burn: { date: string; open: Stat }[];        // step points; first is as_of with every open job
  lanes: ForecastLane[];               // in-house roles only
  waiting_outside: { jobs: number; words: string };
  takeaways: { jobs: Takeaway; clears: Takeaway; lanes: Takeaway };
  what_ifs: ForecastWhatIf[];          // every saved what-if of the project
  previous: null | { run_id: string; as_of: string; on_time_count: number; of: number; words: string };
  vs_no_change: null | { run_id: string; on_time_count: number; likely_late: number; clears_days: number; words: string };
};

type ForecastJob = {
  id: string;
  label: string;                       // "BO-1044 · Harbor Linen"
  step: string; step_label: string;    // where it is at as_of
  lane: string; lane_label: string;
  waiting_outside: boolean;            // true when that lane is external
  won: boolean | null;                 // null = still a quote
  due: string | null;
  priority: number;
  left_hours: number;                  // hands-on hours left, all roles
  finish: { p50: string; p90: string };
  late_chance: number | null;          // 0 to 1. null when due is null
  days_late: { p50: number; p90: number };     // 0 when on time
  status: "late" | "at_risk" | "on_time" | "no_due_date" | "not_done";
  reason: string;                      // one plain sentence. Built from where it waits longest
};

type ForecastLane = {
  id: string; label: string; kind: Kind;
  backlog_hours: number;               // hands-on hours in line for this role at as_of
  hours_per_week: number;              // people x hours x share for this process
  weeks_of_work: number;               // backlog_hours / hours_per_week, counting days out
  jobs_waiting: number;
  out: { from: string; to: string }[];
  status: "ok" | "over";               // over: weeks_of_work > 2, or out inside the window
  words: string;
};

type ForecastWhatIf = {
  whatif: string; label: string; does: string;
  run_id: string | null;               // a done run on the same state and config, else null
  on_time_count: number | null;
  vs_this: null | { on_time_count: number; likely_late: number; clears_days: number };
  sentence: string;
  tone: "good" | "bad" | "same" | "none";
};
```

Rules Python must keep:

- `status`: `late` when `late_chance` ≥ 0.5, `at_risk` when ≥ 0.2, else `on_time`. `not_done`
  when the job did not finish inside the horizon in more than half the runs (then
  `finish.p50` is `horizon_end` and `reason` says so).
- `on_time.count.mean` = jobs with a due date − the sum of their `late_chance`. `headline`
  rounds it half up.
- `finish.p50` and `p90` are dates on the project calendar. P90 is over runs, per job.
- `burn` counts only jobs open at `as_of`. New arrivals use capacity but are not counted.
- `previous` is the newest done forecast with no what-if on an older `as_of` of the same
  project. `vs_no_change` is filled only when this run has a what-if.
- The same check list as DATA-CONTRACT.md section 4 applies (labels for every id, sentences end
  with a full stop, no em dashes).

### A.3 The common `metrics` block (D-181 point 3)

Every run returns `result.metrics` so history and compare work for all three questions. Keys the
screens read (absent keys show as "Not in this run"):

| Key | Unit | Forecast | Analysis | Improve |
|---|---|---|---|---|
| `on_time_count`, `on_time_of`, `on_time_pct` | count, 0 to 1 | yes | | |
| `likely_late`, `at_risk` | count | yes | | |
| `clears_days`, `clears_days_p90` (+ `clears_date`, `clears_date_p90`) | working days, date | yes | | |
| `busiest_weeks`, `busiest_lane` | weeks, lane id | yes | | |
| `cost_per_job` | dollars | | yes | yes (the pick, else today) |
| `lead_days_p50`, `lead_days_p90` | working days | | yes | yes |
| `escapes_per_100` | count | | yes | yes |
| `jobs_per_month` | count | | yes | yes |
| `busiest_util`, `busiest_lane` | 0 to 1 | | yes | yes |
| `margin_month_vs_today` | dollars | | | yes |

Plus on every run: `headline` (the one sentence for history rows) and `level` (the pill id:
`all_on_time | most_on_time | many_late | very_likely_better | maybe_better | same | not_sure`).

## B. Workspace API, by screen

Base `/api/workspace`. New unless marked.

### B.1 Projects

`POST /projects` (multipart: many files with relative paths, or one zip; optional `name`) →
`Project`. `GET /projects` → `ProjectRow[]`. `GET /projects/{id}` → `Project`.
`PUT /projects/{id}/files/{path}` (one file; creates or replaces) → `Project`.
`DELETE /projects/{id}/files/{path}` → `Project`. `GET /projects/{id}/files/{path}?preview=20`
→ `{kind, text?: string, columns?: string[], rows?: unknown[][], total_rows?: number}`.
`POST /projects/{id}/import` → `Project` (409 with `issues` when things to fix remain).
`GET /projects/{id}/download` → zip.

```ts
type ProjectRow = {
  id: string; label: string;
  process_type: string;                 // plain: "Floor", "Front office", "Back office"
  status: "empty" | "checking" | "needs_fixes" | "ready" | "imported";
  problems: number; warnings: number; files: number;
  state_as_of: string | null;           // newest load
  runs: number; last_run: string | null;
};
type Project = ProjectRow & {
  unit: string; units: string;
  imported: null | { config_version: string; label: string; at: string; scenario_id: string };
  changed_since_import: number;
  next_setup: string;                // the label the next import makes when the setup changed ("Setup 4")
  files: {
    path: string;
    kind: "config" | "canvas" | "state" | "table" | "whatif" | "other";
    table?: "open_jobs" | "labor" | "resources" | "calendar_exceptions";
    status: "ok" | "warn" | "problem";
    facts: string;                      // "9 rows · sheet Open", "As of Dec 1, 2026 · 1 person out"
    changed: boolean;                   // since the last import
    size: number;
  }[];
  issues: {
    level: "problem" | "warning";
    file: string;
    row?: number; column?: string;      // tables. Header is row 1 (tables.py)
    path?: string;                      // YAML and canvas: dotted path
    words: string; fix: string;
    peek?: { columns: string[]; rows: { row: number; cells: string[] }[]; bad_column: string };
  }[];
  states: { id: string; as_of: string; open_jobs: number; words: string; newest?: boolean }[];
  whatifs: { id: string; label: string; does: string;
             kind: "quality" | "downtime" | "labor" | "timing" | "volume" | "rush" | "mixed";
             file: string | null }[];   // file null = made in the UI and not saved
  key_numbers: { group: "People" | "Pay rates" | "Mistakes" | "Times" | string;
                 rows: KeyNumber[] }[];
  suggested: { runs: number; seed: number; horizon_days: number; seconds_per_run: number };
};
type KeyNumber = {
  path: string;                         // process words: "lanes[engineer].people"
  label: string; what: string;
  value: number | [number, number, number];
  unit: "people" | "hours" | "dollars" | "share" | "minutes" | "days";
  min?: number; max?: number;
  guess?: boolean;
  key: boolean;                         // false = only under "Show all numbers"
};
```

Needs from Python beyond the SDD list: `facts` and `fix` sentences, `peek` rows for table
issues, a "did you mean" in `fix` for unknown step and lane names, `states[]` kept per `as_of`
(D-184), `key_numbers` with `key` flags (about 10 true), `process_type`.

### B.2 New run

Reads `GET /projects/{id}` (above). Writes:

`POST /projects/{id}/whatifs` body `{label, changes: {path: string; value: unknown}[], save:
boolean}` → the `whatifs[]` entry (422 with `{issues: [{path, words}]}` on a bad value). With
`save: true` it writes `whatifs/<slug>.yaml`.

`POST /projects/{id}/runs` body:

```ts
{ request: "forecast" | "analysis" | "improve";
  state: string | null;                 // states[].id, null = a normal month
  whatifs: (string | null)[];           // null = no change. One run per entry
  stack?: boolean;                      // true: null + ONE run with every named what-if applied in list order (D-183a)
  config_version?: string;              // default: the newest setup
  settings: { runs: number; seed: number; horizon_days?: number };
  request_key: string }
→ { group: string; jobs: RunRow[] }
```

It fans out to the existing `Workspace.submit` job path (one job per entry, same seed). 422 when
`request` is `forecast` and `state` is `null`.

`POST /projects/{id}/whatifs/conflicts` body `{whatifs: string[]}` → `{conflicts: {path:
string; label: string; words: string; winner: string}[]}`. Called when the stack switch is on.
`words` is the plain sentence ("Two changes set how many engineers there are. ..."). A stacked
run's `whatif` in `RunRow` and `Inputs` is `{id, label, parts: {id, label}[]}`.

`GET /jobs/{id}` (exists) must also give `progress: {done: number; of: number; eta_seconds:
number | null}`. `POST /jobs/{id}/cancel` exists.

The SDD's `PUT /scenarios/{id}/experiment` is not used by this design: settings travel with the
run, not with the scenario.

### B.3 Run history

`GET /jobs?project=&request=&as_of=&whatif=&status=&domain=&limit=&before=` → `RunRow[]`, newest
first. `as_of=none` means "a normal month". `whatif=none` means no change.
`GET /jobs/facets?project=` → `{projects: {id, label}[]; as_of: (string | null)[]; whatifs:
{id, label}[]}` for the filter menus.

```ts
type RunRow = {
  id: string; group: string | null;
  project: string | null; project_label: string | null; domain: string;
  request: "forecast" | "analysis" | "improve" | null;   // null for other domains
  state_as_of: string | null;
  whatif: { id: string; label: string } | null;
  config_version: string | null;
  status: "queued" | "running" | "done" | "failed" | "cancelled";
  progress: number | null;              // 0 to 1 while running
  created_at: string; finished_at: string | null;
  sentence: string;                     // headline, progress words, or the first problem
  level: string | null;
  problem: null | { words: string; fix: string; file?: string; row?: number; column?: string };
  runs: number; seed: number;
};
```

### B.4 Compare

`POST /compare` body `{ids: string[] (2 to 6), baseline?: string}` → `Compare`. The old
two-id body (`baseline_id`, `candidate_id`) keeps working.

```ts
type Compare = {
  baseline: string;
  unit: string; units: string;
  runs: { id: string; label: string; request: string; state_as_of: string | null;
          whatif: string | null; config_version: string; runs: number; seed: number;
          status: string }[];
  headline: string; sentence: string;
  mismatches: { id: "project" | "state" | "config" | "request" | "runs" | "seed" | "horizon";
                tone: "block" | "warn" | "info"; runs: string[]; title: string; words: string;
                fix: string | null;                    // link text
                rerun: null | { run: string; body: object } }[];   // body for POST /projects/{id}/runs
  metrics: { id: string; label: string;
             unit: "count" | "dollars" | "days" | "date" | "weeks" | "share";
             better: "higher" | "lower"; chart: boolean;
             values: Record<string, number | null>;
             dates?: Record<string, string>;           // unit "date": values are working days from as_of
             of?: Record<string, number>; who?: Record<string, string>;
             low?: Record<string, number>; high?: Record<string, number>;
             missing?: string;                         // why some runs do not have it
             question?: string; takeaway?: string }[]; // for charted rows
  jobs: null | { id: string; label: string; status: Record<string, string | null> }[];  // only rows that differ
  jobs_same: number;
  jobs_takeaway: Takeaway | null;
};
```

Deltas are computed in the page (value − baseline value) and worded from `unit` and `better`.
Paired ranges need the same seed and run count; when they differ the server leaves `low` and
`high` out and adds the `runs` or `seed` mismatch.

### B.5 One run

`GET /jobs/{id}` → the job with `result` holding the results contract (section A) for process
runs. The page picks the view from `result.request` through the view registry (T-308).
`GET /jobs/{id}/export` → the offline HTML of the same view.

### B.6 Setup editor (D-189, D-190, D-191)

```ts
GET    /projects/{id}/setup                 -> SetupModel      // the draft if one exists, else the setup in use
PUT    /projects/{id}/setup/draft           body { changes?: { path: string; value: unknown }[];   // form edits, process words
                                                   files?: Record<string, string>;                // file view: whole text
                                                   add?: { kind: Kind; id: string; label: string }[];
                                                   remove?: string[]; undo?: string[] }           // undo: paths
                                             -> SetupModel      // always 200; problems are in `issues`
DELETE /projects/{id}/setup/draft           -> SetupModel
POST   /projects/{id}/setup/save            body { note?: string; based_on: string } -> Project   // 409 on issues, or when based_on is not the newest
GET    /projects/{id}/setup/versions        -> SetupVersion[]
GET    /projects/{id}/setup/versions/{v}/diff?against={v0} -> Change[]
POST   /projects/{id}/setup/draft/from/{v}  -> SetupModel       // "Start from this one"

type SetupModel = {
  project: { id: string; label: string; unit: string };
  based_on: SetupVersion; next_label: string; has_draft: boolean; parse_ok: boolean;
  groups: { id: "roles" | "machines" | "helpers"; label: string; can_add: Kind[];
            items: { id: string; label: string; kind: Kind; used_by: string;   // "Does 3 steps"
                     source?: string;                                           // table that sets it; fields are then locked
                     fields: Field[] }[] }[];
  steps: { id: string; label: string; who: string; who_kind: Kind; who_was?: string;
           can_use: { id: string; label: string; kind: Kind; warn?: string }[]; locked?: string;
           with?: string; batch?: number;
           touch: [number, number, number]; wait_days: number; fpy: number;
           problems?: Record<string, string> }[];
  settings: Field[];                       // test runs, seed, look-ahead, cost of a mistake
  tables: { path: string; table: string; feeds: "setup" | "state"; facts: string }[];
  diff: Change[]; issues: Issue[];
  files: { path: string; text: string;
           marks: { line: number; sign: "+" | "-" | "!"; text?: string }[] }[];   // "-" rows carry the old text
};
type Field = { path: string; label: string;
               value: number | string | [number, number, number];
               unit: "people" | "count" | "hours" | "minutes" | "seconds" | "days" | "dollars" | "share" | "choice" | string;
               was?: unknown; guess?: boolean; locked?: boolean; problem?: string;
               min?: number; max?: number; choices?: { id: string; label: string }[] };
type Change = { path: string; group: string; words: string;       // "People: 2 → 3"
                file: string; line: number; problem?: boolean };
type Issue  = { level: "problem" | "warning"; group: string; file: string; line: number;
                path: string; words: string; fix: string };
type SetupVersion = { version: string; label: string; saved_at: string; note: string;
                      runs: number; current?: boolean };
```

Needs from Python: field labels and units per resource kind in one table (the same source as
`process-defaults.yaml` docs, so no label lives in the web app); `Change.words` built in Python;
a YAML writer that keeps comments and key order (ruamel or a line patcher); line numbers for
every path; machine fields `count`, `cost_per_hour`, `setup_minutes`, `mtbf_hours`,
`repair_hours`, `planned_stop_hours_week` on the `machine` kind (T-298). Every job and result
must carry `config_version`, and the store must keep each saved version so old runs can still
be opened and re-exported.

### B.7 Clients and the portfolio (D-192)

`ProjectRow` gains `client: {id: string; label: string}` (from the canvas `client`).

```ts
GET  /clients                    -> { id: string; label: string; projects: number }[]
GET  /clients/{id}/portfolio     -> Portfolio        // DATA-CONTRACT.md section 3, plus the fields below
POST /clients/{id}/refresh       body { only?: "stale" | "missing" | "all" } -> { group: string; jobs: RunRow[] }
GET  /clients/{id}/portfolio/export -> offline HTML
```

Added to `portfolio.json` when it is served by the workspace (all optional, so the CLI file is
unchanged):

| Field | Type | Meaning |
|---|---|---|
| `client` | `{id, label, projects, ran, failed, stale, missing, made_from: string}` | Header chips and the first method line |
| `processes[].project` | string | Project id, for the link |
| `processes[].run_id`, `.run_at`, `.setup_label` | string \| null | The Improve run the row came from |
| `processes[].stale` | string \| null | Plain reason when the setup changed after that run |
| `processes[].status` | adds `"not_run"` | No Improve run yet |
| `changes[].run_id`, `.stale` | string, boolean | For `Open the run` and the note |
| `refresh` | `null \| {done: number; of: number}` | While a refresh group is running |

`cautions[]` gains an `out_of_date` caution, first in the order when `client.stale > 0`.
Roles are matched across projects by name, as in the CLI portfolio.

## C. Open questions for Python

1. Can the store keep each state load by `as_of` (D-184)? If not, say so and the Start-from
   list shows only the newest.
2. Is `progress` (test runs done) available from the job path today, or only queued/running?
   The progress bar needs it; without it the UI shows a spinner and "Running".
3. `key_numbers`: which ten are "key" per process? The design assumes people and rate per
   in-house role, right-first-time for steps with rework, error rate per helper, and the touch
   and wait of the three most costly steps.
4. Can the YAML writer keep comments and key order when the form changes one value? If not,
   the file view shows a rewritten file and the line-by-line marks get noisy.
5. Is the canvas `client` field always set? Projects without it go in a group named "No client".
