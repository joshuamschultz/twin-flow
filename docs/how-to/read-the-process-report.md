# Read the process report

![A report board on a floor plate: a wide panel on top, stacked bars below, and a scatter of dots beside them](../images/headers/how-to-read-the-process-report.webp)

This guide shows you how to read the page each process run writes, top to bottom.

## What this does

Every `twinflow process run` writes `report.html` in its run folder. It is one file. It
opens in any web browser with no internet. It leads with the answer, then shows the proof.
Each part of the page is a question in plain words.

## Before you start

- You have a project that runs. Here it is the floor example,
  `examples/process-twin/valve-cell`.

## Steps

1. Run a question. This one is `analysis`: where do the time and money go?

   ```bash
   twinflow process run examples/process-twin/valve-cell --question analysis
   ```

   You will see:

   ```
   One job costs $642 and takes 10 working days.
     Cost per work order: $642
     Working days start to end: 10 (9 in 10 within 20)
     Busiest: mill at 89%
     Saved: examples/process-twin/valve-cell/runs/20261201-223308-analysis
   ```

2. Open `report.html` in the `Saved:` folder. Double-click it, or drag it onto a browser.

3. Read the top first. The big line is the same as the first line in the terminal. For an
   `improve` run it is the pick: "Use AI agent keys the order, the desk approves: $7.67 less
   per order ..." or "Keep today's process". Under it are the cautions: guessed numbers
   that move the answer the most.

4. Read down. Each part answers one question:

   | Part | The question | Look for |
   |---|---|---|
   | Money | What does one job cost, step by step? What kind of cost is it? | The tallest bar is the step to fix first. |
   | Options | How does each option compare to today? Which is cheaper, and which is faster? | Options left of today are cheaper; lower is faster. |
   | Steps | Which steps take the most time and money? | Sort by queue days to find where jobs wait. |
   | Who | How busy is each role? Who does each step in each option? | A role near 100% is where work piles up. |
   | Errors | How many wrong jobs reach the customer? How many mistakes can a new helper make before it stops paying? | The break-even bar for each helper. |
   | Volume | What happens when you get busier? Who runs out of time first? | The volume where the first role fills. |
   | Forecast | When will each job be done? Which will be late, and why? When is today's backlog gone? | Only on `forecast` runs. |
   | What-ifs | What if something changes? | One card per what-if, with each change it made. |
   | Details | Which numbers are guesses? How did we get these dates? | Replace the guesses at the top of this list first. |

5. Find the machines. On a floor process, "How busy is each role?" lists each machine. In
   `process-results.json`, each machine row also has `down_hours_per_month`: the hours a
   month it was under repair from breakdowns. In the floor example the mill is down about
   60 hours a month and the lathe about 23.

## What you get

The decision and its proof on one page you can email. The same numbers are in
`process-results.json` next to it, for a spreadsheet or another program.

The web workspace shows the same page for each run. See
[Run a process in the workspace](run-a-process-in-the-workspace.md).

## If something goes wrong

- **The page is empty**: the run failed. The terminal says why, and `process-results.json`
  lists the problems.
- **"Only today is in this file."**: the run had no options. Ask `--question improve`, or add
  `scenarios:` to `twin.yaml`.
- **"This run did not test other volumes."**: the volume part needs an `improve` run, or
  `twinflow process sweep --volume`.

## Next

[Run a process in the workspace](run-a-process-in-the-workspace.md).
