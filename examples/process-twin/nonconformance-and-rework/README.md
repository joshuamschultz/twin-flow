# Nonconformance and rework

**The question: how many bad parts get past our checks, and what does it take to stop them?**

Granite Ridge Valve is an invented valve shop. This is a floor line, not an office process, so
it uses the floor model (`model.yaml` and `orders.csv`), not the process twin. Parts are milled,
inspected, assembled and pressure tested, then shipped.

Two things go wrong on this line.

- The mill leaves a **burr** on 8 parts in 100. An inspector looks for it and catches 7 in 10.
  A caught part goes to deburr and back in.
- Assembly leaves a **leak** in 5 parts in 100. A pressure test catches 9 in 10. A caught
  part is resealed.

A part that gets past its check is an **escape**. The customer finds it at `ship`. The shop wants
to know how many escapes it has, and which check to improve first.

## What is in this folder

| File | What it is |
|---|---|
| `model.yaml` | The line: 6 work steps, 2 rework steps, 2 defects, 2 quality gates. |
| `orders.csv` | 40 jobs, one every 5 minutes. |
| `sweep.json` | Three versions of the burr check: none, today's, and a better one. |
| `escapes.py` | A short script that counts defects made, caught and escaped, by tag. |

These keys in `model.yaml` do the work. They are explained in
[Modeling](../../../docs/modeling.md#attributes-that-travel-defects-detection-and-escapes).

- `defect: {rate: 0.08, tag: burr}` marks 8% of jobs at `mill` with the tag `burr`.
- `detect: {tags: [burr], catch_rate: 0.7, route: deburr}` on a quality gate catches 70% of tagged
  jobs, clears the tag and sends them to `deburr`.
- `finds_escapes: true` on `ship` records a job that still carries a tag.
- `carry_attrs: [grade]` makes the order's `grade` follow the job through every step.
- `draws: keyed` gives each job the same luck in every scenario, so a change is a real change.

## 1. Check the model

```
$ twinflow validate examples/process-twin/nonconformance-and-rework/model.yaml
```

No output means the model is valid.

## 2. Run the line

```
$ twinflow run examples/process-twin/nonconformance-and-rework/model.yaml --plan examples/process-twin/nonconformance-and-rework/orders.csv --reps 20
run 2026-12-02T04-06-44Z-e16dc637
  orders:   40/40 complete  |  on-time 40 (100%)  |  late 0 (rep 1 of 20)
  makespan: 3.8 h
  dir:    runs/2026-12-02T04-06-44Z-e16dc637
  report: runs/2026-12-02T04-06-44Z-e16dc637/report.html
  kpis:   runs/2026-12-02T04-06-44Z-e16dc637/kpis.json
  view:   twinflow report 2026-12-02T04-06-44Z-e16dc637 --out html
```

Every job finishes on time. The checks and the rework cost some hours, but the line keeps up.

## 3. Count the escapes

```
$ python examples/process-twin/nonconformance-and-rework/escapes.py runs/<the run id printed above>
replications: 20   jobs made: 800
burr: made 52   caught 36   escaped 16
leak: made 39   caught 35   escaped 4
escaped jobs: 20 (2.5% of jobs)
```

Today 20 of 800 jobs (2.5%) get past their check.

- Burrs cause 16 of them. The inspector caught 36 of 52, about 7 in 10, as set.
- Leaks cause 4. The pressure test caught 35 of 39.

The script reads the `defects`, `caught` and `escape` columns of `resource_usage.parquet`.
A job that got through shows `found` in `escape`.

## 4. Which check should we improve?

`sweep.json` tries three versions of the burr check. The same parts are bad in every version, so
the gap comes from the check.

```
$ twinflow balance examples/process-twin/nonconformance-and-rework/model.yaml --plan examples/process-twin/nonconformance-and-rework/orders.csv --sweep examples/process-twin/nonconformance-and-rework/sweep.json --reps 10
sweep comparison (mean across replications):

  point        on_time_pct  busy_hours  levers
  ------------ ----------- -----------  ------
  point-0000         100.0        14.9  locations[inspect_a].quality_gate={'branches': [{'prob': 1.0, 'to': 'assemble'}]}
  point-0001         100.0        15.1  locations[inspect_a].quality_gate={'branches': [{'prob': 1.0, 'to': 'assemble'}], 'detect': {'tags': ['burr'], 'catch_rate': 0.7, 'route': 'deburr'}}
  point-0002         100.0        15.2  locations[inspect_a].quality_gate={'branches': [{'prob': 1.0, 'to': 'assemble'}], 'detect': {'tags': ['burr'], 'catch_rate': 0.95, 'route': 'deburr'}}

sweep 2026-12-02T04-06-50Z-1e8a4fbb
  dir:     runs/2026-12-02T04-06-50Z-1e8a4fbb
  summary: runs/2026-12-02T04-06-50Z-1e8a4fbb/summary.json
  page:    runs/2026-12-02T04-06-50Z-1e8a4fbb/sweep.html
```

The table shows time, not escapes. Count the escapes in each point with the same script. Use the
sweep id your run printed.

```
$ for p in 0 1 2; do echo "point-000$p"; python examples/process-twin/nonconformance-and-rework/escapes.py runs/<sweep id>/sweep_point=point-000$p; done
point-0000
replications: 10   jobs made: 400
burr: made 26   caught 0   escaped 26
leak: made 14   caught 13   escaped 1
escaped jobs: 27 (6.8% of jobs)
point-0001
replications: 10   jobs made: 400
burr: made 26   caught 16   escaped 10
leak: made 14   caught 13   escaped 1
escaped jobs: 11 (2.8% of jobs)
point-0002
replications: 10   jobs made: 400
burr: made 26   caught 24   escaped 2
leak: made 14   caught 13   escaped 1
escaped jobs: 3 (0.8% of jobs)
```

The same 26 burrs are made in every point, so the gap is the check.

| Burr check | Burrs that escape | Jobs that escape | Busy hours |
|---|---|---|---|
| None | 26 of 26 | 27 of 400 (6.8%) | 14.9 |
| Today, catches 7 in 10 | 10 of 26 | 11 of 400 (2.8%) | 15.1 |
| Better, catches 95 in 100 | 2 of 26 | 3 of 400 (0.8%) | 15.2 |

The better check adds about 0.1 busy hour over 40 jobs and cuts escapes from 11 to 3. Burrs are
the bigger problem. Leaks are already down to 1 in 400. Fix the burr check first.

## Try your own

- Put your own defect rates in `defect:` and your own catch rates in `detect:`.
- Put your own orders in `orders.csv`: `work_order_id,part,qty,start_date,due_date`, times in seconds.
- Price the escapes outside the engine: multiply the escape count by what one escape costs you.
- Move `finds_escapes: true` to the step where your customer finds the problem.

All names and numbers here are invented. Runs write to `runs/`, which git ignores.
