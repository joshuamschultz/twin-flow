# CLI reference

![A keyboard and a plain screen with a block cursor, linked to a small factory model](images/headers/cli.webp)

Every command returns a process exit code (0 = success) and never raises past the
boundary. Run inside your virtualenv (`. .venv/bin/activate`).

## Report pages

Several commands write an HTML page. Each page is one file that works offline. Open it in
a web browser. The commands print the path of the page they wrote.

| Page | Written by | What it answers |
|------|------------|-----------------|
| `race.html` | `twinflow policies race`, `twinflow improve` | Which rule earns the most, and by how much? |
| `report.html` | `twinflow run`, `twinflow report` | Will my orders finish on time, where is the choke point, and what one change helps most? |
| `sweep.html` | `twinflow balance`, `twinflow optimize` | Which lever value helps most, and how sure are we? |
| `states.html` | `twinflow states --html`, `twinflow markov --html` | Which situations does the plant live in, and where does it lose money? |
| `improve.html` | `twinflow improve` | Did the new rule win, and can I trust the result? |
| `project.html` | `twinflow extensions check --html` | What is broken, what does the twin hold, and which rules can race? |

The DECISIONS pages in the workspace show the same views for every race, run, sweep and
state map that was published. See [`docs/frontend.md`](frontend.md).

## `twinflow validate <model>`

Check a `model.yaml` before running. Prints one line per problem found (path +
message); exit 0 means the model may run.

```bash
twinflow validate examples/cnc-shop/model.yaml
```

## `twinflow run <model> --plan <plan> --reps N`

Simulate `N` replications and write a run folder under `runs/<run-id>/` containing
`report.html` (the run viewer), `kpis.json`, `intervals.json`, `run_meta.json`, `plan.json`
and `run_detail.json`, plus the event and
resource tables described in [data contracts](data.md).

```bash
twinflow run examples/cnc-shop/model.yaml --plan examples/cnc-shop/plan.csv --reps 30
```

The command prints the run id and the path of `report.html`. Open `report.html` in a browser.
To write it again later, run `twinflow report <run-id> --out html`.

Use `--reps` greater than 1 to estimate confidence intervals. The report shows a
mean and interval for supported aggregate metrics.

The console summary shows completed orders out of the total, on-time count and percentage,
late count, and makespan in hours. With multiple replications these console figures describe
replication 1 (the representative run), marked `rep 1 of N`; the report's aggregate
intervals use all replications. With `--reps 1`, there is no `rep 1 of 1` note and no
multi-replication interval. If orders remain incomplete, the console prints a warning with
possible causes, including reaching the horizon, quality-gate scrap, or a resource deadlock.

Add `--orders` to print one line per order after the summary: its due time, the typical
finish (the middle of the runs), the bad-case finish (9 runs in 10 are done by then), and
how many runs it was late in. Then the three busiest work centers, which point at the
bottleneck. When the shop file has a work calendar, the times print as dates.

```bash
twinflow run shop.yaml --plan data/open-orders.csv --reps 20 --orders
```

A plan may give `start_date` and `due_date` as calendar dates (`2026-11-20` or
`2026-11-20 15:30`) when the shop file has a work calendar. The calendar's `origin` is
time zero. A due date with no time means the end of that day; a start before the origin
releases at once. See [`examples/showcase/cnc-job-shop/`](../examples/showcase/cnc-job-shop/).

## `twinflow scenario run <capsule> [--reps N] [--seed S] [--out DIR] [--summary]`

Run a capsule and print its result as JSON. With `--summary`, print a few plain lines
instead: profit per run for a make-to-stock plant, the on-time share for a shop, or one
line per customer order (typical and bad-case ready dates, chance of on time, short
parts) for a supply network. The last line names the full `result.json`.

A capsule opened from a folder may point at input files next to it. `model: shop.yaml`
reads the model from a YAML file. A list one level inside `model` or `snapshot` may be a
CSV file name, such as `products: data/products.csv` or `orders: data/customer-orders.csv`.
Each row is one item; numbers become numbers, a blank cell leaves the field out, and a
header like `delay_risk.maximum_days` makes a nested field. Every file must be inside the
capsule's folder. See [`examples/showcase/`](../examples/showcase/).

