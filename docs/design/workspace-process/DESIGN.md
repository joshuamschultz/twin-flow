# Workspace process screens: design

Status: design for TF-007 T-309 (projects, run panel, run history, compare, process views in the
workspace) and T-303 (forecast view). Builders work from this file, `API-NEEDS.md`,
`BUILD-PLAN.md`, the two example JSON files and the mockups in `mockups/`.

This design follows the one standard in `docs/design/DESIGN.md` (section 0.1) and the approved
process report in `docs/design/process-report/DESIGN.md`. Same tokens, same components, same
words. This file only says what is new. When it is silent, those two files apply.

| Screen | URL | Mockup | Example data |
|---|---|---|---|
| Projects | `?page=projects`, `?page=projects&id=<project>` | `mockups/projects.html` | `example.workspace.json` `projects`, `project` |
| New run (the run panel) | `?page=new-run&project=<project>` | `mockups/run-panel.html` | `project.states`, `.whatifs`, `.key_numbers` |
| Run history | `?page=history` | `mockups/history.html` | `runs` |
| Compare | `?page=compare&ids=a,b,c&base=a` | `mockups/compare.html` | `compare` |
| One run: Forecast view | `?page=run-result&id=<run>` | `mockups/forecast.html` | `example.forecast.json` |
| One run: Analysis view, Improve view | same URL | approved `process-report/mockups/process-report.html` | `process-report/example.process-results.json` |

Screenshots: `mockups/{name}-{1280,820}-{light,dark}.png`. Build with
`python3 tools/make_example.py && python3 tools/build_mockups.py`, shoot with
`node tools/shoot.mjs`. The numbers are hand-modelled from the blanket-orders fixture. They are
not engine output.

## 1. The one idea

One system, one path, for every kind of process (floor, front office, back office, quote to
cash, production, scheduling):

```
Projects            New run                    Run history         One run            Compare
drop the folder --> ask a question         --> every run, with --> the answer for --> runs side by side,
check, import       pick start, pick changes   its one sentence    that question      against one of them
```

A run is always three things, and the reader sees all three by name on every screen:

| Engine word | The UI says | What it is | Colour tag |
|---|---|---|---|
| config | **Setup** ("Setup 3") | How the work runs: steps, people, pay rates, times. Stays the same from run to run | `--tf-f-config` |
| state | **Where things stand** / "Numbers from Dec 1" | Open work, who is out, what is down. New each load, kept by its date | `--tf-f-state` |
| what-if | **What-if** / "a change to try" | A named change for one question. Never edits the setup | `--tf-f-whatif` |
| request | **Question** | Forecast, Analysis or Improve | see 4.1 |

Nothing in the UI changes by process type. The unit word ("order", "work order", "invoice")
comes from the canvas, as in the process report. The mock history shows a floor project
("Spring production", "Coiler 2 down for 3 days") in the same table as an office one.

## 2. Words

Added to the glossary (`docs/design/DESIGN.md` 8.5 and `process-report/DESIGN.md` 2.2).

| Say | Not |
|---|---|
| project | capsule, scenario, folder model |
| setup, "Setup 3" | config, config version, digest |
| where things stand, numbers from Dec 1 | state, snapshot, as_of |
| a normal month | steady state, no state loaded |
| what-if, a change to try | delta, override, sweep |
| no change | baseline run, control |
| question | request, request type |
| run | job, experiment, evaluation |
| test runs | replications |
| how far to look ahead | horizon |
| seed (kept, with one plain line under it) | random seed, RNG |
| things to fix / things to know | errors / warnings |
| likely done | P50 finish |
| safe date ("9 in 10 runs were done by then") | P90 finish |
| chance late | late probability |
| today's backlog is gone | queue clear date |
| work waiting, weeks of work | backlog hours ÷ capacity |
| compare with | baseline |
| not a like-for-like run | mismatch |
| process map | canvas |

File kinds on the Projects page: Setup (`twin.yaml`, `process-defaults.yaml`), Process map
(`process.json`), Where things stand (`state.yaml`), Table (`data/*`), What-if (`whatifs/*`).

## 3. Shell and navigation

The workspace keeps its sidebar and `?page=` routing. One new group goes on top, in the order
people work:

