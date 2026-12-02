# Process twin report: design

Status: design for TF-007 T-289 (REQ-256, REQ-257, REQ-258). Builders work from this file,
`DATA-CONTRACT.md`, `BUILD-PLAN.md`, the example JSON files and the mockups in `mockups/`.

This page follows the one standard in `docs/design/DESIGN.md` (section 0.1): same layout, same
tokens, same components, same words. This file only says what is new or different. When this
file is silent, the standard rules apply.

Three pages:

| Page | File it reads | Mockup |
|---|---|---|
| Process page (one process) | `process-results.json` | `mockups/process-report.html` |
| Process page, live mode (served) | same, plus `/api/process/meta` and `/api/process/run` | `mockups/process-report-live.html` |
| Portfolio page (one client, many processes) | `portfolio.json` | `mockups/portfolio.html` |

Screenshots: `mockups/{name}-{1280,820}-{light,dark}.png`. The mockups are built from the example
JSON by `tools/build_mockups.py`. The numbers are hand-modelled from the blanket-orders fixture.
They are not engine output.

## 1. Who reads it, and what they must be able to do

- **The owner.** Smart, not technical. Reads at a sixth-grade level. Wants to know what to
  change, what it is worth, and what could go wrong. Stops reading after the first screen if the
  answer is there.
- **The consultant.** Presents the page on a call. Clicks an option and talks through it. In
  live mode, tries the owner's "what if" on the spot.
- **An agent.** Reads `agent_summary` and the JSON. Never the pixels.

The page answers eight questions in this order. Each is one section.

| # | Section id | Tab label | The question (the `h2`) |
|---|---|---|---|
| 1 | `decision` | Decision | (hero) What should we change? |
| 2 | `money` | Money | What does one {unit} cost, step by step? |
| 3 | `options` | Time and cost | Which option is cheaper, and which is faster? |
| 4 | `steps` | Steps | Which steps take the most time and money? |
| 5 | `who` | Who does it | Who does each step in each option? |
| 6 | `errors` | Mistakes | How many mistakes can a new helper make before it stops paying? |
| 7 | `volume` | Getting busier | What happens when you get busier? |
| 8 | `details` | Guesses and method | Which numbers are guesses? |

`{unit}` and `{units}` come from the canvas (`about.process.unit`, `units`): "order", "invoice",
"work order". The page never says "job".

## 2. Three rules that shape the whole page

### 2.1 One selected option, everywhere

A real canvas makes many scenarios (blanket-orders: 11 levers plus the agent mix is 13). Five
charts with 13 series each cannot be read. So:

- The page has **one selected option**. It starts as the pick.
- Every section after the hero shows **today against the selected option**. Two things, never
  more.
- Only two places show every option at once: the trade-off chart and the option list (section
  3), and the who-does-what table (section 5).
- The reader changes the selected option in three ways: the `ScenarioPicker` in the section bar
  ("Compare today with"), a click on a dot in the trade-off chart, a click on a row in the option
  list. All three set the same state.
- The hero never changes with the selection. It is always the verdict from the file.

State lives in `useViewState` (hash in the offline file, query in the workspace) under the key
`with`. A shared link opens on the same option.

### 2.2 Say it in the owner's words

Added to the glossary in `docs/design/DESIGN.md` 8.5. The canvas viewer already uses some of
these in its "plain words" mode, so consultants and clients know them.

| Say | Not |
|---|---|
| option, change | scenario |
| {unit} (order, invoice) | job, entity |
| start to finish | lead time, cycle time |
| a normal {unit} / a slow {unit} | P50 / P90 |
| hands-on hours | touch time |
| days in line | queue time |
| days waiting on others | latency, wait, elapsed |
| the longest chain | critical path |
| mistakes | errors, defects |
| wrong {units} that reach the customer / mistakes that get through | escaped errors |
| fixing mistakes | rework |
| a helper (AI agent, outside firm, overseas team) | non-staff resource |
| AI agent | agent, bot |
| outside firm | outsourced, vendor |
| software | system, automation |
| checking | review |
| monthly fees | fixed cost share, platform cost |
| pays while mistakes stay under 9% | break-even error rate |
| busy, full | utilization, saturated |
| runs out of time | capacity limit, break volume |
| a guess | assumption, assumed |
| test run | replication |
| to set up / to keep running | build cost / run cost |
| pays back in 5 months | payback period |
| passes both checks | qualifies |

Sign rule for costs and days: never show a bare minus sign in a sentence or a headline. Say
"$110 less", "4 days faster", "7 more wrong in 100". Signed numbers (`−$88`) are only used in
small delta pills next to a bar or a table cell, where the column says what the number is.

Less cost is good. Fewer days is good. Fewer mistakes is good. Good is azure. Worse is orange.
The same two-colour rule as the standard.

### 2.3 Every number says if it is a guess

Canvases are built from talks. Most numbers start as guesses (`assumed: true`). The page is
honest about that in three places: a caution card under the hero, the assumptions table, and a
dashed "Guess" tag. It does not hide the answer behind the guesses. It says which three to check
first.

## 3. Layout

The standard page: top bar, sticky section bar, navy hero, caution cards, question sections,
details last. Max width 1200, gutters 32 (20 under 900).

