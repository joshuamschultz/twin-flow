# Process twin spike: a canvas on the plant engine (TF-007 T-276)

**Answer: one engine holds.** A process canvas compiles into a normal plant model dict
and runs on `RunDriver` with no engine change. With unlimited capacity and no variance,
the engine lead time equals the canvas critical path to four decimals. The work found
six engine gaps; all are small, general, and useful for plants too.

- Script: `scripts/spike_process_compile.py` (throwaway quality).
- Fixture: `tests/process/fixtures/blanket-orders.json` (anonymized "Acme" blanket-order
  canvas: 19 steps, 7 lanes, 11 levers; numbers and structure kept).
- Run: `uv run python scripts/spike_process_compile.py` (about 2 seconds).

## Results

| Run | Canvas math | Engine | Notes |
|---|---|---|---|
| check-a: unlimited capacity, likely values, every branch taken, no rework | 41.1750 days (fpy = 1) | 41.1750 days, every job | Exact. The compile map is right. |
| check-b: same, rework gates live (600 jobs) | 42.385 days (adds q x rework_wait) | mean 42.78, P50 41.18 | The canvas adds expected rework to each step, then takes the max path. The engine takes the max per job. A rework on the short branch can make it the long one, so the engine mean is higher. This is the correct answer; the canvas number is a slight underestimate. |
| real-likely: lane calendars, exclusive branches, likely values | 42.4 days | mean 45.7 working days | The extra days are the attention windows (D-167): an engineer lane at `available: 0.1` is open 54 minutes a day, so a 1 hour quote takes 2 days. Half the jobs ship direct, which is shorter. |
| real: calendars, triangular times, Poisson quotes, lost quotes drop, 5 reps x 6 months | 58.3 days (triangular means) | mean 58 to 65, P90 66 to 78 working days | Quotes arrive at 6 a month (3 jobs / 0.5 win rate); about half are won. |

72 locations come from 19 steps. Per-op rows (one per job per location) come out of the
existing event log: 1,436 rows for 38 quotes in one 6-month run, each with the job id.

## How the canvas compiled

Every engine object below already exists; nothing new was needed to run.

| Canvas | Engine | Status |
|---|---|---|
| job | a work order in the plan; the bundle carries `order_id` and `lot_id` | Clean |
| arrivals | plan rows at Poisson times (exponential gaps, volume / win rate) | Clean (the plan is the arrival source; no new source) |
| step | a short chain: entry, `wait` delay, `work`, `elapsed` delay, `done` | Clean |
| internal lane | labor pool, headcount = `people`, skill = lane id, weekday calendar 08:00 to 08:00 + hours_per_week / 5 x available | Clean (`shift_crossing: pause`) |
| external lane, `wait`, `elapsed` | locations on a big "latency" pool with a Mon-Fri 24 h calendar, so days are working days | Clean |
| `after` with one step | quality gate with one branch, prob 1.0, used as a "go to" | Works, a workaround (see gap 2) |
| fork | the node emits one thing per successor; first edge by gate, others by a 2-step `routing` entry | Works, a workaround (gap 2) |
| AND join (2 inputs) | one input in the queue, the other pulled from a stock with `material` | Works for 2 inputs, not matched by job (gap 3) |
| OR join (exclusive branches, rework merge) | every input sends the same thing to the node | Clean |
| `fpy x pca` rework | gate: pass to `done`, fail to rework wait then rework work on the lane, then `done` | Clean (rework_to not re-run; see notes) |
| `share` (siblings that sum to 1) | gate with one branch per sibling | Clean; the steps after a branch with the same share follow it |
| `per_quote` + win rate | gate after the last per_quote step: win to the next step, lose to a null sink | Clean |
| `with` hours | fork before the work, a helper location on the other lane, AND join after | Clean |

## Engine gaps, largest first

1. **Per-job keyed draws (E4).** Times draw from one shared `SOURCE_CYCLE_TIME` stream in
   firing order (`src/twinflow/primitives/location.py:437`) and gates from one
   `SOURCE_ROUTING` stream (`location.py:483`). When a scenario changes the order of
   firings, every later job gets different times, so scenarios are not paired per job.
   `keyed_uniform` already exists (`src/twinflow/engine/rng.py:64`) and is used by the
   plan executor. Add an opt-in keyed mode: draw from `keyed_uniform(seed, rep, source,
   f"{lot_id}:{location}:{visit}")` and turn the uniform into the time by inverse CDF in
   `TimeModel.sample` (`src/twinflow/primitives/time_model.py`). The visit count is
   needed for rework loops. Medium.
