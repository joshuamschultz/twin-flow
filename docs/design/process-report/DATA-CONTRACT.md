# Process twin report: data contract

The page is drawn from one JSON object. Python builds it. The React app only reads it. This
file is the base for `src/twinflow/process/schema/results.schema.json` and the TypeScript types
that `web/scripts/gen-types.mjs` makes from it (D-170).

| File | Built by | Read by | Example |
|---|---|---|---|
| `process-results.json` | `twinflow process run` / `report` (COMP-172, COMP-173, COMP-175) | process page | `example.process-results.json` |
| `GET /api/process/meta` | `twinflow process serve` (COMP-177) | builder | `example.live-meta.json` |
| `POST /api/process/run` | `twinflow process serve` | builder | `example.live-run.json` |
| `portfolio.json` | `twinflow process portfolio` (COMP-174) | portfolio page | `example.portfolio.json` |

The examples are made by `tools/make_example.py` from the blanket-orders fixture with simple
expected-value math. They show the shape and believable sizes. They are not engine output.

## 0. Rules for every object

Same rules as `docs/design/DATA-CONTRACT.md`:

- Top level has `view`, `schema_version` (integer, starts at 1), `about`, `agent_summary`
  (5 to 10 plain sentences), `warnings` and `problems`.
- Every sentence in the model is plain words, sixth-grade level, no em dashes. Sentences that
  state a result are built in Python, so the CLI, agents and the page say the same thing. The
  page builds only labels and number formats.
- Ids are machine names. `label` is the plain name. The page never shows an id when a label
  exists.
- Adding a field is not a breaking change. Removing or renaming one bumps `schema_version`.
- The file holds what the page shows and no more. Raw per-run rows stay in the run folder.

Units, used by every field below:

| Kind | Unit | Precision in the file |
|---|---|---|
| Money per job | US dollars per won job | 2 decimals in step rows, whole dollars in summaries |
| Money per month, per year | US dollars | whole dollars (per year rounded to $100) |
| Time on a step | hours of hands-on work per won job | 2 decimals |
| Waiting, lead time | working days | 1 or 2 decimals |
| Shares, rates, busy | 0 to 1 | 3 or 4 decimals |
| Mistake counts | per 100 won jobs | 1 decimal |
| Volume | `x` = multiple of today's jobs a month; `jobs_per_month` = real number | 2 decimals |

"Per won job" matters for a process with quotes: the cost and hours of quotes that were lost are
spread over the jobs that were won.

`Stat` is `{mean: number, low: number, high: number}`. `low` and `high` are the 95% range on
the mean over test runs. For a `vs_today` value it is the paired range (same random draws,
REQ-245, REQ-249).

`Takeaway` is `{lead: string, body: string, tone: "info" | "warn"}`. `lead` is shown bold.

Sign rule: every `vs_today` number is **option minus today**. Negative cost, negative days and
negative mistakes are good. The page turns the sign into words.

## 1. `process-results.json`

```ts
type ProcessResults = {
  view: "process";
  schema_version: 1;
  request?: "improve";                            // what the run was asked for (1.11)
  about: About;
  economics: Economics;
  phases: { id: string; name: string }[];        // canvas phases, in order
  steps: StepMeta[];                              // canvas steps, in process order
  resources: ResourceMeta[];                      // everyone and everything that can do a step
  buckets: { id: Bucket; label: string; words: string }[];   // always all 7, in stack order
  verdict: Verdict;
  cautions: Caution[];                            // 0 to 3, most important first
  takeaways: { options: Takeaway; assumptions: Takeaway };
  scenarios: Scenario[];                          // today first, then twin.yaml order
  break_even: BreakEven[];                        // one row per helper step per scenario
  volume_sweep: VolumeSweep | null;               // null when the run skipped it
  forecast?: Forecast | null;                     // optional; null when the run started empty (1.10)
  assumptions: Assumptions;
  agent_summary: string[];
  warnings: string[];
  problems: { scenario?: string; words: string; fix?: string }[];
};

type Bucket = "people" | "vendor" | "agent" | "review" | "rework" | "escapes" | "fixed";
type Kind = "staff" | "part_time" | "outsourced" | "overseas" | "agent" | "system" | "machine"
          | "outside";          // "outside" = an external lane (customer, vendor). No cost.
```

### 1.1 `about`

