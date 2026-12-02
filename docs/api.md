# REST API

![A hub cube with small packets travelling both ways between it and three panels](images/headers/api.webp)

An optional local service (`twinflow.service`) the front end drives. It never lets a
request read a file outside the models root: `model` in every request names a
discovered example, never a free path.

Scheduling takes a v2 `SolveRequest` (`schema_version` `2.0`) at
`POST /api/workspace/schedules` with `{request, backend, time_limit}`. See the
[RM-06 spec](enterprise/rm-06/SPEC.md) for the model and the issue codes.

The routes fall in four groups: the [example floors](#discovery) and their
[local jobs](#work-background-jobs), the [workspace](#workspace) (scenarios, data,
scheduling, planning), the [process routes](#process-projects-and-runs) (projects, setup,
runs, clients), and the [decision views](#decision-views). A test fails when a route is
missing from this page.

## Start it

```bash
pip install -e ".[api]"
twinflow serve --host 127.0.0.1 --port 8000 --models-root examples
# or: python -m twinflow.service.serve --port 8000
```

## Who may call

| Situation | What it means |
|---|---|
| Open local mode | No token file, and the server listens on `127.0.0.1`. Every caller is `local` and has every scope. |
| Token mode | `TWINFLOW_TOKENS_FILE` is set. Every route except `/health` and `/ready` needs `Authorization: Bearer <token>`. A missing or bad token gets 401. |
| Any other address | `twinflow serve --host` off loopback needs a token file and a signing key. It will not start without them. |

Make tokens with `twinflow admin token new` ([CLI](cli.md#twinflow-admin-command)). A token has
`read`, `plan`, `admin` or a mix.

- Only the planning routes check the scope. They are marked in the tables below.
- Every other route needs a valid token and no particular scope.
- A token in the query string (`?token=` or `?access_token=`) is refused with 400.
- The `/api/run`, `/api/sweep` and `/api/optimize` routes work only when the server listens on
  loopback. Otherwise they answer 403. Use the workspace routes instead.

The scopes for planning routes:

| Scope | Which routes |
|---|---|
| `read` | The `GET` planning routes, `POST /erp/validate`, `/plans/compare`, `/plans/{plan_id}/explain` |
| `plan` | `POST /erp/problems`, `/plans/portfolio`, `/plans/{plan_id}/resolve`, `/rush`, `/simulate`, `/portfolios/{portfolio_id}/simulate` |
| `admin` | `PUT /planning-profile` and `PUT /k-table` |

Every request and answer carries `X-Correlation-ID`. A refusal is `{code, detail, correlation_id}`.
Bodies over 5 MiB are refused with 413. The schedule route allows 64 MiB, ERP routes 16 MiB, and
project uploads 50 MiB.

## Endpoints

### Probes

These two need no token and are not in the OpenAPI list.

| Method | Path | Returns |
|---|---|---|
| GET | `/health` | `{status:"ok"}` |
| GET | `/ready` | `{status:"ready"}` once the workspace database answers |

### Discovery

| Method | Path | Returns |
|---|---|---|
| GET | `/api/health` | `{status:"ok", mcp:"available"|"unavailable"}` |
| GET | `/api/modules` | `{objectives, costs, optimizers, models}`, the registered plugin names |
| GET | `/api/adapters` | `{plan_sources, result_sinks, actual_sources, demand_generators, forecasters, dispatch_policies}` |
| GET | `/api/models` | `[{name, has_plan}]`, the example floors |

### The visual model

| Method | Path | Returns |
|---|---|---|
| GET | `/api/models/{name}/floor` | `{nodes, edges, parts}`, the floor graph |
| GET | `/api/models/{name}/levers` | `[{path, label, current, min, max}]`, tunable knobs |

A floor node is `{id, kind:"location"|"stock", label, ...}`; a location node carries
`capacity`, `labor_skill`, `machine`, `time_model`; a stock node carries `uom`. An edge
is `{source, target, label}` (the label is the part or the stock feeding a center).

### Work (background jobs)

Local mode only. Each returns a job immediately: `{id, kind, status:"running", result:null, error:null}`.

| Method | Path | Body |
|---|---|---|
| POST | `/api/run` | `{model, reps}` |
| POST | `/api/sweep` | `{model, sweep:{path:[values]}, reps}` |
| POST | `/api/optimize` | `{model, space:{path:{min,max,step?}|{choices}}, objective, optimizer, budget, reps, seed?}` |

### Polling

| Method | Path | Returns |
|---|---|---|
| GET | `/api/jobs` | every job |
| GET | `/api/jobs/{job_id}` | `{id, kind, status, result, error}` |

Poll `/api/jobs/{job_id}` (about every 1.5 s) until `status != "running"`. Then:

- **run** result: `{kpis:{...}, intervals:{...}}`
- **sweep** result: `{points:[{levers, kpis, intervals}]}`
- **optimize** result: `{objective, direction, best:{levers, kpis, intervals}, best_score, evaluations_used, history:[{levers, score}]}`

An `intervals` block carries a confidence band per metric, e.g.
`on_time_pct: {mean, lo, hi, p50, n}`. `on_time_pct` is a 0-100 percentage;
`utilization_by_cell` values are 0-1 fractions.

## Workspace

All paths start with `/api/workspace`. The body is JSON unless it says otherwise. A body with a
key that is not listed is refused with 422.

### Scenarios and examples

A scenario is a capsule you stored.

| Method | Path | Body or query | Returns |
|---|---|---|---|
| GET | `/api/workspace/capabilities` | none | Mode, actions, limits, profiles |
| GET | `/api/workspace/schema` | none | The capsule JSON Schema |
| GET | `/api/workspace/tool-contracts` | none | The input and output shape of each decision tool |
| GET | `/api/workspace/examples` | none | `[{id, name, domain}]` |
| POST | `/api/workspace/examples/load` | `{example_id}` | A scenario (201) |
| GET | `/api/workspace/scenarios` | none | Every scenario |
| POST | `/api/workspace/scenarios` | `{name, content}` | A scenario (201). `content` is capsule text. |
| GET | `/api/workspace/scenarios/{scenario_id}` | none | One scenario |
| GET | `/api/workspace/scenarios/{scenario_id}/export` | none | The capsule as a file, `scenario.twin.json` |
| POST | `/api/workspace/scenarios/{scenario_id}/branch` | `{name, content}` | A new scenario with this one as its parent (201) |
| POST | `/api/workspace/scenarios/{scenario_id}/evaluate` | `{reps?, seed?, request_key}` | A job (202). `reps` is 1 to 50 (10). `seed` defaults to 42. |
| POST | `/api/workspace/validate` | `{content}` | The problems in a capsule |

### Experiments (jobs)

| Method | Path | Body or query | Returns |
|---|---|---|---|
| GET | `/api/workspace/jobs` | query: `project`, `scenario`, `domain`, `request`, `status`, `since`, `cursor` or `before`, `as_of`, `whatif`, `limit` (1 to 500, 100) | Run history, newest first. The `X-Next-Cursor` header names the next page. |
| GET | `/api/workspace/jobs/facets` | query: `project` | The values each history filter can take |
| GET | `/api/workspace/jobs/{job_id}` | none | One job, with its detail |
| POST | `/api/workspace/jobs/{job_id}/cancel` | none | The job |
| GET | `/api/workspace/jobs/{job_id}/export` | none | The job as a file, `experiment-evidence.json` |
| GET | `/api/workspace/jobs/{job_id}/evidence` | query: `offset`, `limit` (1 to 1000) | A page of evidence rows |
| POST | `/api/workspace/jobs/{job_id}/query` | `{topic, entity_id?, offset?, limit?}` | A slice of the result. `topic` is `metrics`, `dates`, `blockers`, `waits`, `termination`, `assumptions`, `process` or `schedule`. |
| POST | `/api/workspace/compare` | one of three forms | The comparison |

A job `status` is `queued`, `running`, `completed`, `failed`, `canceled`, `cancel_requested` or
`interrupted`. `evaluate` repeats are safe: the same `request_key` returns the same job.

`compare` takes one of these bodies:

- `{baseline_id, candidate_id}`: two scenario runs.
- `{baseline, candidates:[...]}`: one baseline against up to 20.
- `{ids:[2 to 6 process run ids], baseline?}`: process runs, side by side.

A comparison that is not like for like answers 409 and says why.

### Building a model

| Method | Path | Body | Returns |
|---|---|---|---|
| POST | `/api/workspace/drafts` | `{name, facts?, answers?}` | A building brief (201) |
| GET | `/api/workspace/drafts` | none | Every brief |
| POST | `/api/workspace/drafts/{draft_id}/answers` | `{answers:[{...}]}` | The brief with its next questions |
| POST | `/api/workspace/model-drafts` | `{name, draft}` | A model draft (201) |
| GET | `/api/workspace/model-drafts/{draft_id}` | none | The draft |
| POST | `/api/workspace/model-drafts/{draft_id}/compile` | none | The compiled capsule and its problems |
| POST | `/api/workspace/model-drafts/{draft_id}/import` | none | A scenario (201) |

### Operational data

| Method | Path | Body | Returns |
|---|---|---|---|
| POST | `/api/workspace/data/events` | `{records:[1 to 1000 events]}` | `{inserted, duplicates}` (201) |
| POST | `/api/workspace/data/snapshots` | `{known_at, freshness_rules?}` | A snapshot (201) |
| GET | `/api/workspace/data/snapshots` | none | Every snapshot |
| POST | `/api/workspace/erp/validate` | `{snapshot, profile_digest?}` | The problems in an ERP snapshot. Scope `read`. |
| POST | `/api/workspace/erp/problems` | `{snapshot, profile_digest?}` | A scheduling problem built from the snapshot. Scope `plan`. |

### Scheduling

| Method | Path | Body | Returns |
|---|---|---|---|
| POST | `/api/workspace/schedules` | `{request, backend?, time_limit?}` | A schedule (201). `request` is a `SolveRequest` v2. `time_limit` is seconds, at most 30. |
| GET | `/api/workspace/schedules` | none | Every schedule |
| POST | `/api/workspace/schedule-uploads/preview` | `{scenario_id, filename, content_base64}` | What the upload would become |
| POST | `/api/workspace/schedule-uploads/commit` | the preview body plus `original_file_digest` | A schedule snapshot (201) |
| GET | `/api/workspace/schedule-snapshots/{snapshot_id}` | none | One snapshot |
| POST | `/api/workspace/schedule-snapshots/{snapshot_id}/simulate-baseline` | `{reps?, seed?, request_key}` | A job (202). `reps` is 1 to 10. |
| POST | `/api/workspace/schedule-snapshots/{snapshot_id}/solve` | `{backend?, time_limit?}` | A schedule plan. An unknown solver answers 422. |
| GET | `/api/workspace/schedule-plans/{plan_id}` | none | One schedule plan |

### Planning

These routes run the same tools as `/mcp`. The scope is checked, calls are rate limited and every
call is audited. The body is the tool's input, and the answer is its output. Send a
`request_key` on every call that asks for one, so a repeat is safe.

| Method | Path | Body | Scope |
|---|---|---|---|
| POST | `/api/workspace/plans/portfolio` | `{problem_id, request_key, time_budget_seconds?, portfolio?, seed?}` | `plan` |
| POST | `/api/workspace/plans/compare` | `{plan_ids, simulation_ids?}` | `read` |
| GET | `/api/workspace/plans/{plan_id}` | query: `offset`, `limit`, `job_id` | `read` |
| POST | `/api/workspace/plans/{plan_id}/resolve` | `{plan_id, overrides, request_key, time_budget_seconds?, seed?}` | `plan` |
| POST | `/api/workspace/plans/{plan_id}/rush` | `{plan_id, rush, request_key, time_budget_seconds?, seed?}` | `plan` |
| POST | `/api/workspace/plans/{plan_id}/explain` | `{plan_id, job_ids?}` | `read` |
| POST | `/api/workspace/plans/{plan_id}/simulate` | `{plan_id, request_key, reps?, seed?, time_budget_seconds?, profile_digest?, baseline?}` | `plan` |
| POST | `/api/workspace/portfolios/{portfolio_id}/simulate` | `{portfolio_id, request_key, reps?, seed?, time_budget_seconds?, profile_digest?, baseline?}` | `plan` |
| GET | `/api/workspace/portfolios/{portfolio_id}/menu` | none | `read` |
| GET | `/api/workspace/planning-profile` | none | `read` |
| PUT | `/api/workspace/planning-profile` | `{profile_toml?, profile?}` | `admin` |
| GET | `/api/workspace/k-table` | none | `read` |
| PUT | `/api/workspace/k-table` | `{table}` | `admin` |

When the id is in the path and in the body, both must match. If not, the answer is 400
`id_mismatch`.

An error from a planning route is `{code, message, correlation_id}`. The code sets the status:

| Status | Codes |
|---|---|
| 400 | `id_mismatch` |
| 401 | `unauthenticated` |
| 403 | `forbidden` |
| 404 | `not_found` |
| 409 | `idempotency_conflict`, `conflict`, `no_planning_profile` |
| 413 | `size_limit` |
| 422 | `invalid_input`, `unsupported_solver`, `blocked`, `plan_unverified`, `schedule_source_changed`, `mixed_problems`, `incomparable`, `incomparable_simulations` |
| 429 | `rate_limited` (with `Retry-After`) |
| 500 | `internal_error`, `artifact_signature_invalid` |
| 503 | `capability_unavailable` |
| 504 | `timeout`, `budget_exhausted` |

### Action review

An action is a proposal. Nothing is sent to a production system. The last step is a dry run.

| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/api/workspace/proposals` | none | Every proposal |
| POST | `/api/workspace/proposals` | `{job_id, action}` | A proposal (201) |
| POST | `/api/workspace/proposals/{proposal_id}/approve` | `{reviewed_digest, reviewer}` | An approval (201) |
| POST | `/api/workspace/proposals/{proposal_id}/dry-run` | `{approval_id, request_key, current_revision}` | The dry-run record. A stale `current_revision` answers 409. |

## Process projects and runs

A process project is a folder: `process.json`, `twin.yaml`, `state.yaml`, tables and what-ifs.
See [process reference](process-reference.md). Missing things answer 404, a bad body 422, a
project that is not ready 409, and a feature this build lacks 501.

### Projects and files

| Method | Path | Body or query | Returns |
|---|---|---|---|
| GET | `/api/workspace/projects` | none | One row for each project: `id`, `label`, `status`, `problems`, `warnings`, `files` |
| POST | `/api/workspace/projects` | multipart form: `name`, `files` with `paths` (one path for each file), or one `archive` (a zip) | The project (201) |
| GET | `/api/workspace/projects/{project_id}` | none | The project with its file list |
| GET | `/api/workspace/projects/{project_id}/download` | none | The project as `project.zip` |
| GET | `/api/workspace/projects/{project_id}/files/{path}` | query: `preview=N` (1 to 1000) | The file. With `preview`, the first N rows of a table, or the file's text. |
| PUT | `/api/workspace/projects/{project_id}/files/{path}` | the raw file as the body | The project. Replaces or adds the file. |
| DELETE | `/api/workspace/projects/{project_id}/files/{path}` | none | The project |
| POST | `/api/workspace/projects/{project_id}/import` | optional `{file?, name?}` | A process project records its setup version. A folder with a capsule imports as a scenario. A project with problems answers 409 and `{detail, issues}`. |

### What-ifs and runs

| Method | Path | Body | Returns |
|---|---|---|---|
| POST | `/api/workspace/projects/{project_id}/whatifs` | `{label, changes:[{path, value}], save?}` | The what-if (201). A bad path answers 422 with `{detail, issues}`. |
| POST | `/api/workspace/projects/{project_id}/whatifs/conflicts` | `{whatifs:[ids]}` | `{conflicts:[...]}`: what-ifs that change the same thing |
| POST | `/api/workspace/projects/{project_id}/runs` | `{request, state?, whatifs?, stack?, config_version?, settings?, request_key}` | The queued runs (202) |

For `runs`, `request` is `forecast`, `analysis` or `improve`. `whatifs` is up to 12 ids; `null`
means today. `stack` puts every what-if into one run. `settings` is `{runs, seed, horizon_days}`
(30, 7, none). `config_version` is a setup version such as `v2`. The same `request_key` returns
the same runs.

### Setup editor

The setup is `twin.yaml` and its tables. You edit a draft. A save makes a numbered version.

| Method | Path | Body or query | Returns |
|---|---|---|---|
| GET | `/api/workspace/projects/{project_id}/setup` | none | The setup model: values, files, draft changes, next version label |
| PUT | `/api/workspace/projects/{project_id}/setup/draft` | `{changes?, files?, add?, remove?, undo?}` | The setup model with the draft |
| DELETE | `/api/workspace/projects/{project_id}/setup/draft` | none | The setup model with the draft gone |
| POST | `/api/workspace/projects/{project_id}/setup/save` | `{based_on, note?}` | The new version. If someone saved first, 409 with `{detail, issues}`. |
| GET | `/api/workspace/projects/{project_id}/setup/versions` | none | Every version |
| GET | `/api/workspace/projects/{project_id}/setup/versions/{version}/diff` | query: `against` | The changes between two versions |
| POST | `/api/workspace/projects/{project_id}/setup/draft/from/{version}` | none | A draft that starts from an older version |

In `changes`, each item is `{path, value}`. `add` takes `{kind, id, label}`. `remove` and `undo`
are lists of ids and paths.

### Clients

A client is a folder with a `process-canvas/` of process projects.

| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/api/workspace/clients` | none | Every client |
| GET | `/api/workspace/clients/{client_id}/portfolio` | none | The portfolio: each process, the top changes, people's hours |
| POST | `/api/workspace/clients/{client_id}/refresh` | `{only?, request_key?}` | The queued runs (202). `only` is `stale` (the default), `missing` or `all`. |
| GET | `/api/workspace/clients/{client_id}/portfolio/export` | none | The portfolio as an HTML file |

### Live builder

| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/api/workspace/projects/{project_id}/live/meta` | none | What the builder offers: steps, who may take them, the volume range |
| POST | `/api/workspace/projects/{project_id}/live` | `{runs?, seed?, request_key?, ...}` | A run of your own mix (202). `runs` is 1 to 1000 (20). `seed` is 0 to 4294967295 (7). The other keys are the mix. |

## Decision views

The views behind the DECISIONS pages. `{kind}` is `race`, `states`, `improve`, `project`, `run`
or `sweep`. `{plural}` is `races`, `states`, `improves`, `projects`, `runs` or `sweeps`.

| Method | Path | Returns |
|---|---|---|
| GET | `/api/v1/decision/{plural}` | One summary row for each stored view, newest first |
| GET | `/api/v1/decision/{kind}/{item_id}` | The view model for one item. Query keys pass to the view. |
| GET | `/api/v1/decision/{kind}/{item_id}/export` | The same view as one offline HTML file |

## MCP

When the `agent` extra is installed, the server also speaks MCP at `/mcp`. It runs the same
tools as the planning and workspace routes, with the same scopes. `/api/health` says whether it
is `available`.

## Example

```bash
curl -s localhost:8000/api/modules
curl -s localhost:8000/api/models/cnc-shop/floor
JOB=$(curl -s -X POST localhost:8000/api/run \
  -H 'content-type: application/json' \
  -d '{"model":"cnc-shop","reps":20}' | python -c 'import sys,json;print(json.load(sys.stdin)["id"])')
curl -s localhost:8000/api/jobs/$JOB      # repeat until status == "done"
```

With a token file, add `-H "Authorization: Bearer $TOKEN"` to each call.

## Notes

- The job store for `/api/run`, `/api/sweep` and `/api/optimize` is in-memory and
  single-process, a local alpha driver for one operator's twin. Restarting the API forgets
  finished jobs; the `runs/` artifacts on disk are the durable record. Workspace jobs and process
  runs are stored in the workspace folder.
- Interactive API docs are available at `/docs` (FastAPI's built-in Swagger UI) while
  the server runs. They need a token too, in token mode.
