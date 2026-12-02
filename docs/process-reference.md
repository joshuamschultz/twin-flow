# Process reference

Look up every key of a process project here. For the ideas, read
[the process twin](process-twin.md). To start, read
[Model any process](how-to/model-any-process.md). The commands are in
[the CLI reference](cli.md#twinflow-process-command).

## The project folder

| File | What it holds | Kind of input |
|---|---|---|
| `process.json` | The canvas: steps, lanes, waits, quality, levers | Config |
| `twin.yaml` | Who does the work, what it costs, the options to compare | Config |
| `process-defaults.yaml` | Optional. Overrides any default number, key by key | Config |
| `state.yaml` | The date, who is out, what is down, the open jobs | State |
| `data/` | Tables: open jobs, labor, resources, calendar exceptions | State |
| `whatifs/*.yaml` | One change for one question | What-if |
| `runs/<time>-<question>/` | `process-results.json` and `report.html` for each run | Output |

A table can be CSV, JSON or Excel. Every key on this page is checked. A mistake names the file,
the row and the column.

## `twin.yaml`

These are the only top-level keys. A key that is not on this list gets a warning and is not used.

| Key | Default | Unit | Meaning |
|---|---|---|---|
| `canvas` | `process.json` | file name | The canvas file, next to `twin.yaml` |
| `seed` | 7 | number | Same seed, same answer |
| `replications` | 30 | runs | Test runs for each scenario |
| `horizon_days` | 130 | working days | Days played after the warm-up |
| `warmup_days` | 20 | working days | Days dropped at the start |
| `escape_cost` | 250 | dollars | Cost of one mistake that gets out |
| `resources` | one staff resource per internal lane | map | Who or what does a step. See [resource kinds](#resource-kinds). |
| `assign` | `{}` | map | Who does each step today |
| `scenarios` | `today` only | list | The options to compare |

### `assign`

A map from a key to a resource id.

- The key is a step id, or `lane:<id>` for every step on that lane.
- A step key beats a lane key.
- A scenario's own `assign` goes on top of the global one.
- A step on an outside lane (a customer, a carrier) cannot be given to another resource.
- An agent cannot take a `hands` step. It can take a `mixed` step, with a warning.

### `scenarios`

Each entry is an option to compare with today. The scenario `today` is always there.

| Key | Meaning |
|---|---|
| `id` | A short name. Required. |
| `name` | The words the report shows. |
| `lever` or `levers` | Canvas lever ids to switch on. |
| `assign` | Who does which step in this option. |
| `economics` | Economics numbers to change in this option. Same names as the canvas `economics`. |

```yaml
scenarios:
  - {id: today}
  - id: agent-entry
    name: "AI agent keys the order, the desk approves"
    assign: {enter-the-order: order_agent, check-price: order_agent}
```

## Resource kinds

A resource has a `kind` and the settings of that kind. A setting that does not belong to the
kind gets a warning and is not used. A setting you leave out takes its fallback from
`process-defaults.yaml`. A resource built from defaults carries `assumed: true`.

Today's staff come from the canvas lanes. A resource with a lane's id overrides that lane's numbers.

| Kind | What it is |
|---|---|
| `staff` | People on your payroll |
| `part_time` | Part-time people |
| `outsourced` | An outside firm that does the step and sends it back |
| `overseas` | A team in another time zone |
| `agent` | An AI agent |
| `system` | Software that does the step with no person |
| `machine` | A machine on the floor |

### Every setting

A share is a number from 0 to 1. A range is one number, or `[low, likely, high]`.

| Setting | Type, unit and rule | Used by |
|---|---|---|
| `rate` | dollars per hour, 0 or more | `staff`, `part_time`, `overseas`, `machine` |
| `people` | people, 0 or more | `staff`, `part_time`, `overseas` |
| `count` | machines, whole number, 1 or more | `machine` |
| `hours_per_week` | hours, 0 or more | `staff`, `part_time`, `overseas`, `machine` |
| `days_per_week` | whole days, 1 up to `resources.limits.days_per_week_max` (5) | `part_time` |
| `available` | share of their week on this process | `staff`, `part_time`, `machine` |
| `speed_factor` | above 0, 1 is normal | `staff`, `part_time`, `overseas`, `machine` |
| `error_factor` | above 0, 1 is normal | `staff`, `part_time`, `overseas` |
| `price_per_hour` | dollars per hour, 0 or more | `outsourced` |
| `price_per_job` | dollars, 0 or more | `outsourced` |
| `turnaround` | days, a range | `outsourced` |
| `capacity` | jobs at once, whole number, 1 or more | `outsourced` |
| `error_rate` | share of jobs with a mistake | `outsourced`, `agent`, `system`, `machine` |
| `handoff_hours` | hours of your time per job, 0 or more | `outsourced`, `overseas` |
| `handoff_lane` | a lane id (internal) | `outsourced`, `overseas` |
| `tz_offset_hours` | hours from you, -14 to 14 (`resources.limits.timezone_hours`) | `overseas` |
| `question_rate` | share of jobs that come back with a question | `overseas` |
| `cost_per_run` | dollars, 0 or more | `agent`, `system` |
| `platform_month` | dollars per month, 0 or more | `agent`, `system` |
| `run_minutes` | minutes, a range | `agent` |
| `run_seconds` | seconds, a range | `system` |
| `concurrency` | runs at once, whole number, 1 or more | `agent` |
| `exception_rate` | share of runs kicked to a person | `agent` |
| `exception_lane` | a lane id (internal): who gets the kicked runs | `agent` |
| `review` | `none`, `human_approves` or `sample` | `agent` |
| `review_hours` | hours, a range | `agent` |
| `review_touch_share` | share of the step's touch time a review takes | `agent` |
| `review_lane` | a lane id (internal): who reviews | `agent` |
| `catch_rate` | share of mistakes the review catches | `agent` |
| `sample_rate` | share of runs a `sample` review looks at | `agent` |
| `assumed` | `true` or `false`: the numbers are guesses | every kind |

Two more settings are read from a `machine` for breakdowns. Leave both out for a machine that
never breaks.

| Setting | Unit | Meaning |
|---|---|---|
| `mtbf_hours` | hours on the clock | Average time between breakdowns. It counts day and night. |
| `repair_hours` | hours | Average time to fix one. |

### What each kind must have

- `outsourced` needs `price_per_hour` or `price_per_job`.
- An `agent` with `review` other than `none` needs a `review_lane`.
- A lane setting (`handoff_lane`, `exception_lane`, `review_lane`) must name an internal lane.

### Starting numbers

These come from `process-defaults.yaml`. Every one of them is a guess, and the resource is marked
`assumed: true`.

| Kind | Starting numbers | Rate rule |
|---|---|---|
| `staff` | from the canvas lane: rate, people, hours a week, share of week | none |
| `part_time` | 1 person, 20 hours a week, 3 days a week, available 1 | rate is 0.9 times the lane rate |
| `outsourced` | turnaround `[1, 2, 5]` days, error rate 0.03, handoff 0.25 hours | price per hour is 1.3 times the lane rate |
| `overseas` | 1 person, 40 hours a week, 11 hours ahead, question rate 0.2, error factor 1.5, handoff 0.2 hours | rate is 0.3 times the lane rate |
| `agent` | $0.25 a run, $200 a month, run minutes `[0.5, 2, 6]`, 5 at once, error rate 0.06, exception rate 0.12, review `human_approves`, review touch share 0.15, catch rate 0.85 | none |
| `system` | $0.01 a run, $50 a month, 5 seconds, error rate 0.002 | none |
| `machine` | rate 50, 1 machine, 40 hours a week, available 1, error rate 0.01 | none |

## `process-defaults.yaml`

Every default number lives in one file. A file of the same name next to `twin.yaml` overrides
any key, one key at a time. The file is `src/twinflow/process/process-defaults.yaml`.

### `analysis`

| Key | Default | Meaning |
|---|---|---|
| `confidence` | 0.95 | The range on every mean and every paired gap |
| `warmup.count_by` | `arrival` | `arrival` counts jobs that arrive after warm-up. `finish` counts jobs that finish after it. |
| `warmup.count_open_jobs` | `false` | Jobs loaded from a state file count toward cost and lead time |
| `verdict.slower_limit` | 0.10 | The pick may be at most this much slower for the slow job (P90) |
| `verdict.escape_limit` | 1.0 | The pick may let at most this many more mistakes out in 100 jobs |
| `break_even.search_top` | 0.6 | The top of the error-rate search |
| `break_even.runs` | 8 | Model runs for each row, the two ends included |
| `break_even.replications` | 10 | Test runs for each model run |
| `sweep.volume_xs` | `[0.5, 0.75, 1, 1.5, 2, 3]` | The volume points of `process sweep --volume`, times today |
| `sweep.busy_limit` | 0.9 | At or above this a role is full |
| `sweep.busy_cap` | 1.5 | Busy is capped here in the file |
| `sweep.replications` | 10 | Test runs for each volume point |
| `forecast.late_chance` | 0.5 | An open job goes on the late list at this chance or more |
| `forecast.late_list_max` | 20 | The most jobs on the late list |
| `words.near_full` | 0.7 | Busy at or above this reads "close to full" |
| `words.mostly_guesses` | 0.5 | The share of guessed numbers that earns a caution |
| `words.cautions_max` | 3 | The most cautions on a page |
| `words.summary_max` | 10 | The most lines in a summary |
| `portfolio.top_n` | 3 | Top changes shown for a client |
| `portfolio.changes_max` | 10 | The most changes kept for a client |
| `portfolio.almost_full` | 0.8 | A role at or above this share is almost full |

### `resources`

| Key | Meaning |
|---|---|
| `limits.timezone_hours` | An overseas team may sit up to this many hours from you (14) |
| `limits.days_per_week_max` | Part-time days a week, from 1 up to this (5) |
| `limits.rate_decimals` | Rates made from a lane rate round to this many places (2) |
| `kinds.<kind>.source` | A sentence that says where the starting numbers come from |
| `kinds.<kind>.values` | The starting numbers for the kind |
| `kinds.<kind>.rate_factors` | Factors that scale the lane rate |
| `kinds.<kind>.lane_fields` | Settings that point at the lane (`handoff_lane`, `exception_lane`, `review_lane`) |
| `fallbacks.<kind>` | The number used when a `twin.yaml` resource leaves a setting out |

### `start`

Used by `twinflow process new`. A guess made here is marked `assumed`.

| Key | Default | Meaning |
|---|---|---|
| `jobs_per_month` | 20 | When nobody says how many jobs a month |
| `workdays_per_month` | 21.7 | An average month |
| `hours_per_day` | 8 | Hours in one working day |
| `people` | 1 | People in a lane nobody sized |
| `hours_per_week` | 40 | Hours a week for each person in a lane nobody sized |

### `compile`

How a canvas becomes an engine model.

| Key | Default | Meaning |
|---|---|---|
| `unlimited` | 500 | Heads or slots that stand for "no limit" |
| `day_start` | `"08:00"` | An in-house work window opens at this time each working day |
| `vendor_day_start` | `"08:00"` | An overseas team's day opens at this time, on their clock |
| `origin` | `"2026-01-05"` | Day 0 of a run that starts with no state file (a Monday) |
| `drain_days` | 260 | Working days after the last arrival for open work to finish |
| `window.min_won_jobs` | 30 | Each run should finish at least this many won jobs |
| `window.max_jobs` | 300 | A busy process stops the window at about this many new jobs |
| `window.max_days` | 1300 | Never look further than this many working days |
| `workers` | 0 | Processes for test runs side by side. 0 is one for each CPU. 1 is none. |
| `parallel_min_jobs` | 150 | Run side by side only when one test run has at least this many jobs |
| `attention.mode` | `rolling_budget` | `rolling_budget` or `daily_window`. How a role's `available` share works. |
| `attention.period_days` | 20 | Working days the rolling budget looks back over |

### `optimize`

Used by `twinflow process optimize`.

| Key | Default | Meaning |
|---|---|---|
| `budget` | 60 | The most mixes to try in the screen |
| `method` | `auto` | `auto`, `grid` or `greedy` |
| `screen_replications` | 3 | Test runs for each mix in the screen |
| `race_top` | 3 | The best few that go on to the race |
| `race_replications` | 10 | Test runs for each finalist, paired with today |
| `volume_x` | 1.0 | Search at this multiple of today's jobs a month |
| `weights.lead_p90_day` | 5.0 | Dollars for each working day on a slow job |
| `weights.escaped_per_100` | 2.5 | Dollars for each escaped mistake in 100 jobs |
| `space.resource_kinds` | agent, outsourced, overseas, part_time, system | Who else may take a step |
| `space.steps` | `{}` | A step id mapped to the resource ids it may take |
| `space.levers` | `all` | `all`, `none`, or a list of lever ids |
| `space.lanes` | `all` | `all`, `none`, or a list of lanes whose people may change |
| `space.people_change` | 1 | People for each lane: up or down by at most this |
| `space.people_min` | 1 | Never fewer people in a lane than this |
| `people_savings` | `process_share` | `process_share` or `full`. Pay counted for a person added or taken away. |
| `people_cost.weeks_per_month` | 4.33 | Weeks in a month |

## `state.yaml`

Where the work stands today. It does not change the config.

| Key | Meaning |
|---|---|
| `as_of` | The date. Required. Write it as `2026-12-01`. |
| `open_jobs` | A table file with the open jobs, such as `data/open-jobs.csv` |
| `jobs` | The same open jobs, written in the file |
| `out` | Who is out: `[{lane, from, to, people?}]` |
| `down` | What is down: `[{resource, from, to}]` |
| `calendar_exceptions` | A table file of absences |

- Any other key gets a warning.
- An `out` or `down` entry names a lane or resource in `twin.yaml` in `lane`, `resource` or `who`.
  `to` is optional. Without it, the day is just `from`.
- `people: 1` takes one of several people out. Without it, everyone is out.
- A job in `jobs` has `id` or `job_id`, `step`, `left_h` or `left_hours`, `done_share`,
  `due` or `due_date`, `priority`, `won`. `step` is a step id or name from the canvas.
- When a job gives `done_share` and no hours left, the twin works the hours left out of the step's
  typical touch time.

```yaml
as_of: 2026-12-01
open_jobs: data/open-jobs.csv
out:
  - {lane: order-desk, people: 1, from: 2026-12-03, to: 2026-12-04}
```

## The five table kinds

A header matches its column when case, spaces and dashes are ignored, so `Job ID` is `job_id`.
Dates are year-month-day (or an Excel date). A share is `90`, `90%` or `0.9`. A yes or no is
`yes`, `no`, `true`, `false`, `y`, `n`, `1`, `0` or `x` (x means yes). A blank cell reads as no value.
It is an error only in a column marked required. A fully blank row is skipped.

Files are `.csv`, `.json` (a list of objects, or `{"rows": [...]}`) or `.xlsx` (the first sheet,
or `file.xlsx#Sheet name`).

### `open_jobs`

| Column | Type, unit | Required | Also read as |
|---|---|---|---|
| `job_id` | text | yes | `work_order_id`, `order_id`, `work_order` |
| `step` | text | yes | |
| `left_hours` | number, hours, 0 or more | one of these two | `left_h`, `hours_left` |
| `done_share` | share | one of these two | `done`, `percent_done` |
| `due_date` | date | no | `due` |
| `priority` | whole number | no | |
| `won` | yes or no | no | |
| `qty` | number, units, 0 or more | no | |

A row needs `left_hours` or `done_share`.

### `labor`

| Column | Type, unit | Required |
|---|---|---|
| `person` | text | yes |
| `lane` | text | yes |
| `rate` | number, dollars per hour, 0 or more | no |
| `hours_per_week` | number, hours, 0 or more | no |
| `days_per_week` | whole number, days, 1 to 7 | no |
| `available` | share | no |
| `start_date` | date | no |
| `end_date` | date | no |

The labor table is checked and listed. It does not set the people numbers. Those come from
`twin.yaml`.

### `resources`

One row for each resource. The columns are `resource_id` (also `id` or `resource`), `kind`,
and one column for each setting in [every setting](#every-setting). `resource_id` and `kind`
are required. A cell for a setting that does not belong to the row's kind is an error.

### `calendar_exceptions`

| Column | Type | Required |
|---|---|---|
| `who` | text: a lane or resource id | yes |
| `who_kind` | `lane`, `resource` or `person` | no |
| `from` | date | yes |
| `to` | date, not before `from` | yes |
| `reason` | text | no |

### `steps`

Used by `twinflow process new --steps`. Every cell is read as text, and `process new` turns it
into numbers.

| Column | Meaning | Required |
|---|---|---|
| `step` | The step name | yes |
| `who` | The lane that does it | yes |
| `minutes` | Touch time: `10`, or `low-likely-high` such as `20-30-60` | yes |
| `wait_days` | Days of waiting after the step | no |
| `after` | The step it follows | no |
| `rate` | Dollars per hour | no |
| `people` | People in the lane | no |
| `right_first_time` | Share done right the first time | no |
| `share` | Share of jobs that take this step | no |
| `outside_days` | Days an outside party takes | no |
| `kind` | The kind of step | no |

## `process.json`, the canvas

The canvas comes from the process canvas tool, or from `twinflow process new`. twinflow reads it
and never changes it. A field it does not use is kept as it is. `schema_version` is optional
(1 when missing).

A range field is one number, or `[low, likely, high]`. A share is 0 to 1.

| Top key | Meaning |
|---|---|
| `schema_version` | Optional, 1 |
| `process` | `id`, `name`, `unit` (the word for one job, default `job`) |
| `economics` | Volume and money. See below. |
| `lanes` | The roles |
| `steps` | The steps |
| `levers` | Changes you could make |
| `constraint_lane` | The lane you think is the bottleneck |

### `economics`

| Key | Default | Meaning |
|---|---|---|
| `jobs_per_month` | 1 | Also read as `units_per_month` |
| `target_jobs_per_month` | `jobs_per_month` | Also read as `target_units_per_month` |
| `job_value` | 0 | Dollars for one job. Also read as `unit_value`. |
| `contribution_pct` | 1 | Share of the value that is profit |
| `win_rate` | none | Share of quotes won. Needed when a step is `per_quote`. |
| `hours_per_day` | 8 | Hours in a working day |
| `workdays_per_month` | 21.7 | Working days in a month |

### `lanes`

| Key | Default | Meaning |
|---|---|---|
| `id`, `name` | required | |
| `external` | `false` | A customer or vendor. It has no capacity and no cost. |
| `people` | 1 | |
| `hours_per_week` | 40 | |
| `available` | 1 | Share of the week on this process |
| `rate` | 0 | Dollars per hour |
| `proposed` | `false` | A lane that does not exist yet |

### `steps`

| Key | Meaning |
|---|---|
| `id`, `name`, `lane` | Required. `lane` is a lane id. |
| `phase` | A phase label from the canvas tool |
| `after` | A list of step ids this step follows |
| `touch` | Hands-on time in hours, a range |
| `wait` | Waiting time in days, a range |
| `elapsed` | Time an outside party takes, in days, a range |
| `changeover` | Setup time before each job, in hours, a range |
| `batch` | Jobs that share one changeover (1) |
| `people` | People the step needs (1) |
| `fpy` | Share done right the first time |
| `pca` | Share of errors caught |
| `rework`, `rework_wait` | Time to redo (hours), and wait before it (days), as ranges |
| `rework_to` | The step id where rework goes |
| `share` | Share of jobs that take this step |
| `per_quote` | `true` when the step is done once for each quote |
| `value` | A text value from the canvas tool, kept as it is |
| `work` | `brain`, `computer`, `mixed` or `hands` |
| `kind` | `start` or `end` mark the ends. `end` is where the finish is counted. |
| `with` | Other people a floor step needs at once: `{"operators": [0.3, 0.5, 1]}` |
| `actor`, `future_actor` | `human`, `agent` or `human_approves_agent` |

The chance of rework is `1 - fpy x pca`.

### `levers`

| Key | Meaning |
|---|---|
| `id`, `name` | Required |
| `tag`, `group` | Words for the report |
| `changes` | A list of changes. Each is `{economics: {...}}`, `{remove: <step id>}`, or `{step: <id>, set: {...}, lane: <id>, after: [...]}`. |
| `effort` | A whole number |
| `build_cost` | Dollars, once |
| `run_cost_month` | Dollars a month |
| `actor` | Who does the work after the change |

Levers apply in canvas order. A removed step's followers take its `after` list.

## What-if paths

A what-if file has a `label`, an optional `does`, an optional `kind`, and `changes`. `changes`
is a map of path to value. Paths may also sit at the top level of the file.

`kind` is one of `quality`, `downtime`, `labor`, `timing`, `volume`, `rush` or `mixed`. When you
leave it out, twinflow picks it from the paths.

| Path | What it changes |
|---|---|
| `steps[<id>].<field>` | A step: `touch`, `wait`, `elapsed`, `rework`, `rework_wait`, `changeover` (ranges), `fpy`, `pca`, `share` (shares), `people`, `batch`, `per_quote`, `lane` |
| `lanes[<id>].<field>` | A lane: `people`, `hours_per_week`, `available`, `rate` |
| `resources[<id>].<field>` | Any setting of that resource's kind |
| `economics.<field>` | Any economics key |
| `volume_x` | Volume as a multiple of today. Above 0. |
| `out` | A list of absences: `[{lane, from, to, people?}]`. Also `absences`. |
| `downtime` | A list: `[{resource, from, to}]`. Also `down`. |
| `rush` | A list of open job ids that go first |
| `locations[<id>].<field>`, `labor[...]`, `stocks[...]`, `machines[...]`, `defaults[...]` | An engine path, applied to the compiled model |

```yaml
label: CFO out next week, one more engineer
kind: labor
changes:
  lanes[engineer].people: 4
  steps[invoice].fpy: 0.8
  out: [{lane: cfo, from: 2026-12-08, to: 2026-12-12}]
```

- A what-if cannot change who does a step. Use a scenario in `twin.yaml` or `process try`.
- Several what-ifs stack in list order. A later value wins.
- A JSON file whose keys are engine paths with lists as values is a grid. Each point is one what-if.
- A bad path says what is wrong and suggests the close match.

## What a run writes

| File | Holds |
|---|---|
| `runs/<time>-<question>[-<what-if>]/process-results.json` | The answer, with the config, the state date and the what-if that made it |
| `runs/<time>-<question>/report.html` | The report page. See [Read the process report](how-to/read-the-process-report.md). |
| `<client>/twin/portfolio.json` and `portfolio.html` | The client portfolio from `twinflow process portfolio` |
