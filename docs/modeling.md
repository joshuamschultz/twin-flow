# Modeling a floor

![A flat floor plan with machines and a conveyor rising out of it in 3D](images/headers/modeling.webp)

A floor is one `model.yaml` plus a production plan (`.xlsx`/`.csv`). The engine has no
per-client code, every capability below is declarative config the Layer-2 compiler
turns into pure primitives. This page is the config reference; the README's "building
blocks" section is the plain-language tour.

For constrained scheduling, use the separate `twinflow.scheduling` problem model v2
and the [RM-06 spec](enterprise/rm-06/SPEC.md). Its jobs, lots, calendars, operator
pools, and setup functions are not silently compiled from this YAML surface; the
workspace translator reads a scenario capsule and names what it cannot express.

## Skeleton

```yaml
defaults:
  cycle_time_cv: 0.2          # model-wide cycle-time spread (a variable floor by default)

stocks:
  - {name: round_bar, uom: ft}

part_types:
  - {name: round_bar, uom: ft, attributes: {}}
  - {name: blank, uom: piece, attributes: {}}

labor:
  pools:
    - {name: floor_pool, headcount: 6, skills: [machinist]}

locations:
  - name: saw
    consumes: [{thing: round_bar, qty: 1, uom: ft}]
    emits:    [{thing: blank, qty: 4, uom: piece}]
    setup_key: grp_saw
    time_model: {kind: rate_based, rate: 0.5}
    machine: saw_m
    labor_skill: machinist

routing:
  - {part: blank, steps: [saw]}
```

## Time models

| Kind | Shape | Time charged |
|---|---|---|
| `rate_based` | `{kind: rate_based, rate: R}` | `qty / R` |
| `distribution` | `{kind: distribution, dist: lognormal, mean: M, cv: C}` | a seeded draw (`lognormal`, `normal`, `triangular`, `uniform`, `exponential`) |
| `attribute_scaled` | scales by a bundle attribute | per the attribute |
| `batch_hold` | `{kind: batch_hold, seconds: N}` (or a `dist`) | **one** hold for the whole accumulated batch (Tier 0) |

Add `cv: C` to any time model (or set `defaults.cycle_time_cv`) for a lognormal spread;
`0` keeps it deterministic. A `load`/`unload` split is optional.

## Core knobs

- **`scrap: {rate, thing, uom}`**: a fixed fraction becomes a scrap output bundle.
- **`batch_size: "200 piece"`**: accumulate to a threshold in the thing's own unit
  before the operation fires (otherwise arrival order).
- **`capacity: N`**: N identical machines in parallel at this center.
- **`split_output: true`**: explode each output lot after the transform into quantity-one
  bundles, preserving its thing, unit, and attributes. A fractional remainder becomes
  one final fractional bundle. This lets whole units move through later queues and capacity
  slots separately; the default keeps output lots intact.
- **`setup_key: grp_x`**: parts in the same group run back to back; see changeover.
- **`output_stocks: {thing: stock_name}`**: route an output back into a named stock
  (recycle / remelt).

Locations that name the same `machine` use one physical machine pool, with each physical
instance tracking its own setup identity across those locations. The declared capacity
and breakdown configuration must agree at every reference. Recipe and route definitions
remain location-specific; the shared name does not create extra machine capacity.

## Tier 0 capabilities

### Changeover time

```yaml
locations:
  - name: melt
    changeover_seconds: 120     # charged when the machine's setup group changes
    setup_key: grp_melt
    ...
```

The setup time elapses in simulation and appears in the `setup_seconds` event-log column
and the `setup_hours` KPI.

### Reorder-point / self-refilling stock + secondary material

```yaml
stocks:
  - {name: sand, uom: kg, initial: 0, reorder_point: 20, refill_to: 200}

locations:
  - name: mold
    material: {stock: sand, qty: 3, uom: kg}   # pull 3 kg of sand per firing
    ...
```

`sand` starts empty and tops itself back up to `refill_to` the instant a pull would drop
it below `reorder_point`, so a finite feedstock never deadlocks.

### Supplier lead time + multi-echelon inventory

