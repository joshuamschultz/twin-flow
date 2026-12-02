# Run a process in the workspace

![A folder of papers slides onto a desk screen, and three small answer cards rise from it](../images/headers/how-to-run-a-process-in-the-workspace.webp)

This guide shows how to put one process into the web workspace, ask it questions, and change its setup.

## What this does

You drop your project folder in. The workspace checks it and says what to fix. You import it, then ask one of three questions: when will the work be done, where do time and money go, or what should we change. Every answer stays in Run history, so you can read it again or compare it with other runs.

A run always names three things:

- **Setup**: how the work runs. Steps, people, pay rates and times. It stays the same from run to run. Each save makes a new number: Setup 1, Setup 2.
- **Where things stand**: the open work and who is out on one date. It is new each time you load it.
- **What-if**: a change to try for one question. It never edits your setup.

## Before you start

- Start the workspace with `twinflow serve` and open it in your browser.
- Have your project folder ready. It holds `twin.yaml` (the setup), `process.json` (the process map), `state.yaml` (where things stand), a `data/` folder with your tables, and a `whatifs/` folder with the changes you want to try.

## Steps

1. **Upload the folder.** Open **Projects**. Drop the folder on the box that says "Drop a folder or a zip here", or click **Choose files**. A zip works too.

2. **Check it.** The page lists every file with one line about it, for example "9 rows" or "As of Dec 1, 2026". Read "What do I need to fix?". Each problem says where it is, what is wrong and how to fix it. Fix the file on your computer and drop that one file again. It replaces the old one. Things to fix stop the import. Things to know do not.

3. **Import.** When the page says "Ready to import.", click **Import**. The page says "Imported as Setup 1." Runs use this setup until you save a new one.

4. **Ask a question.** Click **New run**. Pick the question:
   - **When will it be done?** (Forecast) gives a finish date for every open job and when the backlog is gone. It needs open work, so start from a date.
   - **Where do time and money go?** (Analysis) gives the cost of one job, step by step, and who is busy.
   - **What should we change?** (Improve) puts every option next to today and picks the best one.

   Pick the numbers to start from, and tick any what-ifs. Each ticked what-if is its own run. Click **Run**. You can leave the page while it runs. When it is done, click **Open** to read the answer.

5. **Read the history.** Open **Run history**. Each row shows when it ran, the question, the setup and what-if, and the answer in one sentence. Use the filters to find a run.

6. **Compare.** Tick two to six runs in Run history, then click **Compare**. The page puts the runs side by side against the one you pick in "Compare with". The cards under "Before you compare" say when two runs are not like-for-like, for example when they start from different dates.

7. **Change a setup number.** In **Projects**, click **Edit the setup**. Change one number, for example how many people do a step. "What changes in Setup 2" lists your change. To replace a table that sets numbers, such as the people list, click **Replace** next to it; the change shows in the same list. Click **Save as Setup 2**.

8. **Run again.** Click **New run** and ask the same question. The run names Setup 2. Runs you made before keep Setup 1, so you can compare the old and new setup in Run history.

## What you get

- One answer page per run, made for its question.
- A list of every run in Run history, with its setup, its start date and its what-if.
- A side-by-side table that says, in words, how much better or worse each run is.
- A numbered setup for each save, so every answer can be traced to the setup it used.

## If something goes wrong

- **Import is off**: the page still has things to fix. Fix them, drop the file again, then import.
- **The forecast question is off**: there is no open work loaded. Add a `state.yaml` and an open-jobs table.
- **A run did not finish**: open its row in Run history and click **Why**. It shows the first problem and how to fix it.
- **Save says another setup was saved**: someone saved while you worked. Look at what changed, then keep your changes or drop them.

## Next

[Compare to today](compare-to-today.md) explains why runs with the same seed compare fairly.
