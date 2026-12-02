# Valve body cell: a floor process

Harbor Valve Co. machines brass valve bodies in one small cell. A work order is a lot of 25
bodies. It goes saw, lathe, mill, deburr and wash, pressure test, pack and ship. About 50
work orders a month go through. (The company and its numbers are made up for this example.)

## The decision

**Keep the cell as it is. The risk is the mill, not the people.**

- All 10 open work orders look on time this week.
- If the mill goes down for two days, 5 of the 10 are late. If one of the two operators is
  out, nothing changes.
- The mill is 89% busy and under repair about 60 hours a month. It is the machine to watch.
- A second shift on the mill cuts the slow work order (9 in 10 finish within) from 20
  working days to 3, at the same cost per work order. The twin's pick counts money only,
  so it says "keep today". If faster orders win you sales, the second shift is the move.
- Sending deburr to an outside shop saves $15 a work order but makes slow orders 2 days
  slower, so the twin does not pick it.

## What is in this folder

| File | What it is | Kind |
|---|---|---|
| `process.json` | The routing as a canvas: 7 steps, the machine each runs on, the operator time beside each machine, setups | config |
| `twin.yaml` | The machines (rate, hours, breakdowns), the people, and the two options to compare | config |
| `state.yaml` | Where the work stands on 2026-12-01: the open work orders table and the saw down today | state |
| `data/open-work-orders.csv` | 10 open work orders: the step each is at, hours left, due date, priority | state |
| `whatifs/mill-down.yaml` | The mill is down two days | what-if |
| `whatifs/operator-out.yaml` | One of the two operators is out this week | what-if |

The machines in `twin.yaml`:

```yaml
saw: {kind: machine, rate: 25, count: 1, hours_per_week: 40, mtbf_hours: 160, repair_hours: 2}
lathe: {kind: machine, rate: 65, count: 1, hours_per_week: 80, mtbf_hours: 120, repair_hours: 4}
mill: {kind: machine, rate: 70, count: 1, hours_per_week: 40, mtbf_hours: 60, repair_hours: 6, assumed: true}
test-stand: {kind: machine, rate: 20, count: 1, hours_per_week: 40}
```

`mtbf_hours` is the average time between breakdowns, on a clock that runs day and night.
`repair_hours` is the average time to fix one. The test stand never breaks down.

## How the folder was made

The routing started as a table, `../valve-routing.csv`, with one row per step:

```
step,who,minutes,wait_days,after,rate,right_first_time,kind
Release the work order,Planner,10-15-30,0-0.5-1,,42,,document
Saw the bar stock,Saw,25-40-70,,,,,process
Turn the body,Lathe,120-180-300,,,,,process
Mill the ports,Mill,75-120-200,,,,,process
Deburr and wash,Operators,30-60-90,,,30,,manual
Pressure test,Test stand,20-30-60,,,,95,process
Pack and ship,Shipping,10-15-30,,,28,,manual
```

From `examples/process-twin/`:

```bash
twinflow process new valve-cell --steps valve-routing.csv --name "Valve body cell" --per-month 50
```

```
Made Valve body cell: 7 steps.
  Canvas: valve-cell/process.json
  Setup:  valve-cell/twin.yaml
12 numbers are guesses. Check them when you can:
  - Working days a month: 21.7 is a standard guess.
  - Planner: 1 person, 40 hours a week is a guess.
  - Saw: 1 person, 40 hours a week is a guess.
  - Saw: no hourly rate, so its hours cost nothing yet.
  - Lathe: 1 person, 40 hours a week is a guess.
  - Lathe: no hourly rate, so its hours cost nothing yet.
  - Mill: 1 person, 40 hours a week is a guess.
  - Mill: no hourly rate, so its hours cost nothing yet.
  - Operators: 1 person, 40 hours a week is a guess.
  - Test stand: 1 person, 40 hours a week is a guess.
  - Test stand: no hourly rate, so its hours cost nothing yet.
  - Shipping: 1 person, 40 hours a week is a guess.
Next: twinflow process run valve-cell --question analysis
```

Then three things the table cannot hold went into `process.json`, step by step:

- `"work": "hands"` on each machine step.
- `"with": {"operators": [0.3, 0.5, 1]}`: an operator loads the lathe and the mill and
  checks the first piece (hours).
- `"changeover": [0.5, 1, 2]` on the lathe and `[0.5, 0.75, 1.5]` on the mill: the setup
  for each work order (hours). And a failed pressure test goes back to the mill:
  `"rework": [0.5, 1, 2], "rework_to": "mill-the-ports"`.

Last, `twin.yaml` got the real numbers: each machine lane became `kind: machine` with its
breakdowns, two operators at 85% of their week, and the two options.

## Run it

Every command runs from `examples/process-twin/`. The outputs are what each command printed.

### 1. Check the folder

```bash
twinflow process check valve-cell
```