Other flags: `--seed S` (default: the capsule's `experiment.seed`) and `--reps N` (default: the
capsule's `experiment.replications`; allowed 1 to 50). `--out DIR` names the output folder. It
must be new or empty. The default is `runs/<new id>/`. A capsule with an error prints each
problem on stderr and exits 1.

## `twinflow scenario import <model> <plan> --out FILE`

Turn an old `model.yaml` and its plan file into one capsule (`*.twin.yaml`). The command
prints the path it wrote.

```bash
twinflow scenario import examples/cnc-shop/model.yaml examples/cnc-shop/plan.csv --out cnc.twin.yaml
twinflow scenario run cnc.twin.yaml --reps 5 --summary
```

## `twinflow scenario validate <capsule>`

Check a capsule. `capsule` is a `.twin.yaml` file, or a folder that holds exactly one. Prints
one line per problem, `error: <path>: <what is wrong> Fix: <how>`. Exit 0 means no errors.
Warnings print too, and do not change the exit code.

```bash
twinflow scenario validate examples/molding-press/molding-press.twin.yaml
```

## `twinflow scenario export <capsule> --out FILE`

Read a capsule and write a clean copy to `FILE`. The command prints the path. Use it to
move a capsule that points at input files into one file.

```bash
twinflow scenario export examples/molding-press/molding-press.twin.yaml --out copy.twin.yaml
```

## `twinflow scenario schema`

Print the JSON Schema of a capsule. The same text is at `GET /api/workspace/schema`. Use it
to check a capsule in your own tools.

```bash
twinflow scenario schema > capsule.schema.json
```

## `twinflow balance <model> --plan <plan> --sweep <sweep.json> --reps N`

Run a declared lever grid and report every point side by side, fairly paired with
common random numbers. The sweep file is plain JSON:

```json
{ "labor.pools[0].headcount": [2, 3, 4] }
```

```bash
twinflow balance examples/cnc-shop/model.yaml --plan examples/cnc-shop/plan.csv \
  --sweep sweep.json --reps 30
```

The command prints and writes `summary.json` in the sweep output directory. Each point
includes its lever values, replication count, mean `on_time_pct`, and mean `busy_hours`
(the legacy sweep's total machine `run_hours`), and `late_orders_per_run`. With `--run <run-id>`
the sweep is linked to that run (`sweep_meta.json`), and the run's viewer lists the changes,
best first.

## `twinflow report <run-id> --out html`

Write `report.html` again for an already-completed run, from the files in its run folder.
Use it after `twinflow balance --run <run-id>` so the run viewer shows the tested changes.

## `twinflow optimize <model> --plan <plan> --lever PATH:MIN:MAX[:STEP] ...`

Search an integer lever space for the scenario a named objective prefers, via a named
optimizer, and print the winner with its confidence band. Repeat `--lever` for more
than one knob. The twin scores the options; it proposes no commit. The decision stays
yours.

```bash
twinflow optimize examples/cnc-shop/model.yaml --plan examples/cnc-shop/plan.csv \
  --lever labor.pools[0].headcount:2:6 \
  --objective on_time_pct --optimizer hill_climb --budget 12 --reps 12
```

| Flag | Default | Meaning |
|---|---|---|
| `--lever` | (required) | `PATH:MIN:MAX[:STEP]`; a dot-path lever and its integer search range |
| `--objective` | `on_time_pct` | one of the registered objectives (see [modules.md](modules.md)) |
| `--optimizer` | `hill_climb` | `grid`, `random`, `hill_climb`, or `genetic` |
| `--budget` | 12 | maximum real (simulated) evaluations |
| `--reps` | 12 | replications per evaluation (the confidence band) |
| `--seed` | 0 | seeds the optimizer's own randomness |

## `twinflow states <run_dir> [--view NAME] [--top K] [--project DIR] [--html]`

Summarise the moves a run captured. `run_dir` is one run folder, or a folder that holds
replication folders (the `--out` folder of `twinflow scenario run`). The summary shows how
many runs, episodes and moves were found, the time span, the number of different states, the
top states by share of moves (default 10, view `family`), and the money by part (revenue,
production, setup, holding, lost sales, late).

```bash
twinflow scenario run examples/molding-press/molding-press.twin.yaml --reps 2 --out out
twinflow states out --view full --top 5
```

Add `--html` to also write `states.html` into the run folder. The page answers: which
situations does the plant live in, which ones cost money, and where does the money go.

A make-to-stock run writes its moves by itself. A factory (discrete-event) run writes them
only when the capsule has `experiment.state_capture`, for example
`state_capture: {every_hours: 4}`. If no moves are found, the command says so, names the
folder and tells you how to turn capture on (exit 1).

The `family` view needs product facts (families and demand rates). A make-to-stock run
leaves them in `scenario.json` beside its replication folders. When they are missing, as in
a factory run, the command prints a note and uses the `full` view. The views you define in
`model.state_groups` can be named with `--view`. To use a view file from a project's
`views/` folder (or the project's own views), add `--project DIR`; the project's model facts
are used too. If a run has only a few moves, `states` says so and tells you to lower
`experiment.state_capture.every_hours`.

## `twinflow markov <run_dir> [--view NAME] [--top K] [--min-prob P] [--out DIR] [--project DIR] [--html]`

Estimate how the plant moves from state to state, print the top states and the likely
moves, and write `markov.json` and `markov.mmd` (a Mermaid chart) into the run folder, or
into `--out`. `--top` is how many states to keep (default 15). `--min-prob` hides arrows
less likely than `P` (default 0.05). The view rules and the fallback note are the same as
for `twinflow states`.

```bash
twinflow markov out --view simple --top 8
```

Add `--html` to also write `states.html`, the same page as `twinflow states --html`.

Exit codes for both commands: 0 ok, 1 a problem you can fix (the message names the path and
the fix), 2 an internal failure.

## `twinflow extensions list|check <project>`

Look at the extension files of a project folder (it holds one `*.twin.yaml` capsule).

`list` prints one row per extension: its kind (policy, reward, view, feature, demand,
observation, engine), its name, its source (`builtin` or `project`), what it overrides, and
how many problems it has. A project file with the name of a built-in replaces it, and the
`overrides` column says so. Add `--json` for a machine-readable list.

`check` runs every extension on sample states and prints each problem in plain words: the
file and line, what is wrong and how to fix it. It exits 1 when any problem is an error,
and 0 otherwise.

```bash
twinflow extensions list examples/molding-press
twinflow extensions check examples/molding-press
twinflow extensions check examples/molding-press --html
```

`check --html` also writes `project.html` into the project folder. The page answers: what is
broken, what the twin holds, and which rules can race. It lists the problems first.

A folder that does not exist, or has no capsule, gives exit 1 with a message that names the
path and the fix.

## `twinflow policies list|check|race <project>`

Work with the policy files of a make-to-stock project or a custom engine. A policy is a
short Python file that picks what to make next.

`list` shows every policy: its name, where it comes from (`builtin` or `project`), its
decision type, the settings the race can tune, and how many problems it has.

`check` runs the policy files on sample states and prints each problem in plain words.
It leaves out other kinds of extension files, so use `extensions check` for those. It exits
1 when a problem is an error, and 0 otherwise.

`race` runs every policy on the same random demand and prints a ranking:

```bash
twinflow policies race examples/molding-press --episodes 20
```

The table shows rank, policy, score, dollars per run with a 95% range, fill rate and
changeovers per run. Dollars are always shown, so you can see when a policy wins on your
score but loses money. The command prints one progress line for each policy, lists any
policy it had to skip and why, and prints the path of `race.html`.

| Flag | What it does |
|------|--------------|
| `--policies DIR` | Race the files in `DIR` instead of the project's `policies/` folder. Built-in policies still run. |
| `--episodes N` | How many runs each policy gets. The default is the capsule's `experiment.race.episodes` (200). |
| `--seed S` | The seed for the demand draws. |
| `--out DIR` | Where to write `race.json` and `race.html`. The default is `<project>/runs/race-<UTC time>/`. |
| `--observation NAME` | What the policies may see, like `bucketed`. The default is the capsule's `experiment.observation`. |
| `--workspace DIR` | Publish the race into a workspace folder, so it shows on the DECISIONS pages. The default is `$TWINFLOW_WORKSPACE_ROOT`, when that is set. |

`race.html` answers: which rule earns the most, is the gain real, and when does it pull ahead
of today's rule. The page has these parts: why the pick wins, all rules side by side, a floor
replay, a what-if panel for your own cost numbers, and the details.

To see the race in the workspace, publish it and start the service with the same folder:

```bash
twinflow policies race examples/molding-press --episodes 20 --workspace .twinflow-workspace
twinflow serve --workspace-root .twinflow-workspace
```

Then open DECISIONS > Rule races in the web app. Set `TWINFLOW_WORKSPACE_ROOT` once to skip the
`--workspace` flag.

The race also writes `scenario.json` beside `race.json`, so `twinflow states` and
`twinflow markov` can read the kept moves in `policies/<name>/` with the plant's own views
(for example `--view simple`).

Exit codes for all three: 0 ok, 1 a problem you can fix (a missing folder, a capsule that
is not make-to-stock or custom, a broken file, a bad flag), 2 an internal failure.

## `twinflow improve <project> --candidate FILE [--replace] [--episodes N] [--seed S] [--out DIR]`

Try a new policy file against the ones you have. The candidate and your current policies
play the same random demand. The candidate is copied into `policies/` only when both are true:

- it ranks first, and
- its lead over the previous best is proven. The default rule is that the 95% range of the
  paired difference in score is above zero. The capsule can set `experiment.race.promote_rule`
  to `mean_above_zero` to ask only that the average is above zero.

```bash
twinflow improve examples/molding-press --candidate my_rule.py
```

The command prints the score and dollars of both policies and the difference between them.
When the candidate wins, it prints where the file went. When it does not, it prints why and
copies nothing. Either way the exit code is 0. A file that does not exist, a policy that
fails to load or breaks, or a project with no policies gives exit 1.

- If `policies/` already has a file with the same name, the command stops with exit 1.
  Add `--replace` to overwrite it when the candidate wins. The old copy is not in the race.
- If your project has no policy files, the candidate is raced against the built-in policies.
- `improve.json` (in `--out`, default `<project>/runs/improve-<UTC time>/`) holds the proof:
  both policies, their settings, both ranges, the seeds and the reason. `race.json` and
  `race.html` are written next to it.
- `improve.html` is the page for the same result. It answers: did the new rule win, can you
  trust it (a checklist of passes and fails), and how did the two rules do. Open it in a browser.

## `twinflow new <folder> --template NAME` and `twinflow new --list`

Start a new project from a template. `--list` shows the templates:

| Template | What you get |
|----------|--------------|
| `make-to-stock` | The molding press from `examples/molding-press`, with two policy files. |
| `job-shop` | The CNC shop with state capture and money turned on, and one dispatch rule file. |
| `custom-engine` | A small Python world (a bakery) in `engines/`, a capsule, one policy and a README. |

```bash
twinflow new my-plant --template make-to-stock
twinflow extensions check my-plant
twinflow policies race my-plant --episodes 50
```

The capsule in the new folder is named after the folder (`my-plant.twin.yaml`). Every
template has a README in plain words. The command stops with exit 1 when the folder is not
empty, and changes nothing. The `job-shop` template is a discrete-event twin: run it with
`twinflow scenario run`, then read it with `twinflow states`. `policies race` and
`extensions check` are for make-to-stock and custom projects.

## `twinflow process <command>`

Model any business process: an office process, a floor routing, or a mix. The folder, the
keys and the tables are in [process reference](process-reference.md). The ideas are in
[the process twin](process-twin.md). Every `process` command takes a project folder.

Exit codes for all nine commands: 0 ok, 1 a problem you can fix (the message names the file
and the fix), 2 an internal failure. Each run saves `process-results.json` and `report.html`
in `<project>/runs/<time>-<question>/`.

| Command | What it does |
|---|---|
| `process new` | Start a project from a steps table or a few questions |
| `process init` | Write a starting `twin.yaml` next to a `process.json` |
| `process check` | Check a project and list what to fix |
| `process run` | Ask one question: forecast, analysis or improve |
| `process compare` | Put two or more runs side by side |
| `process try` | Try one change of who does a step |
| `process sweep` | Test more volume, or how many mistakes a helper can make |
| `process portfolio` | Run every process of a client and add them up |
| `process optimize` | Search for the best mix of who does what |

### `twinflow process new <dir> (--steps FILE | --ask) [--name NAME] [--per-month N]`

Make a new project folder with `process.json` and `twin.yaml`. Give a steps table
(`--steps`, a CSV with `step`, `who` and `minutes`, and optional `wait_days`), or answer a few
questions (`--ask`). The command lists every number it had to guess.

| Flag | Meaning |
|---|---|
| `--steps FILE` | A CSV with `step, who, minutes` and optional `wait_days`. See the `steps` table in the [process reference](process-reference.md#the-five-table-kinds). |
| `--ask` | Answer a few questions instead of giving a file. |
| `--name NAME` | What you call the process. Default: the folder name. |
| `--per-month N` | How many jobs you do in a month. Default: `start.jobs_per_month` in `process-defaults.yaml`. |

```bash
twinflow process new my-quotes --steps steps.csv --per-month 40
```

```text
Made My Quotes: 2 steps.
  Canvas: my-quotes/process.json
  Setup:  my-quotes/twin.yaml
Next: twinflow process run my-quotes --question analysis
```

Guide: [Model any process](how-to/model-any-process.md).

### `twinflow process init <dir> [--force]`

You have a `process.json` from the canvas tool but no `twin.yaml`. This writes a starting
`twin.yaml`: one staff resource for each internal lane, and one scenario for each lever. It
stops if `twin.yaml` is already there. Add `--force` to replace it.

```bash
twinflow process init my-process
```

Guide: [Model any process](how-to/model-any-process.md).

### `twinflow process check <dir>`

Read the whole folder and print what is wrong, what to check later, how many numbers are
guesses, and the what-ifs it found. Exit 1 when there is a problem to fix first.

```bash
twinflow process check examples/process-twin/order-to-cash
```

```text
Ready to run. Office process, counted in orders.
3 things to check later:
  - twin.yaml resources.order_agent: The numbers for order_agent are guesses. ...
8 key numbers are guesses. Run setup in the workspace or edit twin.yaml.
What-ifs: agent-mistakes, billing-firm-slow, billing-out, overseas-questions
```

Guide: [Model any process](how-to/model-any-process.md).

### `twinflow process run <dir> --question forecast|analysis|improve [flags]`

Ask one question. `--question` is required.

| Flag | Default | Meaning |
|---|---|---|
| `--question` | (required) | `forecast`, `analysis` or `improve` |
| `--state FILE` | `state.yaml` in the folder | The state file to start from. A forecast needs one. |
| `--whatif FILE` | none | A what-if file, relative to the project folder. Give it more than once. Each file is its own run. |
| `--together` | off | Stack every `--whatif` into one run instead. |
| `--runs N` | `replications` in `twin.yaml` (30) | Test runs for each scenario |
| `--seed S` | `seed` in `twin.yaml` (7) | Same seed, same answer |
| `--days N` | `horizon_days` in `twin.yaml` (130) | Working days to play |

```bash
twinflow process run examples/process-twin/order-to-cash --question forecast \
  --whatif whatifs/billing-out.yaml --runs 5
```

```text
4 of 14 open orders may be late.
  On time: 9 of 14
  Likely late: 4
  Queue clears about 2027-02-09
  Most work waiting: order-desk
  Saved: .../runs/20261201-224504-forecast-billing-out
```

Guides: [Load today's state and forecast](how-to/load-todays-state-and-forecast.md) and
[Write a what-if](how-to/write-a-what-if.md).

### `twinflow process compare <run> <run> [...]`

Put two or more run folders side by side. Each folder must hold `process-results.json`.
It prints the cheapest run, a table, and one line for each run.

```bash
twinflow process compare my-process/runs/20261201-224357-analysis my-process/runs/20261201-224156-forecast
```

Guide: [Compare runs](how-to/compare-runs.md).

### `twinflow process try <dir> --set STEP=RESOURCE [--runs N] [--seed S] [--days N]`

Try one change of who does a step, against today. `--set` is `step=resource`, or
`step=kind:resource` (for example `quote=agent:order_agent`). Give `--set` more than once for
more steps. It prints the cost, the time and the gain a month against today.

```bash
twinflow process try examples/process-twin/order-to-cash --set enter-the-order=order_agent
```

```text
  Working days start to end: 42 (9 in 10 within 50)
  Gain a month vs today: $1,141
  Busiest: billing at 80%
  Saved: .../runs/20261201-224609-try
  The change: $38 per order, today $43.
```

Guide: [Optimize a process](how-to/optimize-a-process.md).

### `twinflow process sweep <dir> (--volume | --errors) [--runs N] [--seed S]`

Pick one of two tests:

- `--volume`: more and more work a month. It finds the point where a role fills up.
- `--errors`: how many mistakes a helper can make before it stops paying.

```bash
twinflow process sweep examples/process-twin/order-to-cash --volume --runs 3
```

```text
Order desk fills up first, at about 240 orders a month (1 times today).
  0.5x (120 a month): $42 per order, 42 days typical, 49 days for 9 in 10
  ...
  3x (720 a month): $42 per order, 59 days typical, 67 days for 9 in 10
```

The volume points (`0.5x` to `3x`) come from `analysis.sweep.volume_xs` in
`process-defaults.yaml`. Guide: [Optimize a process](how-to/optimize-a-process.md).

### `twinflow process portfolio <client_dir> [--write] [--out DIR] [--runs N] [--seed S] [--days N]`

Run every process of a client and add them up. `client_dir` holds a `process-canvas/` folder
with one folder for each process. It prints the one-line answer and the top changes, and writes
`portfolio.json` and `portfolio.html`.

| Flag | Meaning |
|---|---|
| `--write` | Also write each process report to `<canvas>/twin/`. |
| `--out DIR` | Where `portfolio.json` and `portfolio.html` go. Default: `<client>/twin`. |
| `--runs`, `--seed`, `--days` | The same as `process run`. |

```bash
twinflow process portfolio my-client --runs 10
```

A process that cannot run is listed with its reason. The others still run.

### `twinflow process optimize <dir> [--budget N] [--seed S]`

Search who does each step, which levers to pull and how many people, for the best mix. It
screens many mixes with a few test runs, then races the best few against today. The settings
(`optimize.*`) are in [process reference](process-reference.md#process-defaultsyaml).

| Flag | Default | Meaning |
|---|---|---|
| `--budget N` | `optimize.budget` (60) | The most mixes to try |
| `--seed S` | `seed` in `twin.yaml` | Same seed, same answer |

```bash
twinflow process optimize examples/process-twin/order-to-cash --budget 20
```

Guide: [Optimize a process](how-to/optimize-a-process.md).

## `twinflow data import|events|snapshot|validate-forecasts`

Operational data from your ERP. Events go into a SQLite file. A snapshot is what you knew at one
moment. Every command prints JSON, and exits 0 on success or 1 on an error you can fix.
The formats are in [data contracts](data.md) and [ERP schema](enterprise/ERP-SCHEMA.md).

### `twinflow data import --db DB <input>`

Load events from a JSON file (an array or one object) or a JSONL file into `DB`. Repeat
events are skipped. It prints `{"inserted": N, "duplicates": M}`.

```bash
twinflow data import --db plant.sqlite events.jsonl
```

### `twinflow data events --db DB [--known-at TIME] [--occurred-through TIME]`

Print the events in `DB`. `--known-at` keeps only what the system knew at that time.
`--occurred-through` keeps only events that happened up to that time. Times are ISO 8601.

```bash
twinflow data events --db plant.sqlite --known-at 2026-12-01T08:00:00Z
```

### `twinflow data snapshot --db DB --known-at TIME [--occurred-through TIME] [--freshness-rules FILE] [--save]`

Build the snapshot as known at `--known-at`. `--freshness-rules` is a JSON array of rules, each
with `name` and `maximum_age_seconds`, and optional `source` and `entity_type`. Old data is
flagged. `--save` also stores the snapshot in the database.

```bash
twinflow data snapshot --db plant.sqlite --known-at 2026-12-01T08:00:00Z --save
```

### `twinflow data validate-forecasts <forecasts> <actuals>`

Score past forecasts against what happened (a backtest). Both files are JSON arrays.
A forecast row has `item_id`, `decision_at`, `point_date`, and optional `quantiles`, `segment`
and `baseline_date`. An actual row has `item_id` and `observed_date`, or `censored_at` when the
item was not done yet.

```bash
twinflow data validate-forecasts forecasts.json actuals.json
```

## `twinflow schedule <request> [--solver NAME] [--time-limit SECONDS]`

Solve one finite-capacity schedule. `request` is a `SolveRequest` JSON file with
`schema_version` `2.0`. The command prints the result as JSON. It exits 0 when the plan is
verified, and 1 when it is not or the request is bad.

| Flag | Default | Meaning |
|---|---|---|
| `--solver NAME` | `baseline` | A registered solver name |
| `--time-limit SECONDS` | the profile budget | At most 30 |

```bash
twinflow schedule examples/scheduling/problem.json --time-limit 10
```

The model and the issue codes are in the [RM-06 spec](enterprise/rm-06/SPEC.md). The sample
files are in [`examples/scheduling/`](../examples/scheduling/README.md).

## `twinflow admin <command>`

Offline tools for the person who runs the service. They work on files, not on a running server.
Exit 0 is ok, 1 is an error you can fix, 2 is a missing setting.

| Command | What it does |
|---|---|
| `admin backup --workspace DIR --out FILE` | Pack a workspace folder into one archive. Prints JSON. |
| `admin restore --workspace DIR <archive>` | Unpack an archive into a workspace folder. Prints JSON. |
| `admin token new --caller NAME --scopes LIST [--days N \| --no-expiry] [--tokens-file FILE]` | Make a caller token. It prints the token once, and stores only its hash. |
| `admin signing-key new --out FILE` | Write a new Ed25519 service key. It prints only the key id. |

A workspace is a folder the service made. It holds the workspace database. `backup` stops with
an error when the folder has none.

`--scopes` is a comma list from `read`, `plan` and `admin`. `--days` defaults to 90.
`--tokens-file` defaults to `$TWINFLOW_TOKENS_FILE`; the command exits 2 when neither is set.

```bash
twinflow admin backup --workspace .twinflow-workspace --out backup.tar
twinflow admin restore --workspace restored-workspace backup.tar
twinflow admin token new --caller planner --scopes read,plan --tokens-file tokens.json
twinflow admin signing-key new --out service.key
```

Which scope can call which route is in [the REST API](api.md#who-may-call).

## `twinflow serve [--host --port --models-root --workspace-root]`

Start the local REST API (needs the `api` extra). Defaults to `127.0.0.1:8000` and
serves the example floors under `examples/`.

```bash
twinflow serve --port 8000
```

| Flag | Default | Meaning |
|---|---|---|
| `--host` | `127.0.0.1` | The address to listen on. Any other address needs `TWINFLOW_TOKENS_FILE` and a signing key. |
| `--port` | 8000 | The port |
| `--models-root` | `examples` | The folder of example floors the `/api/models` routes read |
| `--workspace-root` | `.twinflow-workspace` | The folder the DECISIONS pages and the workspace read |

`--workspace-root` is the folder the DECISIONS pages read. Races published with `--workspace`
or `TWINFLOW_WORKSPACE_ROOT` appear there.

These settings come from the environment, not from flags: `TWINFLOW_TOKENS_FILE` (caller
tokens), `TWINFLOW_SIGNING_KEY_FILE` (the service key), `TWINFLOW_ALLOWED_HOSTS`,
`TWINFLOW_CORS_ORIGINS`, `TWINFLOW_MCP_ALLOWED_ORIGINS` (comma lists), and
`TWINFLOW_PROCESS_PORT`.

See [api.md](api.md) for the endpoints and [frontend.md](frontend.md) for the UI. The
workspace flows and limits are in the [workspace guide](enterprise/README.md) and the
[agent integration guide](enterprise/AGENT-GUIDE.md).
