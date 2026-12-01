# Process twin report: build plan

For builders. Read `DESIGN.md` (what to build) and `DATA-CONTRACT.md` (what data it reads)
first. Open the three files in `mockups/` in a browser. They are the target picture, not code to
copy. The mock is plain JS with string templates. The build is React with the shared components.

Covers PLAN.md T-290 (static page), T-291 (live mode and serve), T-292 (portfolio page), and the
front-end half of T-285 (types from the schema).

Ground rules (same as `docs/design/BUILD-PLAN.md`):

- TDD. Write the failing test first, then the code.
- One small commit per task on `feat/TF-007-process-twin`. Tasks marked **[P]** can run in
  parallel with their neighbours (different files).
- Model per task: **Opus** for stateful or tricky pieces, **Sonnet** for plain components and
  wiring, **Haiku** for copy checks and docs.
- New page code lives in `web/src/process/`. Shared parts stay in `web/src/decision/`. If a part
  is useful to other views, put it in `decision/` and add it to `docs/design/DESIGN.md`
  section 9.
- All user-facing text follows the word list in `DESIGN.md` 2.2 and `docs/design/DESIGN.md` 8.5.
  Sixth-grade level, short sentences, no em dashes. Sentences that state a result come from the
  JSON. The page builds labels and number formats only.
- No new runtime dependency. Size budget for the offline file: as the race report (under 900 KB
  with fonts, plus data).

Task ids are `P-01` and up. They are local to this plan.

## What to reuse from `web/src/decision/`

| Need | Reuse | Change needed |
|---|---|---|
| Page shell, top bar, sticky section bar, scroll spy, theme, print | `Page.tsx`, `applyThemeFromUrl` | Add an optional `barEnd` slot at the right of the section bar for `ScenarioPicker` |
| Section, card, takeaway, pills, tags, segmented, empty state | `primitives.tsx` | `Tag` gets two kinds: `yours` (dashed) and `guess` (dashed). `Takeaway` takes `{lead, body, tone}` through a small `TakeawayOf` helper |
| Hero band | `hero.tsx` `DecisionHero` layout and CSS (`.tf-hero*`), `ConfidenceBadge` | The four-figure row and the side card are new (`HeroFigures`, `ChangeCard`). Do not bend `MoneyFigure` or `FloorChanges` |
| One dot per run | `RunDots.tsx` | Add a `better: "left" \| "right"` prop. Today it assumes right of zero is good. Here left of zero (cheaper) is good |
| Caution cards | `CautionCards.tsx` | Add an optional `section` link and the `info` tone. Eyebrow text becomes a prop ("Before you decide") |
| Chart width, table toggle, tooltips | `ChartFrame.tsx`, `Tooltip.tsx` | None |
| View state in the hash or query | `viewState.ts` `useViewState` | None. Keys: `with` (selected option), `show` (`today` or `sel`), `sort`, `order`, `be`, `guess` |
| Number formats | `format.ts` (`usd`, `signedUsd`, `num`, `pct`, `MINUS`) | Add to `process/words.ts`, not here: `lessMore`, `fasterSlower`, `moreFewer` |
| Details | `MethodNote.tsx`, `RunFacts.tsx`, `ProblemList.tsx`, `DownloadJson.tsx` | `RunFacts` takes a list of `{label, value}` so it can show the four process facts |
| Bars | `.tf-track`, `.tf-bar`, `.tf-val`, `.tf-pill` CSS from `decision.css` | None |
| Line charts | Recharts set-up from `GapLine.tsx` (axes, grid, direct end labels) | None |
| Fonts, tokens, base CSS | `fonts/`, `tokens.css`, `decision.css` | New tokens from `DESIGN.md` section 8 |
| Offline entry and inlining | `web/report.html`, `src/report/main.tsx`, `vite.report.config.ts`, `scripts/inline-report.mjs` | A second entry, see P-02 |
| Generated types | `scripts/gen-types.mjs`, `types-lib.mjs` | A second schema input, see P-01 |

Do not reuse: `Leaderboard` (diverging bars on one measure; `OptionList` shows three measures as
pills), `CompareTable` (two free picks; this page always compares with today), `WhatIfPanel`
(client-side math; the builder calls the engine).

## Files under `web/src/process/`

