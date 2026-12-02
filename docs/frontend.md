# Front end

![Three floating glass panels showing a floor map, a band chart and bars](images/headers/frontend.webp)

A React + TypeScript + Vite app in `web/`. It has two parts. The first part is the report
pages. `twinflow` writes each one as a single HTML file that works offline. The second part
is the workspace app. It has the TWIN screens for process projects, the DECISIONS pages, and
the scenario, data, scheduling and agent screens. Both parts show the same views.

## Run the workspace app (development)

Two terminals.

**1. Start the API** (serves the data the app reads):

```bash
pip install -e ".[api]"
twinflow serve --port 8000 --workspace-root .twinflow-workspace
```

**2. Start the front end:**

```bash
cd web
npm install
npm run dev
```

Open the URL Vite prints (default `http://localhost:5173`). The dev server proxies
`/api` to `http://localhost:8000`, so both must be running. If port 8000 is taken, see
[`web/README.md`](../web/README.md).

## Build

```bash
cd web
npm run build         # tsc --noEmit && vite build, output in web/dist/
npm run build:report  # rebuilds the report template every HTML page uses
npm run preview       # serve the built dist/ locally
```

Run `npm run build:report` after you change anything in `web/src/decision/`. The template
is `src/twinflow/report/assets/report.template.html`. A test fails when the template is older
than the source.

## Report pages

Open a page in a browser. Each section answers one question. The question is the heading.

| Page | Written by | Sections, and what each answers |
|------|------------|---------------------------------|
| `race.html` | `twinflow policies race`, `twinflow improve` | **Why it wins**: where the extra money comes from, and when the pick pulls ahead of today. **All rules**: every rule side by side. **Compare two**: two rules side by side. **What if**: your own cost numbers. **Floor replay**: watch the floor run. **Details**: how this was made. |
| `report.html` | `twinflow run`, `twinflow report` | **Orders at risk**: which orders are late, and why. **Choke point**: where the line chokes. **Best fix**: which one change helps most. **Details**: run facts and problems. |
| `sweep.html` | `twinflow balance`, `twinflow optimize` | **Changes**: which change helps most. **Details**: every point tested. |
| `states.html` | `twinflow states --html`, `twinflow markov --html` | **Map**: which situations the plant lives in, and which ones cost money. **Money**: where the money goes. **Leaks**: where the plant loses money. **Details**: run facts and warnings. |
| `improve.html` | `twinflow improve` | **Proof**: can you trust the result, from a checklist of passes and fails, and how the two rules did. **Details**: run facts and problems. |
| `project.html` | `twinflow extensions check --html` | **Fix first**: problems to fix. **The twin**: what the twin holds and what things cost. **Rules**: which rules can race, and how they are scored. |