```
TWIN                          WORKSPACE (as today, minus Experiments)
  Projects                      Scenario library
  New run                       Build a twin
  Run history   [count]         Operational data ...
  Compare                     DECISIONS (as today)
```

- **Run history replaces "Experiments".** It is the same jobs list with filters. Every domain's
  runs show here, not only process runs.
- The existing Decisions item "Projects" (extension checks, `plural: "projects"`) is renamed
  **"Project checks"** with `plural: "checks"`, so `?page=projects` can be the new page. See
  the open calls in section 10.
- "Compare" in the nav opens the last comparison, or an empty state that says "Tick two or more
  runs in Run history."
- "Import scenario" in the top bar stays for capsule files. The Projects page is the front door
  for folders.

Width. The pages lay out on the width of the **content column**, not the window (container
queries on `.ws-content`), the same rule as the process report hero.

| Content column | What changes |
|---|---|
| 1100 px and up (window about 1400) | Two-column hero. All grids at full columns |
| 760 to 1100 (window 1280 with the sidebar) | Hero in one column with the "Do this first" card under it as a two-column band. Card grids stay in columns |
| under 760 (window 820) | Everything in one column. Tables scroll inside their card with a sticky first column. History rows reflow into stacked rows |

The sidebar becomes the 72 px icon rail at window widths under 1100 on these pages (today it
does that under 800). At 820 that leaves 748 px for content instead of 612.

## 4. Screens

### 4.1 Projects

**Purpose.** Get the folder in, show what is in it, say what to fix in plain words, import.
**Reader's question.** "Is my data in, and is it right?"

Layout (mock: `projects.html`):

1. Page head: eyebrow `Projects`, h1 "Your data, in one folder.", one line, `New project`.
2. Left: `ProjectList`. One card per project: name, status pill (`Ready` azure, `2 to fix`
   orange outline), process type tag (Floor, Front office, Back office), "Numbers as of Dec 1 · 8
   runs". Under 760 the list is a row of cards on top.
