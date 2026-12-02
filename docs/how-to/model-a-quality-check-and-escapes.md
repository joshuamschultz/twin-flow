# Model a quality check and its escapes

![A short production line with an inspection arch; one crate slips past the arch](../images/headers/how-to-model-a-quality-check-and-escapes.webp)

This guide answers one question. How many bad parts get past our check, and what does the check cost?

## What this does

It adds a defect to one step and a check to the next. The check catches most bad parts and sends them to rework. It misses the rest. You count the misses.

## Before you start

- You did [Model your floor](model-your-floor.md). You know `locations`, `routing` and `part_types`.
- The folder `docs/how-to/files/quality-check/` has a small line: make, inspect, fix, ship.

## Steps

1. Open `docs/how-to/files/quality-check/model.yaml`. Four keys do the work.

   ```yaml
   defaults:
     draws: keyed
   ...
     - name: make
       defect: {rate: 0.10, tag: scratch}
       next: [{to: inspect}]
     - name: inspect
       quality_gate:
         branches: [{prob: 1.0, to: ship}]
         detect: {tags: [scratch], catch_rate: 0.8, route: fix}
     - name: ship
       finds_escapes: true
   ```

   - `defect` marks 10% of jobs at `make` with the tag `scratch`.
   - `detect` makes `inspect` look for that tag. It catches 80% of them and sends them to `fix`.
   - `finds_escapes: true` makes `ship` record a marked job that got through.
   - `draws: keyed` gives each job the same luck in every scenario. A change shows up as a change, not as noise.
   - `next` sends a job from one step to the next. `carry_attrs` is for your own job fields, such as `won: true`. Defect tags need no `carry_attrs`.

2. Check the file.

   ```bash
   twinflow validate docs/how-to/files/quality-check/model.yaml
   ```

   You will see no output. That means it is valid.

3. Run it.

   ```bash
   twinflow run docs/how-to/files/quality-check/model.yaml --plan docs/how-to/files/quality-check/orders.csv --reps 20
   ```

   You will see:

   ```
   run 2026-12-02T03-46-20Z-0af789b2
     orders:   40/40 complete  |  on-time 40 (100%)  |  late 0 (rep 1 of 20)
     makespan: 3.7 h
   ```

4. Count the escapes. Use the run ID your run printed.

   ```bash
   python docs/how-to/files/quality-check/escapes.py runs/2026-12-02T03-46-20Z-0af789b2
   ```

   You will see:

   ```
   replications: 20   jobs made: 800
   defects made: 72   caught at inspect: 63   escaped: 9
   escape rate: 1.1% of jobs
   ```

   The script reads the `defects`, `caught` and `escape` columns of `resource_usage.parquet`. A job that got through shows `found` in `escape`.

5. Compare with no check. The file `sweep.json` has two points: a gate with no `detect`, and the gate above.

   ```bash
   twinflow balance docs/how-to/files/quality-check/model.yaml --plan docs/how-to/files/quality-check/orders.csv --sweep docs/how-to/files/quality-check/sweep.json --reps 20
   ```

   You will see:

   ```
     point        on_time_pct  busy_hours  levers
     ------------ ----------- -----------  ------
     point-0000          100.0         8.7  locations[inspect].quality_gate={'branches': [{'prob': 1.0, 'to': 'ship'}]}
     point-0001          100.0         9.5  locations[inspect].quality_gate={'branches': [{'prob': 1.0, 'to': 'ship'}], 'detect': {'tags': ['scratch'], 'catch_rate': 0.8, 'route': 'fix'}}
   ```

   Run `escapes.py` on each point folder in the sweep run (`runs/<sweep id>/sweep_point=point-0000`). With no check, 72 of 800 jobs escape (9.0%). With the check, 9 escape (1.1%).

## What you get

The check costs 0.8 busy hours over 40 jobs. It stops 63 of 72 bad parts. The same 72 parts are bad in both runs, because of `draws: keyed`.

Price the escapes outside the engine. Money is not in the engine. Multiply the escape count by what one escape costs you.

## If something goes wrong

- **"0/40 complete"**: the last step must make a thing no other step uses. Here `ship` makes `job`, and nothing consumes `job`. The `routing` must end at `ship`.
- **"error: routing never reaches the finished part"**: the last routing step must emit the finished part.
- **No escapes at all**: no step has `finds_escapes: true`, or no step declares `defect`.

## Next

[Route and join jobs](route-and-join-jobs.md). The field list is in [Modeling](../modeling.md#attributes-that-travel-defects-detection-and-escapes). For an office process, use the [process twin](model-any-process.md).
