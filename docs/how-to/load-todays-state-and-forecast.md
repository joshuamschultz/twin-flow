# Load today's state and forecast

![A process line with work folders at different stations, and a blank calendar grid above it with dotted lines from each folder to later days](../images/headers/how-to-load-todays-state-and-forecast.webp)

This guide answers one question. Which of the jobs open today will be late?

## What this does

You tell the twin where each open job is this morning. The twin plays those jobs forward
many times. It gives each job a finish date, a chance of being late, and the day the queue
clears.

The setup (`process.json`, `twin.yaml`) stays the same every day. Only the state changes.

## Before you start

- You have a project folder that runs. Here it is the floor example,
  `examples/process-twin/valve-cell`.
- You can export your open jobs from your ERP or shop-floor screen.

## Steps

1. Make the open jobs table. Put it in `data/`. The name must have `open` in it. Use these
   columns:

   | Column | What to put in it |
   |---|---|
   | `job_id` | The job or order number |
   | `step` | The step id it is at now (from `process.json`) |
   | `left_hours` | Hours of work left at that step. Or leave it empty and use `done_share`. |
   | `done_share` | How much of the step is done: `40%`, `40` or `0.4` |
   | `due_date` | The date it is due, like `2026-12-04` |
   | `priority` | 1 goes first |

   The floor example has 10 work orders in `data/open-work-orders.csv`:

   ```
   job_id,step,left_hours,done_share,due_date,priority
   WO-5501,mill-the-ports,1.5,,2026-12-02,1
   WO-5506,turn-the-body,,40%,2026-12-03,2
   ```

   A CSV, a JSON list, or an Excel sheet all work. The columns are the same.

2. Write `state.yaml` next to `twin.yaml`. Give the date of the data, the table, and anyone
   out or anything down today:

   ```yaml
   as_of: 2026-12-01
   open_jobs: data/open-work-orders.csv
   down:
     - {resource: saw, from: 2026-12-01, to: 2026-12-01}
   out:
     - {lane: operators, people: 1, from: 2026-12-03, to: 2026-12-04}
   ```

   `out` takes a lane and how many people. `down` takes a machine or other resource.

3. Check the folder. It reads the table and tells you about any bad row.

   ```bash
   twinflow process check examples/process-twin/valve-cell
   ```

4. Run the forecast.

   ```bash
   twinflow process run examples/process-twin/valve-cell --question forecast
   ```

   You will see:

   ```
   All 10 open work orders look on time.
     On time: 10 of 10
     Queue clears about 2026-12-04
     Most work waiting: mill
     Saved: examples/process-twin/valve-cell/runs/20261201-223238-forecast
   ```

5. Read the first line. It is the answer. "Most work waiting" names the role or machine
   with the most hours in its queue.

## What you get

`runs/<run-id>/report.html` opens with the same answer. Below it is one row per open job:
the finish date most runs reach (P50), the date 9 runs in 10 beat (P90), and the chance it is
late. `process-results.json` holds the same numbers under `forecast`.

## If something goes wrong

- **"Job WO-5501 is at step "mil", which is not in the canvas."**: the step id is wrong.
  Use the ids in `process.json`. The fix line says the closest one.
- **"A forecast needs a state file."**: there is no `state.yaml` in the folder. Make one, or
  name one with `--state`.
- **A job never finishes**: the run ended first. Add working days with `--days 120`.

## What it cannot do yet

- The forecast plays only the jobs you load. New orders that come in later are not added.
- The labor table in `data/` is checked but does not set people numbers. Those come from
  `twin.yaml`.

## Next

[Write a what-if](write-a-what-if.md): test a bad day against this forecast.
