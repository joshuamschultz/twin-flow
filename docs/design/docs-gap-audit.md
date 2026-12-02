# Docs coverage audit (TF-007)

Branch `feat/TF-007-process-twin`. Read-only audit. Files other agents are writing now are marked **in progress** and are not counted as gaps: `README.md` (process section), `docs/process-twin.md`, `docs/how-to/{model-any-process,compare-runs,test-an-agent,read-the-process-report,test-outsourced-or-overseas,load-todays-state-and-forecast,write-a-what-if}.md`, `examples/process-twin/`.

Legend: none = covered. Evidence is a grep of `docs/`, `examples/`, `README.md`.

## 1. CLI

| Capability | Documented in | How-to | Example | Gap |
|---|---|---|---|---|
| `validate`, `run`, `balance`, `report`, `optimize`, `serve` | cli.md | run-your-twin, optimize-your-floor, check-your-twin | cnc-shop | none |
| `states`, `markov`, `extensions`, `policies`, `improve`, `new` | cli.md | read-the-markov-map, race-your-policies, improve-a-policy, build-a-twin | tier0-foundry | none |
| `policies check` | cli.md heading says `list\|check\|race` | write-a-policy | none | none |
| `scenario run` | cli.md | none | capsules | missing how-to |
| `scenario import / validate / export / schema` | README only (4 files) | none | capsules | missing doc (not in cli.md), missing how-to |
| `data import / events / snapshot / validate-forecasts` | data.md, enterprise | none | examples/data | missing doc in cli.md, missing how-to |
| `schedule` (`twinflow-schedule`) | README, enterprise rm-06 | none | examples/scheduling | missing doc in cli.md, missing how-to |
| `admin backup / restore / token new / signing-key new` | enterprise/AGENT-GUIDE only | none | none | missing doc in cli.md, missing how-to (ops) |
| `process new / init / check / run / compare / try / optimize` | process-twin.md, how-tos (in progress) | run-a-process-in-the-workspace, optimize-a-process | process-twin | cli.md has no `process` section: missing doc |
| `process sweep`, `process portfolio` | 1 mention each | none | none | missing doc, how-to, example |

## 2. Model and config keys

