# Compare runs

![Three identical process lines side by side, each with one upright bar above it of a different height](../images/headers/how-to-compare-runs.webp)

This guide answers one question. How much worse is this week if the mill goes down?

## What this does

`twinflow process compare` puts two or more runs side by side, one column each. It names
the best run on the question they share, and gives each run's answer in one line.

## Before you start

- You did [Write a what-if](write-a-what-if.md).
- Each run you want to compare has a folder under the project's `runs/`. The `Saved:` line
  of each run prints it.

## Steps

1. Run today's forecast and the what-if. Each run prints where it saved.

   ```bash
   twinflow process run examples/process-twin/valve-cell --question forecast
   twinflow process run examples/process-twin/valve-cell --question forecast --whatif whatifs/mill-down.yaml
   twinflow process run examples/process-twin/valve-cell --question forecast --whatif whatifs/operator-out.yaml
   ```

2. Compare them. Use the run folders your runs printed.

   ```bash
   twinflow process compare examples/process-twin/valve-cell/runs/20261201-223238-forecast examples/process-twin/valve-cell/runs/20261201-223243-forecast-mill-down examples/process-twin/valve-cell/runs/20261201-223249-forecast-operator-out
   ```

   You will see:

   ```
   20261201-223238-forecast has the fewest likely late: 0.
                       20261201-223238-forecast               20261201-223243-forecast-mill-down     20261201-223249-forecast-operator-out
                       forecast                               forecast                               forecast
   On time             99%                                    53%                                    96%
   Queue clears, days  4                                      6                                      4
     20261201-223238-forecast: All 10 open work orders look on time.
     20261201-223243-forecast-mill-down: 5 of 10 open work orders may be late.
     20261201-223249-forecast-operator-out: All 10 open work orders look on time.
   ```

3. Read the first line. It names the best run. The table shows the numbers that matter for
   the question. For `forecast` runs that is the on-time share and the days until the
   queue clears. For `analysis` and `improve` runs it is the cost of one job, the working
   days for a typical job and a slow one, and the gain a month. The best of those runs is
   the one that costs the least.

## What you get

The answer to "how bad is it?" in one table. Here: a two-day mill failure drops on-time from
99% to 53%. One operator out costs almost nothing.

In the web workspace, Run history lets you tick runs and compare them the same way. See
[Run a process in the workspace](run-a-process-in-the-workspace.md).

## If something goes wrong

- **"... has no process-results.json. Give a folder from runs/."**: the folder is not a
  run. Use the path from a `Saved:` line.
- **"Give two or more run folders to compare."**: name at least two runs.
- **The columns are hard to read**: compare fewer runs at a time, or open each run's
  `report.html`.
- **Runs of different questions**: you can compare them, but only the numbers they share
  line up.

## Next

[Read the process report](read-the-process-report.md).
