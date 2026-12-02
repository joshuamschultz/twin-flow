# Model any process

![A table of rows lying flat on a glass sheet, and the same rows standing up as a chain of connected boxes](../images/headers/how-to-model-any-process.webp)

This guide makes a twin of one business process. It can be office work (order entry,
quotes, billing) or floor work (a routing on machines).

## What this does

`twinflow process new` turns a short table of steps into a project folder: a canvas
(`process.json`) and a setup file (`twin.yaml`). If you already have a canvas from the
process canvas tool, `twinflow process init` writes the setup file next to it. Then you
can run the three questions: forecast, analysis and improve.

## Before you start

- You know the steps of the process, who does each one, and about how long each takes.
- You know about how many jobs you do in a month.

## Steps

1. Write the steps table. One row per step, in order. Save it as a CSV or Excel file.
   Only `step`, `who` and `minutes` are needed.

   | Column | What to put in it |
   |---|---|
   | `step` | What the step is, in a few words |
   | `who` | The person, team or machine that does it. A customer, vendor or carrier is outside. |
   | `minutes` | Hands-on time. One number, or low-likely-high: `8-15-40` |
   | `wait_days` | Days it waits before someone starts it |
   | `after` | The steps it waits for, split by `;`. Empty means the row above. |
   | `rate` | Dollars an hour for that person or team |
   | `right_first_time` | Share done right the first time: `92` |
   | `share` | Share of jobs that go through this step: `30` |
   | `outside_days` | Days the step takes outside, like a customer paying |
   | `kind` | `input`, `process`, `decision`, `document`, `database`, `outside` and others |

   This is `examples/process-twin/order-steps.csv`:

   ```
   step,who,minutes,wait_days,after,rate,right_first_time,share,outside_days,kind
   Enter the order,Order desk,8-15-40,0.2-0.5-2,,34,92,,,input
   Check price,Order desk,5-10-25,,,,95,,,process
   Check credit,Credit,5-10-30,0.5-1-3,,48,,30,,decision
   Confirm ship date,Order desk,5-10-20,0.2-0.5-2,Check price;Check credit,,,,,process
   ```

2. Make the project.

   ```bash
   twinflow process new my-order-desk --steps examples/process-twin/order-steps.csv --name "Order to cash" --per-month 240
   ```

   You will see:

   ```
   Made Order to cash: 9 steps.
     Canvas: my-order-desk/process.json
     Setup:  my-order-desk/twin.yaml
   4 numbers are guesses. Check them when you can:
     - Working days a month: 21.7 is a standard guess.
     - Order desk: 1 person, 40 hours a week is a guess.
     - Credit: 1 person, 40 hours a week is a guess.
     - Billing: 1 person, 40 hours a week is a guess.
   Next: twinflow process run my-order-desk --question analysis
   ```

   No table? Run `twinflow process new my-order-desk --ask` and answer a few questions.

3. Fix the guesses in `twin.yaml`. Each lane is a resource with the same id. Set how many
   people, their hours, and `available`: the share of their week that goes to this process.

   ```yaml
   resources:
     order-desk: {kind: staff, rate: 34, people: 2, hours_per_week: 40, available: 0.65}
   ```

4. Mark the kind of work on each step in `process.json`: `"work": "computer"`, `"brain"`,
   `"hands"` or `"mixed"`. The twin uses it to know which steps an AI agent can take.
   For a floor step that needs a person beside the machine, add `"with": {"operators": [0.3, 0.5, 1]}`
   (hours). For a setup before each job, add `"changeover": [0.5, 1, 2]` (hours).

5. Check the folder.

   ```bash
   twinflow process check my-order-desk
   ```

   ```
   Ready to run. Office process, counted in jobs.
   3 things to check later:
     - twin.yaml resources.order-desk: The numbers for order-desk are guesses. Fix: You can run now. Check the numbers when you can.
     - twin.yaml resources.credit: The numbers for credit are guesses. Fix: You can run now. Check the numbers when you can.
     - twin.yaml resources.billing: The numbers for billing are guesses. Fix: You can run now. Check the numbers when you can.
   6 key numbers are guesses. Run setup in the workspace or edit twin.yaml.
   ```

   "Ready to run" means you can run now. The list says which numbers to replace first.

6. Run a first look. `--runs 5` is quick; the setting in `twin.yaml` is for the real answer.

   ```bash
   twinflow process run my-order-desk --question analysis --runs 5
   ```

   With the guessed numbers, the first line says the order desk cannot keep up:
   `Order desk needs 47.9 hours a week for this work but has 40.0; work piles up.`
   That is the twin telling you the guesses are wrong, or the desk is short.

### Start from a canvas instead

If you drew the process in the process canvas tool, put its `process.json` in a folder and
write the setup next to it:

```bash
twinflow process init my-canvas
```

```
Wrote my-canvas/twin.yaml.
  3 resources, 1 scenarios to compare.
  3 resources use guessed numbers. Check them in twin.yaml.
Next: twinflow process check my-canvas
```

The canvas file is never changed. Everything else goes in `twin.yaml`.

### A floor routing

A routing is a steps table too. Put the machine in `who`. Then in `twin.yaml` make that lane
a machine, with its breakdowns:

```yaml
mill: {kind: machine, rate: 70, count: 1, hours_per_week: 40, mtbf_hours: 60, repair_hours: 6}
```

See `examples/process-twin/valve-cell` for a full floor project.

## What you get

A project folder that the command line and the web workspace both read. Every number you
did not give is a guess, marked `assumed: true`, and `check` lists them.

## If something goes wrong

- **"Row 3, column "minutes": "ten" is not a number of minutes."**: write `10`, or
  low-likely-high like `5-10-30`.
- **"Row 5, column "after": "Price" is not an earlier step."**: use the exact name of a
  step above it.
- **"... needs 47.9 hours a week ... but has 40.0"**: raise `people` or `available` for that
  lane in `twin.yaml`, or check the minutes.

## Next

[Load today's state and forecast](load-todays-state-and-forecast.md).