```
+----------------------------------------------------------------------------------+
| twinflow.  Process twin . Acme . Blanket orders . 3 orders a month  [Light/dark] |
|                                                    [Print] [Try your own mix]*   |
| Decision Money Time-and-cost Steps Who Mistakes Busier Guesses | Compare today   |
|                                                                 with [ pick  v]  |
+----------------------------------------------------------------------------------+
| RECOMMENDATION . BLANKET ORDERS                    | What you change             |
| Use the standing price sheet.                      |  1. ...  2. ...  3. ...     |
| Each order costs $110 less and is done 4.2 days    |  Cost to set up     $1,500  |
| sooner than today. It was cheaper in 30 of 30 ...  |  Cost to keep running   $0  |
| +-----------+-----------+-----------+-----------+  |  Hands-on time  7.9 -> 6.4h |
| | $110 less | 4.2 days  | 5 months  | Same      |  |  Who does the work  Same    |
| | per order | faster    | to pay    | wrong     |  |  Who owns it  Lead engineer |
| | $650->$540| 59 -> 55  | back      | orders    |  +-----------------------------+
| +-----------+-----------+-----------+-----------+
| (o Very likely cheaper) The saving is likely between $96 and $124 per order.
|  . . .:.:|:.. .  .                  | $0, same as today
| That is about $4,000 a year at 3 orders a month, and about $8,000 at the 6 you want.
| [See where the money goes] [Compare every option] [Check the guesses]
+----------------------------------------------------------------------------------+
| [caution 1]              [caution 2]               [caution 3]                   |
+----------------------------------------------------------------------------------+
| sections 2 to 8                                                                  |
+----------------------------------------------------------------------------------+
* live mode only
```

Breakpoints as in the standard (`docs/design/DESIGN.md` 8.2), plus:

| Width | What changes here |
|---|---|
| 1280 and up | Hero in two columns. Four hero figures in a row. Section cards in two columns. In live mode the builder is a 440 px panel on the right and the page gets 440 px of right padding |
| 901 to 1100 | The builder covers the right side of the page and does not push it |
| 820 to 900 | One column. Hero figures 2 by 2. Wide tables scroll inside their card with a sticky first column |
| under 600 | Supported, not tuned |

The hero figures and the two-column card grids switch on the **width of their container**, not
the window (CSS container queries on `.tf-hero` and `.tf-main`). When the builder is open at
1440, the page column is about 1000 px wide and must lay out as if the window were 1000 px.

## 4. The sections

Each section below lists: purpose, layout, components, copy rules, interactions and states.
Copy in `code` is a template. `{}` fields come from the JSON.

### 4.1 Decision (hero)

**Purpose.** Say what to change and what it is worth. A reader who stops here has the answer.

Components: `DecisionHero` (reuse), `HeroFigures` (new, four figures in a ruled row),
`ConfidenceBadge` (reuse), `RunDots` (reuse), `ChangeCard` (new, replaces `FloorChanges`),
`YoursNote` (new, live mode only).

Copy when `verdict.kind` is `switch`:

- Eyebrow: `Recommendation · {about.title}`
- Headline: `verdict.headline` ("Use the standing price sheet.").
- Lede: `Each {unit} costs {$X less|more} and is done {N days sooner|later} than today. It was
  cheaper in {wins} of {runs} test runs on the same {units}.`
- Four figures. Each has a big value, a small word, a label and a "from → to" line.

| # | Big | Small word | Label | Under it |
|---|---|---|---|---|
| 1 | `$110` | `less` or `more` | `per {unit}` | `$650 → $540` |
| 2 | `4.2` | `days faster` or `days slower` | `start to finish` | `59.1 → 54.9 working days` |
| 3 | `5` | `months` | `to pay back` | `$1,500 to set up` |
| 4 | `Same`, or `2` | (none), `fewer` or `more` | `wrong {units} reach the customer` | `6 in 100, as today` or `6 → 8 in 100` |

  A figure that got worse takes the amber small word. Payback with no set-up cost reads
  `Right away` with `nothing to set up` under it. Payback is rounded half up to whole months in
  the hero. One decimal elsewhere.
- Confidence: badge is `vs_today.sure.words`. Beside it: `The saving is likely between {$low}
  and {$high} per {unit}.`
- `RunDots`: one dot per test run, cost difference per {unit} on a dollar axis. Zero is on the
  right and is labelled "$0, same as today". Left is cheaper. Caption: `Each dot is one test run.
  All {runs} dots are left of zero, so the change was cheaper every time.` When some are right of
  zero: `{n} of {runs} dots are right of zero. In those runs today was cheaper.`
- Year line: `That is about {$Y} a year at {jobs} {units} a month, and about {$Z} a year at the
  {target} you want.` Round to $100. Leave out the second half when there is no target.
- `ChangeCard` (right side), title "What you change": the `does` list as numbered steps (up to
  four), then rows: Cost to set up, Cost to keep running, Hands-on time per {unit} (before →
  after), Who does the work, Who owns it.
  - "Who does the work" reads `Same people` with `No step moves to a new person, firm or tool.`
    when no step changes hands. Else `{n} steps move` with the helpers named: `4 steps to an
    overseas team`.
  - "Who owns it" shows only when the option has `owner`.
- Buttons: `See where the money goes`, `Compare every option`, `Check the guesses`.

Other verdicts (all copy comes from `verdict.headline` and `verdict.sentence`, built in Python so
the CLI says the same):