The commands and their flags are in [`docs/cli.md`](cli.md#report-pages).

## DECISIONS pages in the workspace

The workspace app has a DECISIONS area. It lists every published view in one place:

- **Rule races**: each race, with its rules and the pick.
- **Runs**: each run viewer page.
- **Sweeps**: each sweep page.
- **States**: each state map.
- **Improve**: each improve result.
- **Projects**: each project check.

A view reaches DECISIONS when it is published into a workspace folder. The folder is the
one `twinflow serve --workspace-root` reads. There are two ways to publish:

- Pass `--workspace <folder>` to `twinflow policies race`.
- Set `TWINFLOW_WORKSPACE_ROOT` to the folder. Then the run viewer, sweep, and race
  reports are published as they are written.

```bash
export TWINFLOW_WORKSPACE_ROOT=.twinflow-workspace
twinflow policies race examples/molding-press --episodes 20
twinflow serve --workspace-root .twinflow-workspace
```

## The workspace app

Start it as shown above. The left menu has three groups: TWIN, the scenario and data
screens, and DECISIONS. Three TWIN screens open from links, not from the menu. Every screen
has its own address, in the form `?page=<name>`, so you can bookmark it or send the link.

| Group | Screens |
|---|---|
| TWIN | Projects, New run, Run history, Compare |
| Reached by a link | One run, Setup editor, Client portfolio |
| Scenarios and data | Scenario library, Build a twin, Operational data, Scheduling, Action review, Agent access |
| DECISIONS | Rule races, Runs, Sweeps, States, Improve, Projects |

The TWIN screens work on process projects. [Run a process in the workspace](how-to/run-a-process-in-the-workspace.md)
walks through them in order. The routes they call are in [the REST API](api.md#process-projects-and-runs).

| Screen | Address | What it answers |
|---|---|---|
| **Projects** | `?page=projects` and `&id=<project>` | Which projects do I have, and is this one ready? Drop a folder, a zip or one file. The page lists every file, says "What do I need to fix?", and has an **Import** button. An open project shows the setup in use and **Edit the setup**. |
| **Setup editor** | `?page=setup&project=<id>` (`&view=file`) | What can I change in the setup? **Form** edits numbers. **Edit the file** edits `twin.yaml` text. Both change one draft. A table that sets numbers has **Replace**. The list "What changes in Setup 2" shows each edit. **Save as Setup 2** makes a new version. The versions list shows the changes of each one, and **Start from this one** begins a draft from it. |
| **New run** | `?page=new-run&project=<id>` | What do I want to ask? Pick a question: **When will it be done?** (forecast), **Where do time and money go?** (analysis) or **What should we change?** (improve). Pick the state, tick what-ifs (each is its own run, or stack them), and open **More settings** for test runs, seed and days. A progress bar follows the run. |
| **Run history** | `?page=history` (`&project=`, `&request=`, `&as_of=`, `&whatif=`, `&status=`, `&domain=`) | What did I run, and what did it say? One row for each run: when, the question, the setup, the what-if, and the answer in one sentence. Filters live in the address. Tick two to six rows and click **Compare**. |
| **One run** | `?page=run-result&id=<run>` | What is the answer? The run's own report page, with links to history and **New run**. |
| **Compare** | `?page=compare&ids=<a>,<b>&base=<a>` | How much better or worse is each run than the one I picked in **Compare with**? A table, bars and a sentence for each run. **Before you compare** lists runs that are not like for like, with a link that starts the run that fixes it. |
| **Client portfolio** | `?page=client&id=<client>` | Where should this client start? It adds up every process of one client. **Refresh** runs the stale, the missing or all processes. **Export HTML** saves the page. A client with no runs shows **Run all N**. |

## The process pages

A process run writes `report.html`. The workspace shows the same page. The forecast, the
portfolio and the live builder have their own pages.

| Page | Written by | Sections |
|---|---|---|
| Process report (`analysis` or `improve`) | `twinflow process run` | **Decision**, **Money**, **Time and cost**, **Steps**, **Who does it**, **Mistakes**, **Getting busier**, **Guesses and method**. The page has one selected option. It drives every section and sits in the address under `with`. In the workspace, **Time and cost** comes second. |
| Forecast | `twinflow process run --question forecast` | **Forecast** (with "Do this first"), **Orders**, **Backlog**, **Who is loaded**, **What-ifs**, **Details**. A timeline shows when each open job finishes, and a burn-down shows when the backlog clears. |
| Portfolio | `twinflow process portfolio` | **Decision**, **Top changes**, **Each process**, **People's hours**, **Details** |

How to read each one: [Read the process report](how-to/read-the-process-report.md).

### Try your own mix

The process report has a **Try your own mix** button. It opens a panel. Give the mix a name, pick
what to **Start from**, set the volume a month, and pick who does each step. Press **Run**. The
mix joins every chart. In the workspace it runs on the server (`/api/workspace/projects/{project_id}/live`).
Mixes live in that browser tab only. Copy the ones you want to keep.

## Files

- `web/src/api.ts`: the typed client for the API. See [API contract](api.md).
- `web/src/decision/`: the report views, one per page, and the shared parts they use.
  `tokens.json` holds the shared colors and fonts.
- `web/src/workspace/`: the workspace app. `WorkspaceApp.tsx` holds the menu and the routes
  (`routes.ts`). `DecisionPages.tsx` holds the DECISIONS tabs. The TWIN screens are in
  `projects/`, `setup/`, `run/`, `history/`, `compare/` and `client/`.
- `web/src/process/`: the process pages: the report (`ProcessView.tsx`), `forecast/`,
  `portfolio/` and `live/` (the builder).
- `web/src/components/`: the floor map (`FloorMap.tsx`) and its layout (`floorLayout.ts`).