3. Right, for the open project:
   - `ProjectHead`: name, "In use now: Setup 3, imported Dec 1 at 9:14 AM. 5 files changed since
     then.", status pill.
   - `ThreeInputs`: three boxes that teach the model once: Setup "stays the same from run to
     run", Where things stand "new each time you load", What-if "never edits your setup".
     Collapses to one line with a "What are these?" link after the first import (stored per
     viewer).
   - `FolderDrop`: "Drop a folder or a zip here. Or drop one file to replace it. Setup files are
     YAML. Tables can be CSV, JSON or Excel." Whole card is the drop target. `Choose files`
     opens a picker (`webkitdirectory` for a folder, plain for files and zip). While files
     upload, the card shows a progress line per file. A dropped single file whose name matches a
     file in the tree asks nothing and replaces it. A new name goes to the folder its kind
     implies (`*.csv|json|xlsx` to `data/`, a what-if YAML to `whatifs/`) and the row shows
     `NEW`.
   - `FileTree` "What is in the folder?": one row per file, grouped under `data/` and
     `whatifs/`. Row: name (mono), one plain line of what is in it ("9 rows · sheet Open", "As
     of Dec 1, 2026 · 1 person out", the what-if's label), kind tag, check pill (`OK`, `1 to
     fix`, `1 to know`), `Replace`. `NEW` marks files changed since the last import. Click a
     row to preview it: first 20 rows for a table, the text for YAML (read-only).
   - `CheckResults` "What do I need to fix?": the count line, then one row per issue, problems
     first. Each row has three lines: **where** (`data/open-jobs.xlsx · row 7 · column "step"`,
     or a YAML path for setup files), **what is wrong** in plain words, **how to fix it**. A
     table issue can open a `RowPeek`: the header, the row before, and the bad row with the bad
     cell outlined in orange. `Check again` re-runs.
   - `ImportBar`: one sentence and two buttons. `Import` is disabled while there are things to
     fix: "Fix 2 things, then import. Import makes Setup 4. Runs you already made keep Setup 3."
     When clean: "Ready to import." and after import: "Imported as Setup 4." with `New run`.

Rules:

- Things to fix block the import. Things to know do not.
- Import with only state or table changes does **not** make a new setup. It adds a new "numbers
  from" date (or replaces that date's load) and says so: "New numbers for Dec 1. Setup 3 is
  unchanged."
- The check words come from the server. The page never builds a sentence from a code.
- A row count, sheet name or as-of date in the tree is the fastest proof the right file went
  in, so every file has a facts line.

States: no projects (`EmptyState` with the drop zone and "Try the example"); uploading; checking
(pills show a spinner dot, text "Checking"); clean; has problems; import running; import failed
(the first problem with its fix, files untouched); a zip with no `twin.yaml` or process map
("This folder has no setup file. Add twin.yaml, or start with New project.").

### 4.2 New run (the run panel)

**Purpose.** Ask one question of one project. **Reader's question.** "What do I want to know,
from which numbers, with which changes?"

Layout (mock: `run-panel.html`): a form in four numbered cards and a sticky `RunSummary` card on
the right (under the form below 1100).

1. **The question** (`RequestPicker`, a radio group of three cards). The card title is the
   question, the tag is the short name, one line says what you get.

   | Tag | Title | You get |
   |---|---|---|
   | Forecast | When will it be done? | A finish date for every open {unit}, who is likely late, and when the backlog is gone |
   | Analysis | Where do time and money go? | What one {unit} costs, step by step, where it waits, and who is busy |
   | Improve | What should we change? | Every option against today, the best one, what it saves, and when it pays back |

2. **Start from** (`StatePicker`, radio rows). One row per load of open work, newest first with a
   `Newest` tag: the date and the one-line summary from the server ("9 open orders. The CFO is
   out Dec 8 to 12."). Last row: "A normal month" (no open work loaded). Forecast turns that row
   off and says why. Analysis and Improve default to "A normal month".
3. **Changes to try** (`WhatIfPicker`, checkbox rows). First row "No change" is always on and
   cannot be unticked: "Every change is measured against this." Then one row per saved what-if
   with its label, its one-line "does" and a kind tag (labor, timing, quality, downtime, volume,
   rush). **Each ticked change is its own run.** All start from the same numbers with the same
   seed, so they compare fairly. For Improve, the options already in the setup run inside the
   one run as today; a ticked what-if still makes its own run.
   - `NumberEditor` "Change a number" (a `details`, closed by default): the key numbers in four
     groups (People, Pay rates, Mistakes, Times). Each row: name, what it is, the value in the
     setup, an arrow, a "Try" input with placeholder "same". A changed input gets the azure
     edge. Guesses carry the dashed `Guess` tag. `Show all 41 numbers` opens the full list with
     a search box. Under it: "Name this change" and `Save as a what-if`. An unsaved edit shows
     in the list above as a ticked row tagged `New, not saved` and still runs.
   - The editor never writes setup files. It writes a what-if in process words
     (`lanes[engineer].people: 2`). The line under the title says so.
   - Bad input is caught as you type, next to the field: "Right the first time must be between
     0% and 100%."
4. **More settings** (a `details`, closed by default; the summary line shows the values: "30
   test runs · 60 working days · seed 7"). Test runs ("More test runs give a steadier answer
   and take longer."), How far to look ahead (forecast only; default is the server's
   suggestion), Seed ("Keep the same number to get the same run again.").

`RunSummary` (right): Question, Setup, Start from, and the list "3 runs will start". Primary
button `Run 3 runs`. Under it: "About 40 seconds. You can leave this page."

After Run, the same card becomes `RunProgress`: "Running 2 of 3", one bar for the current run
("18 of 30 test runs · about 15 seconds left"), then a row per run with `Open` when done,
`Running` or `Waiting`, and `Stop the rest`. When all are done: `Open the forecast` (the
"No change" run) and `Compare all 3`. Runs go through the async job path, so leaving the page
loses nothing. The mock shows both cards at once; the second is labelled as a state sample.

"Run again with a change" on a result page opens this panel with the same question, start and
settings filled in.

States: project not imported ("Import the project first" with a link); no loads of open work
(Forecast card is off: "Add open work to forecast. Drop a state file and an open-jobs table in
Projects."); no saved what-ifs (the list shows only "No change" and the editor is open); a run
fails (the row turns orange with the first problem and `Why`).

### 4.3 Run history

**Purpose.** Find a run, read its answer without opening it, pick runs to compare.

Layout (mock: `history.html`):

- `RunFilters`: Project (select), Question (segmented: All, Forecast, Analysis, Improve),
  Numbers from (select of as-of dates plus "A normal month"), What-if (select: Any or none, No
  change, each name), Status (Any, Done, Running, Did not finish). Filters live in the URL
  (`project`, `request`, `as_of`, `whatif`, `status`). A count on the right.
- `PickBar` (navy, sticky under the filters, only when at least one run is ticked): "3 runs
  picked", a chip per run, `Clear`, `Compare 3 runs`. The button is off with one run: "Pick one
  more." Past six: "Compare shows up to 6 runs."
- `RunTable`: one row per run, newest first. Columns: tick box, when (date over time), question
  tag, project with "From Dec 1 · {what-if or No change}" under it, **the answer sentence** with
  a status pill under it, `Open`.
  - The sentence is `headline` from the run (built in Python). The pill is the level: `Most on
    time`, `Many late`, `Very likely better`, as in `DecisionPages`.
  - A running row shows "18 of 30 test runs done.", a progress bar, `Running`, and `Stop`.
  - A failed row shows the first problem in orange text, `Did not finish`, and `Why` (opens the
    problem and its fix). Its tick box is off.
  - Ticked rows get the azure left edge and tint.
- Under 760 each row stacks: tick, date, then tag, project line, sentence, pill.

Empty states: no runs ("No runs yet." with `New run`); filters match nothing ("No runs match.
Clear the filters.").

### 4.4 Compare

**Purpose.** Put two to six runs side by side against one of them. **Decision supported.**
Which change to make.

Layout (mock: `compare.html`):

1. Head: back link, eyebrow `Compare · 4 runs · {project}`, **h1 is the answer** (`headline`
   from the API: "Covering the CFO is the best of these: 8 of 9 orders on time."), one sentence
   under it.
2. `BaselinePicker`: "Compare with [No change (Dec 1) v]". Defaults to the "No change" run when
   one is in the set, else the oldest. Plus `Add a run`, `Export HTML`. Changing it changes
   every pill and the headline (one API call).
3. `MismatchCards` "Before you compare": up to three cards from `mismatches[]`, amber edge for
   `warn`, azure for `info`. Each names the run, says what differs in plain words, and offers
   the fix as a link that starts the matching run ("Run it again from Dec 1"). A run named in a
   mismatch gets "▲ Not a like-for-like run" in its column head. The checks, in order:
   different project (blocks: "These runs are from two projects. Compare runs from one."),
   different numbers-from date, different setup, different question, different test runs or
   seed, different look-ahead.
4. `CompareTable` "How do the runs differ?": one **row per number**, one **column per run**. The
   compare-with column is tinted and tagged. Each cell: the value in mono, then a delta pill in
   words ("1 more", "6 days later", "1.2 weeks less", "same"). Azure is better, orange is worse,
   grey is same. The compare-with cell has no pill. A number a run does not have reads "Not in
   this run", and the row label says why ("A forecast does not work out cost. Run an analysis
   to see it."). First column sticky; the table scrolls sideways inside its card.
   Rows come from the server's metric list for the questions in the set. Order: Forecast
   numbers (done on time, likely late, backlog gone likely and safe, most work waiting), then
   the common block (cost of one {unit}, days start to finish, wrong {units} in 100, {units} a
   month, busiest role).
5. `MetricBars` "Where are the gaps biggest?": one small card for each of the top three numbers
   (the server marks them `chart: true`). One bar per run on a shared scale, a dashed line at
   the compare-with value, the value at the right. Bar colour: grey for the compare-with run,
   azure better, orange worse, light grey same. Card title is a question, takeaway under it.
6. `JobGrid` "Which {units} change?" (only when every run is a forecast): rows are open {units}
   whose status differs in any run, columns are runs, each cell a status pill. A cell that
   differs from the compare-with run is tinted. "3 more orders are on time in every run."

With two runs the table has two columns and the bars two rows. Nothing else changes; there is
no separate two-way page. States: one run left after a remove ("Add one more run to compare.");
a run still running (its column shows a progress bar and its cells "Running").

### 4.5 One run: the view depends on the question

`?page=run-result&id=<run>` draws a `RunHeader`, then the view for the run's question. All three
views use the standard page: section bar, navy hero, caution cards, question sections, details
last. They are registered in the shared decision-view registry, so the in-app page and the
offline HTML export are one source (D-181).

`RunHeader` (mock: top of `forecast.html`): back link, then fact chips that name the run's three
inputs: question tag, project, `Setup 3`, `From Dec 1, 2026`, `What-if none` (or its name),
`30 test runs`. Actions: `Run again with a change` (primary), `Compare`, `Export HTML`.

#### 4.5.1 Forecast view (T-303, new)

The question: **When will it be done?** Sections (mock: `forecast.html`):

| # | Id | Tab | The question (`h2`) |
|---|---|---|---|
| 1 | `forecast` | Forecast | (hero) How many open {units} finish on time? |
| 2 | `orders` | Orders | Which {units} will be late, and why? |
| 3 | `backlog` | Backlog | When is today's backlog gone? |
| 4 | `roles` | Who is loaded | Who has the most work waiting? |
| 5 | `whatifs` | What-ifs | What if something changes? |
| 6 | `details` | Details | How did we get these dates? |

**Hero.** Eyebrow `Forecast · {title} · as of {date}`. Headline `forecast.headline` ("7 of 9
open orders should finish on time."). Lede `forecast.sentence`. Four figures:

| # | Big | Small word | Label | Under it |
|---|---|---|---|---|
| 1 | `7` | `of 9` | done on time | `likely 6 to 7` |
| 2 | `2` | `likely late` (amber when above 0) | and {n} more at risk | `worst: 4 days late` |
| 3 | `Feb 9` | | today's backlog is gone | `to be safe, Feb 17` |
| 4 | `2.4` | `weeks` (amber when the role is over) | of work waiting on the {role} | `11 hours · out Dec 8 to 12` |

Then one line against the last load (`forecast.previous.words`), left out when there is none.
This is the forecast's "delta vs today": the same question on last week's numbers. When the run
has a what-if, the figures show the gap to the "No change" run on the same numbers instead
("1 more than with no change").

Side card "Do this first" (`forecast.first_action`): a title that is an action, two sentences,
"If you do: 7 → 8 of 9 on time" with the what-if it came from, the {units} it helps, `Open that
run`. With no action to give, the card is "Nothing to do. Every open {unit} has room."

Hero by state: every {unit} on time ("All 9 open orders should finish on time."); none has a due
date ("Your open orders have no due dates. Here is when each one will be done." and figure 1
becomes the count of open {units}); backlog not gone inside the look-ahead (figure 3 reads
"After Feb 23" with "look further ahead to see the date" and a caution card).

**Cautions.** Eyebrow `Before you plan · {n}`. Python picks in this order and keeps three: a
person out or a resource down inside the window; {units} that wait on outside parties; hours
left that were estimated from share done; {units} with no due date; backlog not gone inside the
look-ahead; numbers older than 7 days.

**Orders.** Card A is `FinishTimeline`, the run viewer's `OrderRiskList` with dates:

- One row per open {unit}, highest chance late first. Left: id and customer, "Now: {step}".
- One shared date axis from today to the end of the look-ahead. A bar from today to the likely
  done date. A thin line with an end cap on to the safe date. A dark tick with a small flag at
  the due date. Azure when the safe date is before the due date, orange when the finish may
  pass it.
- Right: status pill. `Late · 86%` solid orange (chance 50% and up), `At risk · 31%` orange
  outline (20% and up), `On time · 8%` azure. No due date: dashed `No due date`.
- Late and at-risk rows get one reason line under the bar (`job.reason`, built in Python from
  where the {unit} waits longest).
- Head control: segmented [All 9 | Late and at risk]. More than 25 rows: show late and at risk
  plus the next 10, fold the rest under `Show {n} more on time`.
- Takeaway `takeaways.jobs`.

Card B is `FinishTable` "When will each {unit} be done?": {unit}, where it is now (step, and
"With {role}" or "Waiting on {outside party}"), due, likely done (with "4 days late" under it in
orange text), safe date, chance late. Sortable. It is also the "Show as table" form of card A.
Sub line: "Give the customer the safe date when the {unit} must not be late."

**Backlog.** Card A `BurnDown`: a step line of how many of today's {units} are still open, from
today to the end of the look-ahead, with a band for the range across test runs. Two dashed
drops: "Likely gone, Feb 9" and "Safe, Feb 17". Y starts at zero. Takeaway `takeaways.clears`.
Card B "The dates to plan on": likely gone, safe, half done by, waiting on other people today.
The note says new {units} that come in after today still take people's time but are not
counted in the line.

**Who is loaded.** `BacklogBars`: one row per in-house role, most weeks first. The bar is
**weeks of work waiting** (hours waiting ÷ hours a week that role has for this work) on a shared
axis with a mark at each week. Orange when the role is over (more than 2 weeks, or out inside
the window). Right: "2.4 weeks" over "11 hours". One line of words under each bar
(`lane.words`). A note for {units} waiting on outside parties. Takeaway `takeaways.lanes`.
Why weeks and not hours: 14.5 hours for three engineers is less of a problem than 11 hours for
one CFO, and hours alone hide that.

**What-ifs.** `WhatIfCards`: one card per saved what-if. If it has a run on the same numbers and
setup: the big figure ("8 of 9 on time"), pills against this run ("1 more on time", "clears the
same day"), its sentence, `Open` and `Compare`. Azure top edge when better, orange when worse.
If not run yet: a dashed card "Not run on these numbers yet." with `Run it`. `Try another
change` opens the run panel with this run's question and start filled in.

**Details.** "What went into this run" (setup, numbers from, what-if, test runs, look-ahead,
seed, open {units}, people out) and "How the forecast works" (`about.method`). `Download the
numbers (JSON)`.

#### 4.5.2 Analysis view (mapped from the approved process report)

The question: **Where do time and money go?** No options are compared. Every section shows
today only, so the `ScenarioPicker` and the Today/option toggles are hidden.

| # | Tab | Report section reused | What changes |
|---|---|---|---|
| 1 | Answer | 4.1 hero, verdict kind `only_today` | Headline "One {unit} costs $650 and takes 59 working days." Figures: cost per {unit}, days start to finish, wrong in 100, hands-on hours. Side card "Where it goes": the top cost step, the longest wait, the busiest role, each a link to its section |
| 2 | Money | 4.3 Money (`CostBars`, `BucketSplit`) | One bar set, no grey tick, no delta pills |
| 3 | Steps | 4.5 Steps (`StepTable`) | Today's columns only |
| 4 | Who is busy | 4.6 lower card "How busy is each role?" | The who-does-what matrix is dropped (one column says nothing) |
| 5 | Getting busier | 4.8 Getting busier | As is, today's line only |
| 6 | Guesses and method | 4.9 Details | As is |

Cautions as in 4.2 of the report (rules 4, 5). Footer card: "Want to know what to change? Ask
the Improve question." with `New run`.

#### 4.5.3 Improve view (mapped from the approved process report)

The question: **What should we change?** This is the approved process report, whole, inside the
workspace chrome.

| # | Tab | Report section reused |
|---|---|---|
| 1 | Decision | 4.1 hero (`switch`, `switch_maybe`, `keep_today`) and 4.2 cautions |
| 2 | Time and cost | 4.4 (`TradeoffChart`, `OptionList`) |
| 3 | Money | 4.3 |
| 4 | Steps | 4.5 |
| 5 | Who does it | 4.6 |
| 6 | Mistakes | 4.7 |
| 7 | Getting busier | 4.8 |
| 8 | Guesses and method | 4.9 |

Two changes from the offline order: "Time and cost" moves up to second, because in the workspace
the reader came to choose between options. And the live builder (report section 5) is opened by
`Run again with a change`; its "Run" posts to workspace evaluate (T-291) and the result is a
normal run in Run history, tagged `Yours`.

When an Improve or Analysis run starts from real numbers (not "A normal month"), the header
chip says so and the method note adds one sentence. The sections do not change.

## 5. New components

All under `web/src/workspace/` (screens) and `web/src/process/` (views). Each uses `Page`,
`Section`, `Card`, `Takeaway`, `StatusPill`, `Segmented`, `EmptyState` and the tokens from
`web/src/decision/`.

| Component | Screen | Notes |
|---|---|---|
| `ProjectList`, `ProjectHead`, `ThreeInputs` | Projects | |
| `FolderDrop` | Projects | Folder, zip or one file. Keyboard: Enter opens the picker |
| `FileTree`, `KindTag`, `FilePreview` | Projects | `KindTag` is reused for question tags |
| `CheckResults`, `RowPeek` | Projects | Also used by the failed-run `Why` dialog |
| `ImportBar` | Projects | |
| `RequestPicker` | New run | `role="radiogroup"`, arrow keys move |
| `StatePicker`, `WhatIfPicker` | New run | |
| `NumberEditor` | New run | Emits a what-if document in process words |
| `RunSettings` | New run | |
| `RunSummary`, `RunProgress` | New run | `RunProgress` is `aria-live="polite"` |
| `RunFilters`, `RunTable`, `PickBar` | History | |
| `BaselinePicker`, `MismatchCards`, `CompareTable`, `MetricBars`, `JobGrid` | Compare | |
| `RunHeader` | One run | |
| `ForecastHero`, `FirstActionCard` | Forecast | `DecisionHero` + `HeroFigures` with new copy |
| `FinishTimeline`, `FinishTable` | Forecast | Timeline extends `decision/run/OrderRiskList` to dates |
| `BurnDown` | Forecast | SVG, measures its container |
| `BacklogBars` | Forecast | |
| `WhatIfCards` | Forecast | |

New tokens (add to `web/src/decision/tokens.css`, both themes, values in `mockups/src/ws.css`):
`--tf-f-config`, `--tf-f-canvas`, `--tf-f-state`, `--tf-f-table`, `--tf-f-whatif`. They colour
the small square in a kind tag. The tag always carries its word.

## 6. Accessibility

As `docs/design/DESIGN.md` 8.4, plus:

- The drop zone is a `label` around a file input, so it works with a keyboard and a screen
  reader. Drag and drop is never the only way.
- Check results are a list. Each issue reads as "file, row, column: what is wrong. How to fix."
- The request cards, start rows and change rows are real radio and checkbox groups.
- `RunProgress` and the pick bar announce changes politely. Progress bars have `aria-valuenow`.
- Status is never colour alone: every pill has a word, late dates also say "4 days late", the
  compare pills say "more", "fewer", "sooner", "later".
- Every chart has an `aria-label` that states the takeaway and a "Show as table" toggle
  (`FinishTimeline` → `FinishTable`, `BurnDown` and `MetricBars` → small tables).
- Wide tables scroll inside a focusable region with a label.

## 7. Mockups

Five files in `mockups/`, each self-contained (no network), each shot at 1280 and 820 in light
and dark (20 PNGs). All 20 were looked at; none overflows sideways and none logs an error.
The `Light / dark` button in the top bar switches the theme. `?theme=dark` opens dark.

The mocks are static: buttons do not act. They show one state each. Other states are in the
text above.

## 8. What is not in this design

- Editing setup files in the browser. Setup changes by replacing a file. Numbers change through
  a what-if.
- A file editor for tables. Replace the file.
- Scheduling runs ("every morning"). Not asked for.
- Portfolio in the workspace. The approved portfolio page stays an offline file for now.

## 9. Decisions made here (for the SDD)

- D-182 UI words: Setup, Where things stand, What-if, Question. The engine words never show.
- D-183 Each ticked what-if is its own run, next to an always-on "No change" run, same numbers,
  same seed.
- D-184 The project keeps every load of open work by its as-of date. A forecast must pick one.
  "A normal month" is the no-state choice for Analysis and Improve.
- D-185 Things to fix block import. Things to know do not. State-only changes do not make a new
  setup number.
- D-186 Compare is one page for 2 to 6 runs with one compare-with run. Mismatches are warnings
  with a one-click fix, except different projects, which blocks.
- D-187 Run history replaces Experiments in the nav. `?page=projects` is the new Projects page;
  the extension-check list moves to `?page=checks`.
- D-188 Forecast role load is shown as weeks of work waiting, with hours as the small number.

## 10. The calls I am least sure of

1. **D-183, one run per ticked what-if.** It keeps "run = setup + numbers + one what-if" true
   and makes compare fair. But a reader may expect ticking two boxes to apply both at once. To
   stack two changes they must use "Change a number" and save a new what-if.
2. **D-184, keeping every load by date.** The folder has one `state.yaml`. The service must keep
   older loads so last week's forecast can be compared with this week's. If the store only keeps
   the newest, the "Start from" list has one row and `forecast.previous` goes away.
3. **D-187, the nav.** Renaming the existing "Projects" (checks) and replacing "Experiments"
   touches pages other domains use. The safe fallback is new ids (`twin-projects`,
   `twin-history`) and leaving the old items in place, at the cost of two things called
   "Projects".
