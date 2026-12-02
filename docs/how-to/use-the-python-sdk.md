# Use the Python SDK

![A glass code window beside a process line, with three lines of light running to three desks](../images/headers/how-to-use-the-python-sdk.webp)

This guide answers one question. How do I run twinflow what-ifs from my own Python code?

## What this does

`TwinflowClient` is a small Python client for the twinflow service. You use it to load a scenario, ask a what-if, wait for the run, and compare the answers. It uses only the Python standard library.

## Before you start

- You have twinflow installed, with the `api` extra, so the service can run.
- You started the service. The default address is `http://127.0.0.1:8000`. This guide uses port 8010, in case 8000 is taken.

  ```
  python -m twinflow.service.serve --port 8010 --workspace-root my-workspace
  ```

  It serves the example floors from the `examples/` folder of the folder it starts in. Keep it running in its own terminal.

- If the service uses tokens, set `TWINFLOW_CALLER_TOKEN`. See [Connect an agent](connect-an-agent.md#steps) to make one.

## Steps

1. Read the script `docs/how-to/files/python-sdk/sdk_demo.py`. The parts that matter:

   ```python
   from twinflow.sdk import TwinflowClient

   client = TwinflowClient("http://127.0.0.1:8010", token=None)
   baseline = client.load_example("cnc-shop")
   job = client.evaluate(baseline["id"], request_key, reps=5, seed=42)
   job = client.job(job["id"])          # poll until the status is "completed"
   ```

   - A run is a **job**. `evaluate` returns at once. You poll `client.job(id)` until `status` is `completed`, `failed`, `canceled` or `interrupted`.
   - `request_key` is a fresh random text for each new request. The same key with the same inputs gives the stored result back. The same key with different inputs is an error.
   - To make a what-if, export the scenario, change the file, and `branch` it. The script cuts the floor from 6 people to 2.

2. Run it.

   ```bash
   python docs/how-to/files/python-sdk/sdk_demo.py http://127.0.0.1:8010
   ```

   You will see:

   ```
   today:       {'on_time_pct': 92.0, 'run_hours': 1.8646272925831375, 'setup_hours': 0.0}
   two people:  {'on_time_pct': 76.0, 'run_hours': 1.8150170375450827, 'setup_hours': 0.0}
   difference:  {'on_time_pct': -16.0, 'run_hours': -0.04961025503805483, 'setup_hours': 0.0}
   ```

   Two people cost 16 points of on-time delivery. The difference is "second minus first".

3. Know the other methods. They are grouped here.

   | You want to | Methods |
   |---|---|
   | See what the service can do | `capabilities`, `schema`, `scenarios` |
   | Bring a scenario in | `load_example`, `import_scenario`, `branch`, `validate` |
   | Run and read | `evaluate`, `job`, `query`, `compare` |
   | Describe a floor in steps | `save_model_draft`, `compile_model_draft`, `import_model_draft`, `save_brief`, `answer_brief` |
   | Upload a schedule | `preview_schedule_upload`, `commit_schedule_upload`, `solve_schedule_snapshot`, `simulate_schedule_baseline` |
   | Plant data | `ingest_events`, `build_snapshot` |
   | Plans from ERP data | `validate_snapshot`, `build_problem_from_erp`, `solve_portfolio`, `resolve_with_overrides`, `insert_rush_order`, `get_plan`, `get_pareto_menu`, `compare_plans`, `simulate_plan`, `simulate_portfolio` |
   | Scheduling | `schedule`, `propose` |
   | Planning profile | `get_planning_profile`, `put_planning_profile`, `get_k_table`, `put_k_table` |
   | Any other route | `request(path, body)` |

   The planning methods have the same names as the [MCP tools](connect-an-agent.md) and send the same inputs.

## What you get

Your code can run what-ifs, wait for them, and read the results. A call that fails raises `TwinflowError`. Its `status` is the HTTP status. Its text is the service's reply.

## If something goes wrong

- **"Request key was used with different inputs"**: you reused a key for a new request. Make a fresh key with `uuid.uuid4().hex`.
- **"Compare requires the same operational snapshot"**: you can only compare runs of scenarios that share a snapshot. Branch from the baseline. Do not load two different examples.
- **A connection error**: the service is not running, or it is on another port.
- **`TwinflowError` with status 401**: the service needs a token. Set `TWINFLOW_CALLER_TOKEN`.
- **A `ValueError` about the URL**: pass a plain `http://host:port` address. It cannot hold a user name, password or `?` query.

## Next

The complete flow with a baseline, a branch, a compare and an export is in the [agent guide](../enterprise/AGENT-GUIDE.md#executable-sdk-workflow). For the shell, use the [CLI](../cli.md). To let an agent call the tools, [connect an agent](connect-an-agent.md).