| Field | Type | Meaning |
|---|---|---|
| `title` | string | Process name for the crumb and eyebrow ("Blanket orders") |
| `client` | string | Client name |
| `process.id`, `.name`, `.purpose` | string | From the canvas `process` block |
| `process.unit`, `.units` | string | Singular and plural of one job ("order", "orders"). The page uses these everywhere |
| `made_at` | date `YYYY-MM-DD` | When the results were made |
| `canvas_date` | date | `date` in the canvas (empty string when the canvas has none) |
| `status` | `"complete" \| "incomplete"` | `incomplete` when a scenario failed or a sweep was cut short |
| `seed` | integer | Run seed |
| `runs` | integer | Test runs per scenario (replications) |
| `horizon_days` | integer | Working days simulated per run, after warm-up |
| `warmup_days` | integer | Working days dropped at the start |
| `jobs_counted` | integer | Won jobs that finished, summed over the runs of `today` |
| `twinflow_version` | string | |
| `method` | string[] | 3 to 6 plain sentences for the method note |
| `config_digest` | string, optional | Stable name of the resolved config (canvas, `twin.yaml`, defaults). Same config, same digest (D-179) |
| `state_as_of` | date \| null, optional | The state the run started from. `null` when it started empty |
| `whatif_id` | string \| null, optional | The what-if this run answers. `null` for none |

### 1.2 `economics`

| Field | Type | Unit | Meaning |
|---|---|---|---|
| `jobs_per_month` | number | jobs a month | Today's volume (canvas) |
| `target_jobs_per_month` | number \| null | jobs a month | The volume the owner wants. Marks "your goal" |
| `job_value` | number \| null | dollars | Price of one job. `null` when the canvas has none |
| `contribution_per_job` | number \| null | dollars | `job_value × contribution_pct`. What is left after materials, before the costs on this page |
| `win_rate` | number \| null | 0 to 1 | Quotes that become jobs. `null` when the process has no quote steps |

### 1.3 `steps[]` and `resources[]`

`StepMeta`, one per canvas step, in process order:

| Field | Type | Meaning |
|---|---|---|
| `id` | string | Canvas step id |
| `label` | string | Short name (canvas `short`, else `name`) |
| `name` | string | Full name, for tooltips |
| `phase` | string | Phase id |
| `work` | `"computer" \| "brain" \| "hands" \| "mixed"` | Canvas work type. The builder uses it to explain a missing choice |
| `external` | boolean | True when an outside party does it. Such a step has no cost and cannot be reassigned |

`ResourceMeta`, one per lane and per `twin.yaml` resource:

| Field | Type | Meaning |
|---|---|---|
| `id` | string | Lane id or resource id |
| `label` | string | Plain name ("Engineers", "AI agent", "Overseas team") |
| `kind` | `Kind` | |
| `terms` | string | One plain line with its main numbers ("$75 an hour, 3 people, about 1 hour a day each for this work") |
| `assumed` | boolean | True when any of its numbers is a guess |

### 1.4 `verdict`

| Field | Type | Meaning |
|---|---|---|
| `kind` | `"switch" \| "switch_maybe" \| "keep_today" \| "only_today" \| "incomplete"` | Which hero to draw (DESIGN.md 4.1) |
| `scenario` | string \| null | Id of the pick. `null` unless `switch` or `switch_maybe` |
| `headline` | string | Hero `h1` ("Use the standing price sheet.") |
| `sentence` | string | The one-line verdict of D-169, same as the CLI prints |
| `why` | string | One sentence: why this one |
| `rule` | string | The pick rule in plain words, with its real limits (10% slower, 1 more in 100) |
| `not_picked` | `{scenario: string; label: string; reason: string}[]` | Every other scenario and the first reason it lost |

### 1.5 `cautions[]`

`{id: string; tone: "warn" | "info"; title: string; body: string; section: SectionId}`.
`title` is five to nine words. `body` is one or two short sentences. `section` is where "See the
detail" jumps: `"money" | "options" | "steps" | "who" | "errors" | "volume" | "details"`.

### 1.6 `scenarios[]`

One per scenario that was asked for. `today` is always first.

