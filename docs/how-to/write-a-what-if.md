# Write a what-if

![A process line of desks with one glass card hovering above a desk, and a dotted outline of other equipment that could take its place](../images/headers/how-to-write-a-what-if.webp)

This guide answers one question. What happens to this week if the mill goes down for two days?

## What this does

A what-if is a small file that changes a few numbers for one run. Your setup files do not
change. The run says which what-if it used, so you can compare it with the run without it.

## Before you start

- You did [Load today's state and forecast](load-todays-state-and-forecast.md). The floor
  example forecast says all 10 open work orders look on time.

## Steps

1. Make a file in the project's `whatifs/` folder. Give it a label, one line on what it
   tests, and the changes. This is `examples/process-twin/valve-cell/whatifs/mill-down.yaml`:

   ```yaml
   label: The mill is down two days
   does: Tests the week if the mill spindle fails and waits two days for a part.
   kind: downtime
   changes:
     downtime: [{resource: mill, from: 2026-12-02, to: 2026-12-03}]
   ```

2. Pick what to change. Each line under `changes` is one change:

   | Change | Example |
   |---|---|
   | A step number | `steps[pressure-test].fpy: 0.85` (right first time) or `steps[turn-the-body].touch: [2, 3, 6]` (hours) |
   | A lane | `lanes[operators].people: 3`, `lanes[order-desk].available: 0.8` |
   | A resource | `resources[order_agent].error_rate: 0.06`, `resources[billing_firm].turnaround: [1, 3, 7]` |
   | How much work | `volume_x: 1.5` (half again as many jobs) or `economics.jobs_per_month: 70` |
   | Someone out | `out: [{lane: operators, people: 1, from: 2026-12-02, to: 2026-12-04}]` |
   | Something down | `downtime: [{resource: mill, from: 2026-12-02, to: 2026-12-03}]` |
   | Rush jobs | `rush: [WO-5505]` (these open jobs go first) |

   `kind` is a tag for the report: `quality`, `downtime`, `labor`, `timing`, `volume`,
   `rush` or `mixed`.

3. Run the forecast with the what-if. The path is inside the project folder.

   ```bash
   twinflow process run examples/process-twin/valve-cell --question forecast --whatif whatifs/mill-down.yaml
   ```

   You will see:

   ```
   5 of 10 open work orders may be late.
     On time: 5 of 10
     Likely late: 5
     Queue clears about 2026-12-09
     Most work waiting: mill
     Saved: examples/process-twin/valve-cell/runs/20261201-223243-forecast-mill-down
   ```

   Two days without the mill make half the open work orders late.

4. Try a second what-if. One operator out this week:

   ```bash
   twinflow process run examples/process-twin/valve-cell --question forecast --whatif whatifs/operator-out.yaml
   ```

   ```
   All 10 open work orders look on time.
     On time: 10 of 10
     Queue clears about 2026-12-04
     Most work waiting: mill
     Saved: examples/process-twin/valve-cell/runs/20261201-223249-forecast-operator-out
   ```

   The cell can lose one operator this week. The mill is what matters.

5. To test two what-ifs at once, give both and add `--together`. Without `--together`, each
   what-if gets its own run.

   ```bash
   twinflow process run examples/process-twin/valve-cell --question forecast --whatif whatifs/mill-down.yaml --whatif whatifs/operator-out.yaml --together
   ```

## What you get

Each run folder name ends with the what-if, like `20261201-223243-forecast-mill-down`. The
report has a card for the what-if with every change it made. Put the runs side by side with
[Compare runs](compare-runs.md).

A what-if works with every question: `forecast`, `analysis` and `improve`.

## If something goes wrong

- **""mil" is not a resource in twin.yaml."**: the id is wrong. The fix line says the closest one.
- **""speed" is not a setting a what-if can change."**: use one of the paths in the
  table above.
- **"... cannot be read: No such file or directory"**: give the path from inside the
  project folder, like `whatifs/mill-down.yaml`.

## What it cannot do yet

- A what-if cannot change who does a step. Put that in `twin.yaml` as a scenario, or use
  `twinflow process try`.

## Next

[Compare runs](compare-runs.md).
