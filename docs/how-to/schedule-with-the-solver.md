# Schedule with the solver

![A glass calendar board with rows of bars, and a glass ruler laid along one row](../images/headers/how-to-schedule-with-the-solver.webp)

This guide answers one question. In what order should we run these jobs on these machines, and is the answer better than a simple rule?

## What this does

It gives a schedule request to the solver two ways. The first is the `baseline`, a fast greedy rule. The second is `ortools`, a search that can prove its answer is the best. You compare the two.

## Before you start

- You did [Model your floor](model-your-floor.md), or you know your machines and jobs.
- You can run Python. The `ortools` solver needs the `scheduling` extra. The `baseline` solver needs nothing.
- The folder `docs/how-to/files/solver/` has a request with 10 jobs. Each job is cut on a saw, then assembled on a bench. There are 2 saws (one slower) and 2 benches.

## Steps

1. Look at one job in `lateness.json`. A job has a `due` time and a list of `operations`. Each operation lists the machines that can run it (`options`). `predecessors` says what must finish first.

   ```json
   {"id": "assemble-01", "work_center_id": "assembly", "quantity": 9,
    "options": [{"machine_id": "bench-1", "fixed_seconds": 1, "unit_seconds": 2, "preference_cost": 0},
                {"machine_id": "bench-2", "fixed_seconds": 1, "unit_seconds": 2, "preference_cost": 0}],
    "predecessors": [{"operation_id": "cut-01"}]}
   ```

   The goal is in `profile`: `"levels": [{"kind": "max_lateness"}]`. That means finish the latest-running job as close to its due time as you can. The other choice in this folder is `makespan`: finish everything as early as you can. `make_problem.py` wrote both files.

2. Run the baseline.

   ```bash
   twinflow schedule docs/how-to/files/solver/lateness.json --solver baseline --time-limit 5
   ```

   You will see one line of JSON. The parts that matter, trimmed:

   ```
   {"schedule": {"status": "FEASIBLE", "primary_value": 70.0, "best_bound": null, "solver": "baseline", ...},
    "objective_values": {"makespan": 115.0, "max_lateness": 70.0, "tardy_count": 6.0, "total_tardiness": 195.0, ...},
    "verified": true, ...}
   ```

   `verified: true` means a separate checker confirmed that every rule holds. The exit code is 0 when it does.

3. Run the search solver on the same file.

   ```bash
   twinflow schedule docs/how-to/files/solver/lateness.json --solver ortools --time-limit 5
   ```

   You will see:

   ```
   {"schedule": {"status": "OPTIMAL", "primary_value": 25.0, "best_bound": 25.0, "solver": "ortools", ...},
    "objective_values": {"makespan": 115.0, "max_lateness": 25.0, "tardy_count": 8.0, "total_tardiness": 189.0, ...},
    "verified": true, ...}
   ```

4. Read the two side by side.

   | | `baseline` | `ortools` |
   |---|---|---|
   | Status | `FEASIBLE` | `OPTIMAL` |
   | Worst lateness | 70 | 25 |
   | Late jobs | 6 | 8 |
   | Total lateness | 195 | 189 |
   | Makespan | 115 | 115 |

5. Try the other goal. With `makespan`, the search may not finish in the time limit.

   ```bash
   twinflow schedule docs/how-to/files/solver/makespan.json --solver ortools --time-limit 5
   ```

   You will see `"status": "FEASIBLE"`, a `primary_value` near 100, and a `best_bound` of 84. The baseline gives 115. The gap between 100 and 84 means the search has not proved the best answer. Give it a longer `--time-limit` to close the gap.

## What you get

For the goal "no job very late", the solver cut the worst lateness from 70 to 25. It proved that 25 cannot be beaten. It did this with two more late jobs, so the goal matters. Pick the goal that matches what you promise your customers.

`OPTIMAL` is only given for `makespan` and `max_lateness`. For other goals the status is `FEASIBLE`. The baseline never says `OPTIMAL`.

## If something goes wrong

- **"install the 'ortools' extra to use ORToolsSolver"**: install the `scheduling` extra. Use `--solver baseline` until you do.
- **`"status": "UNKNOWN"` with an `unsupported_feature` issue**: the request uses a feature this solver does not support. The solver never drops a rule. It tells you.
- **`UNKNOWN` and no schedule**: a machine window is too short, a job needs itself, or the time ran out. Raise `--time-limit`.

## Next

The request format is in [Constrained schedules](../enterprise/rm-06/USER-GUIDE.md) and the [RM-06 spec](../enterprise/rm-06/SPEC.md). It also covers calendars, operator pools, setups and overrides such as lock, expedite and hold. The workspace solves a saved plan snapshot with `POST /api/workspace/schedule-snapshots/{id}/solve` (see the [agent guide](../enterprise/AGENT-GUIDE.md)). To feed the solver from ERP data, start with [Import your ERP data](import-your-erp-data.md).
