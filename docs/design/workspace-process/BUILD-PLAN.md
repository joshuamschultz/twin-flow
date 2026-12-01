# Workspace process screens: build plan

For T-310 (build the T-309 UI) and the web part of T-303. Design: `DESIGN.md`. Data:
`API-NEEDS.md`. Mock CSS to port: `mockups/src/ws.css` (mock class names; ship them with the
`ws-` and `tf-` prefixes). Every task: test first, seen failing, then code. Prettier, eslint,
tsc clean. No new libraries.

## 1. Files

### `web/src/workspace/` (screens and shell)

| File | Holds | From |
|---|---|---|
| `WorkspaceApp.tsx` (edit) | TWIN nav group; pages `projects`, `new-run`, `history`, `compare`, `run-result`; remove `experiments` from nav (keep the route as a redirect to `history`) | DESIGN 3 |
| `DecisionPages.tsx` (edit) | Project checks: `plural: "checks"`, label "Project checks" | D-187 |
| `api.ts` (edit) | `projectsApi`, `runsApi`, N-way `compare`; types from API-NEEDS B | |
| `projects/ProjectsPage.tsx` | List + open project, data loading, drop handling | 4.1 |
| `projects/ProjectList.tsx` | | |
| `projects/FolderDrop.tsx` | Folder (`webkitdirectory`, `DataTransferItem.webkitGetAsEntry`), zip, single file | |
| `projects/FileTree.tsx` | Rows, `KindTag`, `FilePreview` dialog | |
| `projects/CheckResults.tsx` | Issues, `RowPeek` | |
| `projects/ImportBar.tsx` | | |
| `projects/ThreeInputs.tsx` | | |
| `run/NewRunPage.tsx` | Form state, submit, progress | 4.2 |
| `run/RequestPicker.tsx`, `StatePicker.tsx`, `WhatIfPicker.tsx` | | |
| `run/NumberEditor.tsx` | Builds `{path, value}[]`; validation words from 422 | |
| `run/RunSettings.tsx`, `RunSummary.tsx`, `RunProgress.tsx` | | |
| `run/newRun.ts` | Pure: form state → request body; run count; time estimate | |
| `history/HistoryPage.tsx` | Filters in the URL, polling while any row runs | 4.3 |
| `history/RunFilters.tsx`, `RunTable.tsx`, `PickBar.tsx` | | |
| `compare/ComparePage.tsx` | | 4.4 |
| `compare/BaselinePicker.tsx`, `MismatchCards.tsx`, `CompareTable.tsx`, `MetricBars.tsx`, `JobGrid.tsx` | | |
| `compare/deltas.ts` | Pure: value, baseline, unit, better → pill words and tone | |
| `run/StackSwitch.tsx` | Switch, order, conflict note | 4.2, D-183a |
| `setup/SetupPage.tsx` | Draft loading and saving (debounced PUT), view switch, save | 4.6 |
| `setup/ResourceCard.tsx`, `NumberField.tsx`, `RangeField.tsx` | Fields are drawn from `SetupModel`; no field list in the web app | |
| `setup/StepRows.tsx` | | |
| `setup/ChangeList.tsx`, `SaveSetup.tsx`, `SetupVersions.tsx` | | |
| `setup/SetupFile.tsx` | Textarea + gutter + marked layer | |
| `setup/parse.ts` | Pure: "85%", "$34", "0.85" → number by unit; number → display | |
| `client/ClientPage.tsx`, `ClientHeader.tsx` | Wraps `process/portfolio` with freshness and refresh | 4.7 |
| `RunResultPage.tsx` | `RunHeader` + view from the registry by `result.request` | 4.5 |
| `RunHeader.tsx` | | |
| `KindTag.tsx` | File kinds and question tags | |
| `workspace.css` (edit) | New `ws-` rules; container queries on `.ws-content`; rail under 1100 | |

`ExperimentView.tsx` keeps drawing results for the other domains. Its list half is replaced by
`history/`. `ImportDialog.tsx` stays for capsule files.

### `web/src/process/` (views; registered in the decision-view registry, T-308)

| File | Holds | From |
|---|---|---|
| `forecast/ForecastView.tsx` | The six sections | 4.5.1 |
| `forecast/ForecastHero.tsx`, `FirstActionCard.tsx` | Uses `decision/hero`, `HeroFigures` | |
| `forecast/FinishTimeline.tsx` | Extends `decision/run/OrderRiskList` to a date axis | |
| `forecast/FinishTable.tsx` | Uses `decision/FullTable` | |
| `forecast/BurnDown.tsx` | SVG, measures container | |
| `forecast/BacklogBars.tsx`, `WhatIfCards.tsx`, `ForecastDetails.tsx` | | |
| `forecast/dates.ts` | Pure: date → axis position, tick dates, "Dec 9" formats | |
| `AnalysisView.tsx` | Composes `MoneySection`, `StepTable`, busy card, volume, `DetailsSection` in today-only mode | 4.5.2 |
| `ProcessView.tsx` (edit) | Improve view: accept `order` (Time and cost second in the workspace) and `todayOnly` | 4.5.3 |
| `select.ts`, `ctx.ts` (edit) | `todayOnly` flag hides `ScenarioPicker` and toggles | |
| `process.css` (edit) | Forecast rules | |
| `portfolio/*` (edit) | Optional `client`, `stale`, `not_run`, `run_id`; link targets passed in as props so the offline file keeps its hrefs | 4.7 |

