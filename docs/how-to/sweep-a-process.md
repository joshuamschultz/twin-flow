# Sweep a process

![A process line of desks with a fan of faint copies behind it, each with a different number of people](../images/headers/how-to-sweep-a-process.webp)

This guide answers one question. How much more work can this process take before someone runs out of time, and how many mistakes can an AI helper make before it stops paying?

## What this does

`twinflow process sweep` runs today again and again with one thing turned up. `--volume` adds more work a month. `--errors` adds more mistakes to each AI helper step. It prints where the process breaks.

## Before you start

- You have a project folder: `twin.yaml` and `process.json` side by side. Here it is `my-process`.
- `twinflow process check my-process` says "Ready to run."
- A sweep plays the whole process many times. It takes about 25 seconds on this small project. A big project takes minutes. Use `--runs 5` to go faster, and a higher number for a firm answer.

## Steps

1. Sweep the volume.

   ```bash
   twinflow process sweep my-process --volume --runs 5 --seed 7
   ```

   You will see something like this:

   ```
   CFO fills up first, at about 9 orders a month (3 times today).
     0.5x (2 a month): $557 per order, 55 days typical, 67 days for 9 in 10
     0.75x (2 a month): $553 per order, 55 days typical, 67 days for 9 in 10
     1x (3 a month): $552 per order, 55 days typical, 68 days for 9 in 10
     1.5x (4 a month): $550 per order, 55 days typical, 68 days for 9 in 10
     2x (6 a month): $546 per order, 55 days typical, 68 days for 9 in 10
     3x (9 a month): $550 per order, 55 days typical, 70 days for 9 in 10
     Saved: my-process/runs/20261201-230656-sweep-volume
   ```

   - The first line is the answer. The CFO is the first role to fill up, at 3 times today's volume.
   - Each row is a volume. "1x" is today.
   - Cost per order barely changes. Lead time starts to rise at the top row: 70 days, against 67.
   - The same seed gives the same answer. Change `--seed` to see how much luck matters.

2. Read the file. The run saved `sweep.json` in the folder named on the last line. It holds each point, how busy each role was (`busy`), and `breaks`: the volume where each role passes the busy limit (`busy_limit`, 0.9). For the CFO, busy goes 0.35 at 1x, 0.71 at 2x and 1.04 at 3x.

3. Sweep the mistakes. This tests each AI helper step against a rising error rate.

   ```bash
   twinflow process sweep my-process --errors --runs 5
   ```

   You will see something like this:

   ```
   2 helper steps tested.
     agent-quotes: makerq by order_agent does not pay, even with no mistakes (now 5%).
     agent-quotes: quote by order_agent pays even at 60% mistakes (now 5%).
     Saved: my-process/runs/20261201-230630-sweep-errors
   ```

   - "Does not pay, even with no mistakes": a perfect helper would still cost more than the person. Do not use it on that step.
   - "Pays even at 60% mistakes": there is a lot of room. The 5% error rate today is far from the line.
   - A project with no agent step has nothing to test with `--errors`.

## What you get

Volume tells you when to hire, or when to add a helper. Errors tell you how much to trust a helper. Both write a folder under `runs/`. Neither one changes your files.

To compare a change you chose (not a sweep), use a [what-if](write-a-what-if.md) and [Compare runs](compare-runs.md). To let the twin search for the best mix, use [Optimize a process](optimize-a-process.md).

## If something goes wrong

- **It prints nothing and exits with code 2**: you gave neither `--volume` nor `--errors`, or both. Give one.
- **It is slow**: lower `--runs`, or `horizon_days` in `twin.yaml`.
- **A role never shows a break**: the top row (3x) is the limit of the sweep. The process is fine up to there.

## Next

[Test an AI agent](test-an-agent.md). To add up several processes, [run a client portfolio](run-a-client-portfolio.md).
