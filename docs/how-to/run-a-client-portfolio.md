# Run a client portfolio

![Four small buildings of different heights share one floor plate, with lines rising to one glass card](../images/headers/how-to-run-a-client-portfolio.webp)

This guide answers one question. A client has many processes. Which change should we make first?

## What this does

`twinflow process portfolio` runs every process of one client folder, adds up what they cost, and picks the best change from each. It writes one page and one data file.

## Before you start

- You have a client folder. Each process sits in its own folder, with a `process.json` canvas inside `process-canvas/`. A `twin.yaml` next to it is optional. Without one, twinflow makes a starting one in memory.
- The folder `docs/how-to/files/client-portfolio/acme/` has two processes: `engineering-quote` and `inventory-count`.

  ```
  acme/
    process-canvas/
      engineering-quote/   process.json  twin.yaml
      inventory-count/     process.json  twin.yaml
  ```

## Steps

1. Run the portfolio. Each process plays today and every option in its `twin.yaml`. Two processes take about a minute with 3 runs and 40 days. A big client takes much longer. Use `--out` so the files do not go into the client folder.

   ```bash
   twinflow process portfolio docs/how-to/files/client-portfolio/acme --runs 3 --days 40 --out acme-portfolio
   ```

   You will see:

   ```
   Running engineering-quote (1 of 2)...
   Running inventory-count (2 of 2)...
   Start with one change. Together they save about $323 a month, out of $8,724 a month these 2 processes cost to run.
     1. Blanket orders: Standing price sheet from the maker for common sizes. About $323 a month.
     Saved: acme-portfolio/portfolio.html
   ```

   - The first line is the answer. One change is worth doing first.
   - `$8,724 a month` is what the two processes cost to run, with people, outside firms, AI fees and mistakes added up.
   - Use more `--runs` for a firm answer. The default comes from each `twin.yaml`.

2. Open `acme-portfolio/portfolio.html` in a browser. It has five parts: **Decision**, **Top changes**, **Each process**, **People's hours** and **Details**. Read it with [Read the process report](read-the-process-report.md).

3. Read the numbers in `acme-portfolio/portfolio.json`. These are the keys to know.

   | Key | What it holds |
   |---|---|
   | `totals` | `cost_per_month`, `hours_per_month`, and `gain_per_month_top` for the top change |
   | `processes` | One entry for each process: `jobs_per_month`, `cost_per_job`, `lead_days_p50`, `cost_by_bucket`, and `best` (its best change) |
   | `roles` | A role that works in many processes is added up by its name, with hours by process |
   | `changes` | The best change from each process, ranked |
   | `problems` | A process that could not run, with the reason in plain words |

   For these two processes: Blanket orders (the engineering quote) costs $543 a job and $1,862 a month. Inventory count costs $17 a job and $6,862 a month. Inventory count is the bigger bill. It has no best change listed, so the first move is the price sheet for blanket orders.

## What you get

A short list of what to do first across the whole client, with the money. A process that cannot run is listed as failed and left out of the totals. The others still run.

To write each process's own report as well, add `--write`. It saves them in `<process folder>/twin/`. It changes the client folder, so use it on a copy.

In the web workspace, the same page is the **Client portfolio** screen (`?page=client&id=<client>`). **Refresh** runs the stale, missing or all processes. See [Frontend](../frontend.md).

## If something goes wrong

- **"No process canvas found under .../process-canvas"**: put each process in `process-canvas/<name>/process.json`.
- **A process is listed under `problems`**: its words say what to fix. Run `twinflow process check <process folder>` on it.
- **It is slow**: lower `--runs` and `--days`.

## Next

[Sweep a process](sweep-a-process.md) on the biggest one. [Optimize a process](optimize-a-process.md) to search for a better mix.