| Field | Type | Unit | Meaning |
|---|---|---|---|
| `id` | string | | Scenario id from `twin.yaml` |
| `label` | string | | Plain name |
| `kind` | `"today" \| "lever" \| "agents" \| "mix" \| "custom"` | | `custom` only comes from the live API |
| `one_line` | string | | One sentence that says what the option is |
| `does` | string[] | | Up to 4 plain steps: what the owner changes. From the lever checklist, or built from the assignment |
| `owner` | string \| null | | Who owns the change (lever `plan.owner`) |
| `start_week` | number \| null | week | Lever `plan.week` |
| `status` | `"ok" \| "failed"` | | A failed scenario has `problem: string` and none of the fields below |
| `tags` | `("today" \| "pick" \| "cheapest" \| "fastest" \| "yours")[]` | | `cheapest` and `fastest` are over all `ok` scenarios, today included |
| `based_on` | string | | `custom` only: the scenario it started from |
| `volume_x` | number | multiple | Volume this scenario ran at. 1 unless it overrides the volume |
| `build_cost` | number | dollars, once | Sum of lever `build_cost` and scenario set-up cost |
| `run_cost_month` | number | dollars a month | Sum of lever `run_cost_month` and monthly fees. For the hero only. The same dollars are in the `fixed` cost kind, per job |
| `summary` | object | | See below |
| `cost_by_bucket` | `Record<Bucket, number>` | dollars per job | Sums to `summary.cost_per_job.mean` |
| `steps` | `StepRow[]` | | One per canvas step, same order as top-level `steps` |
| `resources` | `ResourceLoad[]` | | One per resource that does work in this scenario, plus every staff lane |
| `vs_today` | object \| null | | `null` for today. See below |
| `payback` | object \| null | | `null` for today |
| `qualifies` | `{ok: boolean; reasons: string[]}` | | The D-169 checks. `reasons` are plain sentences, worst first |
| `takeaways` | object | | `{money, steps, who, errors_room?, errors_through?, volume?}`, each a `Takeaway`. The `errors_*` pair exists when the scenario uses a helper. `volume` exists when it is in the sweep |

`summary`:

| Field | Type | Unit | Meaning |
|---|---|---|---|
| `cost_per_job` | `Stat` | dollars per job | People, fees and mistakes for one won job (REQ-246) |
| `lead_days.p50` | number | working days | Start to finish, a normal job |
| `lead_days.p90` | number | working days | A slow job: 9 in 10 finish sooner |
| `lead_days.mean` | number | working days | Average. The step table's days add up to this |
| `jobs_per_month` | number | jobs a month | Jobs finished a month in the run |
| `jobs_in_flight` | number | jobs | Average number in progress at one time |
| `touch_hours_per_job` | number | hours | Hands-on hours by your own people for one job |
| `margin_per_job` | number \| null | dollars | `contribution_per_job − cost_per_job` |
| `margin_per_month` | number \| null | dollars a month | `margin_per_job × jobs_per_month`. Monthly fees are already inside `cost_per_job` (the `fixed` kind), so they are not taken off twice. The pick rule ranks on this. When there is no job value it is minus the cost a month |
| `escaped_per_100` | `Stat` | per 100 jobs | Mistakes that reach the customer or the end of the process |

`StepRow`:

| Field | Type | Unit | Meaning |
|---|---|---|---|
| `step` | string | | Step id |
| `present` | boolean | | False when the scenario removed the step. All numbers are then 0 |
| `who` | `{resource: string; kind: Kind}` | | Who does it in this scenario |
| `cost` | `Record<Bucket, number>` | dollars per job | Mean cost by kind (REQ-247) |
| `cost_total` | number | dollars per job | Sum of `cost` |
| `touch_hours` | number | hours per job | Hands-on hours by your own people, with checking, hand-offs and exceptions |
| `queue_days` | number | working days | Waiting for a busy person. Counted on the jobs that pass this step |
| `wait_days` | number | working days | Waiting on others: canvas `wait`, `elapsed`, rework wait, vendor turnaround |
| `share_of_lead` | number | 0 to 1 | This step's days on the job's longest chain ÷ lead time. Sums to about 1 |
| `on_longest_chain` | number | 0 to 1 | Share of jobs where this step is on the longest chain |
| `mistakes_per_100` | number | per 100 jobs | Mistakes made at this step |
| `escaped_per_100` | number | per 100 jobs | Of those, the ones nobody caught in time |

`ResourceLoad`:

| Field | Type | Unit | Meaning |
|---|---|---|---|
| `id`, `label`, `kind` | | | As in `resources[]` |
| `people` | number \| null | head count | `null` for a helper with no head count |
| `hours_per_month` | number | hours | Work this process gives the resource in a month |
| `hours_free_per_month` | number \| null | hours | Hours it has for this process (people × hours × share of week). `null` = no limit |
| `busy` | number \| null | 0 to 1 | `hours_per_month ÷ hours_free_per_month` (REQ-248). `null` = no limit |
| `cost_per_month` | number | dollars | |
| `queue_days` | number | working days | Average wait for this resource, per step |