| File | Holds |
|---|---|
| `main.tsx` | Offline and served entry. Reads `#twinflow-data`, picks `ProcessView` or `PortfolioView` by `view` |
| `types.ts` | Generated from the JSON schema. Never typed by hand |
| `process.css` | Only what `decision.css` lacks: figure row, cost bars, who chips, matrix, break-even track, busy strip, builder panel, portfolio rows |
| `words.ts` | Pure: `lessMore`, `fasterSlower`, `moreFewer`, `unitWords`, `paybackWords`, `chainWords` |
| `select.ts` | Pure: `today`, `pick`, `byId`, `defaultSelected`, `rankByMoney`, `visibleOptions` (the folds for many options) |
| `layout.ts` | Pure: `spreadLabels` (trade-off labels), `niceDomain`, `shareBarWidth` |
| `ProcessView.tsx` | The page: sections in order, selected-option state, live detection |
| `ScenarioPicker.tsx` | "Compare today with" select |
| `ProcessHero.tsx` | `HeroFigures`, `ChangeCard`, `YoursNote`, and the hero for each `verdict.kind` |
| `CostBars.tsx` | Stacked bar per step with the other option's tick |
| `BucketSplit.tsx` | Two bars and the kind-of-cost table |
| `TradeoffChart.tsx` | SVG scatter with crosshair, marks, leaders, keyboard |
| `OptionList.tsx` | Ranked rows with pills and the reason line |
| `StepTable.tsx` | Sortable table with delta lines and phase bands |
| `WhoChip.tsx` | Shape plus name for a resource |
| `WhoMatrix.tsx` | Step by option table |
| `LoadBars.tsx` | Busy bars per role |
| `BreakEvenBars.tsx` | Track per helper step |
| `EscapeList.tsx` | Big pair and bars per step |
| `VolumeChart.tsx` | Recharts line, used twice |
| `BusyStrip.tsx` | Shaded cells per role and volume |
| `AssumptionTable.tsx` | Meter, groups, filter |
| `live/api.ts` | `fetchMeta`, `runMix`. Plain `fetch`, typed, no react-query |
| `live/useMixes.ts` | Custom scenarios in memory, pending changes, run state |
| `live/ScenarioBuilder.tsx` | The panel: `RunResult`, name, start-from, `VolumeSlider`, `StepAssignRow`, footer |
| `portfolio/PortfolioView.tsx` | The portfolio page |
| `portfolio/ChangeRank.tsx`, `ProcessCostBars.tsx`, `RoleHours.tsx` | Its three sections |

Tests: `web/tests/unit/process-*.test.ts(x)` and `web/tests/browser/process/*.spec.ts`.
Fixtures: the four example JSON files in this folder, copied to `web/tests/fixtures/process/` by
P-01 until real output from T-285 replaces them.

## Test approach

As `docs/design/BUILD-PLAN.md`, with these specifics:

| Layer | What it proves here |
|---|---|
| Unit (Python, with T-285) | The nine checks in `DATA-CONTRACT.md` section 4. The example file passes them today |
| Unit (TS, vitest) | `words.ts` (every sign and plural case, zero, "same"), `select.ts` (pick, default, many-option folds), `layout.ts` (labels never overlap for 2 to 15 options) |
| Component (Playwright fixtures page) | Each component renders from the example JSON, has its `aria-label`, and its table view matches its data |
| Interaction (Playwright on the built file) | Picking an option in each of the three ways changes every section. Sort. Today / option switch. Hash restore. Theme |
| Live (Playwright on `twinflow process serve`) | Meta loads, builder opens, a run adds a mix to the chart and the list, a 422 shows the issue, the page still works with the API down |
| Accessibility | axe on the process page, the page with the builder open, and the portfolio page, light and dark. Keyboard-only walk: pick an option, sort, open the builder, change a step, run, close |
| Visual | Screenshots at 1280 and 820, light and dark, compared by eye with `mockups/*.png` |
| Offline | Network blocked. No `http` URL in the built file |
| States | One fixture per row of the table in `DESIGN.md` section 7, made by editing the example JSON in the test |

## Phase A. Foundations

**P-01 Schema and types.** Sonnet. Goes with T-285.
Write `src/twinflow/process/schema/results.schema.json`, `portfolio.schema.json` and
`live.schema.json` from `DATA-CONTRACT.md`. Extend `web/scripts/gen-types.mjs` to emit
`web/src/process/types.ts`. Copy the example JSON files to `web/tests/fixtures/process/`.
Accept: the four example files validate; types generate; a vitest test fails when types are
stale; the nine contract checks pass on the example in pytest.

