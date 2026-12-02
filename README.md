<div align="center">

<img src="docs/header.webp" alt="twinflow: a machining line beside its glowing digital twin and a supply network" width="100%">

### A digital twin of your business. Test the change before you make it.

**One engine for the shop floor, the front office, and the back office. Load your data, run it, and ask what happens next.**

Release `0.4.0-alpha.1` · Python `0.4.0a1` · web `0.4.0-alpha.1`

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-0b2340)](#status--quality)
[![recorded test evidence](https://img.shields.io/badge/release%20evidence-689%20tests%20recorded-1aa179)](#status--quality)
[![mypy](https://img.shields.io/badge/mypy-strict-2bb5b5)](#status--quality)
[![lint](https://img.shields.io/badge/lint-ruff-46a2f1)](#status--quality)
[![status](https://img.shields.io/badge/status-alpha-f5a623)](#release-scope-and-roadmap)
[![license](https://img.shields.io/badge/license-proprietary-6e7681)](#license)

**[Quick start](#quick-start)  ·  [Workspace](#workspace)  ·  [For AI agents](#for-ai-agents)  ·  [Docs](#docs-map)  ·  [Status](#status--quality)**

</div>

---

## What it is

twinflow builds a working software copy of how your business runs. You test changes on the copy before you touch the real thing.

## The problem

Most businesses plan with a spreadsheet and a good guess. Then a rush order comes in, a person calls in sick, or a machine breaks. A spreadsheet cannot tell you what happens next. It also cannot tell you how sure it is.

> You stop promising dates you cannot hit. You stop hiring for work that is not there.

## One system for every process

The same engine runs a machine shop, an order desk, an invoice run, or a payroll cycle. You do not learn a new tool for each one.

1. **Put your data in a folder.** Config, state, and data tables. See the table below.
2. **Import it and run the engine.** The engine is a discrete-event simulation. It moves each job through each step, one event at a time. Config stays the same. State changes each time you load new data. A what-if is one named change. A run is config + state + what-if.
3. **Ask one of three questions.** See the table after the folder table.
4. **Use the workspace or the command line.** Both read the same folder.

**What goes in the folder**

| Part | Files | How often it changes |
|---|---|---|
| **Config** | `process.json` (process canvas) or `model.yaml` (plant), `twin.yaml`, `process-defaults.yaml` | Seldom |
| **State** | `state.yaml`: the as-of date, who is out, what is down, which tables hold open work | Every load |
| **Data tables** | CSV, JSON, or Excel: open jobs or work orders, labor list, resource list, calendar exceptions | Every load |
| **What-ifs** | `whatifs/*.yaml`: one named change per question | Per question |

**The three questions**

| Question | What it answers | What you get back |
|---|---|---|
| **Forecast**: When will it be done? | Finish dates for each open job | Finish dates, on-time %, the late list, when the queue clears |
| **Analysis**: Where do time and money go? | Cost and time for each step | Cost per job, time per step, who is loaded, errors, volume |
| **Improve**: What should we change? | Options compared with today | Each option next to today, the best pick, payback time, an optimizer search |

The twin scores each option and makes a pick. You make the call.

---

## Who does the work

Any step can be done by a resource. A step can move from one kind to another with a single change in a what-if.

| Kind | What it is | Numbers you set |
|---|---|---|
| **Staff** | People on your payroll | Pay rate, number of people, hours a week, share of time on this process |
| **Part-time** | Part-time people | The same as staff, plus days a week |
| **Outsourced firm** | An outside firm that does the step and sends it back | Price per hour or per job, turnaround days, error rate, handoff time |
| **Overseas team** | A team in another time zone | Pay rate, time zone offset, share of jobs that come back with a question, error factor |
| **AI agent** | An AI agent that does computer and thinking work | Cost per run, monthly platform cost, run time, error rate, exception rate, human review, catch rate |
| **Software or system** | Software that does a step with no person | Cost per run, monthly platform cost, run time, error rate |
| **Machine** | A machine on the floor | Rate, count, hours a week, breakdown time between failures, repair time |

Rules the twin keeps:

- An AI agent never does hands-on work. It can take computer and thinking steps.
- A machine breaks down at random. The twin counts the time it is down.
- Every number you leave out is marked as a guess. `twinflow process check` lists the guesses first.

---

## What you can model

| Area | Example processes | Shipped example | Questions it answers |
|---|---|---|---|
| **Floor** (production, machining, scheduling) | Machining cells, valve bodies, bakery batches, foundry lines, plant schedules | [`valve-cell`](examples/process-twin/valve-cell/), [`cnc-shop`](examples/cnc-shop/), [`home-bakery`](examples/home-bakery/) | Will these jobs ship on time? Which machine chokes the line? Do we need another operator or a second mill? |
| **Front office** (quote to cash, order entry, customer onboarding, sales) | Order entry, quotes, credit checks, billing | [`order-to-cash`](examples/process-twin/order-to-cash/) | When will each order be done? Where do the days and dollars go? Is an AI agent worth it? |
| **Back office** (purchasing, receiving, invoicing, payroll, AP, month-end, compliance, quality, document control) | Purchase orders, receiving, invoice runs, payroll, month-end close, document approvals | Ready to model. No example yet. | When will the close finish? Which step is the bottleneck? What does one invoice cost to process? |
| **Supply chain** | Stock levels, reorder points, supplier lead times, multi-level inventory | [`supply-chain`](examples/supply-chain/), [`supply-chain-network`](examples/supply-chain-network/) | Will we run out of stock? How much buffer do we need? |

The engine is the same for every row. Only the folder changes.

---

## Quick start

### Install once

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
```

### A process twin in five commands

This copies the order-to-cash example, checks it, and runs each question.

```bash
cp -R examples/process-twin/order-to-cash my-process
twinflow process check my-process
twinflow process run my-process --question forecast
twinflow process run my-process --question analysis
twinflow process run my-process --question improve
```

Each run writes a folder under `my-process/runs/` with `process-results.json` and `report.html`. Open the report in a browser.

To start your own process, use `twinflow process new my-process --steps steps.csv` with a table of steps, or `twinflow process init` next to a `process.json` canvas.

### A plant in four commands

Use this when you have a plant `model.yaml` and a `plan.csv`.

```bash
twinflow validate model.yaml                                     # check the floor before running
twinflow run model.yaml --plan plan.csv --reps 30                # simulate 30 replications
twinflow balance model.yaml --plan plan.csv --sweep sweep.json --reps 30   # sweep the levers
twinflow report <run-id> --out html                              # render the emailable report
```

> `--sweep` takes a small **JSON** file: `{"labor.pools[0].headcount": [2, 3, 4]}`.
>
> Run with `--reps` greater than 1 to get confidence ranges. The report shows each number as a mean with a low-to-high band.

### Process commands

| Command | What it does |
|---|---|
| `twinflow process new` | Start a process from a steps table or a few plain questions |
| `twinflow process init` | Write a starting `twin.yaml` next to a process canvas |
| `twinflow process check` | Check the folder and say what to fix |
| `twinflow process run` | Run forecast, analysis, or improve and write the results and report |
| `twinflow process compare` | Put two or more runs side by side |
| `twinflow process try` | Try one change, such as who does a step, against today |
| `twinflow process sweep` | Test more volume, or how many mistakes a helper can make |
| `twinflow process optimize` | Search for the best mix of who does each step, levers, and people |
| `twinflow process portfolio` | Run every process of a client and add them up |

---

## Workspace

The web workspace does the same work as the command line. Use it when you want to click instead of type.

- **Projects.** Drop a folder or a zip. The page checks every file and lists what to fix.
- **Import.** Each import becomes a numbered setup, such as Setup 1.
- **New run.** Pick forecast, analysis, or improve. Tick any what-ifs to run them too.
- **Run history.** Every run stays on record with its setup, start date, and what-if.
- **Compare.** Put two to six runs side by side.
- **Edit the setup.** Change one number and save it as a new setup. Old runs keep the setup they used.

Start the workspace:

```bash
python -m twinflow.service.serve --host 127.0.0.1 --port 8000 \
  --models-root examples --workspace-root .twinflow-workspace
```

In another terminal, start the operator UI with `cd web && npm ci && npm run dev`.

> If port 8000 is already taken on your machine, start the API with `--port 8010`
> and run the UI with `TWINFLOW_API_TARGET=http://127.0.0.1:8010 npm run dev`.
> The UI proxies every `/api` call to that address. Pointing it at the wrong
> server is what makes the example cards fail to load.

Step-by-step guide: [Run a process in the workspace](docs/how-to/run-a-process-in-the-workspace.md).

---

## For AI agents

`twinflow` is built to be driven by software, not just by a person clicking. It is a **safe sandbox** where an agent can try a decision many times before it touches a real worker, planner, or schedule.

- **Four ways in.** The command line, the Python SDK, a local REST API, and MCP for AI agents. MCP runs at `/mcp` or over stdio.
- **Deterministic, seeded runs.** Every option is scored on the same random draws, so comparisons are fair.
- **Structured JSON output.** An agent reads the results back without running the model again.
- **No built-in LLM.** The engine does the simulation. An agent brings the facts, builds the what-if, and asks the twin to score it.
- **No network, no secrets** for the engine itself.

> The pattern: **agents propose changes, the twin scores them, and your planners, schedulers, and operators get the recommendation** with a confidence range attached.

See the [agent guide](docs/enterprise/AGENT-GUIDE.md) for MCP tokens and tool contracts.

---

## The plant model

The plant model describes a floor in plain floor language. You never write code.

```yaml
part_types:
  - { name: wire,  uom: ft }
  - { name: blank, uom: piece }
  - { name: carton, uom: piece }

locations:
  - name: cut
    consumes: [{ thing: wire, qty: 10, uom: ft }]
    emits:    [{ thing: blank, uom: piece }]
    scrap:    { rate: 0.05, thing: scrap_blank, uom: piece }  # 5% scrap, split automatically
    batch_size: "200 piece"
    time_model: { kind: rate_based, rate: 2.0 }
    machine: cut_01
    labor_skill: operator

  - name: pack
    consumes: [{ thing: blank, qty: 1, uom: piece }]
    emits:    [{ thing: carton, qty: 1, uom: piece }]
    time_model: { kind: rate_based, rate: 5.0 }
    machine: pack_01
    labor_skill: operator

labor:
  pools:
    - { name: line_labor, skills: [operator], headcount: 2 }

routing:
  - { part: carton, steps: [cut, pack] }
```

The building blocks:

- **Machines, labor pools, and stocks.** What work competes for.
- **Bundles, part types, and transforms.** What flows, and how one step turns inputs into outputs.
- **Work centers and routings.** Where each step runs, and in what order.
- **Knobs.** Time models, variation, scrap, batching, changeover, bills of materials, reorder points, quality gates, batch holds, and recycling.

Full reference: [`docs/modeling.md`](docs/modeling.md). Examples: [`examples/`](examples/README.md).

---

## Scheduling

`twinflow.scheduling` takes one versioned `SolveRequest` (`schema_version "2.0"`):
jobs of lot operations, unary machines in work centers, calendars, operator pools,
setup functions, planner overrides with a frozen zone, and a scheduling profile. It
reports thirteen objectives. A deterministic baseline schedules everything except
machine restart; the optional CP-SAT backend optimizes `makespan` and `max_lateness`.
An independent verifier checks every `FEASIBLE` or `OPTIMAL` answer before it is
reported. A feature a solver does not support is refused by name, never dropped.
See the [RM-06 spec](docs/enterprise/rm-06/SPEC.md).

```bash
twinflow schedule examples/scheduling/problem.json --solver baseline
```

`FEASIBLE` means the declared constraints were satisfied. It does not claim certified
optimality or empirical plant validation.

---

## Modules

`twinflow.modules` gives every kind of optimizer, objective, cost function, and model one shared surface. Each kind has its own registry, so adding one is a single `register(name, factory)` call.

| Kind | Built in today |
|---|---|
| **Objectives** | `on_time_pct`, `robust_on_time` (a confidence-band edge, not the mean), `makespan`, `mean_lateness`, `utilization`, plus weighted blends and cost objectives |
| **Cost functions** | `labor_cost`, `capacity_cost`, `lateness_penalty`, `total_cost` |
| **Optimizers** | `grid`, `random`, `hill_climb`, `genetic`. They propose. They never commit. |
| **Surrogate models** | `linear`, `nearest_neighbor`. They learn the surface and screen options cheaply. |

```bash
twinflow optimize examples/cnc-shop/model.yaml --plan examples/cnc-shop/plan.csv \
  --lever labor.pools[0].headcount:2:6 --objective robust_on_time --optimizer hill_climb
```

Full guide: [`docs/modules.md`](docs/modules.md).

---

## Three domains in the integrated alpha

- **Manufacturing.** The discrete-event engine, plans, schedules, resources, and seeded experiments. See [`docs/modeling.md`](docs/modeling.md).
- **Office workflows.** Cases, documents, approvals, calendars, roles, and bounded rework through the `office` adapter.
- **Supply networks.** Stock, receipts, BOMs, qualifications, gates, and bounded lead-time decisions through the `supply_chain` adapter.
- **Active control.** Dispatch policies, order release (CONWIP and WIP caps), and seeded disruptions. See [`docs/active-control.md`](docs/active-control.md).
- **Integration surfaces.** ERP and MES connectors, demand generation, and forecaster seams. See [`docs/adapters.md`](docs/adapters.md).
- **Calibration.** Tune a model until its numbers match a real run. See [`docs/tuning.md`](docs/tuning.md).

---

## Architecture

A five-layer design. Lower layers never import higher ones. Layers 0 through 2 never change per client. Only config does.

| Layer | Package | Owns |
|---|---|---|
| 0 · Engine | `twinflow.engine` | SimPy clock, deadlock-safe acquisition, per-source random streams |
| 1 · Primitives | `twinflow.primitives` | Bundle, Stock, Location, Machine, Transform, TimeModel, LaborPool |
| 2 · Model | `twinflow.model` | `model.yaml` to a validated routing graph and BOM. The only YAML and expression trust boundary. |
| 3 · Plan | `twinflow.plan` | Work orders, release timing, initial WIP, the run driver, replications |
| 4 · Instrumentation and report | `twinflow.instrumentation`, `twinflow.report` | Event log to KPIs to sweeps. Self-contained HTML and JSON report. |
| 5 · Modules and service | `twinflow.modules`, `twinflow.service` | Scoring surface (objectives, costs, optimizers, models). Optional REST API. |

**The core rule:** a new client is data, never code. A capability a process needs is added to the engine for everyone.

---

## Docs map

**Start here**

- [Process twin: the parts and the three questions](docs/process-twin.md)
- [Concepts](docs/concepts.md), [Install](docs/install.md), [Quick start](docs/quickstart.md), [Glossary](docs/glossary.md)
- [How-to guides index](docs/how-to/README.md)

**Process twin how-tos**

- [Run a process in the workspace](docs/how-to/run-a-process-in-the-workspace.md)
- [Optimize a process](docs/how-to/optimize-a-process.md)
- [Load today's state and forecast](docs/how-to/load-todays-state-and-forecast.md)
- [Write a what-if](docs/how-to/write-a-what-if.md)

**Plan the floor how-tos**

- [Build a twin](docs/how-to/build-a-twin.md) · [Load data and economics](docs/how-to/load-data-and-economics.md) · [Check your twin](docs/how-to/check-your-twin.md) · [Run your twin](docs/how-to/run-your-twin.md) · [Model your floor](docs/how-to/model-your-floor.md)
- [Add people and shifts](docs/how-to/add-people-and-shifts.md) · [Add jobs](docs/how-to/add-jobs.md) · [Test orders](docs/how-to/test-orders.md) · [Find your bottleneck](docs/how-to/find-your-bottleneck.md) · [Compare to today](docs/how-to/compare-to-today.md)
- [Test a down machine](docs/how-to/test-a-down-machine.md) · [Test a missing person](docs/how-to/test-a-missing-person.md) · [Test a rush order](docs/how-to/test-a-rush-order.md) · [Test an order surge](docs/how-to/test-an-order-surge.md) · [Test adding a worker or machine](docs/how-to/test-adding-a-worker-or-machine.md) · [Test a Saturday shift](docs/how-to/test-a-saturday-shift.md) · [Test a WIP cap](docs/how-to/test-a-wip-cap.md)
- [Change the dispatch rule](docs/how-to/change-dispatch-rule.md) · [Optimize your floor](docs/how-to/optimize-your-floor.md)

**Tune the rules how-tos**

- [Write a policy](docs/how-to/write-a-policy.md) · [Write a reward, view, feature, or demand](docs/how-to/write-a-reward-view-feature-or-demand.md) · [Race your policies](docs/how-to/race-your-policies.md) · [Read the Markov map](docs/how-to/read-the-markov-map.md) · [Improve a policy](docs/how-to/improve-a-policy.md) · [Tune everything](docs/how-to/tune-everything.md) · [Tune](docs/how-to/tune.md)

**Reference**

- [Modeling (plant config)](docs/modeling.md) · [Data contracts](docs/data.md) · [Supply chain](docs/supply-chain.md) · [Active control](docs/active-control.md)
- [CLI reference](docs/cli.md) · [Running and reading the report](docs/running.md) · [Optimizing](docs/optimizing.md) · [Tuning](docs/tuning.md)
- [Modules](docs/modules.md) · [Adapters](docs/adapters.md) · [API](docs/api.md) · [Front end](docs/frontend.md) · [Architecture](docs/architecture.md)
- [Troubleshooting](docs/troubleshooting.md) · [Examples index](examples/README.md)

**Enterprise workspace**

- [Workspace guide](docs/enterprise/README.md) · [Agent guide](docs/enterprise/AGENT-GUIDE.md) · [Build status](docs/enterprise/BUILD-STATUS.md)
- [Roadmap](docs/enterprise-roadmap.md) · [Build playbook](docs/enterprise-build-playbook.md) · [Changelog](CHANGELOG.md)

---

## Status & quality

- **Python** ≥ 3.11.
- **Recorded release validation:** 689 tests passed across unit, analytical, integration,
  enterprise, boundary, and production capability layers. This is release evidence, not a
  fresh count for the current working tree.
- **Blocking CI gates:** `ruff`, `mypy --strict`, `pytest`, `pip-audit`. The build fails on any finding.
- **Layered validation:** YAML loads through one safe door, expressions run in one sandbox, and workspace and API boundaries enforce request, capability, evidence, and action limits before work starts.
- **Reproducibility evidence:** every run carries a stamp with its inputs, seed, runtime, and dependencies, for audit and rerun under recorded conditions.

> Status: **alpha.** The process twin is new. [`docs/process-twin.md`](docs/process-twin.md) lists what it cannot do yet. Consult the enterprise build status for specific limitations and production acceptance gates.

---

## Release scope and roadmap

Release `0.4.0-alpha.1` is an integrated local workspace plus the scheduling problem model v2
(`twinflow.scheduling`). Delivered slices and
their remaining acceptance gates are maintained in [enterprise build status](docs/enterprise/BUILD-STATUS.md)
and the [validation record](docs/enterprise/VALIDATION.md). The [enterprise
roadmap](docs/enterprise-roadmap.md) describes proposed product direction. It
is not a promise that every roadmap item is in this release.

The deterministic simulation core is separate from host-agent reasoning. Twinflow
has no built-in LLM. An agent may retrieve source facts, construct a capsule,
branch it, and ask Twinflow to validate and evaluate bounded experiments. The
service records assumptions and evidence, while operators decide what to act on.

---

## License

Proprietary. © Joshua Schultz. All rights reserved.
