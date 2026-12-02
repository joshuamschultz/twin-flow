# The process twin

![One floor plate with three layers: a fixed grid of steps, work folders in place on it, and one glass card floating on top](images/headers/process-twin.webp)

The process twin runs any business process on the same engine as the floor twin. An
office process (order entry, quotes, billing) and a floor process (a routing on machines)
use the same folder, the same commands, and the same report. This page explains the parts.
To start, see [Model any process](how-to/model-any-process.md). For a full floor example,
see [`examples/process-twin/valve-cell/`](../examples/process-twin/valve-cell/README.md).

## Three inputs, kept apart

Every run is made of three inputs. Each one lives in its own file. One never changes another.

| Input | What it says | Changes | File |
|---|---|---|---|
| **Config** | What the process is: steps, routes, who does each step, rates, costs, time ranges, quality, breakdowns | Seldom. You keep it in version control. | `process.json` (the canvas), `twin.yaml`, `process-defaults.yaml` |
| **State** | Where the work is now: open jobs, the step each one is at, hours left, due dates, who is out, what is down | Every time you load new data | `state.yaml` and the tables in `data/` |
| **What-if** | One change for one question: "the mill is down two days", "the agent makes twice the mistakes" | Once per question | `whatifs/<name>.yaml` |

A run = config + state + what-if.

- Same config, new state: the daily **forecast**. "Which open orders will be late?"
- Same state, a what-if: a **decision test**. "What if a desk person is out next week?"
- Config with options in it: an **improve** run. "Is an AI agent worth it?"

Each result names the config it used, the state date (`as_of`), and the what-if. So you can
always tell which numbers made which answer.

## The folder

The command line and the web workspace use the same folder.

```
my-process/
  process.json            the canvas: steps, lanes, waits, quality (config)
  twin.yaml               who does the work, what it costs, the options to compare (config)
  process-defaults.yaml   optional: change any default number (config)
  state.yaml              as_of date, who is out, what is down, which tables hold open jobs (state)
  data/                   tables: open jobs, labor list (.csv, .json or .xlsx, same columns)
  whatifs/*.yaml          one file per what-if
  runs/<run-id>/          what each run wrote: process-results.json and report.html
```

- The canvas can come from the process canvas tool, or from a steps table with
  `twinflow process new`. A floor routing is a canvas too.
- A table can be CSV, JSON or Excel. The column names are the same in each. A header
  matches when case, spaces and dashes are ignored, so `Job ID` is `job_id`.
- An error names the file, the row and the column, in plain words.

## The three questions

`twinflow process run <folder> --question <question>` asks one of three questions.

| Question | It answers | It needs |
|---|---|---|
| `forecast` | When will each open job finish? Which ones will be late? When does the queue clear? | A state file. `state.yaml` in the folder is used when you give no `--state`. |
| `analysis` | What does one job cost, step by step? Where does the time go? Which role is busiest? How many mistakes get out? | The config only. |
| `improve` | Which option in `twin.yaml` is best? How many mistakes can a helper make before it stops paying? What happens with more work? | The config with `scenarios:` in it. |

Three more commands test changes without editing `twin.yaml`:

- `twinflow process try` tries one change of who does a step.
- `twinflow process sweep --errors` finds how many mistakes a helper can make. `--volume` adds more work a month.
- `twinflow process optimize` searches who does each step, levers and people for the best mix.

`twinflow process compare` puts two or more runs side by side.

## Who does the work: resource kinds

Each step is done by a resource. Today, each step is done by its canvas lane (the same id in
`twin.yaml`). An option can give a step to another resource.

| Kind | What it is | The numbers that matter |
|---|---|---|
| `staff` | People on your payroll | `rate`, `people`, `hours_per_week`, `available` (share of their week on this process) |
| `part_time` | Part-time people | the same, plus `days_per_week` |
| `outsourced` | An outside firm that does the step and sends it back | `price_per_hour` or `price_per_job`, `turnaround` (days), `error_rate`, `handoff_hours` |
| `overseas` | A team in another time zone | `rate`, `tz_offset_hours`, `question_rate` (share of jobs that come back with a question), `error_factor` |
| `agent` | An AI agent | `cost_per_run`, `platform_month`, `run_minutes`, `error_rate`, `exception_rate`, `review`, `review_hours`, `catch_rate` |
| `system` | Software that does the step with no person | `cost_per_run`, `platform_month`, `run_seconds`, `error_rate` |
| `machine` | A machine on the floor | `rate`, `count`, `hours_per_week`, and for breakdowns `mtbf_hours` and `repair_hours` |

Rules the twin keeps:

- An AI agent never takes a `hands` step (work you do with your hands). It can take
  `computer` and `brain` steps. Mark each step's `work` in the canvas.
- A step on an outside lane (a customer, a carrier) stays where it is.
- A floor step can need a person and a machine at once. Put the person's hours in the
  step's `with` field: `"with": {"operators": [0.3, 0.5, 1]}`.
- A setup before each job is the step's `changeover`. A `batch` larger than 1 shares one
  changeover across that many jobs.
- A machine breaks down at random. `mtbf_hours` is the average time between breakdowns,
  counted on the clock (it runs day and night). `repair_hours` is the average time to fix
  one. The results show the repair hours a month for each machine (`down_hours_per_month`).

Every number you leave out comes from `process-defaults.yaml` and is marked as a guess.
`twinflow process check` lists the guesses, so you know which numbers to replace first.

## What the numbers mean

- **Cost per job**: the people hours, machine hours, run costs and outside fees for one
  finished job, plus the cost of mistakes that got out (`escape_cost` in `twin.yaml`).
- **Working days start to end**: lead time. The report gives the typical job (P50) and the
  slow job (P90: 9 in 10 finish within this).
- **Busy**: hours of work a month divided by the hours the role has for this process. Near
  100%, work piles up.
- **Escaped errors**: mistakes that get past every check, per 100 jobs.
- **Range**: each answer is the mean of many test runs. The 95% range shows how sure it is.
  Every option uses the same random draws as today, so a gap comes from the change, not luck.
- **The pick**: an improve run picks the option that adds the most money a month, but only
  if slow jobs are at most 10% slower than today and at most 1 more mistake in 100 gets out.
  The twin picks. You decide.

## What it cannot do yet

- The labor table in `data/` is checked and listed, but it does not set the people numbers.
  Those come from `twin.yaml`. Keep the two the same.
- A what-if changes numbers (steps, lanes, resources, volume, who is out, what is down). It
  cannot change who does a step. Put that in `twin.yaml` as a scenario, or use `process try`.
- A breakdown runs on the clock day and night, so some repair hours fall when the machine
  is closed. Those hours cost no work.
- A forecast plays the open jobs you load. It does not add new orders that arrive later.