Types: add `request`, `inputs`, `forecast` to `src/twinflow/process/schema/results.schema.json`
and regenerate with `web/scripts/gen-types.mjs`. Tokens: add the five `--tf-f-*` to
`web/src/decision/tokens.css` and re-export `tokens.json`.

## 2. Tasks, in build order

Each is one commit. `U` = unit test (vitest), `B` = browser test (Playwright).

| # | Task | Tests first |
|---|---|---|
| W1 | Tokens, `KindTag`, nav group, page routes with empty pages, rail breakpoint | U: tokens contrast; B: each route renders, nav highlights |
| W2 | `api.ts` types and clients against a mocked service (fixtures = the two example JSON files) | U: each client parses the example |
| W3 | Projects: list, head, file tree, check results with `RowPeek`, import bar states | U: issue row words, import-bar state table; B: problems state matches mock, axe clean |
| W4 | Projects: `FolderDrop` (folder, zip, single-file replace), preview | B: upload the example folder, replace one table, see `NEW` and re-check |
| W5 | New run: pickers, summary, request body (`newRun.ts`) | U: body for 1, 2, 3 ticks; forecast with no state is blocked |
| W6 | New run: `NumberEditor` and save as what-if | U: edits → `{path, value}`; 422 words show by the field |
| W7 | New run: `RunProgress` on the job path | B: run, see progress, open result |
| W8 | History: filters in URL, table, running and failed rows, pick bar | U: filter ↔ query string; B: filter by question, pick 3, go to compare |
| W9 | Compare: table, deltas, baseline switch, mismatch cards, bars, job grid | U: `deltas.ts` word table (sign, singular, date, "same"); B: 3 runs, switch baseline |
| W10 | `RunResultPage`, `RunHeader`, registry lookup by request | B: opens each of the three views |
| W11 | Forecast view: hero, cautions, timeline, table | U: `dates.ts`; hero copy by state (all on time, no due dates, not gone in window) |
| W12 | Forecast view: burn-down, backlog bars, what-if cards, details | B: no console errors, axe clean, show-as-table works |
| W13 | Analysis view and Improve order in the workspace | B: analysis has no picker; improve matches the approved report |
| W14 | Offline export of the forecast and analysis views (same registry entry) | B: exported file has no network URLs |
| W17 | Stack switch: body with `stack`, conflict note | U: `newRun.ts` with stack on; conflict words shown |
| W18 | Setup editor form: cards and fields from `SetupModel`, changed and problem states, step rows | U: `parse.ts` table; field state table; B: edit 3 numbers, see the change list, undo one |
| W19 | Setup editor: save, versions, see what changed, start from an older one, newer-setup conflict | B: save makes Setup 4; an old run still says Setup 3 |
| W20 | Setup editor file view: marks, line messages, form locked on a parse error | U: marks → rows; B: edit text, form shows it |
| W21 | Setup editor tables: replace, add, template download | B: replace the people list → draft shows the change |
| W22 | Client grouping in Projects; client page with freshness, run again, links | U: stale and not-run rows; B: open client, run the out-of-date again, totals refresh |
| W15 | End to end (T-310 acceptance): upload folder → import → run forecast, analysis, improve → history → compare 3 runs → change a number → rerun | B |
| W16 | How-to: `docs/how-to/run-a-process-in-the-workspace.md`; coverage test lists it | docs test |

W17 needs `stack` on the runs endpoint. W18 to W21 need API-NEEDS B.6. W22 needs B.7.
Depends on Python: W3 needs T-305; W5 to W7 need T-306; W8, W9 need T-307; W10 needs T-308;
W11, W12 need T-301 output in the contract shape (API-NEEDS A.2). Until then build against the
example JSON through the mocked client from W2.

## 3. Checks before calling it done

- Each screen at 1280 and 820, light and dark, against the mock PNG.
- No sideways page scroll at any width from 820 up.
- Keyboard only: drop zone, radio groups, tick boxes, pick bar, compare table scroll.
- axe clean on all five screens and the three views.
- Every sentence on screen that states a result comes from the API, not from a template in the
  page (grep the components for hard-coded result words).