**P-02 Entry and offline build.** Sonnet. [P with P-01]
`web/process.html`, `web/src/process/main.tsx`, `web/vite.process.config.ts` (copy of the report
config with the new input and `dist-process/`), `inline-report.mjs --entry process` writing
`src/twinflow/process/assets/process.template.html`, npm scripts `build:process` and
`check:process`. The same template serves both views; `main.tsx` switches on `view`.
Accept: one HTML file, no network URL, under budget; renders a stub from the example with the
network blocked; CI fails when the committed template is stale.

**P-03 Tokens.** Haiku. [P]
Add the tokens in `DESIGN.md` section 8 to `web/src/decision/tokens.css` in all three theme
blocks. Run `npm run tokens`.
Accept: `tokens.json` updated; contrast test extended: every `--tf-k-*` and `--tf-b-*` mark is
3:1 on its surface except `--tf-b-review` light, `--tf-b-rework` and `--tf-b-escapes`, which are
listed as "never alone" with the reason.

**P-04 Shared part changes.** Sonnet.
The small changes in the reuse table: `Page` `barEnd` slot, `Tag` kinds, `RunDots` `better`,
`CautionCards` link and tone, `RunFacts` list form.
Accept: existing race and run view tests still pass unchanged; new props have tests.

**P-05 Pure helpers.** Sonnet. [P with P-04]
`words.ts`, `select.ts`, `layout.ts` with vitest tests first.
Accept: the cases in the test table above.

## Phase B. The first screen (T-290)

**P-06 Page shell and selected-option state.** Opus.
`ProcessView.tsx` with the eight sections as empty `Section`s, `ScenarioPicker` in the bar,
`useViewState("with")`, the `show` switch shared by Money and Steps.
Accept: the picker lists every option but today, marks the pick, restores from the hash; an
unknown id in the hash falls back to the pick.

**P-07 Hero.** Opus.
`ProcessHero.tsx`: `HeroFigures`, `ChangeCard`, confidence with `RunDots`, year line, buttons,
and the five `verdict.kind` heroes.
Accept: matches the mock at 1280 and 820; each figure handles better, worse and same; one
fixture per `verdict.kind`; container query gives the 2 by 2 figures when the hero is under
900 px wide.

**P-08 Cautions.** Haiku. [P with P-07]
Wire `CautionCards` to `cautions[]`.
Accept: 0, 1 and 3 cards lay out; links jump.

## Phase C. The sections (T-290)

All [P] with each other once P-06 lands.

**P-09 Money.** Sonnet. `CostBars`, `BucketSplit`.
Accept: bars sum to the step total; tick sits at the other option's total; order switch; fold
line counts the free steps; removed step case; table view.

**P-10 Time and cost.** Opus. `TradeoffChart`, `OptionList`.
Accept: labels never overlap (uses `spreadLabels`); marks differ by shape for each of the five
kinds; click, Enter and Space select; arrow keys move between marks; more than 8 options labels
only the five named ones; list order is money a month; failed scenario row.

**P-11 Steps.** Sonnet. `StepTable`.
Accept: default sort is share of time; each head sorts and sets `aria-sort`; "Step" returns to
process order with phase bands; delta lines only when the option is shown and the cell changed;
foot row sums.

**P-12 Who.** Sonnet. `WhoChip`, `WhoMatrix`, `LoadBars`.
Accept: "same" cells; changed cells have the edge; selected column tinted; fold at more than 6
options; a bar at 90% or more is orange and says "Full"; a helper with no limit has no bar.

**P-13 Mistakes.** Sonnet. `BreakEvenBars`, `EscapeList`.
Accept: the three statuses draw as in the design table; rows sort by least room; the section
starts on the selected option when it has a helper and says so when it does not; empty state.

**P-14 Getting busier.** Sonnet. `VolumeChart`, `BusyStrip`.
Accept: axis in real units a month; today and goal marks; "Full" cells at the limit; falls back
to the pick with a note when the selected option is not in the sweep; `volume_sweep: null`
state.