```
Ready to run. Floor process, counted in work orders.
3 things to check later:
  - twin.yaml resources.mill: The numbers for mill are guesses. Fix: You can run now. Check the numbers when you can.
  - twin.yaml resources.mill_two_shifts: The numbers for mill_two_shifts are guesses. Fix: You can run now. Check the numbers when you can.
  - twin.yaml resources.deburr_shop: The numbers for deburr_shop are guesses. Fix: You can run now. Check the numbers when you can.
15 key numbers are guesses. Run setup in the workspace or edit twin.yaml.
What-ifs: mill-down, operator-out
```

### 2. Forecast: will this week's work orders ship on time?

`state.yaml` is used when you give no `--state`.

```bash
twinflow process run valve-cell --question forecast
```

```
All 10 open work orders look on time.
  On time: 10 of 10
  Queue clears about 2026-12-04
  Most work waiting: mill
  Saved: valve-cell/runs/20261201-223238-forecast
```

### 3. What if the mill goes down? What if an operator is out?

```bash
twinflow process run valve-cell --question forecast --whatif whatifs/mill-down.yaml
```

```
5 of 10 open work orders may be late.
  On time: 5 of 10
  Likely late: 5
  Queue clears about 2026-12-09
  Most work waiting: mill
  Saved: valve-cell/runs/20261201-223243-forecast-mill-down
```

```bash
twinflow process run valve-cell --question forecast --whatif whatifs/operator-out.yaml
```

```
All 10 open work orders look on time.
  On time: 10 of 10
  Queue clears about 2026-12-04
  Most work waiting: mill
  Saved: valve-cell/runs/20261201-223249-forecast-operator-out
```

### 4. Compare the three forecasts

```bash
twinflow process compare valve-cell/runs/20261201-223238-forecast valve-cell/runs/20261201-223243-forecast-mill-down valve-cell/runs/20261201-223249-forecast-operator-out
```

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

### 5. Analysis: where do the time and money go?

```bash
twinflow process run valve-cell --question analysis
```

```
One job costs $642 and takes 10 working days.
  Cost per work order: $642
  Working days start to end: 10 (9 in 10 within 20)
  Busiest: mill at 89%
  Saved: valve-cell/runs/20261201-223308-analysis
```

In `process-results.json`, each machine row has `down_hours_per_month`, the hours a month
it was under repair: the saw about 9, the lathe about 23, the mill about 60.

### 6. Improve: a second mill shift, or send deburr out?

```bash
twinflow process run valve-cell --question improve
```

```
Keep today's process: no change adds money and passes both checks.
  Cost per work order: $642
  Working days start to end: 10 (9 in 10 within 20)
  Gain a month vs today: $0
  Busiest: mill at 89%
  Saved: valve-cell/runs/20261201-223400-improve
```

Open `report.html` in the run folder. "How does each option compare to today?" shows the
second shift: the same $642 a work order, and slow work orders done in 3.4 working days
instead of 20.4. The outside deburr shop saves $15 a work order and pays while it gets
fewer than 3 lots in 100 wrong, but slow orders take 22.6 days.

### 7. How much more work can the cell take?

```bash
twinflow process sweep valve-cell --volume
```

```
Lathe fills up first, at about 75 work orders a month (1.5 times today).
  0.5x (25 a month): $640 per work order, 2 days typical, 4 days for 9 in 10
  0.75x (38 a month): $641 per work order, 3 days typical, 5 days for 9 in 10
  1x (50 a month): $642 per work order, 10 days typical, 20 days for 9 in 10
  1.5x (75 a month): $642 per work order, 41 days typical, 66 days for 9 in 10
  2x (100 a month): $641 per work order, 63 days typical, 97 days for 9 in 10
  3x (150 a month): $643 per work order, 96 days typical, 137 days for 9 in 10
  Saved: valve-cell/runs/20261201-223415-sweep-volume
```

Past today's 50 a month, lead time climbs fast. At 75 a month both the lathe and the mill
are full; `sweep.json` in the run folder shows the mill is the fuller one (136% busy against
the lathe's 99%).

### 8. Let the twin search

```bash
twinflow process optimize valve-cell --budget 8
```

```
Keep today: none of the 8 mixes tried beat it within the limits.
  Tried 8 mixes (greedy); raced the best 0.
  Saved: valve-cell/runs/20261201-223424-optimize
```

## Try it yourself

- Make the mill break down less: set `mtbf_hours: 120` on `mill` in `twin.yaml` and run the
  `mill-down` forecast again.
- Add a what-if with three times the work: `changes: {volume_x: 1.3}`, then run
  `--question improve --whatif whatifs/<your file>.yaml`. With more orders, the twin picks
  an option.
- Load your own open work orders: replace `data/open-work-orders.csv` and change `as_of`.

See [the process twin page](../../../docs/process-twin.md) for what each number means.