2. **Graph routing.** `routing` is a list of linear chains per part
   (`src/twinflow/plan/driver.py:775`), each chain's last step must emit the part
   (`src/twinflow/model/validate.py:582`), and a location has one quality gate for one
   thing (`src/twinflow/model/schema.py:27`). A DAG works only through gates used as
   "go to" and 2-step routing entries per fork edge, which add fake parts and fake
   terminal sinks. Add a location option `next: [{to, prob?}]` for any output (resolved
   like a gate branch in `driver.py:748`). Medium; the compiler gets much simpler.
3. **Job-matched join.** A location takes one bundle at a time (`location.py:117`) and
   the `material` pull takes any token from the stock (`location.py:411`). A join of more
   than two inputs needs chained joins, and two jobs in flight can pair the wrong halves.
   Add `join: {inputs: N, key: order_id}`: hold bundles until N with the same key are
   queued, then fire once. Small to medium. Also the material pull happens after the
   operator is held (`location.py:401`), so a join on a labor location holds a person
   while it waits; the spike puts joins on zero-time locations.
4. **Locations with no labor and no time.** Every location must request a labor pool
   (`location.py:401`), so delays use a 500-head "latency" pool and a 500-head "flow"
   pool. A zero time is refused (`validate.py:644`), so pass-through nodes use one
   microsecond. Add `labor_skill: null` (no operator) and allow `seconds: 0`. Small.
5. **Per-op record gaps (E1 input).** The event log already has one row per job per
   location with `lot_id`, queue arrival, start, end and release
   (`location.py:495`). Missing: the resource row has no `lot_id`
   (`location.py:516`; the spike joins by row order, which works but is fragile), no
   labor seconds by skill on the event row, no visit number, and `actual_start` includes
   time paused off shift, so work time must come from `labor_seconds`. Small.
6. **Job attributes do not travel.** A transform copies only `_FLOW_ATTRS`
   (`src/twinflow/primitives/transform.py:22`). A `defects` tag set at one location is
   dropped at the next. E2 needs `defects` (or a general carried-attrs list) added there.
   Small, but E2 cannot work without it.

Smaller notes:

- A calendar interval with start = end is refused (`validate.py:304`); a 24 h day needs
  two 12 h intervals.
- An OR join on a location that consumes two different things emits qty 0 for the
  second thing (`src/twinflow/model/compile.py:293` uses the first consumed thing as the
  basis). The spike avoids it by sending one thing name to each node.
- `RunDriver.run` takes a compiled model loaded from a file path; the spike writes YAML
  to a temp folder. A `load_model_dict` would help the process compiler.

## Engine additions E1 to E4

| Addition | Verdict | Why |
|---|---|---|
| E1 cost records | **Needed, smaller than planned.** | The per-op record exists (event log + resource log). Add `lot_id` and labor seconds by skill to the record (gap 5) and price it after the run from `twin.yaml` rates. Cost does not need to live in the engine; analysis can multiply hours by rates. Keep only per-run fixed costs out of the engine too. |
| E2 defects that travel | **Needed, change it.** | Gates already route by chance on one stream. Two engine changes: carry `defects` through transforms (gap 6) and let a gate route on a tag (`detect: {tags, catch_rate}`). `escape_cost` is analysis, not engine: count tagged jobs at `finds_escapes` or the sink from the event log. |
| E3 `share_of_day` calendar | **Not needed in the engine.** | The spike built the window from `hours_per_week / 5 x available` with the existing weekly calendar. Do it in the process compiler. A plant-side `share_of_day` shortcut is nice to have, not required. |
| E4 keyed draws | **Needed.** | Without it the paired deltas (REQ-245, D-168) are not paired per job. `keyed_uniform` exists; wire it into `TimeModel` and gates as an opt-in (gap 1). |

Add gap 2 (graph routing), gap 3 (job-matched join) and gap 4 (no-labor, zero-time
locations) to the engine list. They are general plant features (assembly, parallel
operations, queues and conveyors with no operator).

## Per-op records from the existing recorder

Easy. `events.parquet` already has one row per job per location with the job id
(`lot_id`), queue arrival, start, end and release. Queue time = start - queue arrival;
work = `labor_seconds` from `resource_usage.parquet`, joined by row order today. Adding
`lot_id` to the resource row makes the join safe. The state recorder
(`src/twinflow/engines/des.py`) samples the floor in periods and is not the right source
for per-job records.

## Compile choices the spike made (for COMP-170)

- `rework_to` is not re-run. The canvas math adds `q x rework` hours and
  `q x rework_wait` days to the step itself, so the spike does the same. Re-running the
  `rework_to` step would add its wait and elapsed time again (12 days for `sew`) and
  break the match with the canvas.
- `share` is ambiguous in the canvas. Siblings whose shares add to 1 are an exclusive
  choice; a step that has the same share as its only predecessor follows that branch. An
  independent skip (`share < 1`, no sibling) is not built yet.
- Lead time is counted in working days through the weekday calendar, so it compares
  with the canvas.