| Capability | Documented in | How-to | Example | Gap |
|---|---|---|---|---|
| model.yaml core, time models, tier 0 | modeling.md | model-your-floor | cnc-shop, foundry | none |
| New engine keys (keyed draws, `next`, `join`, null `labor_skill`, zero-time, `carry_attrs`, defect/`detect`/`finds_escapes`, labor budget) | modeling.md lines 154-283, current with `c1bb264` | none | none | missing how-to, missing example (no template or example uses them) |
| process `twin.yaml` top keys (`canvas, horizon_days, replications, seed, warmup_days, escape_cost, resources, assign, scenarios`) | process-twin.md (in progress) | write-a-what-if (in progress) | order-to-cash | in progress; check that `escape_cost`, `warmup_days`, `assign` appear |
| Resource kinds (staff, part_time, outsourced, overseas, agent, system, machine) and their columns | process-twin.md table | none yet | order-to-cash | resource fields undocumented: `exception_lane, review_touch_share, review, sample_rate, question_rate, error_factor, speed_factor, tz_offset_hours, handoff_*` have 0 or 1 hits. Missing doc |
| `process-defaults.yaml` keys | 1 how-to snippet | optimize-a-process | none | missing doc (key reference) |
| `state.yaml` | 4 files | load-todays-state-and-forecast (in progress) | both examples | in progress |
| Data table kinds (`open_jobs, labor, resources, calendar_exceptions, steps`) and columns | only design docs; `open_jobs` in 1 how-to | in progress | order-to-cash data | missing doc: no user table-column reference (`resources.csv`, `calendar_exceptions`, `labor` have 0 user-doc hits) |
| What-if paths and levers | write-a-what-if (in progress) | same | whatifs/*.yaml | in progress |
| Canvas `process.json` fields | design docs only | model-any-process (in progress) | process.json | missing doc: no field reference |

## 3. Web workspace and API

| Capability | Documented in | How-to | Example | Gap |
|---|---|---|---|---|
| Legacy UI tabs (run, sweep, optimize) | frontend.md | none | cnc-shop | none |
| Workspace screens: projects, setup editor and versions, new run, history, compare, client portfolio, decision lab/pages, integrations, import dialog | frontend.md covers decision pages only; 0 mentions of "process" | run-a-process-in-the-workspace (covers upload, run, compare, setup) | none | out of date: frontend.md has no process screens |
| Process app: report, forecast, live scenario builder, portfolio view | design docs | read-the-process-report (in progress) | none | portfolio and live builder: missing how-to |
| `/api/run, /sweep, /optimize, /jobs` | api.md | none | curl in api.md | none |
| `/api/workspace/*` (scenarios, drafts, model-drafts, schedules, proposals, data) | enterprise/AGENT-GUIDE | none | none | missing doc in api.md (api.md lists 12 routes, service has about 70) |
| Process routes (`/projects/{id}/runs, whatifs, live, setup/*, files/*`, `/clients/{id}/portfolio`) | design API-NEEDS.md only | none | none | missing doc: `live/meta` has 0 hits |

## 4. SDK, MCP, extensions, templates

| Capability | Documented in | How-to | Example | Gap |
|---|---|---|---|---|
| `TwinflowClient` (about 35 methods) | AGENT-GUIDE (4 files) | none | none | missing how-to, missing runnable example |
| MCP (44 tools, stdio and HTTP) | AGENT-GUIDE, enterprise/README | none | none | missing how-to ("connect an agent") |
| Extensions: policies, rewards, views, features, demand, observations | cli.md, modules.md | write-a-policy, write-a-reward-view-feature-or-demand | tier0-foundry | none |
| Engines (`des`, `step`, custom) | custom-engine template, 1 how-to | build-a-twin | custom-engine template | missing doc: no engine-authoring reference |
| Templates `job-shop`, `make-to-stock`, `custom-engine` | cli.md, build-a-twin | build-a-twin | templates | none |
| No process or office template in `twinflow new --list` | n/a | n/a | n/a | missing example (`process new` exists, but not listed in how-to README track) |

## 5. Domains

| Capability | Documented in | How-to | Example | Gap |
|---|---|---|---|---|
| Manufacturing / plant | modeling, running | many | cnc-shop, foundry, molding-press, hmlv-calendar, home-bakery, led-manufacturer | none |
| Make-to-stock | supply-chain.md | build-a-twin | template | none |
| Supply chain (stocks, multi-echelon, network) | supply-chain.md | none | supply-chain, supply-chain-network | missing how-to |
| Office (capsule) | enterprise-build-playbook only | none | capsules/office.twin.yaml | missing doc, missing how-to (now overlaps the process twin; say which to use) |
| Scheduling (solver, verifier) | enterprise/rm-06 SPEC | none | examples/scheduling | missing how-to |
| ERP schema and import | enterprise/ERP-SCHEMA.md | none | none | missing how-to, missing example (no ERP sample file) |
| Data ingest, freshness, backtest | data.md, examples/data/README | load-todays-state-and-forecast (in progress) | examples/data | `data ...` commands: missing how-to |
| Reports | cli.md, running.md | run-your-twin | cnc-shop | none |
| Active control (dispatch, disruptions) | active-control.md | many test-a-* guides | active-control | none |
| `examples/process-twin/` | no README | in progress | n/a | in progress: needs a README like every other example folder |

## 6. Business processes

Covered today: order to cash (order-to-cash example), production routing and scheduling (job shop, scheduling), maintenance and downtime (test-a-down-machine, valve-cell `mill-down`), a process with a rush order (test-a-rush-order). All other types have no example and no how-to.

| Process | Example | How-to | Note |
|---|---|---|---|
| Quote to cash / order entry | order-to-cash (in progress) | in progress | covered |
| Production routing, shipping | cnc-shop, valve-cell | many | covered; shipping only as the last step |
| Scheduling | scheduling | none | needs how-to |
| Maintenance and downtime | valve-cell | test-a-down-machine | covered |
| QC and nonconformance | modeling.md quality gates | none | missing example (uses `detect`, `finds_escapes`) |
| Purchasing, receiving | supply-chain only | none | missing example |
| AP and invoice | none | none | missing example |
| Payroll, month-end close | none | none | missing example |
| Customer onboarding | none | none | missing example |
| Field service | none | none | missing example |
| Inventory count | none | none | missing example |

## 7. Broken links and stale references

Broken relative links (5, all point at in-progress files, so they resolve when the files land):
- `docs/process-twin.md` to `how-to/model-any-process.md`, `../examples/process-twin/README.md`.
- `docs/how-to/write-a-what-if.md` to `compare-runs.md` (twice) and `test-an-agent.md`.

Stale commands and flags (verified against `--help`):
- `docs/enterprise-build-playbook.md:134` uses `twinflow scenario import --model model.yaml --plan plan.csv --out ...`. Real form: `scenario import --out OUT model plan` (positional). Out of date.
- `docs/design/process-report/{BUILD-PLAN,DATA-CONTRACT,DESIGN}.md` mention `twinflow process serve`. No such command exists. Design docs: mark as planned or fix.
- `docs/design/DESIGN.md:116` says `twinflow run` writes the report with `--out`; `run` has no `--out`. Minor.
- `docs/enterprise/{README,AGENT-GUIDE}.md` use `admin token new --caller --scopes`: correct. The false positives from the scan were `admin token` without `new` in `docs/enterprise/rm-09/USER-GUIDE.md`; check that file.
- `docs/README.md` lists 11 how-tos; there are 33. It does not list the plan-the-floor track (guides 5, 8, 9, 10 to 19 only in `how-to/README.md`), any process doc, or `process-twin.md`. Out of date.
- `docs/how-to/README.md` lists 27 guides. The seven new process how-tos are not listed. In progress, but the index must be updated last.
- `docs/frontend.md`: no process screens. `docs/cli.md`: no `process`, `scenario import/validate/export/schema`, `data`, `schedule`, `admin`.
- `docs/api.md` documents 12 of about 70 routes.
- `README.md` has no `process` command and no process-twin section (in progress).
- Every example folder has a README except `examples/process-twin/`.

## 8. What to write, grouped by writer

Each group touches separate files. Group D writes the indexes last.

### Group A: reference (docs/*.md)
1. **cli.md: add the missing commands.** Purpose: one section each for `process` (all 9 subcommands), `scenario import|validate|export|schema`, `data` (4), `schedule`, `admin`. Audience: all. Must show: real flags from `--help`, one example line each, link to the matching how-to.
2. **process-reference.md: keys and tables.** Purpose: look up every key. Audience: process modelers. Must show: `twin.yaml` keys, each resource kind with its fields and units, `process-defaults.yaml` keys, `state.yaml`, the five data table kinds with columns and blank-cell rules (from `process/tables.py`), `process.json` canvas fields, what-if paths. Do not edit `process-twin.md`; link to it.
3. **api.md: add the workspace and process routes.** Purpose: complete route list grouped by area. Must show: method, path, body, who may call.
4. **frontend.md: add the workspace and process screens.** Must show: projects, setup editor and versions, new run, history, compare, client portfolio, process report, forecast, live builder.
5. **engines.md: write a custom engine.** Purpose: reference for the engine contract (`engines/contract.py`) and the `custom-engine` template. Audience: developers.

### Group B: how-tos (docs/how-to/*.md, new files only)
1. **model-a-quality-check-and-escapes** (floor): defects, `detect`, `finds_escapes`, `carry_attrs`. Must show keys, a run and the escape column.
2. **route-and-join-jobs**: `next`, fork, `join`, keyed draws, zero-time steps, labor budget.
3. **build-a-supply-chain-twin**: reorder points, lead time, two echelons, read inventory KPIs.
4. **build-an-office-process-capsule**: office capsule via `scenario import` and `scenario run`; say when to use the process twin instead.
5. **import-your-erp-data**: ERP schema, `data import`, `data snapshot`, `validate-forecasts`, freshness, backtest.
6. **schedule-with-the-solver**: `twinflow schedule`, snapshots, compare to baseline.
7. **sweep-a-process** and **run-a-client-portfolio**: `process sweep`, `process portfolio`, the portfolio screen.
8. **connect-an-agent**: MCP (stdio and HTTP), tokens (`admin token new`), what tools exist; **use-the-python-sdk** with `TwinflowClient`.
9. **back-up-and-restore** (ops): `admin backup`, `restore`, `signing-key new`.

### Group C: examples (examples/**, new folders only)
Each needs a README, real input files, and a `whatifs/` folder where it applies. Use `process new --steps` where it fits.
1. `examples/process-twin/README.md` (index of the process examples).
2. **invoice-to-pay** (AP): 3-way match, approvals, exception lane, an `agent` resource.
3. **purchasing-and-receiving**: PO approval, supplier turnaround, receiving, `outsourced` step.
4. **month-end-close**: staff and a deadline, `calendar_exceptions`, forecast to the close date.
5. **customer-onboarding** and **field-service**: handoffs, time zones (`overseas`), appointments.
6. **nonconformance-and-rework** (floor): `detect`, `finds_escapes`, `carry_attrs`; pairs with B1.
7. **erp-import-sample**: a small ERP file for B5. Also an inventory-count process if time allows.

### Group D: indexes (last, after A to C)
`README.md` process section (in progress), `docs/README.md` (list all 33+ how-tos, process docs, new references), `docs/how-to/README.md` (add tracks for process, supply chain, integration), `examples/README.md` (add process-twin and new folders), fix the `scenario import` line in `enterprise-build-playbook.md`, fix or mark `process serve` in the design docs. A test like the existing how-to coverage test should fail when a CLI subcommand has no mention in `cli.md`.

## Counts
- CLI subcommands: 17 top level, 9 `process`, 4 `data`, 5 `scenario`, 4 `admin`. Missing from cli.md: 25 (all `process`, `scenario` x4, `data`, `schedule`, `admin`).
- How-tos: 33 exist (7 in progress). Missing: 12 listed above.
- Examples: 17 folders; 1 lacks a README. Process types with no example: 8.
- Broken links: 5 (in progress files). Stale references: 6.