`vs_today` (option minus today):

| Field | Type | Unit |
|---|---|---|
| `cost_per_job` | `Stat` | dollars per job |
| `lead_days_p50` | `Stat` | working days |
| `lead_days_p90` | `Stat` | working days |
| `escaped_per_100` | `Stat` | per 100 jobs |
| `margin_per_month` | number | dollars a month. Positive is good |
| `margin_per_year` | number | dollars a year, `× 12`, rounded to $100 |
| `sure.level` | `"very_likely_better" \| "maybe_better" \| "maybe_worse" \| "very_likely_worse"` | on cost per job |
| `sure.words` | string | Badge text ("Very likely cheaper") |
| `sure.wins`, `sure.runs` | integer | Test runs where the option was cheaper, and all test runs |
| `sure.gaps` | number[] | dollars per job, one per test run: option minus today. Feeds `RunDots` |

`payback`:

| Field | Type | Unit | Meaning |
|---|---|---|---|
| `months` | number \| null | months, 1 decimal | `build_cost ÷ gain_per_month` (REQ-252). 0 when there is nothing to set up. `null` when the option never pays back |
| `gain_per_month` | number | dollars a month | Same as `vs_today.margin_per_month` |
| `words` | string | | "Pays back in about 5 months." |

### 1.7 `break_even[]` (REQ-250)

One row for each step that a helper does (`agent`, `outsourced`, `overseas`) in each scenario.

| Field | Type | Unit | Meaning |
|---|---|---|---|
| `scenario` | string | | Scenario id |
| `step` | string | | Step id |
| `resource` | string | | Resource id of the helper |
| `kind` | `"agent" \| "outsourced" \| "overseas"` | | |
| `error_rate_now` | number | 0 to 1 | The helper's mistake rate in this scenario |
| `break_even` | number \| null | 0 to 1 | The mistake rate where this step costs the same as today. `null` unless `status` is `pays_under` |
| `status` | `"pays_under" \| "always_pays" \| "never_pays"` | | `always_pays`: still cheaper at `tested_up_to`. `never_pays`: costs more at zero mistakes |
| `saves_per_job_now` | number | dollars per job | Today's step cost minus this step's cost now. Negative = costs more |
| `tested_up_to` | number | 0 to 1 | Top of the search range (0.6). The track ends here |
| `words` | string | | "Pays while mistakes stay under 19%. Now 6%." |

### 1.8 `volume_sweep` (REQ-251)

```ts
type VolumeSweep = {
  xs: number[];                 // multiples of today's volume: [0.5, 0.75, 1, 1.5, 2, 3]
  busy_limit: number;           // 0.9: at or above this a role is "full"
  scenarios: {
    scenario: string;
    points: {                   // one per x, same order as xs
      x: number;
      jobs_per_month: number;   // real volume, for the axis
      cost_per_job: number;     // dollars per job
      lead_days_p50: number;    // working days
      lead_days_p90: number;    // working days
      busy: Record<string, number>;   // resource id -> 0 to 1.5 (capped), limited resources only
    }[];
    breaks: {                   // one per limited resource
      resource: string; label: string;
      at_x: number | null;              // first x where busy >= busy_limit, null = never in range
      at_jobs_per_month: number | null;
    }[];
  }[];
};
```

The sweep must hold `today` and the pick. Other scenarios are optional. The page shows the
selected scenario when it is there, else the pick with a note.

### 1.9 `assumptions`

```ts
type Assumptions = {
  assumed: number;              // count of rows with assumed = true
  total: number;
  rows: {
    group: "Money" | "People" | "Other ways to do the work" | "Changes" | "Step times";
    name: string;               // plain name of the number
    value: string;              // plain value with unit ("$75 an hour, 3 people, ...")
    source: "canvas" | "default" | "twin.yaml";
    assumed: boolean;
    note: string;               // optional extra line, "" when none
  }[];
};
```

One row per thing a reader would check, not one per YAML key. A lane is one row. A step's times
are one row. A helper is one row.

### 1.10 `forecast` (REQ-264, optional)

Present when the run started from a state file (open jobs) or jobs have due dates. The page
design for it is still to come; the shape is fixed now so Python can write it.

