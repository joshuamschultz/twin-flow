# Optimize a process

![A row of office desks on a plate, with a dotted path up to the tallest of three cards](../images/headers/how-to-optimize-a-process.webp)

This guide lets the twin search for the best mix of who does each step, which changes to make, and how many people sit in each lane.

## What this does

`twinflow process optimize` tries many mixes against today. Each mix is a choice of who does each step (a person, an AI agent, an outside firm), which levers from the canvas are on, and people per lane. It scores each mix in dollars per job, with slow jobs and escaped errors added in. Then it runs the best few again with more test runs, side by side with today, and picks one. The twin scores the mixes. You decide.

A mix only counts when it passes the same two limits as the Improve verdict: slow jobs at most 10% slower than today, and at most 1 more escaped error in 100 jobs.

## Before you start

- You have a project folder: `twin.yaml` and `process.json` side by side. Here it is `my-process`.
- `twinflow process check my-process` says "Ready to run."

## Steps

1. Run the search. The budget is the most mixes it tries.

   ```bash
   twinflow process optimize my-process --budget 12
   ```

   You will see something like this:

   ```
   Use Standing price sheet from the maker for common sizes: $103 less per order, 4 days faster on a slow order.
     Tried 12 mixes (greedy); raced the best 3.
     1. Standing price sheet from the maker for common sizes: $103 less per order
     2. Quote drafted from the price table and the request: $99 less per order
     3. Size, rating, and ship date asked on the website form: $42 less per order
     $103 less per order than today (95% range -114 to -91).
     Slow orders (9 in 10 finish within): 4.2 working days faster (limit 10% slower).
     Escaped errors: +0.0 in 100 orders (limit +1).
     Better than today in 10 of 10 paired runs.
     Set-up costs $1,500; it pays back in 4.9 months.
     Add it to twin.yaml under scenarios:
       - {id: optimized, name: "Standing price sheet from the maker for common sizes", levers: [L1]}
   ```

2. Read the first line. It is the pick, with what it saves per job and how much faster the slow jobs finish. "Keep today" means no mix beat today within the limits.

3. Save the pick. Copy the last line into `twin.yaml` under `scenarios:`. Now `twinflow process run my-process --question improve` shows it next to today, with the full report. When the pick changes people in a lane, `scenario.yaml` in the run folder also holds a what-if. Save it in `whatifs/` and run it with `--whatif`.

4. Search wider or narrower. Put a `process-defaults.yaml` next to `twin.yaml` with only the keys you change:

   ```yaml
   optimize:
     budget: 80                 # more mixes
     race_replications: 20      # tighter ranges on the finalists
     volume_x: 1.5              # search for half again as much work a month
     weights:
       lead_p90_day: 20         # a faster slow job is worth more to you
     space:
       resource_kinds: [agent]  # only try AI agents on steps
       levers: [L1, L2, L3]     # only these levers
       lanes: none              # keep people as they are
   ```

## What you get

Each run writes a folder under `my-process/runs/`:

- `optimize.json`: every mix tried, the finalists with ranges against today, the mixes that are best on cost or on time (no other mix beats them on both), and the pick.
- `scenario.yaml`: the pick, ready to paste into `twin.yaml`.

## Good to know

- Every mix uses the same random draws, so the gaps come from the mix, not from luck.
- The same seed gives the same answer. Change it with `--seed`.
- An AI agent never takes hands work. Steps on an outside lane stay as they are.
- Taking a person away counts only their pay for their share of the week on this process, and the answer says how many hours a week it frees. That saving is cash only if those hours go to other paid work, and the answer says so. Adding a person costs the same share. To count their whole pay, set `people_savings: full` under `optimize:`.
- In the workspace, an Improve run with `optimize: true` adds the same answer to its results.
