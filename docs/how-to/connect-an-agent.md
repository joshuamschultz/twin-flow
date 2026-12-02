# Connect an agent

![A glowing cube module linked by a cable to a socket on a process line](../images/headers/how-to-connect-an-agent.webp)

This guide answers one question. How do I let an AI agent (like Claude) use twinflow as a set of tools?

## What this does

twinflow ships an MCP server. MCP is a standard way for an agent to call tools. The server has 45 tools: load a scenario, run it, read the evidence, compare, schedule and more. There are two ways to connect. Use **stdio** for an agent on your own machine. Use **HTTP** with a **token** for a service.

## Before you start

- You have the `agent` extra: `pip install "twinflow[agent]"`. HTTP needs it. Without it the service runs with no `/mcp` route.
- You know where your workspace folder is. It can be a new, empty folder.

## Steps

1. Connect over stdio. The agent starts the server as a child process. The local user is the boundary, so there is no token. Most agent apps take a block like this in their MCP settings.

   ```json
   {"mcpServers": {"twinflow": {
     "command": "python",
     "args": ["-m", "twinflow.mcp.server", "--workspace-root", "/path/to/workspace",
              "--caller-id", "my-agent"]
   }}}
   ```

   The server shows examples from the `examples/` folder of the folder it starts in. Start it there. Every call is logged under `--caller-id`. A second server on the same workspace is refused.

2. Try it without an agent. The script `mcp_demo.py` is a tiny MCP client. Run it from the folder that holds `examples/`.

   ```bash
   python docs/how-to/files/connect-an-agent/mcp_demo.py my-workspace
   ```

   You will see:

   ```
   45 tools. First five: ['describe_capabilities', 'erp_schema', 'scenario_schema', 'decision_tool_contracts', 'list_examples']
   loaded scenario: bcc6f3943d494fe8b0e3377e04be5b02
   job completed
   metrics: {'on_time_pct': 92.0, 'run_hours': 1.8646272925831375, 'setup_hours': 0.0}
   ```

   The script did what an agent does. It listed the tools, loaded the `cnc-shop` example, started `evaluate`, and polled `get_job` until the job finished. A run is a job. An agent must poll for it.

3. Connect over HTTP. First make a token for each caller. The command prints the token once. twinflow keeps only its hash.

   ```bash
   twinflow admin token new --caller agent1 --scopes read,plan --tokens-file tokens.json
   ```

   You will see one line, a long random text. Copy it now. It cannot be shown again. A token lasts 90 days. Use `--days N` for another time, or `--no-expiry`.

4. Start the service with the token file. Then restart it each time you add a token. It reads the file at start.

   ```
   export TWINFLOW_TOKENS_FILE=tokens.json
   python -m twinflow.service.serve --workspace-root my-workspace
   ```

   The service serves `/mcp` at `http://127.0.0.1:8000/mcp`. Every POST carries its own header: `Authorization: Bearer <token>`. Without it you get 401. A token in the address gets 400.

5. Pick the scopes. Scopes are not nested.

   | Scope | Lets the caller | Tools |
   |---|---|---|
   | `read` | Look, validate, compare | 21 |
   | `plan` | Load, import, run, schedule, write drafts and events | 22 |
   | `admin` | Replace the planning profile and K-table (`put_planning_profile`, `put_k_table`) | 2 |

   `admin` does not include `read` or `plan`. Give `--scopes read,plan,admin` to an operator who needs all three. A caller without the scope for a tool gets `forbidden`. Example: "This caller lacks the 'plan' scope". Nothing runs.

6. Learn the tools by group.

   | Group | Tools |
   |---|---|
   | Look around | `describe_capabilities`, `list_examples`, `list_scenarios`, `scenario_schema`, `erp_schema` |
   | Scenarios and runs | `load_example`, `import_scenario`, `branch_scenario`, `validate_scenario`, `evaluate`, `get_job`, `query_evidence`, `compare`, `cancel_job`, `export_scenario` |
   | Model drafts | `save_model_draft`, `compile_model_draft`, `import_model_draft`, `save_building_brief`, `answer_building_brief` |
   | Plant data | `ingest_operational_events`, `build_operational_snapshot` |
   | Plans and schedules | `validate_snapshot`, `build_problem_from_erp`, `solve_portfolio`, `resolve_with_overrides`, `insert_rush_order`, `schedule_operations`, `simulate_plan`, `compare_plans` |
   | Actions | `propose_action` (MCP has no approve or deliver) |

   The full table with scope, idempotency and the destructive flag is in the [agent guide](../enterprise/AGENT-GUIDE.md#tool-classification). `cancel_job` is the only destructive tool.

## What you get

An agent that can run twinflow on its own. It can ask a what-if, wait for the job, and read the evidence. Every call is checked, rate limited, logged and size capped, on both transports.

Give a tool call a fresh `request_key`. Reuse the same key only to retry the same request. Same key and same inputs give the stored result. Same key and different inputs give `idempotency_conflict`.

## If something goes wrong

- **401 "Authentication required"**: the header is missing, the token is wrong or expired, or you added the token after the service started. Restart the service.
- **`forbidden` with `isError: true`**: the token lacks the scope. Mint one with more scopes.
- **421 or 403 from `/mcp`**: the Host or Origin is not allowed. Set `TWINFLOW_ALLOWED_HOSTS` or `TWINFLOW_MCP_ALLOWED_ORIGINS`.
- **"Workspace is already owned by another service process"**: two servers cannot share one workspace. Stop one.
- **`list_examples` is empty**: start the server in the folder that holds `examples/`, or pass `--models-root`.
- **A service on a non-local address will not start**: it needs `TWINFLOW_TOKENS_FILE` and a signing key. See [Back up and restore](back-up-and-restore.md#steps) for the key.

## Next

[Use the Python SDK](use-the-python-sdk.md) does the same from your own code over HTTP. The complete tool list and the ERP planning flow are in the [agent guide](../enterprise/AGENT-GUIDE.md#mcp).