**P-15 Guesses and method.** Sonnet. `AssumptionTable`, details wiring.
Accept: filter; groups open and closed as designed and all open in print; meter count matches;
download gives the inlined JSON.

**P-16 Static page gate.** Opus.
Python `report.py` fills the template (T-290). Playwright on the built example: no console
errors, axe clean in both themes, every section renders, every state fixture renders, offline.
Screenshots compared with the mockups and the gaps listed.
Accept: T-290 acceptance in PLAN.md.

## Phase D. Live mode (T-291)

**P-17 API client and mix state.** Opus.
`live/api.ts`, `live/useMixes.ts`. Meta probe with a short timeout: any failure means static
mode with no error shown.
Accept: unit tests with a mocked `fetch`: pending changes, reset, run success adds and selects
the mix, 422 keeps state and returns the issue, network error keeps state; cap of 5 mixes.

**P-18 Builder panel.** Opus.
`ScenarioBuilder.tsx` and its parts. Focus in and out, Escape, the three row states, locked
rows, volume slider with real-unit labels, running state, `RunResult` with copy.
Accept: keyboard-only run works; `aria-live` reads the result; a hands-on step has no AI agent
choice; a locked step is text, not a control.

**P-19 Mixes in every section.** Sonnet.
`Yours` tag and mark in `OptionList`, `TradeoffChart`, `WhoMatrix`, the picker; `YoursNote` in
the hero; the volume note and "test at every volume" call; the different-volume rule.
Accept: Playwright on `twinflow process serve` with the example: run a mix, see it in the chart,
the list, the who table and the money bars; the hero headline does not change.

## Phase E. Portfolio (T-292)

**P-20 Portfolio page.** Sonnet. [P with Phase D]
`portfolio/*`. Hero, problems bar, cautions, `ChangeRank`, `ProcessCostBars`, `RoleHours`,
details.
Accept: renders the example; a failed process row shows its problem and is not in a total; the
four edge states in `DESIGN.md` section 6; axe clean; links go to each process report.

## Phase F. Copy and close

**P-21 Copy pass.** Haiku.
Read every string on the three pages against the word list. Check: no banned word, no em dash,
no bare minus in a sentence, every chart title is a question, every chart has a takeaway.
Accept: a vitest test scans the rendered example pages for the banned words in `DESIGN.md` 2.2
("Not" column).

**P-22 How-to.** Haiku. Goes with T-294.
`docs/how-to/read-the-process-report.md`: one screen per section, what to look at, what to do
next.

## Order and parallel work

```
A: (P-01 | P-02 | P-03) -> (P-04 | P-05)
B: P-06 -> (P-07 | P-08)
C: (P-09 | P-10 | P-11 | P-12 | P-13 | P-14 | P-15) -> P-16
D: P-17 -> P-18 -> P-19          (needs COMP-177 serve; until then use the two live examples)
E: P-20                          (any time after A)
F: P-21 -> P-22
```

Front-end work does not wait for the engine. Until T-282 to T-285 write real results, every
task uses the example JSON. When real output lands, swap the fixtures and expect number
changes only.

## The five tasks that matter most

1. **P-01** schema and types. The page and Python must agree before either is built.
2. **P-06** selected-option state. Every section hangs off it. Get the three ways to select and
   the hash right once.
3. **P-07** the hero. It is the first screen and the point of the brief.
4. **P-10** the trade-off chart and option list. The only place the owner sees every option, and
   where "why not the cheapest" is answered.
5. **P-18** the builder. The live demo is what a consultant will show first.

## Questions for the engine side

The design needs these from Python. Each is in `DATA-CONTRACT.md`. They are listed here because
they go past what SDD.md says today.

1. `takeaways` per scenario and the two page-level ones. Plain sentences built from the numbers.
2. `cautions` picked by the rule in `DESIGN.md` 4.2.
3. `scenarios[].does`, `owner`, `start_week` from the lever `plan` block.
4. `vs_today.sure` with one cost gap per test run (`gaps`).
5. `steps[].on_longest_chain` as a share of jobs, and `share_of_lead` that sums to 1.
6. `assumptions.rows` rolled up to one row per thing a reader would check.
7. `POST /api/process/run` takes `based_on`, `volume_x` and `include`, and returns
   `beats_pick` and `twin_yaml`.
8. `GET /api/process/meta` returns `can_use`, `warn` and `locked` per step.
