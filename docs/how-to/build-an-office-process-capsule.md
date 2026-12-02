# Build an office process capsule

![A sealed glass capsule on a floor plate holding a few desks and folders](../images/headers/how-to-build-an-office-process-capsule.webp)

This guide answers one question. How do I model a small office process as one portable file, and how many people does it need?

## What this does

It writes one capsule file for a quote process. It runs the process with one analyst and with two. It reads how long each quote took.

## Before you start

- You can read a YAML file. The shipped capsules are in `examples/capsules/`; see its README.
- The folder `docs/how-to/files/office-capsule/` has two capsules and a small reader script.

## Which tool to use

- Use the **process twin** for most office work. It has a canvas, random times, people on shifts, AI agents, outsourced steps, reports and the workspace. Start with [Model any process](model-any-process.md).
- Use an **office capsule** when you want one small file with fixed task times, task order, approvals and rework. It has no random times and no reports.
- Use `scenario import` for a **floor**. It packs a `model.yaml` and a plan into one file. It does not make office capsules.

## Steps

1. Open `docs/how-to/files/office-capsule/quote-1-analyst.twin.yaml`. It has five parts.

   | Part | What it holds |
   |---|---|
   | `model` | `resources` (people and when they work) and `tasks` (time, role, `prerequisites`) |
   | `snapshot` | The `cases` to run. Each has an `id` and a `start_time` in seconds. |
   | `experiment` | `replications` and `seed` |
   | `assumptions` | What a reader must know before trusting the numbers |
   | `provenance` | Where the file came from |

   The task order is a fork and a join. `legal_review` and `finance_review` both need `intake`. `release` needs both.

   ```yaml
   tasks:
     - {id: intake, duration: 900, role: analyst}
     - {id: legal_review, duration: 1800, role: analyst, prerequisites: [intake]}
     - {id: finance_review, duration: 1800, role: analyst, prerequisites: [intake]}
     - {id: release, duration: 600, role: analyst, prerequisites: [legal_review, finance_review]}
   ```

   One quote arrives every 30 minutes. There are 12 quotes. One analyst does all the work.

2. Check the file.

   ```bash
   twinflow scenario validate docs/how-to/files/office-capsule/quote-1-analyst.twin.yaml
   ```

   You will see no output. That means it is valid.

3. Run it.

   ```bash
   twinflow scenario run docs/how-to/files/office-capsule/quote-1-analyst.twin.yaml --summary --out quote-1-out
   ```

   You will see:

   ```
   Ran 1 run (seed 0).
   case_count: 12
   completed_cases: 12
   incomplete_cases: 0
   event_count: 48
   elapsed_simulation_seconds: 31,536,000
   Full result: quote-1-out/result.json
   ```

4. Read the turnaround.

   ```bash
   python docs/how-to/files/office-capsule/turnaround.py quote-1-out
   ```

   You will see:

   ```
   12 of 12 quotes done
   turnaround: mean 7.9 h, slowest 10.6 h
   ```

5. Add a second analyst. The second capsule is the same file with `capacity: 2`.

   ```bash
   twinflow scenario run docs/how-to/files/office-capsule/quote-2-analysts.twin.yaml --summary --out quote-2-out
   ```

   Then read it.

   ```bash
   python docs/how-to/files/office-capsule/turnaround.py quote-2-out
   ```

   You will see:

   ```
   12 of 12 quotes done
   turnaround: mean 2.3 h, slowest 3.2 h
   ```

6. Pass the file on. Export a copy, or read the rules for a capsule.

   ```bash
   twinflow scenario export docs/how-to/files/office-capsule/quote-1-analyst.twin.yaml --out quote-export.twin.yaml
   twinflow scenario schema
   ```

## What you get

One analyst cannot keep up. Each quote takes 5,100 seconds of work, and a new one arrives every 1,800 seconds. The queue grows, and the mean turnaround is 7.9 hours. With two analysts the mean is 2.3 hours.

The file is the whole story. Send it to someone, and they get the same numbers with the same seed.

## What it cannot do

- Task times are fixed. For random times, shifts, AI agents and reports, use the [process twin](model-any-process.md).
- `scenario run` writes JSON. It does not make a report page.

## If something goes wrong

- **A validation error with a `$.tasks[...]` path**: a task needs a positive `duration`, and `prerequisites` must name real task IDs.
- **`quote-1-out/rep-0000/office-result.json` is missing**: you ran without `--out`. The default folder is `runs/`.
- **A floor model**: `scenario import --out my-shop.twin.yaml examples/cnc-shop/model.yaml examples/cnc-shop/plan.csv` packs it. The arguments are `model` and `plan`, in that order.

## Next

[Model any process](model-any-process.md). For a project with several processes, see [Run a client portfolio](run-a-client-portfolio.md).
