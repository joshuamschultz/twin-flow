# Route and join jobs

![One folder splits into two lanes that meet again at a single glass gate](../images/headers/how-to-route-and-join-jobs.webp)

This guide answers one question. How do I send a job down two lanes at once, skip a step by chance, and wait for both lanes to finish?

## What this does

It builds a small flow with a fork, a skip, a join, a step with no operator, a step that takes no time, and a labor budget. You then read where each job waited.

## Before you start

- You did [Model your floor](model-your-floor.md).
- The folder `docs/how-to/files/route-and-join/` has the model, 30 orders, a sweep and a small reader script.

## Steps

1. Open `docs/how-to/files/route-and-join/model.yaml`. The flow is:

   ```
   intake -> build -> (30%: review) -> assemble (join) -> hand_off -> ship
          \-> paperwork -> customer_wait -> assemble
   ```

   Each key does one thing.

   | Key | Where | What it does |
   |---|---|---|
   | `next` with two edges and no `prob` | `intake` | Fork. Each job makes one copy for each lane. |
   | `next: [{to: review, prob: 0.3, else: assemble}]` | `build` | Skip. 30% of jobs go to `review`. The rest go to `assemble`. |
   | `join: {inputs: 2, key: lot_id}` | `assemble` | Wait for two copies with the same job ID. Then run once. |
   | `labor_skill: null` | `customer_wait` | No operator. The clock runs, and nobody is busy. |
   | `seconds: 0` | `hand_off` | A pass-through. It takes no time. |
   | `budget: {share: 0.5, period: 576000}` | pool `clerks` | The clerks give at most half of their time to this work. |
   | `draws: keyed` | `defaults` | The same job gets the same luck in every scenario. |

   A fork needs the target steps to use the thing `intake` makes. Here they all use `piece`.

2. Check the file.

   ```bash
   twinflow validate docs/how-to/files/route-and-join/model.yaml
   ```

   You will see no output. That means it is valid.

3. Run it.

   ```bash
   twinflow run docs/how-to/files/route-and-join/model.yaml --plan docs/how-to/files/route-and-join/orders.csv --reps 20
   ```

   You will see:

   ```
   run 2026-12-02T03-47-18Z-da97d349
     orders:   30/30 complete  |  on-time 30 (100%)  |  late 0 (rep 1 of 20)
     makespan: 12.2 h
   ```

4. See where jobs went and where they waited. Use the run ID your run printed.

   ```bash
   python docs/how-to/files/route-and-join/lanes.py runs/2026-12-02T03-47-18Z-da97d349
   ```

   You will see:

   ```
   step           jobs  share  mean wait (min)
   intake          600   100%       0.0
   build           600   100%       0.0
   review          176    29%       0.0
   paperwork       600   100%       0.0
   customer_wait   600   100%       0.0
   assemble        600   100%      99.1
   hand_off        600   100%       0.0
   ship            600   100%       0.0

   hands-on hours by step: {'assemble': 100.0, 'build': 300.0, 'customer_wait': 0.0, 'hand_off': 0.0, 'intake': 50.0, 'paperwork': 150.0, 'review': 58.7, 'ship': 20.0}
   ```

   - `review` saw 29% of jobs. That is the 30% skip chance.
   - `assemble` waits 99 minutes on average. It is waiting for the slow lane, the two-hour `customer_wait`.
   - `customer_wait` has 0 hands-on hours. `hand_off` takes no time and no people.
   - Every row of `resource_usage.parquet` has `lot_id`, `visit`, `labor_skill` and `labor_seconds`. Multiply the hours by a rate after the run to get cost.

5. Squeeze the clerks. The sweep file sets the budget to 50% and then to 2%.

   ```bash
   twinflow balance docs/how-to/files/route-and-join/model.yaml --plan docs/how-to/files/route-and-join/orders.csv --sweep docs/how-to/files/route-and-join/sweep.json --reps 20
   ```

   You will see:

   ```
     point        on_time_pct  busy_hours  levers
     ------------ ----------- -----------  ------
     point-0000         100.0        93.9  labor.pools[clerks].budget={'share': 0.5, 'period': 576000}
     point-0001         100.0        93.9  labor.pools[clerks].budget={'share': 0.02, 'period': 576000}
   ```

   Both points are on time. The orders have a lot of slack. Run `lanes.py` on each point folder (`runs/<sweep id>/sweep_point=point-0001`). At 2%, `paperwork` waits 22 minutes and `assemble` waits 121 minutes. At 50%, `paperwork` waits 0.

## What you get

A job can fork, skip and join. Work waits where a lane is slow or a budget is low. The `lanes.py` table shows which.

Because of `draws: keyed`, a job that went to `review` in one scenario goes there in all scenarios. A change in the table is the change you made.

## If something goes wrong

- **A job never leaves `assemble`**: one lane never sends its copy. Check that both `next` edges lead to `assemble`.
- **"routing never reaches the finished part"**: the last routing step must emit the finished part. Here `ship` emits `job`.
- **"location 'build' does not consume 'assembled', the thing `next` sends"**: a `next` target uses a different thing. Add the thing to its `consumes`.
- **"next and quality_gate both route the same output"**: a step cannot have both on one output. Keep one.

## Next

[Model a quality check](model-a-quality-check-and-escapes.md). The full key list is in [Modeling](../modeling.md#flow-and-job-tracking-tf-007).