| `verdict.kind` | Headline | What the hero shows |
|---|---|---|
| `switch` | `Use the {label}.` | As above |
| `switch_maybe` (sure level is `maybe_better`) | `{Label} may be better. Test more before you switch.` | Same figures. Dashed badge |
| `keep_today` (options ran, none passes the checks and beats today) | `Keep what you do today. No option beats it.` | Lede: `We tried {n} options. {verdict.why}` Figures show today's own numbers: cost per {unit}, days start to finish, wrong in 100, hands-on hours. The side card becomes "Why not the others" with one row per option and its reason from `verdict.not_picked` |
| `only_today` (no other scenario in the file) | `This is what {title} costs today.` | Today's four figures. Side card: "Next: add a change to test" with the command `twinflow process init` |
| `incomplete` | `We could not finish this run.` | `EmptyState` in the hero with the first problem and its fix |

Mixed results in a `switch` verdict (cheaper but slower, inside the 10% rule): the headline does
not change. The days figure turns amber and the first caution card says it.

### 4.2 Before you decide (cautions)

`CautionCards` (reuse). Up to three cards from `cautions[]`, built in Python. Amber left edge for
`tone: "warn"`, azure for `info`. Eyebrow `Before you decide · {n}`. A link, `See the detail`,
jumps to `caution.section`.

Python picks the cautions in this order and keeps the first three that apply:

