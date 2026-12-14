# Twinflow

**Simulate a change to your operation before you put it on the schedule.**

Twinflow is a local Python toolkit for building digital twins of factories, office workflows and supply networks. Give it the work waiting today, the resources available and the rules people follow. It simulates how jobs compete for time, then shows which orders run late, where work piles up and what changes the outcome.

[Run the example](#quick-start) · [Trace one order](#why-one-order-misses-its-deadline) · [Model a process](#from-order-entry-to-payment) · [Open the workspace](#workspace) · [Developer guide](#under-the-hood) · [Full manual](docs/README.md)

![Illustration of a machine shop with queued blanks on the left and its simulated counterpart on the right](docs/images/cnc-twin.webp)

**Alpha · Python 3.11+ · Proprietary**

The examples run locally without an AI account or a connection to a live plant. The illustrations below explain the models. The software produces reports, data files and a browser workspace.

## Would a second mill help?

A shop has ten orders to fill, five for shafts and five for brackets. The shaft mill is busy **99%** of the time. The next station, deburring, is busy just **1%**. Should the planner move someone to deburring, buy more milling time or change the order sequence?

![The shaft route runs from saw to mill to deburring to inspection. The mill is 99% busy while deburring is 1% busy.](docs/images/shaft-route.svg)

Start with one experiment. Keep the same ten orders, due dates, six-person labor pool and bracket equipment. Change only how many shaft jobs can run on mills at once.

![In 30 runs per setup, one shaft mill averaged 87.3% on time and 1.27 late orders per run, two averaged 98.7% and 0.13 late, and three averaged 99.7% and 0.03 late.](docs/images/mill-capacity.svg)

**The second mill does most of the work.** In this example, mean on-time delivery rose from 87.3% to 98.7%. A third mill brought it to 99.7%. If the target is 98% on average, two mills are the smallest tested configuration that clears it.

That gives the planner a narrower question. Is avoiding roughly one more late order per ten worth the cost of the second mill? The experiment measures delivery performance. Pricing the machine, staffing it and comparing overtime or a different dispatch rule are separate tests.

## Quick start

From the repository root on macOS or Linux, create a Python 3.11+ environment and install the core package. See [installation](docs/install.md) for optional dependencies.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

### Run the current shop

```bash
twinflow validate examples/cnc-shop/model.yaml
twinflow run examples/cnc-shop/model.yaml --plan examples/cnc-shop/plan.csv --reps 30 --orders
```

Validation succeeds silently. The second command plays the order book 30 times with varying cycle times. Each replay is a **replication**. Open the printed `report.html` path in a browser.

Read the terminal output in two passes. The first summary is **replication 1**, where nine of ten orders finished on time. The table below it spans **all 30 replications**. Find `wo-9` in the **Late in** column. It missed its deadline in 17 of 30 runs. The average across the entire shop hides how often this particular order is at risk.

### Repeat the capacity experiment

```bash
twinflow balance examples/cnc-shop/model.yaml --plan examples/cnc-shop/plan.csv \
  --sweep examples/cnc-shop/sweep.json --reps 30
```

A **sweep** reruns the model at each value in a list. Here is the entire [sweep file](examples/cnc-shop/sweep.json).

```json
{ "locations[mill_shaft].capacity": [1, 2, 3] }
```

Open the printed `sweep.html` for the comparison or read `summary.json` for the values behind the figure. Each point averages 30 replications of the same plan. These are simulated results from the bundled example.

## Why one order misses its deadline

Follow `wo-9` through the [order book](examples/cnc-shop/plan.csv). The times in this example are seconds from the start of the simulation.

```csv
work_order_id,part,qty,start_date,due_date
wo-9,shaft,20,1200,3500
```

The [plant model](examples/cnc-shop/model.yaml) sends shafts through a saw, mill, deburring station and inspection. The saw cuts four blanks per foot of bar. Milling runs at a nominal 0.03 pieces per second, about 33 seconds per piece. Deburring handles two pieces per second. A new batch can reach the mill long before the previous one finishes.

![Timeline of the five shaft orders in the first replication. The queue grows from zero seconds for wo-1 to 1,578 seconds for wo-9.](docs/images/mill-queue.svg)

Read the last row from left to right. Times are rounded from the first replication's event log.

| Elapsed time | What happens to `wo-9` |
|---:|---|
| 1,200 s | The order releases to the saw. |
| 1,212 s | The blanks reach the mill. Three earlier orders still need milling time. |
| 2,790 s | The mill starts the job after **1,578 seconds of waiting**. |
| 3,494 s | Milling finishes with six seconds left before the due time. |
| 3,519 s | Deburring and inspection finish. The order is **19 seconds late**. |

The order spent more than twice as long waiting for the mill as it spent in the mill. That explains why the nearly idle deburring station is a poor first place to add capacity.

<details>
<summary>Reconstruct the timeline from the raw events</summary>

Run this from the repository root after the baseline run. Enter the baseline run ID printed by `twinflow run` when prompted.

```python
from pathlib import Path
import polars as pl

folder = Path("runs") / input("Baseline run ID: ").strip()
events = pl.read_parquet(folder / "events.parquet")
print(
    events.filter(pl.col("location_id") == "mill_shaft")
    .sort("actual_start")
    .select(
        "lot_id", "queue_arrival_time", "actual_start", "actual_end",
        (pl.col("actual_start") - pl.col("queue_arrival_time")).alias("wait_seconds"),
    )
)
```

The top-level event log shows one realization. Look under `replications/` for individual replays and in `intervals.json` for estimates across runs. See [running and reading reports](docs/running.md).

</details>

## From order entry to payment

An order can also wait for a credit check, a person to correct an entry or a customer to pay. The [order-to-cash project](examples/process-twin/order-to-cash/) models those handoffs. It separates the process design from the open orders on a particular morning.

```mermaid
flowchart TD
    A["process.json · steps and handoffs"] --> C["Process setup"]
    B["twin.yaml · people, costs and scenarios"] --> C
    C --> F["Forecast"]
    S["state.yaml + open jobs · today's backlog and absences"] --> F
    C --> N["Analysis"]
    C --> I["Improve"]
    W["Optional what-if · change one assumption"] -.-> I
    F --> D["Finish dates and late orders"]
    N --> E["Cost, lead time and resource load"]
    I --> G["Options compared with today"]
```

Copy the example so you can edit the assumptions and keep the original for comparison.

```bash
cp -R examples/process-twin/order-to-cash my-process
twinflow process check my-process
twinflow process run my-process --question forecast
twinflow process run my-process --question analysis
twinflow process run my-process --question improve
```

Each question writes its own `report.html` and `process-results.json` under `my-process/runs/`.

| Question | What to look for in the example |
|---|---|
| **Forecast** · Which customers may need a call? | The [snapshot](examples/process-twin/order-to-cash/state.yaml) includes 14 open orders and a two-day absence. The forecast flagged three as likely late. Check individual due dates and late probabilities. |
| **Analysis** · Where does a typical order spend time? | At the configured monthly volume, the order desk was 92% busy. A typical order took 42 working days, with nine in ten finishing within 50. Compare elapsed time with hands-on time. |
| **Improve** · Who should do the work? | Of the options tested, human-reviewed AI entry led with an estimated $1,863 monthly gain. The busiest team shifted from the order desk to billing. Compare that result with overseas entry and outsourced billing. |

**Try challenging the recommendation.** The [setup](examples/process-twin/order-to-cash/twin.yaml) assumes a 3% agent error rate and human approval. The [agent mistakes scenario](examples/process-twin/order-to-cash/whatifs/agent-mistakes.yaml) doubles that rate. Run it and compare the recommendation with the original improve report.

```bash
twinflow process run my-process --question improve --whatif whatifs/agent-mistakes.yaml
```

The agent here is a simulated resource. Twinflow models its cost, speed, exceptions and review burden. No purchase orders go to an AI service. The setup marks the agent costs and performance as guesses. Check those inputs against a pilot before using the estimated savings in a budget.

[Build a process](docs/how-to/model-any-process.md) · [Load today's state](docs/how-to/load-todays-state-and-forecast.md) · [Write a what-if](docs/how-to/write-a-what-if.md) · [Process assumptions and limits](docs/process-twin.md)

## Choose a model for your decision

| Decision | Start with | What to change |
|---|---|---|
| Can we accept a rush order? | [CNC model](examples/cnc-shop/model.yaml) and [plan](examples/cnc-shop/plan.csv) | [Add the order](docs/how-to/test-a-rush-order.md) and check which promised dates move. |
| What if a machine goes down? | [Valve cell](examples/process-twin/valve-cell/) | [Model downtime](docs/how-to/write-a-what-if.md) against open work. |
| Would a different release rule help? | [Active control](examples/active-control/) | [Limit work in progress](docs/how-to/test-a-wip-cap.md) and compare throughput and delay. |
| Where do errors get through? | [Nonconformance and rework](examples/process-twin/nonconformance-and-rework/) | [Change the quality check](docs/how-to/model-a-quality-check-and-escapes.md) and measure escaped errors. |
| Will inventory last until replenishment? | [Supply network](examples/supply-chain-network/) | [Vary stock and lead times](docs/supply-chain.md) across connected sites. |
| Can we finish the close sooner? | [Month-end close](examples/process-twin/month-end-close/) | [Compare assignments](docs/how-to/optimize-a-process.md) while watching cost and lead time. |

### When you need a schedule

A simulation estimates what happens as work moves through a system. A scheduler assigns operations to machines and times while respecting declared constraints. Try the built-in baseline on a [small scheduling problem](examples/scheduling/problem.json).

```bash
twinflow schedule examples/scheduling/problem.json --solver baseline
```

The example schedules cutting from 0 to 5 and assembly from 5 to 11. An independent verifier checks the result. `FEASIBLE` means the schedule satisfies the supplied constraints. Optimality and resilience to disruptions require separate evidence. The optional `scheduling` extra adds OR-Tools for CP-SAT. See the [solver guide](docs/how-to/schedule-with-the-solver.md).

## Workspace

Use the local web app to import projects, save versions of a setup, inspect run history and compare results. With the Python environment active, start the API from the repository root.

```bash
python -m pip install -e ".[api]"
python -m twinflow.service.serve --host 127.0.0.1 --port 8000 \
  --models-root examples --workspace-root .twinflow-workspace
```

In a second terminal with Node.js 22.12+ and npm, start the frontend.

```bash
cd web
npm ci
npm run dev
```

Open the local URL printed by Vite. In **Projects**, import `examples/process-twin/order-to-cash/`, review the assumptions and select **New run → Forecast**. For a plant scenario, use **Import scenario** with [cnc-shop.twin.yaml](examples/cnc-shop/cnc-shop.twin.yaml). The standalone plant model lacks the plan included in the scenario.

If port 8000 is occupied, use `--port 8010` for the API and `TWINFLOW_API_TARGET=http://127.0.0.1:8010 npm run dev` for the frontend.

[Workspace walkthrough](docs/how-to/run-a-process-in-the-workspace.md) · [Frontend guide](docs/frontend.md) · [Troubleshooting](docs/troubleshooting.md)

## How to trust a result

1. **Replay a known period.** Start with a completed week. Compare actual output, late jobs and queues with the simulated baseline. Ask an operator where the model disagrees with the floor.
2. **Check the inputs that could change the decision.** Verify units, shift calendars, downtime, staffing and rework. For process projects, `process check` flags assumptions. Staff counts come from `twin.yaml` even when you provide a labor table.
3. **Hold demand steady while testing one change.** Keep the original inputs and seed. Compare repeated runs and inspect the orders that get worse, even if the average improves.
4. **Test the limits.** Try a busier week, a missing person or a slower supplier. A confidence interval around a mean measures simulation uncertainty under the model's assumptions. It cannot tell you whether those assumptions match your operation.

[Calibrate a model](docs/tuning.md) · [Compare with today](docs/how-to/compare-to-today.md) · [Load costs and demand](docs/how-to/load-data-and-economics.md)

## Under the hood

The plant simulator uses **discrete events**. Its clock jumps to the next release, resource change or completion. A job waits until the required inputs, machine and labor are available. Completing a step changes inventory and can unblock another job. Repeating the plan with seeded variation produces a distribution of outcomes.

```mermaid
flowchart LR
    M["Model + plan"] --> V["Validate and compile"]
    V --> R["Run replications"]
    R --> E["Event logs"]
    E --> K["Metrics and intervals"]
    K --> H["HTML and JSON"]
    K --> O["Score options"]
    O -->|Next candidate| V
```

| To understand | Read |
|---|---|
| How YAML becomes routings, inputs and outputs | [Modeling guide](docs/modeling.md) · [Model compiler](src/twinflow/model/) |
| How a job acquires resources and advances | [Engine](src/twinflow/engine/) · [Primitives](src/twinflow/primitives/) · [Plan driver](src/twinflow/plan/) |
| How events become delivery and utilization metrics | [Instrumentation](src/twinflow/instrumentation/) · [Reports](src/twinflow/report/) |
| How to search across more than a few options | [Optimization](docs/optimizing.md) · [Objectives, costs and optimizers](docs/modules.md) |
| How to connect other software | [Adapters](docs/adapters.md) · [API](docs/api.md) · [Python SDK](src/twinflow/sdk.py) · [Architecture](docs/architecture.md) |

### For AI agents

An external agent can use the SDK or MCP to construct a scenario, validate it, branch a change, submit evaluations and retrieve evidence. Poll asynchronous jobs until they finish. Keep the baseline, assumptions and run IDs with the recommendation so a planner can review it. Twinflow has no built-in LLM.

[Agent guide and executable SDK example](docs/enterprise/AGENT-GUIDE.md) · [Connect an agent](docs/how-to/connect-an-agent.md)

### Development and release status

The Python package is `0.4.0a1`. The workspace release is `0.4.0-alpha.1`. Check the [build status](docs/enterprise/BUILD-STATUS.md) and [validation record](docs/enterprise/VALIDATION.md) for tested capabilities and outstanding acceptance criteria.

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
ruff check src tests
mypy
```

[Documentation index](docs/README.md) · [How-to guides](docs/how-to/README.md) · [CLI reference](docs/cli.md) · [Examples](examples/README.md) · [Glossary](docs/glossary.md) · [Changelog](CHANGELOG.md) · [Roadmap](docs/enterprise-roadmap.md)

## License

Proprietary. © Joshua Schultz. All rights reserved.