```ts
type Forecast = {
  as_of: string | null;           // state date
  scenarios: {                    // one per ok scenario that has state
    scenario: string;
    open_jobs: number;            // jobs open at as_of
    on_time: number | null;       // 0 to 1, over jobs with a due date (open and new), mean of runs
    jobs_with_due: number;
    queue_clear: { p50_days: number | null; p90_days: number | null;
                   p50_date: string | null; p90_date: string | null };  // last open job done
    jobs: {                       // one per open job
      job: string; priority: number | null;
      due_days: number | null; due_date: string | null;
      finish_p50_days: number | null; finish_p90_days: number | null;   // null = not done in the run
      finish_p50_date: string | null; finish_p90_date: string | null;
      late_chance: number | null; // 0 to 1; null without a due date
      days_late: { p50: number; p90: number }; // working days late, 0 when on time
    }[];
    late: string[];               // job ids at or over `analysis.forecast.late_chance`, worst first
    backlog: { resource: string; label: string; hours: number }[];   // work in the open jobs
    headline: string;             // "2 of 12 open orders may be late."
    sentence: string;             // one plain line with late count, queue clear, on-time share
  }[];
};
```

Days are working days from `as_of`. Dates step over the run calendar's non-working days and
holidays. Thresholds come from `process-defaults.yaml` (`analysis.forecast`), not code.

### 1.11 Request types (D-181)

A run is asked for one of three things. The file holds only the sections that request needs.
`request` is optional: a file without it is `improve`. The process page reads `improve`.

| `request` | Top-level sections | Each scenario holds | Schema root |
|---|---|---|---|
| `forecast` | `about`, `economics`, `steps`, `resources`, `scenarios`, `forecast` | `id, label, kind, status, summary` | `$defs/ForecastResults` |
| `analysis` | `about`, `economics`, `phases`, `steps`, `resources`, `buckets`, `scenarios`, `volume_sweep`, `assumptions` | `id, label, kind, status, summary, cost_by_bucket, steps, resources, takeaways` (money, steps, who, volume) | `$defs/AnalysisResults` |
| `improve` | everything in section 1 | everything in 1.6 | the schema root |

Every request also has `view`, `schema_version`, `request`, `agent_summary`, `warnings` and
`problems`. A failed scenario is `{id, label, kind, status: "failed", problem}` in every
request. Python validates a file against the root its `request` names.

## 2. Live API

### 2.1 `GET /api/process/meta`

The page calls this once on load. Any failure, or `live: false`, means static mode: no builder.

```ts
type LiveMeta = {
  live: true;
  max_runs: number;             // cap on test runs per live run (20)
  typical_seconds: number;      // for "About 6 seconds."
  volume: { min_x: number; max_x: number; step_x: number; jobs_per_month: number };
  start_from: { id: string; label: string }[];    // scenarios a mix can start from
  steps: {
    id: string;
    can_use: string[];          // resource ids allowed on this step, today's first (D-162)
    warn: Record<string, string>;   // resource id -> plain warning when allowed with care
    locked: string | null;      // plain reason when the step cannot change. can_use is then []
  }[];
};
```

### 2.2 `POST /api/process/run`

Request:

| Field | Type | Meaning |
|---|---|---|
| `label` | string | The name the reader typed |
| `based_on` | string | Scenario id to start from (`today` for a clean start). Its levers and assignments apply first |
| `assign` | `Record<string, string>` | Step id → resource id. Only the steps that differ from `based_on` |
| `volume_x` | number | Multiple of today's volume, inside `meta.volume` |
| `include` | `("break_even" \| "volume_sweep")[]` | Extra tests to run. The first run asks for `break_even`. `volume_sweep` is asked for on demand |

Response `200`:

| Field | Type | Meaning |
|---|---|---|
| `scenario` | `Scenario` | Same shape as 1.6, `kind: "custom"`, `tags: ["yours"]`, with `based_on`, `vs_today`, `qualifies`, `payback` and `takeaways` |
| `break_even` | `BreakEven[] \| null` | Rows for this scenario. `null` when not asked for |
| `volume_sweep` | one entry of `VolumeSweep.scenarios` \| `null` | `null` when not asked for |
| `beats_pick` | boolean | True when it passes both checks and has more money a month than the pick |
| `twin_yaml` | string | The scenario as a `twin.yaml` list item, ready to paste |
| `seconds` | number | How long the run took |

Response `422`: `{issues: {path: string; step?: string; words: string}[]}`, the same plain issues
as `twinflow process check`. The page shows the first one.