1. The cheapest option fails a check ("The cheapest mix lets mistakes through.").
2. The pick is slower than today ("Orders take 2 days longer.").
3. The pick moves steps to a helper whose numbers are defaults ("The overseas numbers are
   guesses.").
4. More than half of the numbers are guesses ("Most of these numbers are guesses.").
5. A role is full at the target volume, or within 3 times today ("The CFO runs out of time near 9
   orders a month.").
6. The gain is small against its range ("The saving is small. It could be zero.").

### 4.3 Money: where one {unit}'s cost goes

**Purpose.** Show which steps cost money, and what kind of cost it is. **Decision supported.**
Where to aim a change.

Head controls: `Segmented` [Today | {selected label}]. It sets which option the bars draw. The
same control sits on section 4.4 and they share state (`show`).

Two cards (1.5 : 1).

**Card A, "Which steps cost the most?"** Component `CostBars` (new).

- One row per step that costs anything in either option. Step label, and under it who does it.
- A stacked horizontal bar, one segment per cost kind, on a shared dollar scale.
- A grey tick marks the other option's total for that step ("The grey mark is today"). The eye
  reads the gap between the bar end and the tick.
- Right: the step total, then a delta pill when the two differ by $1 or more.
- `Segmented` [Biggest first | In step order]. Biggest first is the default.
- Steps that cost nothing fold into one line: `{n} steps cost you nothing. The customer, the
  maker or the carrier does them. They still take time: see Steps.`
- More than 14 costed steps: show the top 12 and fold the rest under `Show {n} smaller steps`.
- Takeaway (`scenario.takeaways.money`): the biggest step and its share. "Writing the quote is the
  biggest cost: $175 of $650. You write two quotes for each order you win, so half of that is
  work on quotes you lose."

**Card B, "What kind of cost is it?"** Component `BucketSplit` (new).

- Two full-width stacked bars, today and the selected option, on one scale so the shorter bar is
  the cheaper one.
- A small table: kind of cost, today, new, delta pill. Only kinds that are above $0.50 in either.
  Last row "One {unit}".
- Note: `You keep {$contribution} from each {$job_value} {unit} after materials. After these
  costs: {$a} today, {$b} with this change.` Left out when the canvas has no job value.

The seven kinds of cost (`buckets[]` in the JSON carries labels and one-line meanings for
tooltips):

| id | Label | Colour token | Meaning (tooltip) |
|---|---|---|---|
| `people` | Your people | `--tf-b-people` | Hours your own people spend, at their hourly cost |
| `vendor` | Outside firms | `--tf-b-vendor` | What an outside firm or overseas team charges |
| `agent` | AI agent fees | `--tf-b-agent` | What each AI run costs |
| `review` | Checking | `--tf-b-review` | Time a person spends checking the AI's work |
| `rework` | Fixing mistakes | `--tf-b-rework`, hatched | Doing work again after a mistake is caught |
| `escapes` | Mistakes that get through | `--tf-b-escapes` | What a mistake costs when nobody catches it in time |
| `fixed` | Monthly fees | `--tf-b-fixed` | Monthly fees, split across the {units} in a month |

Stack order is always this order. Both mistake kinds are orange (the "needs attention" colour).
Fixing is hatched and escapes is solid, so they differ without colour.

### 4.4 Time and cost: every option at once

**Purpose.** Show the trade. **Decision supported.** Which option, and why not the cheapest.

Two cards (1.1 : 1).

**Card A, "Where does each option land?"** Component `TradeoffChart` (new, SVG).

- X: working days, start to finish, for a normal {unit}. Left is faster. Y: cost per {unit}.
  Down is cheaper.
- Two dashed lines cross at today. The box below and left of today is tinted and labelled
  "Cheaper and faster". The far corner is labelled "Costs more and slower".
- One mark per option. A thin line runs right from each mark to a slow {unit} (9 in 10 finish
  sooner).
- Marks differ by shape and fill, not only by colour:

| Option | Mark |
|---|---|
| Today | grey ring |
| Pick | solid azure dot |
| Passes both checks | solid ink dot |
| Fails a check | dashed orange ring |
| Yours (live) | teal square outline |
| Selected | a faint ring around its mark, and bold label |

- Labels sit in a column on the right, spread so they never overlap, with a dotted leader to the
  mark. Each label has the name and `{$cost} · {days} d`.
- More than 8 options: label today, the pick, the selected one, the cheapest and the fastest.
  The rest get labels on hover, focus and tap.
- Click, Enter or Space on a mark selects that option for the whole page.
- Takeaway (`takeaways.options`): says why the pick beat the cheapest, or that the pick is also
  the cheapest.

**Card B, "How does each option compare to today?"** Component `OptionList` (new).

- One row per option, best money a month first. Today is not a row. Its numbers are in the card
  sub line.
- Row: the mark, the name, tags (`Pick`, `Cheapest`, `Fastest`, `Yours`), then pills:
  `$110 less`, `4.2 days faster`, `same mistakes`, `pays back in 4.5 mo`.
- A last line in each row says why: the pick shows `verdict.why`. Others show `Not picked.
  {reason}`. A failed check is in amber text.
- The selected row has an azure left edge and a tint. Click selects.
- More than 6 rows: show 6, then `Show {n} more options`.
- Under the list, always visible: `How we pick. {verdict.rule}`

### 4.5 Steps: the table

**Purpose.** The full step numbers, for the reader who wants to check. Component `StepTable`
(new; builds on the standard table styles).

Columns, left to right:

| Column head | Field | Format |
|---|---|---|
| Step | `steps[].label` | Full name in the tooltip |
| Who | `who` | `WhoChip` |
| Cost per {unit} | `cost_total` | `$88` |
| Hands-on hours | `touch_hours` | `1.2` |
| Days in line | `queue_days` | `0.7` |
| Days waiting on others | `wait_days` | `15.3` |
| Share of all the time | `share_of_lead` | small bar and `27%`. The bar is orange at 10% and up |
| On the longest chain | `on_longest_chain` | `Always`, `Never`, or `About 5 in 10` |
| Mistakes per 100 {units} | `mistakes_per_100`, `escaped_per_100` | `6 made, 6 through`, or `none` |

- Shows the option chosen in the section's `Segmented` [Today | {selected}].
- When the selected option is shown, a cell that changed has a small signed number under it
  (`−$88`), azure when better and amber when worse.
- Sort: click a column head. First click sorts biggest first. Second click flips. The default is
  "Share of all the time", biggest first, because the first thing the table should say is where
  the days go. Click "Step" to go back to process order, with a grey band per phase.
- Steps the option removed (`present: false`) stay in the table, greyed, with `Removed` in the
  Who column.
- Foot row "One {unit}" with the totals.
- Takeaway (`scenario.takeaways.steps`): the three biggest shares of time and who owns them.
- A note under the table defines the three time words in one line each.
- A second note line: `About {jobs_in_flight} {units} are in progress at any one time.` With the
  selected option shown: `..., down from {today}.`
- "Show as table" is not needed here. It is a table.

### 4.6 Who does it

**Purpose.** Show who does each step in each option, and what that does to each role's load.

**Card A, the table.** Component `WhoMatrix` (new). Full width.

- Rows: the steps your business does, in process order. Steps done by an outside party are left
  out, and the section hint says how many.
- Columns: Today, then every option, in file order. The selected option's column is tinted.
- Today's cells always show a `WhoChip`. Other cells show `same` in grey when nothing changed,
  and a `WhoChip` with an azure left edge when the step moved.
- More than 6 options: show Today, the pick, the selected one and any option that moves a step,
  up to 6. Then a `Show all {n} options` button turns on sideways scroll with the Step column
  stuck.
- Legend under the table: all seven kinds.

`WhoChip` (new): a small shape plus the resource name. Shape and colour both carry the kind.

| Kind | Label in legend | Shape | Token |
|---|---|---|---|
| `staff` | Your staff | square | `--tf-k-staff` |
| `part_time` | Part-time | striped square | `--tf-k-staff` |
| `outsourced` | Outside firm | square | `--tf-k-outsourced` |
| `overseas` | Overseas team | circle | `--tf-k-overseas` |
| `agent` | AI agent | diamond | `--tf-k-agent` |
| `system` | Software | half round | `--tf-k-system` |
| `machine` | Machine | square | `--tf-k-machine` |
| `outside` | Not yours (customer, vendor) | hollow circle | `--tf-k-outside` |

**Card B, "How busy is each role?"** Component `LoadBars` (new).

- One block per resource in the selected option. Name, kind, head count.
- Two thin bars: today (grey) and the selected option (azure). A hairline at 90%. A bar at 90% or
  more turns orange and the text adds `Full. Work will wait in line.`
- Right: `27% → 19%`.
- Under: `{h} of their {free} hours a month for this work, down from {h0}. {$} a month.`
- A helper with no limit (an AI agent, an outside firm) has no bar: `{h} hours of work a month.
  No limit set.` and its cost a month.
- Takeaway (`scenario.takeaways.who`): `Nobody's job moves...` or `{n} steps move to someone new...`.

### 4.7 Mistakes

**Purpose.** Answer "what if the helper is worse than we think?" **Decision supported.** Whether
an AI agent, an outside firm or an overseas team is safe to try.

Head control: `Segmented` with one button per option that uses a helper. It starts on the
selected option. When the selected option uses no helper, it starts on the first one that does,
and a note says so: `{Selected} keeps your own people on every step, so there is nothing to test
for it. Showing {other}.`

Two cards (1.5 : 1).

**Card A, "How much room does each step have?"** Component `BreakEvenBars` (new).

- One row per step done by a helper, least room first.
- A track from 0% to 60% wrong. The blue part runs from 0 to the break-even rate: the step still
  costs less than today. The rest is a pale orange: it costs more. A dark mark shows the mistake
  rate now, labelled `now 6%`. The break-even is labelled `19%`.
- Under the track: `words` from the JSON in bold, then what it saves now.

| `status` | Sentence | Track |
|---|---|---|
| `pays_under` | `Pays while mistakes stay under 19%. Now 6%.` | blue to 19% |
| `always_pays` | `Pays at every mistake rate we tested, up to 60%.` | all blue |
| `never_pays` | `Costs more than today even with no mistakes.` | all orange |

- Takeaway: `On money, every step has room. The tightest is {step}...` or a warning when a
  step's rate now is past its break-even: `{Step} already costs more than today. Its mistake
  rate is {now}% and it only pays under {be}%.`

**Card B, "How many wrong {units} reach the customer?"** Component `EscapeList` (new).

- A big pair: `6 → 13 in 100 {units}` and a delta pill.
- One bar per step that lets mistakes through, biggest first, with the number.
- Takeaway. More than 1 extra per 100 is a warning: `Money is not the problem. Mistakes are...`
  This card exists because break-even is about money, and the pick rule is about mistakes that
  reach the customer. The owner must see both side by side.

State: no option uses a helper. The section shows one `EmptyState`: `No option here uses an AI
agent, an outside firm or an overseas team.` with the fix `twinflow process try --set
quote=agent:order_agent`. In live mode the fix is a button: `Try one in the builder`.

### 4.8 Getting busier

**Purpose.** Show what volume does to cost and speed, and who breaks first. **Decision
supported.** Whether today's team can carry the growth the owner wants.

- Two line charts side by side. Component `VolumeChart` (new; Recharts line, as `GapLine`).
  - Left, "Does one {unit} cost more or less?": cost per {unit} by {units} a month.
  - Right, "Does it get slower?": working days start to finish, a normal {unit}.
  - Two lines: today (grey) and the selected option (azure, heavier). Direct labels at the right
    end with the last value. Dashed uprights at `today` and at `your goal`
    (`economics.target_jobs_per_month`, when present).
  - X ticks are {units} a month (1.5, 2.3, 3, 4.5, 6, 9), not multipliers. The owner thinks in
    orders, not in "2x".
- Under them, full width, "Who runs out of time first?" Component `BusyStrip` (new).
  - One row per role with a limit. Six cells, one per volume. Each cell shows the busy share and
    is shaded with the stock ramp (`--tf-seq-1/2/3` at under 30%, 30 to 60%, 60 to 90%). At 90%
    and up the cell is orange and reads `Full`.
  - Column heads: {units} a month, with `today` and `your goal` under the right ones.
- Takeaway: `The {role} runs out of time near {n} {units} a month. You are fine at your goal of
  {target}...` or `Nobody runs out of time, even at {n} {units} a month.`

### 4.9 Guesses and method (details)

Always last. Components: `AssumptionTable` (new), `MethodNote`, `RunFacts`, `ProblemList`,
`DownloadJson` (all reuse).

- Head control: `Segmented` [Guesses only | Every number]. Guesses only is the default.
- A meter: `30 of 33 numbers are guesses` with a hatched orange bar.
- Rows grouped by `group`, each group a `<details>` with its count. Groups: Money, People, Other
  ways to do the work, Changes, Step times. "Step times" starts closed because it is long.
- Row: name, value in plain words, where it came from, and a tag: dashed `Guess` or plain
  `Known`.

| `source` | Shown as |
|---|---|
| `canvas` | From the process map |
| `default` | twinflow default |
| `twin.yaml` | Set in your twin file |

- Takeaway (`takeaways.assumptions`): `Check three first: ...`. Python names the three guessed
  numbers that sit under the biggest cost and time shares.
- Method: `about.method` as a short list, and four fact tiles: Test runs, Days in each run,
  {Units} counted, Process map dated.
- `Download the numbers (JSON)`.
- `ProblemList` when `problems` is not empty.

## 5. Live mode: the builder

When the page is served by `twinflow process serve`, it asks `GET /api/process/meta`. If that
answers, the page is live:

- The top bar shows a small `LIVE` mark and a primary button, `Try your own mix`.
- The button opens `ScenarioBuilder`, a panel on the right (440 px). It does not block the page.
  The page stays live behind it so the consultant can point at a chart while the owner picks.

```
+------------------------------------------+
| Try your own mix                 [Close] |
| Pick who does each step. Press Run.      |
| Your mix joins every chart.              |
+------------------------------------------+
| LAST RUN . 20 TEST RUNS . 5.2 SECONDS    |   <- RunResult, after a run
| My mix 1 [YOURS]                         |
| ($145 less)(3.3 days faster)(same ...)   |
| It beats the pick by $35 per order and   |
| passes both checks. Pays back in 8 mo.   |
| [Copy for twin.yaml] [Remove]            |
+------------------------------------------+
| Name [My mix 2     ]  Start from [pick v]|
| Orders a month                 3 (today) |
| |----o-----------------------------|     |
| 1.5   3 today      6 goal            9   |
| PRICE AND QUOTE IT                       |
| Confirm size and rating  [Engineers   v] |
| Ask the maker for a price[Engineers   v] |
| Customer asks ...        (lock) Customer |
| ORDER AND PAY                            |
| | Invoice ...            [Overseas    v] |  <- changed: azure edge
| | Make the label         [AI agent    v] |  <- changed, not run: amber edge
+------------------------------------------+
| 1 change not run yet. About 6 seconds.   |
|                          [Reset] [Run]   |
+------------------------------------------+
```

Parts, top to bottom:

1. **`RunResult`** (after the first run). Eyebrow `Last run · {runs} test runs · {s} seconds`.
   The mix name with a dashed `Yours` tag. Three pills against today. One sentence that compares
   it to the pick: `It beats the pick by {$} per {unit} and passes both checks.` or `The pick is
   still better by {$} per {unit}.` or, in amber, `It would not be picked. {reason}`. Buttons:
   `Copy for twin.yaml` (copies `twin_yaml` from the response) and `Remove`.
2. **Name.** Text field. Starts as `My mix {n}`.
3. **Start from.** Select of every option in the file. Default: the pick. It loads that option's
   levers and who-does-what, so "the pick, but with an overseas team for invoices" is two clicks.
4. **{Units} a month.** A range slider from 0.5 to 3 times today, in steps of 0.25. The label
   shows real {units} a month, with `(today)` or `(your goal)` when it matches. Tick labels under
   it.
5. **Steps**, grouped by phase. One row per step.
   - A step you can change has a native `<select>`. It lists only what `meta.steps[].can_use`
     allows. A hands-on step has no AI agent. Today's choice is marked `(today)`.
   - Under the step name, one short status: `Was: CFO` (changed and run), `Changed, not run yet`
     (amber), `Hands-on work. No AI agent.` (a reason an option is missing), or a warning from
     `meta.steps[].warn` when the choice is allowed with care.
   - A step done by an outside party is locked: a lock mark, the party's name, and the reason in
     the tooltip (`meta.steps[].locked`).
6. **Footer**, always in view. `{n} changes not run yet. About {s} seconds.` Buttons `Reset`
   (back to the "Start from" option) and `Run` (primary).

What Run does:

1. `POST /api/process/run` with the name, the start option, the changed steps and the volume.
2. The button reads `Running {runs} test runs…` with a thin progress line. The fields lock. The
   charts do not change yet. No skeletons: the old numbers stay readable.
3. The answer adds the mix to the option list of the page, selects it, and the page redraws. It
   is now in the trade-off chart, the option list, the who table, the money bars, the step
   table. `aria-live="polite"` on `RunResult` reads the three pills.
4. The hero does not change. If the mix passes both checks and beats the pick, a `YoursNote`
   appears in the hero: `Your mix "{name}" beats this pick. It saves {$} more per {unit} and
   still passes both checks. It is a quick run of {runs}.` with a link to the option list.

Rules:

- A mix is marked `Yours` everywhere: dashed tag, teal square mark. It is never marked `Pick`,
  even when it would win. A quick run of 20 must not replace a full run of 30 or more in the
  headline. The note and the copy button are how it becomes real: paste it into `twin.yaml` and
  run the report again.
- A mix at a different volume gets `at {n} a month` after its name everywhere, and its pills say
  `per {unit}` only. Its money-a-month and payback are not compared with today's, because the
  volumes differ. The option list says so: `Run at 6 a month. Today is 3.`
- The first run asks for the mistake test too (`include: ["break_even"]`), so the Mistakes
  section works at once. The volume test is slower, so the Getting busier section shows the pick
  and a link: `Your mix was a quick run. It has not been tested at other volumes yet. Test my
  mix at every volume` (a second call with `include: ["volume_sweep"]`).
- Up to 5 mixes are kept in the page (session only). The sixth asks to remove one.
- Errors: a 4xx answer with `issues[]` shows the first issue in plain words above the footer and
  marks the step row. A network or 5xx error: `The run did not finish. Nothing changed. Try
  again.` The old results stay.
- A reload drops the mixes. The note under the builder head says: `Mixes live in this tab only.
  Copy the ones you want to keep.`

## 6. Portfolio page

One page for one client across many processes. Same standard layout. Mockup:
`mockups/portfolio.html`.

Sections: Decision, Top changes, Each process, People's hours, Details.

**Hero.** Eyebrow `Recommendation · all processes · {client}`. Headline `portfolio.headline`
("Start with three changes."). Lede: `Together they save about {$} a month. Your {n} processes
cost {$} a month to run today, in people time, fees and mistakes.` Four figures: saved a month
(with `total → total after`), a year (rounded to $1,000, "if months stay like this"), months to
pay back all of them, people hours a month today. Side card "The three changes": rank, change,
process, dollars a month, payback and speed. Under the hero, a quiet `ProblemsBar` when a process
could not run: `1 of 7 processes could not run and is not in the totals. See Details`.

Headline rules: the top `totals.top_n` changes (3, or fewer if fewer exist) that pass both checks
on their own page. `Start with one change.` for one. `Keep what you do today. No change beats it
in any process.` when none.

**Cautions.** As on the process page. Python order: a process failed, a shared role is at 85% or
more, rates are guesses in most processes, one change is most of the gain.

**Top changes, "Which changes are worth the most money?"** Component `ChangeRank` (new). The best
change from each process, biggest money a month first, up to 10. Row: rank, change name, process
name, a bar on a shared scale, dollars a month. Under it pills: `$17 less per order`, `0.8 days
faster`, `0.6 more wrong in 100`, `pays back in 1.7 mo`, then `$12,000 to set up` and a link
`Open the process page`.

**Each process, "What does each process cost a month?"** Component `ProcessCostBars` (new, shares
the stack with `CostBars`). One row per process, biggest first: name (a link to its page), a sub
line `{n} a month · {$} per {unit} · {d} days`, a stacked bar by kind of cost, dollars a month.
A process that failed is a row with its plain problem and `not counted`.

**People's hours, "Where do each role's hours go?"** Component `RoleHours` (new). One row per
role, busiest first. A bar that fills to the role's busy share, stacked by process (one colour
per process, legend above), a hairline at 90%, then `264 / 300 h` and a pill `88% busy` (amber at
85% and up, `Full` at 90% and up). Roles are matched across processes by name.

**Details.** How it was added up, what could not run and why, download.

Empty and edge states:

| Case | What shows |
|---|---|
| No canvas found | `EmptyState`: `No process maps found in this folder.` Fix: `twinflow process new` |
| One process only | The page still works. Hero: `Start with one change.` A note links to the process page |
| A process has no change that passes | It is in "Each process" and "People's hours". It is not in "Top changes" |
| More than 6 processes in "People's hours" | First five get a colour. The rest fold into "Other" |

## 7. States

| State | Where | What shows |
|---|---|---|
| Loading | Live mode and workspace only | Skeleton blocks in the hero shape. The offline file has no loading state: data is inline |
| No data in the file | Offline | `This report has no data. Make it again with twinflow.` (as today) |
| Run incomplete (`about.status: "incomplete"`) | Process page | `ProblemsBar` under the hero: `{n} options could not run. See Details.` Failed options show in the option list as a greyed row with `Could not run. {problem}`. They are in no chart |
| No option beats today | Hero | `keep_today` in 4.1. Sections 2 to 8 still work: the selected option starts as the best money option, and its amber deltas say why it lost |
| Only today in the file | All | `only_today` hero. The picker is hidden. Money and Steps show today alone. Time and cost, Who, Mistakes and Getting busier show an `EmptyState` with the next command |
| Option has no helper | Mistakes | See 4.7 |
| No volume test in the file (`volume_sweep: null`) | Getting busier | `EmptyState`: `This run did not test other volumes.` Fix: `twinflow process sweep` |
| No target volume | Hero, volume | Leave out "at the 6 you want" and the `your goal` mark |
| No job value in the canvas | Money | Leave out the "You keep..." note. Everything else is cost only |
| A step was removed by the option | Money, Steps, Who | Money: the row shows only the grey tick and `removed`. Steps and Who: greyed row, `Removed` |
| Numbers are equal | Pills | `same cost`, `same speed`, `same mistakes`, in a grey pill |
| Print | All | As the standard: sticky bars unstick, buttons and the builder hide, every `<details>` opens, charts keep their size |

Rounding: dollars per {unit} to whole dollars. Dollars a year to $100. Days to one decimal, and
to whole days in sentences when 10 or more. Shares to whole percent. Mistakes per 100 to one
decimal in tables and to whole numbers in sentences.

## 8. Design system additions

All existing tokens apply. New tokens go in `web/src/decision/tokens.css` (and so into
`tokens.json`). Values, light then dark:

| Token | Light | Dark | Used for |
|---|---|---|---|
| `--tf-b-people` | `#002550` | `#e6ecf5` | cost kind: your people |
| `--tf-b-vendor` | `#b98a3a` | `#c99a4a` | cost kind: outside firms |
| `--tf-b-agent` | `#0073fe` | `#5a9cff` | cost kind: AI agent fees |
| `--tf-b-review` | `#8fbaff` | `#2f66bd` | cost kind: checking |
| `--tf-b-rework` | `#f68d2e` | `#f68d2e` | cost kind: fixing mistakes (hatched with the surface colour) |
| `--tf-b-escapes` | `#f68d2e` | `#f68d2e` | cost kind: mistakes that get through (solid) |
| `--tf-b-fixed` | `#0e7c8f` | `#22d3ee` | cost kind: monthly fees |
| `--tf-k-staff` | `#002550` | `#e6ecf5` | who: your staff, part-time |
| `--tf-k-outsourced` | `#b98a3a` | `#c99a4a` | who: outside firm |
| `--tf-k-overseas` | `#0e7c8f` | `#22d3ee` | who: overseas team |
| `--tf-k-agent` | `#0073fe` | `#5a9cff` | who: AI agent |
| `--tf-k-system` | `#2f7de8` | `#8fbaff` | who: software |
| `--tf-k-machine` | `#54585c` | `#9fb3cd` | who: machine |
| `--tf-k-outside` | `#9aa4b1` | `#6f86a8` | who: not yours (outline only) |
| `--tf-yours` | `#0e7c8f` | `#22d3ee` | a mix the reader built in live mode |

These reuse the hues of `--tf-fam-1..5` on purpose. No new hue enters the product. The
`--tf-b-review` light value is under 3:1 on white, so a review segment always sits between two
stronger segments and every stacked bar has a table next to it or behind "Show as table".

Colour is never alone: cost kinds have a legend with words and a table. Who-kinds have a shape
and a name. Options in the trade-off chart differ by shape and fill. Good and worse have words
("less", "more", "faster", "slower").

Portfolio process colours (`RoleHours`): the five `--tf-fam-*` series tokens in order, then
`--tf-today` for "Other".

Type, shape, space and motion: as the standard. One addition to motion: when a live run lands,
the new row in the option list and the new mark in the trade-off chart fade in over
`--ba-motion-micro`. Nothing else moves. `prefers-reduced-motion`: no fade.

## 9. Accessibility

Target: WCAG 2.2 AA, checked with axe in Playwright in both themes, as the standard. Specific to
these pages:

- **Charts.** `TradeoffChart`, `VolumeChart`, `RunDots`, `CostBars`, `BucketSplit`, `BusyStrip`
  and `BreakEvenBars` each sit in a `ChartFrame` with an `aria-label` that states the takeaway
  and a "Show as table" toggle. `OptionList` is the table for the trade-off chart, so that
  toggle scrolls to it.
- **Trade-off marks** are `role="button"`, `tabindex="0"`, with a label like `Standing price
  sheet: $540 per order, 54.9 days. Pick.` Enter or Space selects. Arrow keys move to the next
  mark by cost.
- **Option rows** are buttons with `aria-pressed`.
- **Sortable heads** are real `<button>`s inside `<th scope="col">`, with `aria-sort` on the
  `<th>`.
- **The picker** is a native `<select>` with a visible label.
- **Break-even tracks** are `role="img"` with the full sentence as the label. The sentence is
  also on screen.
- **The builder** is an `<aside aria-label="Try your own mix">`, not a modal. Focus moves to its
  heading when it opens and back to the button when it closes. Escape closes it. Every step
  select has a label, `Who does: {step}`. The slider has `aria-valuetext` in {units} a month. The
  result block is `aria-live="polite"`. Locked steps are plain text, not disabled controls, so a
  screen reader reads the reason.
- **Touch.** Selects and buttons are at least 36 px high in the builder and 40 px in the page.
- **Not colour alone.** See section 8.
- **Language.** `lang="en"`. Sixth-grade words. No em dashes. A real minus sign in signed
  numbers.

## 10. Component inventory

Reused from `web/src/decision/` with no change: `Page`, `Section`, `Card`, `Takeaway`, `Money`,
`Delta`, `Tag`, `Segmented`, `EmptyState`, `ChartFrame`, `Tooltip`, `useViewState`,
`DecisionHero` shell, `ConfidenceBadge`, `RunDots`, `CautionCards`, `MethodNote`, `RunFacts`,
`ProblemList`, `DownloadJson`.

New, in `web/src/process/` (props are the JSON fields named):

| Component | Section | Data it needs |
|---|---|---|
| `ScenarioPicker` | section bar | `scenarios[].{id,label,tags}`, selected id |
| `HeroFigures` | hero | pick `summary`, `vs_today`, `payback`; today `summary` |
| `ChangeCard` | hero | pick `does`, `build_cost`, `run_cost_month`, `owner`, `start_week`, `steps[].who` |
| `YoursNote` | hero, live | custom scenario, pick |
| `CostBars` | money | two scenarios' `steps[].cost`, `buckets`, `steps` meta |
| `BucketSplit` | money | two scenarios' `cost_by_bucket`, `economics` |
| `TradeoffChart` | options | `scenarios[].summary`, `tags`, `qualifies`, selected id |
| `OptionList` | options | `scenarios[].vs_today`, `payback`, `qualifies`, `verdict` |
| `StepTable` | steps | one scenario's `steps[]`, today's `steps[]`, `phases` |
| `WhoChip` | steps, who, mistakes, builder | `{resource, kind}`, `resources` |
| `WhoMatrix` | who | every scenario's `steps[].who` |
| `LoadBars` | who | selected and today `resources[]` |
| `BreakEvenBars` | mistakes | `break_even[]` for one scenario |
| `EscapeList` | mistakes | one scenario's `steps[].escaped_per_100`, `summary`, `vs_today` |
| `VolumeChart` | volume | `volume_sweep.scenarios[]` for today and selected, `economics` |
| `BusyStrip` | volume | `volume_sweep.scenarios[].points[].busy`, `breaks` |
| `AssumptionTable` | details | `assumptions` |
| `ScenarioBuilder`, `RunResult`, `StepAssignRow`, `VolumeSlider` | live | `/api/process/meta`, run response |
| `ChangeRank`, `ProcessCostBars`, `RoleHours` | portfolio | `portfolio.json` |

Chart choices (added to the table in `docs/design/DESIGN.md` 9.4):

| Question | Chart | Why this one |
|---|---|---|
| Where does one {unit}'s cost go? | Stacked bars, one per step, with a tick for the other option | Parts of a whole per step, and the tick shows the change without a second bar |
| Which option is cheaper and faster? | Scatter with a crosshair on today | Two measures, one mark each. The crosshair makes "better than today" a place |
| Who does what? | A table of chips | It is a lookup, not a quantity |
| How much room for mistakes? | A track with a mark and a zone | Shows the distance between "now" and "too many" |
| Who runs out of time? | A shaded strip per role | One row per role, one cell per volume. The orange cell is the answer |
| What does volume do? | Two small line charts | A trend over an ordered scale. Two measures, so two charts. No dual axis |

Not used, on purpose: a Sankey of cost flows, a radar of options, a swim-lane map (the canvas
viewer already is the map; this page links to it and does not redraw it), gauges for busy.

## 11. Mockups

- `mockups/process-report.html`: the static page with today and four options.
- `mockups/process-report-live.html`: the same page served, builder open, one mix already run
  and one change waiting.
- `mockups/portfolio.html`: one client, seven processes, one of them failed.

They are self-contained and need no network. Open them in a browser. The picker, the option
list, the trade-off marks, the sort heads, the Today / option switches and the theme button all
work. Run in the builder does not call anything.

To rebuild after a change: `python3 docs/design/process-report/tools/make_example.py`, then
`python3 docs/design/process-report/tools/build_mockups.py`, then
`node docs/design/process-report/tools/shoot.mjs` for the screenshots.

Known gaps in the mockups (the build must follow this file, not the mock):

- Takeaway sentences are fixed text in the mock JS. In the build they come from `takeaways` in
  the JSON.
- The hero and the side card only draw the `switch` verdict.
- The mock uses a body class to narrow the page when the builder is open. The build uses
  container queries.
- "Show as table" toggles, tooltips and the long-list folds are not in the mock.