```yaml
stocks:
  # An upstream echelon replenished from an infinite external supplier after 1 hr.
  - {name: bulk_resin, uom: kg, initial: 2000, reorder_point: 500, refill_to: 3000, lead_time: 3600}
  # A downstream stock that reorders FROM bulk_resin (an echelon), delivered after 10 min.
  - {name: resin, uom: kg, initial: 400, reorder_point: 100, refill_to: 800, supplier: bulk_resin, lead_time: 600}
```

- `lead_time` (seconds) delays a placed order's arrival; the policy is order-up-to
  `refill_to` with a single-order-in-transit guard. Default 0 = instantaneous.
- `supplier: <stock>` draws the refill from an upstream stock instead of an infinite
  source, forming a cascading chain (validated against cycles).
- A stock that empties before its order lands is a real stockout that blocks consumers
  without deadlocking. Every run writes an `inventory.parquet` next to `events.parquet`;
  `twinflow.instrumentation.inventory.compute_inventory_kpis` turns it into average level,
  stockout time, and orders placed per stock. See [`examples/supply-chain/`](../examples/supply-chain/).

### Probabilistic quality gate

```yaml
locations:
  - name: inspect
    quality_gate:
      thing: part
      branches:
        - {prob: 0.9, to: null}         # pass -> finished (terminal)
        - {prob: 0.1, to: scrap_bin}    # fail -> another location, or a stock name
    ...
```

Whole units are routed down a pass/fail branch by chance. Branch probabilities must sum
to 1.0 (validated). The draw comes from a dedicated seeded `SOURCE_ROUTING` stream, so
the split is reproducible and pairs across replications (common random numbers). This is
distinct from `scrap`, which splits a fraction of every firing rather than routing whole
units.

### Batch / hold

```yaml
locations:
  - name: anneal
    batch_size: "5 piece"
    time_model: {kind: batch_hold, seconds: 400}   # ONE 400 s hold for the group
    ...
```

## Flow and job tracking (TF-007)

These options are off by default. A model that does not use them runs exactly as
before. They came from the process twin (TF-007), and they work for any plant.

### Keyed draws: the same job gets the same luck in every scenario

```yaml
defaults:
  draws: keyed          # or `stream` (the default)
```

With `stream`, every time and gate draw comes from one shared stream per source, in
the order steps fire. When a scenario changes that order, each job gets different
draws, so a scenario delta mixes the change with luck. With `keyed`, a draw depends
only on the seed, the replication, the job (`lot_id`), the location, the visit number
and what the draw is for (time, gate, `next` edge, defect, detect). The same job gets
the same time and the same branch in every scenario, so deltas pair job by job
(D-168). A rework loop gets a new draw on each visit.

### Graph routing: go to, fork, skip

```yaml
locations:
  - name: quote
    next:
      - {to: engineering}                         # always (one edge = go to)
      - {to: credit_check, prob: 0.3, else: null} # by chance; else go to `else`
```

`next` sends the location's main output (its first `emits` thing) along each edge.
An edge with no `prob` always takes a copy, so two or more such edges fork the job.
An edge with `prob` takes a copy by chance; when the draw misses, the copy goes to
`else` if you name one (a skip: `{to: review, prob: 0.3, else: ship}`), or nowhere.
`to` and `else` name a location, a stock, or `null` (the job ends there). The target
location must consume the routed thing. A location cannot have both `next` and a
`quality_gate` on the same output.

### Join matched by job

```yaml
locations:
  - name: assemble_order
    join: {inputs: 2, key: lot_id}   # key is optional; lot_id is the default
```