The server gives each custom scenario an id (`custom-1`, `custom-2`). The page keeps custom
scenarios in memory only.

## 3. `portfolio.json` (REQ-255, REQ-258)

```ts
type Portfolio = {
  view: "portfolio";
  schema_version: 1;
  about: {
    client: string; made_at: string; status: "complete" | "incomplete";
    processes_found: number; processes_run: number; runs: number; method: string[];
  };
  totals: {
    cost_per_month: number;         // dollars a month, sum over processes that ran
    hours_per_month: number;        // hours of your people a month, sum over roles
    top_n: number;                  // how many changes the headline counts (3 or fewer)
    gain_per_month_top: number;     // dollars a month from the top_n changes
    gain_per_month_all: number;     // dollars a month from every change in `changes`
    build_cost_top: number;         // dollars, once, for the top_n changes
  };
  headline: string;                 // "Start with three changes."
  sentence: string;                 // the one-line roll-up, same as the CLI prints
  buckets: { id: Bucket; label: string; words: string }[];
  processes: ProcessRow[];
  roles: RoleRow[];
  changes: ChangeRow[];             // up to 10, biggest gain_per_month first
  cautions: Caution[];              // section is "changes" | "processes" | "roles" | "details"
  takeaways: {                      // one per section chart, built in Python (added in T-290)
    changes: Takeaway; processes: Takeaway; roles: Takeaway;
  };
  agent_summary: string[];
  warnings: string[];
  problems: { process: string; words: string }[];
};
```

`ProcessRow`:

| Field | Type | Unit | Meaning |
|---|---|---|---|
| `id`, `label` | string | | Process id and name |
| `unit` | string | | Singular unit of that process ("invoice") |
| `kind` | `"office" \| "floor"` | | |
| `status` | `"ok" \| "failed"` | | A failed row has `problem: string` and none of the number fields |
| `jobs_per_month` | number | jobs a month | Today |
| `cost_per_job` | number | dollars per job | Today |
| `cost_per_month` | number | dollars a month | `cost_per_job × jobs_per_month` |
| `lead_days_p50` | number | working days | Today |
| `escaped_per_100` | number | per 100 jobs | Today |
| `cost_by_bucket` | `Record<Bucket, number>` | dollars a month | Sums to `cost_per_month` |
| `best` | object \| null | | The pick of that process's own page, or `null` when it keeps today. Fields: `scenario_label`, `cost_per_job_delta`, `lead_days_delta`, `escaped_per_100_delta` (option minus today), `gain_per_month`, `payback_months`, `build_cost` |
| `report_href` | string \| null | | Relative link to that process's report |

`RoleRow` (lanes with the same name are one role across processes):

| Field | Type | Unit | Meaning |
|---|---|---|---|
| `id`, `label` | string | | |
| `people` | number | head count | |
| `hours_per_month` | number | hours | Sum over processes, today |
| `hours_free_per_month` | number | hours | Hours the role has for these processes |
| `busy` | number | 0 to 1 | |
| `cost_per_month` | number | dollars a month | |
| `by_process` | `{process: string; hours: number}[]` | hours a month | Biggest first |

`ChangeRow`: `rank`, `process`, `process_label`, `label`, `unit`, `gain_per_month` (dollars a
month, positive), `cost_per_job_delta` (dollars per job, option minus today),
`lead_days_delta` (working days), `escaped_per_100_delta` (per 100 jobs), `payback_months`,
`build_cost` (dollars), `report_href`.

## 4. What Python must check before it writes the file

These are the tests T-285 should hold. Each one was a real bug risk while the example was built.

1. For every scenario, `sum(cost_by_bucket) == summary.cost_per_job.mean` within $1, and
   `sum(steps[].cost_total)` equals the same.
2. For every step row, `sum(cost) == cost_total` within 1 cent.
3. `scenarios[0].kind == "today"` and exactly one scenario has the `today` tag.
4. At most one scenario has the `pick` tag, and it is `verdict.scenario`.
5. `verdict.not_picked` holds every `ok` scenario except today and the pick.
6. Every `steps[].step`, `who.resource`, `break_even[].step` and `busy` key points at an id that
   exists in `steps` or `resources`.
7. `volume_sweep.scenarios[].points` has one point per `xs` entry, in order.
8. No sentence field holds an em dash or an id.
9. `assumptions.assumed` equals the count of rows with `assumed: true`.