The location waits until `inputs` bundles with the same `key` value are in its queue,
then fires once for that job. Bundles of other jobs are never paired by mistake.
While it waits nothing is held: no machine and no operator. The firing counts as one
unit of the job (its `qty` is one input's qty), and defect tags from all inputs are
merged. A join cannot also have a `batch_size`.

### Steps with no operator, and zero-time steps

```yaml
locations:
  - name: customer_wait
    labor_skill: null                          # no operator; time passes on the clock
    time_model: {kind: batch_hold, seconds: 172800}
  - name: hand_off
    labor_skill: null
    time_model: {kind: batch_hold, seconds: 0}  # a pass-through
```

`labor_skill: null` runs the step with no labor pool: it waits only for its machine
slot (`capacity`), and time is plain clock time (no shift calendar). `seconds: 0` is
allowed for a `batch_hold` time model.

### A rolling labor budget

```yaml
labor:
  pools:
    - name: engineers
      headcount: 3
      skills: [engineer]
      budget: {share: 0.1, period: 576000}   # 10% of on-shift time, over 160 on-shift hours a head
```

People work at full speed while the pool's budget lasts. Each task pays for its labor
seconds up front; the budget refills at `share` x headcount per on-shift second, up to
`share` x headcount x `period`. When it is used up, new work waits for it to refill, so
over the long run the pool gives at most `share` of its time to this work. A pool with
no `budget` runs as before. The process twin uses it for a role's `available` share
(D-167 revised, `attention: rolling_budget`).

### Per-job op records

Every row of `resource_usage.parquet` now also has:

| Column | Meaning |
|---|---|
| `lot_id` | the job (the same id as in `events.parquet`) |
| `visit` | 1 for the job's first firing at this location, 2 for the second, ... |
| `defects` | defect tags the job carried at this firing, comma separated, or empty |
| `caught` | tags a `detect` gate caught at this firing, or empty |
| `escape` | `found` at a `finds_escapes` step, `shipped` at a terminal sink, else empty |

`labor_skill` and `labor_seconds` on the same row give hands-on time per skill per job.
Price it after the run (rate x hours); money is not in the engine. A labor-free step
has an empty `labor_pool` and `labor_skill` and `labor_seconds` of 0.

### Attributes that travel, defects, detection and escapes

```yaml
carry_attrs: [won]          # bundle attributes that travel through every step

locations:
  - name: enter_order
    defect: {rate: 0.04, tag: wrong_price}     # or a list of {rate, tag}
  - name: check_order
    quality_gate:
      branches: [{prob: 1.0, to: ship}]
      detect: {tags: [wrong_price], catch_rate: 0.8, route: fix_order}
  - name: invoice
    finds_escapes: true
```

`due_date`, `priority`, `order_id`, `lot_id` and `schedule_piece_id` always travel.
`carry_attrs` adds more names. Defect tags travel on their own once any location
declares `defect`.

- `defect` tags the job with `tag` by chance (`rate` from 0 to 1), once per firing.
- `detect` on a quality gate looks at a job that carries any of `tags`. By chance
  (`catch_rate`) it catches it: the caught tags are removed and the job goes to
  `route` (a location, a stock, or `null`). A job that is not caught, or carries no
  such tag, follows the gate's `branches` as usual.
- A tagged job at a `finds_escapes: true` step, or a tagged job sent to a terminal
  sink, is recorded as an escape (the `escape` column). Price escapes in analysis.

## The plan

A table (`.xlsx` first sheet, or `.csv`) with these columns:

| work_order_id | part | qty | start_date | due_date |
|---|---|---|---|---|
| WO-1001 | carton | 500 | 0 | 3600 |

Times are seconds from the start. When the model has a labor calendar, `start_date` and
`due_date` may instead be calendar dates (`2026-11-20`, `2026-11-20 15:30`), counted from
the calendar's `origin`; a due date with no time means the end of that day. An optional
`priority` column marks rush orders.

Optional snapshot columns are `completed_good_qty`, `initial_wip_location`,
`initial_wip_qty`, and `initial_wip_remaining_time`. The three initial-WIP fields appear
together or not at all. Positive active remaining time resumes only the retained active
phase and does not repeat setup or material already consumed. Completed good contributes
to the order outcome without creating another release. The legacy quantity-zero WIP row
convention remains supported for queued full-cycle work. Contradictory completed/WIP
quantities and non-finite or negative values are rejected. Formula cells are never
evaluated.

## Worked examples

The [examples index](../examples/README.md) lists the worked manufacturing floors,
scenario capsules, scheduling and supply-network examples, and operational data fixtures.
It includes [`home-bakery`](../examples/home-bakery/README.md), which models dough as a
batch through mixing and fermentation, then splits it into individually tracked loaves.
