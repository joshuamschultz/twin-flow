"""Service entry points: run, check, describe and edit a process project folder (D-181, D-193).

A project folder (D-181):

```
<project>/
  twin.yaml               config: canvas ref, resources, scenarios, run settings
  process.json            canvas (or process.yaml)
  process-defaults.yaml   optional overrides
  state.yaml              state: as_of, out, down, table refs
  data/                   tables: open-jobs, labor, resources, calendar-exceptions
  whatifs/*.yaml          what-ifs
```

A run = config + state + what-if (D-179). Every run compiles the config onto the one DES
engine (`compile.py`), runs it (`simulate.py`) and writes the results contract through
`results.build_results`, plus `inputs`, `metrics`, `headline` and `level` (API-NEEDS A).
Problems raise `ProjectError` (a ValueError with `.issues`); a cancel raises
`InterruptedError`.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from twinflow.model.loader import dump_document, parse_document
from twinflow.process.canvas import Canvas, CanvasError, load_canvas
from twinflow.process.compile import CompileError
from twinflow.process.overlay import (
    TODAY,
    Overlay,
    OverlayError,
    Scenario,
    check_overlay,
    init_overlay,
    parse_overlay,
    resolve_assignments,
)
from twinflow.process.records import HELPER_KINDS, ScenarioRun, with_identity
from twinflow.process.results import build_results, results_problems, scenario_label
from twinflow.process.settings import AnalysisSettings, load_analysis_settings
from twinflow.process.simulate import RunStart, simulate
from twinflow.process.state import STATE_FILE, LoadedState, ProjectError, load_state
from twinflow.process.sweeps import RunFn, break_evens, volume_sweep
from twinflow.process.tables import TableError, read_table
from twinflow.process.whatif import Applied, WhatIf, apply_whatifs, load_whatifs, stacked

TWIN_FILE = "twin.yaml"
CANVAS_FILES = ("process.json", "process.yaml")
REQUESTS = ("forecast", "analysis", "improve")
TABLE_DIR = "data"
WHATIF_DIR = "whatifs"
TABLE_KINDS = {
    "open": "open_jobs",
    "labor": "labor",
    "resource": "resources",
    "calendar": "calendar_exceptions",
}
LIVE_MAX_RUNS = 20

Progress = Callable[[int, int], None]
Cancelled = Callable[[], bool]


def _issue(
    words: str, *, file: str | None = None, path: str | None = None, fix: str = ""
) -> dict[str, Any]:
    return {"file": file, "row": None, "column": None, "path": path, "words": words, "fix": fix}


# --- the project --------------------------------------------------------------------------------


@dataclass(frozen=True)
class Project:
    folder: Path
    canvas: Canvas
    overlay: Overlay
    settings: AnalysisSettings
    canvas_file: str
    has_twin: bool


def _canvas_file(folder: Path, raw_twin: Mapping[str, Any] | None) -> Path:
    if raw_twin and raw_twin.get("canvas"):
        return folder / str(raw_twin["canvas"])
    for name in CANVAS_FILES:
        if (folder / name).is_file():
            return folder / name
    return folder / CANVAS_FILES[0]


def load_project(folder: str | Path) -> Project:
    """Read the config of a project folder. Raises ProjectError naming every problem."""
    root = Path(folder)
    twin = root / TWIN_FILE
    raw_twin: Any = None
    if twin.is_file():
        try:
            raw_twin = parse_document(twin.read_bytes()) or {}
        except ValueError as exc:
            raise ProjectError(
                [_issue(f"twin.yaml cannot be read: {exc}", file=TWIN_FILE)]
            ) from exc
        if not isinstance(raw_twin, Mapping):
            raise ProjectError([_issue("twin.yaml must be a list of settings.", file=TWIN_FILE)])
    path = _canvas_file(root, raw_twin)
    rel = path.relative_to(root).as_posix() if path.is_relative_to(root) else path.name
    if not path.is_file():
        raise ProjectError(
            [
                _issue(
                    f"The canvas {rel} is missing.", file=rel, fix="Add process.json to the folder."
                )
            ]
        )
    try:
        canvas = load_canvas(path)
    except CanvasError as exc:
        raise ProjectError(
            [_issue(i.message, file=rel, path=i.path, fix=i.suggestion or "") for i in exc.issues]
        ) from exc
    except ValueError as exc:
        raise ProjectError([_issue(f"{rel} cannot be read: {exc}", file=rel)]) from exc
    raw = raw_twin if raw_twin is not None else init_overlay(canvas, rel, root)
    try:
        overlay = parse_overlay(raw, canvas, root)
    except OverlayError as exc:
        raise ProjectError(
            [
                _issue(i.message, file=TWIN_FILE, path=i.path, fix=i.suggestion or "")
                for i in exc.issues
            ]
        ) from exc
    return Project(root, canvas, overlay, load_analysis_settings(root), rel, raw_twin is not None)


def _resolve(folder: Path, path: Path | str) -> Path:
    p = Path(path)
    return p if p.is_absolute() else folder / p


def _whatifs(folder: Path, paths: Sequence[Path | str]) -> WhatIf | None:
    found: list[WhatIf] = []
    for p in paths:
        found += load_whatifs(_resolve(folder, p))
    return stacked(found)


# --- runs ---------------------------------------------------------------------------------------


@dataclass
class _Ticker:
    total: int
    progress: Progress | None
    done: int = 0

    def add(self, n: int = 1) -> None:
        self.done = min(self.total, self.done + n)
        if self.progress is not None:
            self.progress(self.done, self.total)


@dataclass(frozen=True)
class _Plan:
    """Everything one request runs from: config copies, state, what-if, settings."""

    project: Project
    applied: Applied
    start: RunStart
    state: LoadedState | None
    whatif: WhatIf | None
    runs: int
    seed: int
    horizon_days: float
    fit: bool = True  # size the window to the volume (analysis, improve, sweeps)


def _plan(
    folder: Path,
    *,
    state: Path | None,
    whatifs: Sequence[Path],
    runs: int,
    seed: int,
    horizon_days: float | None,
) -> _Plan:
    project = load_project(folder)
    whatif = _whatifs(folder, whatifs)
    applied = apply_whatifs(project.canvas, project.overlay, [whatif] if whatif else [])
    loaded = None
    start = RunStart()
    if state is not None:
        loaded = load_state(_resolve(folder, state), project.canvas, project.overlay)
        loaded = loaded.with_absences(applied.absences)
        start = loaded.start(applied.canvas, applied.overlay, project_dir=folder, rush=applied.rush)
    elif applied.absences:
        raise ProjectError(
            [_issue("Who is out and what is down need a state date.", fix="Pick a state file.")]
        )
    if runs < 1:
        raise ProjectError([_issue("Runs must be 1 or more.", path="settings.runs")])
    horizon = float(horizon_days if horizon_days is not None else project.overlay.horizon_days)
    return _Plan(project, applied, start, loaded, whatif, runs, seed, horizon)


def make_run_fn(
    plan: _Plan,
    *,
    cancelled: Cancelled | None = None,
    extra: Mapping[str, Scenario] | None = None,
    tick: Callable[[int], None] | None = None,
) -> RunFn:
    """A `run_fn` for `sweeps.py`: re-compiles and re-runs on the real engine (COMP-173).
    Overrides: scenario, replications, volume_x, error_rates."""

    def run(overrides: Mapping[str, Any]) -> ScenarioRun:
        sid = str(overrides.get("scenario", TODAY))
        reps = int(overrides.get("replications", plan.runs))
        overlay = plan.applied.overlay
        if extra and sid in extra:
            overlay = replace(overlay, scenarios=(*overlay.scenarios, extra[sid]))
        out = simulate(
            plan.applied.canvas,
            overlay,
            sid,
            replications=reps,
            seed=plan.seed,
            horizon_days=plan.horizon_days,
            volume_x=plan.applied.volume_x * float(overrides.get("volume_x", 1.0)),
            error_rates=overrides.get("error_rates"),
            start=plan.start,
            project_dir=plan.project.folder,
            settings=plan.project.settings,
            whatif_id=plan.whatif.id if plan.whatif else None,
            engine_changes=plan.applied.engine,
            cancelled=cancelled,
            fit_window=plan.fit,
        )
        if tick is not None:
            tick(reps)
        return replace(out, base_canvas=plan.project.canvas, facts=with_identity(out))

    return run


def project_run_fn(
    folder: str | Path, *, runs: int | None = None, seed: int | None = None
) -> RunFn:
    """A `run_fn` on a project folder with no state and no what-if."""
    root = Path(folder)
    project = load_project(root)
    plan = _plan(
        root,
        state=None,
        whatifs=(),
        runs=runs or project.overlay.replications,
        seed=project.overlay.seed if seed is None else seed,
        horizon_days=None,
    )
    return make_run_fn(plan)


def _scenario_ids(plan: _Plan, request: str) -> list[str]:
    if request != "improve":
        return [TODAY]
    return [s.id for s in plan.applied.overlay.scenarios]


def _helpers(run: ScenarioRun) -> bool:
    kinds = {getattr(run.overlay.resources.get(r or ""), "kind", "") for r in run.assign.values()}
    return bool(kinds & set(HELPER_KINDS))


def run_project(
    folder: Path,
    *,
    request: str,
    state: Path | None,
    whatifs: Sequence[Path],
    runs: int,
    seed: int,
    horizon_days: int | None = None,
    labels: Mapping[str, Any] | None = None,
    progress: Progress | None = None,
    cancelled: Cancelled | None = None,
) -> dict[str, Any]:
    """Run one request on a project folder; the results contract (D-193)."""
    if request not in REQUESTS:
        raise ProjectError(
            [_issue(f'"{request}" is not a request.', fix=f"Use one of {', '.join(REQUESTS)}.")]
        )
    if request == "forecast" and state is None:
        raise ProjectError(
            [_issue("A forecast needs a state file.", fix="Pick the state to start from.")]
        )
    root = Path(folder)
    plan = _plan(
        root, state=state, whatifs=whatifs, runs=runs, seed=seed, horizon_days=horizon_days
    )
    plan = replace(plan, fit=request != "forecast")
    settings = plan.project.settings
    ids = _scenario_ids(plan, request)
    sweep_reps = min(settings.sweep_replications, runs)
    sweep_units = 0 if request == "forecast" else sweep_reps * (len(settings.volume_xs) - 1)
    ticker = _Ticker(len(ids) * runs + sweep_units, progress)
    run_fn = make_run_fn(plan, cancelled=cancelled)
    done: list[ScenarioRun] = []
    for sid in ids:
        if cancelled is not None and cancelled():
            raise InterruptedError("The run was cancelled.")
        try:
            done.append(run_fn({"scenario": sid}))
        except CompileError as exc:
            if sid == TODAY:
                raise ProjectError([_issue(**i) for i in exc.issues]) from exc
            base = done[0]
            done.append(
                replace(
                    base,
                    scenario=plan.applied.overlay.scenario(sid),
                    problem=str(exc),
                    ops=(),
                    jobs=(),
                )
            )
        ticker.add(runs)
    from twinflow.process.analysis import analyze

    breaks = []
    sweeps = []
    try:
        analyze(done[0])
        today_ok = True
    except ValueError:
        today_ok = False  # build_results says why in plain words
    if request != "forecast" and today_ok:
        sweep_fn = make_run_fn(plan, cancelled=cancelled, tick=lambda n: ticker.add(n))
        try:
            sweeps.append(volume_sweep(sweep_fn, TODAY, replications=sweep_reps, settings=settings))
        except ValueError:
            pass  # a volume point with no finished job; the sweep is left out
    if request == "improve" and today_ok:
        stats = {}
        for r in done:
            try:
                stats[r.scenario.id] = analyze(r)
            except ValueError:
                continue
        today = stats.get(TODAY)
        be_reps = min(settings.break_even_replications, runs)
        if today is not None:
            for r in done[1:]:
                if r.scenario.id in stats and _helpers(r):
                    breaks += break_evens(run_fn, stats[r.scenario.id], today, replications=be_reps)
    doc = build_results(done, break_even=breaks, sweeps=sweeps, request=request)
    ticker.add(ticker.total)
    return _finish(doc, plan, done[0], labels, request)


# --- the run's identity and metrics -----------------------------------------------------------


def _state_inputs(plan: _Plan, project: Project) -> dict[str, Any] | None:
    st = plan.state
    if st is None:
        return None

    def label(who: str) -> str:
        for lane in project.canvas.lanes:
            if lane.id == who:
                return lane.name
        return who

    def rows(kind: str) -> list[dict[str, str]]:
        return [
            {
                "who": a.who,
                "label": label(a.who),
                "from": a.start.isoformat(),
                "to": a.end.isoformat(),
            }
            for a in st.absences
            if a.kind == kind
        ]

    out, down = rows("out"), rows("down")
    unit = project.canvas.process.unit
    words = f"{len(st.jobs)} open {unit}s."
    for a in out:
        words += f" {a['label']} is out {a['from']} to {a['to']}."
    for a in down:
        words += f" {a['label']} is down {a['from']} to {a['to']}."
    return {
        "id": st.id,
        "as_of": st.as_of.isoformat(),
        "open_jobs": len(st.jobs),
        "out": out,
        "down": down,
        "words": words,
    }


def _inputs(plan: _Plan, today: ScenarioRun, labels: Mapping[str, Any]) -> dict[str, Any]:
    digest = today.facts.config_digest or ""
    config = dict(labels.get("config") or {})
    config.setdefault("version", digest[:12])
    config.setdefault("digest", digest)
    config.setdefault("imported_at", "")
    config.setdefault("label", plan.project.canvas.process.name)
    config.setdefault("words", f"Setup {config['version']}.")
    project = labels.get("project") or {
        "id": plan.project.folder.name,
        "label": plan.project.canvas.process.name,
    }
    whatif = None
    if plan.whatif is not None:
        whatif = dict(labels.get("whatif") or {})
        whatif.setdefault("id", plan.whatif.id)
        whatif.setdefault("label", plan.whatif.label)
        whatif.setdefault("does", plan.whatif.does)
        whatif["changes"] = [dict(c) for c in plan.applied.changes]
    return {
        "project": dict(project),
        "config": config,
        "state": _state_inputs(plan, plan.project),
        "whatif": whatif,
        "settings": {"runs": plan.runs, "seed": plan.seed, "horizon_days": plan.horizon_days},
    }


def _busiest(sc: Mapping[str, Any]) -> tuple[float | None, str | None]:
    rows = [r for r in sc.get("resources") or () if isinstance(r.get("busy"), int | float)]
    if not rows:
        return None, None
    top = max(rows, key=lambda r: r["busy"])
    return round(float(top["busy"]), 3), str(top["id"])


def _model_metrics(doc: Mapping[str, Any], request: str) -> tuple[dict[str, Any], str, str]:
    scenarios = {s["id"]: s for s in doc.get("scenarios") or () if s.get("status") != "failed"}
    verdict = doc.get("verdict") or {}
    pick = verdict.get("scenario") if request == "improve" else None
    sc = scenarios.get(pick or TODAY) or scenarios.get(TODAY) or {}
    summary = sc.get("summary") or {}
    metrics: dict[str, Any] = {
        "cost_per_job": (summary.get("cost_per_job") or {}).get("mean"),
        "lead_days_p50": (summary.get("lead_days") or {}).get("p50"),
        "lead_days_p90": (summary.get("lead_days") or {}).get("p90"),
        "escapes_per_100": (summary.get("escaped_per_100") or {}).get("mean"),
        "jobs_per_month": summary.get("jobs_per_month"),
    }
    busy, lane = _busiest(sc)
    metrics["busiest_util"], metrics["busiest_lane"] = busy, lane
    if request == "improve":
        vs = sc.get("vs_today") or {}
        metrics["margin_month_vs_today"] = vs.get("margin_per_month", 0 if sc else None)
        level = (vs.get("sure") or {}).get("level") or "same"
        headline = str(verdict.get("sentence") or verdict.get("headline") or "")
    else:
        level = "same"
        unit = (doc.get("about") or {}).get("unit") or "job"
        cost, lead = metrics["cost_per_job"], metrics["lead_days_p50"]
        headline = (
            f"One {unit} costs ${cost:,.0f} and takes {lead:.0f} working days."
            if isinstance(cost, int | float) and isinstance(lead, int | float)
            else "The run did not finish any jobs."
        )
    return {k: v for k, v in metrics.items() if v is not None}, headline, level


def _forecast_metrics(doc: Mapping[str, Any]) -> tuple[dict[str, Any], str, str]:
    block = (doc.get("forecast") or {}).get("scenarios") or []
    fc = next((b for b in block if b.get("scenario") == TODAY), block[0] if block else None)
    if fc is None:
        return {}, "No open jobs to forecast.", "all_on_time"
    jobs = fc.get("jobs") or []
    with_due = [j for j in jobs if j.get("due_days") is not None]
    chance = [float(j["late_chance"]) for j in with_due if j.get("late_chance") is not None]
    unknown = len(with_due) - len(chance)  # not done in the window: cannot say on time
    late = sum(1 for c in chance if c >= 0.5)
    risk = sum(1 for c in chance if 0.2 <= c < 0.5) + unknown
    of = len(with_due)
    on_time = len(chance) - sum(chance)
    clear = fc.get("queue_clear") or {}
    backlog = fc.get("backlog") or []
    metrics: dict[str, Any] = {
        "on_time_count": int(on_time + 0.5),
        "on_time_of": of,
        "on_time_pct": round(on_time / of, 3) if of else None,
        "likely_late": late,
        "at_risk": risk,
        "clears_days": clear.get("p50_days"),
        "clears_days_p90": clear.get("p90_days"),
        "clears_date": clear.get("p50_date"),
        "clears_date_p90": clear.get("p90_date"),
    }
    if backlog:
        top = max(backlog, key=lambda b: b.get("hours", 0))
        metrics["busiest_lane"] = top["resource"]
    level = (
        "all_on_time"
        if late == 0 and risk == 0
        else "many_late"
        if late * 2 > of
        else "most_on_time"
    )
    return {k: v for k, v in metrics.items() if v is not None}, str(fc.get("headline") or ""), level


def canvas_lead(canvas: Canvas) -> tuple[float, list[str]]:
    """The canvas's own lead time (process.js math, triangular means): the slowest path
    through every step, whatever its share. Returns the days and the steps on that path
    that only some jobs take (share under 1)."""
    hpd = canvas.economics.hours_per_day
    finish: dict[str, float] = {}
    before: dict[str, str | None] = {}
    for s in canvas.steps:  # canvas order puts a step after the steps it follows
        q = s.rework_chance
        work = s.touch.mean + q * s.rework.mean + s.changeover.mean / max(s.batch, 1e-9)
        days = s.wait.mean + q * s.rework_wait.mean + s.elapsed.mean + work / s.people / hpd
        prior = max(s.after, key=lambda a: finish.get(a, 0.0), default=None)
        before[s.id] = prior
        finish[s.id] = finish.get(prior, 0.0) + days if prior else days
    if not finish:
        return 0.0, []
    end: str | None = max(finish, key=lambda k: finish[k])
    lead = finish[end] if end else 0.0
    rare = []
    while end is not None:
        step = canvas.step(end)
        if step.share is not None and step.share < 1:
            rare.append(end)
        end = before.get(end)
    return lead, list(reversed(rare))


def _lead_note(canvas: Canvas, doc: Mapping[str, Any]) -> str | None:
    days, rare = canvas_lead(canvas)
    twin = (doc.get("metrics") or {}).get("lead_days_p50")
    if not rare or not isinstance(twin, int | float):
        return None
    names = [canvas.step(s).name for s in rare[:3]]
    return (
        f"The canvas lead time ({days:,.0f} working days) is the slowest path, through steps "
        f"only some jobs take ({'; '.join(names)}). Most jobs skip them, so the twin's typical "
        f"job ({twin:,.0f} days) can be faster."
    )


def capacity_check(
    canvas: Canvas, overlay: Overlay, volume_x: float, near: float
) -> list[dict[str, Any]]:
    """Per in-house role: hours a week the canvas says this work needs (touch, changeover,
    rework, `with` hours, share, quotes / win rate) against the hours the role has for it.
    A load at or over 1 means work piles up whatever the twin does."""
    econ = canvas.economics
    win = econ.win_rate if econ.win_rate and econ.win_rate < 1 else 1.0
    weeks_per_month = econ.workdays_per_month / 5
    need: dict[str, float] = {}
    for s in canvas.steps:
        times = (1 / win if s.per_quote else 1.0) * (1.0 if s.share is None else s.share)
        hours = (
            s.touch.mean + s.changeover.mean / max(s.batch, 1e-9) + s.rework_chance * s.rework.mean
        )
        need[s.lane] = need.get(s.lane, 0.0) + hours * times
        for helper, extra in s.with_hours.items():
            need[helper] = need.get(helper, 0.0) + extra.mean * times
    rows = []
    for lane in canvas.internal_lanes:
        r = overlay.resources.get(lane.id)
        people = float(getattr(r, "people", lane.people) or 0)
        per_week = float(getattr(r, "hours_per_week", lane.hours_per_week) or 0)
        share = float(getattr(r, "available", lane.available) or 0)
        has = people * per_week * share
        needed = need.get(lane.id, 0.0) * econ.jobs_per_month * volume_x / weeks_per_month
        load = needed / has if has else None
        status = "over" if load is None or load >= 1 else "near" if load >= near else "ok"
        if needed <= 0:
            status = "ok"
        if status == "over":
            words = (
                f"{lane.name} needs {needed:,.1f} hours a week for this work "
                f"but has {has:,.1f}; work piles up."
            )
        else:
            words = f"{lane.name} needs {needed:,.1f} of {has:,.1f} hours a week for this work."
        rows.append(
            {
                "lane": lane.id,
                "label": lane.name,
                "needed_hours_week": round(needed, 2),
                "available_hours_week": round(has, 2),
                "load": None if load is None else round(load, 3),
                "status": status,
                "words": words,
            }
        )
    return rows


def _finish(
    doc: dict[str, Any],
    plan: _Plan,
    today: ScenarioRun,
    labels: Mapping[str, Any] | None,
    request: str,
) -> dict[str, Any]:
    if request == "forecast":
        metrics, headline, level = _forecast_metrics(doc)
    else:
        metrics, headline, level = _model_metrics(doc, request)
    doc["request"] = request
    doc["inputs"] = _inputs(plan, today, labels or {})
    doc["metrics"] = metrics
    capacity = capacity_check(
        plan.applied.canvas,
        plan.applied.overlay,
        plan.applied.volume_x,
        plan.project.settings.near_full,
    )
    over = sorted(
        (r for r in capacity if r["status"] == "over"),
        key=lambda r: -(r["load"] if r["load"] is not None else float("inf")),
    )
    if over:
        headline = over[0]["words"]
        doc["warnings"] = [r["words"] for r in over] + list(doc.get("warnings") or [])
    doc["capacity_check"] = capacity
    note = _lead_note(plan.applied.canvas, {"metrics": metrics}) if request != "forecast" else None
    if note:
        doc["warnings"] = list(doc.get("warnings") or []) + [note]
    doc["headline"] = headline
    doc["level"] = level
    if request != "forecast":
        doc.pop("forecast", None) if request == "analysis" else None
    problems = results_problems(doc)
    if problems:
        doc.setdefault("warnings", [])
        doc["warnings"] = list(doc["warnings"]) + [f"Contract check: {p}" for p in problems[:5]]
    return doc


# --- check, describe, edit ---------------------------------------------------------------------


def _level(issue: Mapping[str, Any], level: str = "problem") -> dict[str, Any]:
    return {"level": level, **{k: v for k, v in issue.items() if v is not None}}


def _table_kind(name: str) -> str | None:
    for key, kind in TABLE_KINDS.items():
        if key in name.lower():
            return kind
    return None


def _file_facts(folder: Path, project: Project | None) -> dict[str, str]:
    facts: dict[str, str] = {}
    for p in sorted(folder.rglob("*")):
        if not p.is_file() or p.is_symlink():
            continue
        rel = p.relative_to(folder).as_posix()
        if rel.startswith("runs/") or rel.startswith("twin/"):
            continue
        text = ""
        if project is not None and rel == project.canvas_file:
            text = f"{len(project.canvas.steps)} steps · {len(project.canvas.lanes)} lanes"
        elif rel == TWIN_FILE and project is not None:
            n = len(project.overlay.resources)
            text = f"{n} roles and helpers · {len(project.overlay.scenarios)} options"
        elif p.suffix in (".csv", ".json", ".xlsx") and rel.startswith(TABLE_DIR + "/"):
            kind = _table_kind(p.name)
            try:
                rows = read_table(p, kind) if kind else []
                text = f"{len(rows)} rows"
            except (TableError, OSError, ValueError):
                text = "Cannot be read"
        elif p.name.startswith("state") and p.suffix in (".yaml", ".yml"):
            raw = _yaml(p)
            text = (
                f"As of {raw.get('as_of')}"
                if isinstance(raw, Mapping) and raw.get("as_of")
                else "No as_of date"
            )
        facts[rel] = text
    return facts


def _yaml(path: Path) -> Any:
    try:
        return parse_document(path.read_bytes())
    except (OSError, ValueError):
        return None


def _whatif_rows(folder: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    rows: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    for p in sorted((folder / WHATIF_DIR).glob("*.y*ml")) if (folder / WHATIF_DIR).is_dir() else []:
        rel = p.relative_to(folder).as_posix()
        try:
            for w in load_whatifs(p):
                rows.append(
                    {"id": w.id, "label": w.label, "does": w.does, "kind": w.kind, "file": rel}
                )
        except ProjectError as exc:
            issues += [_level({**i, "file": rel}) for i in exc.issues]
    return rows, issues


def _key_numbers(project: Project) -> list[dict[str, Any]]:
    """About ten key numbers: people and rate per in-house role, right-first-time where
    there is rework, error rate per helper, touch of the three costliest steps."""
    people: list[dict[str, Any]] = []
    rates: list[dict[str, Any]] = []
    for lane in project.canvas.internal_lanes:
        guess = bool(lane.extra.get("assumed"))
        people.append(
            _kn(f"lanes[{lane.id}].people", lane.name, "People", lane.people, "people", True, guess)
        )
        rates.append(
            _kn(
                f"lanes[{lane.id}].rate",
                lane.name,
                "Cost per hour",
                lane.rate,
                "dollars",
                True,
                guess,
            )
        )
    mistakes = [
        _kn(f"steps[{s.id}].fpy", s.name, "Right the first time", s.fpy, "share", True, False, 0, 1)
        for s in project.canvas.steps
        if s.fpy is not None
    ]
    for rid, r in project.overlay.resources.items():
        rate = getattr(r, "error_rate", None)
        if r.kind in HELPER_KINDS + ("system",) and isinstance(rate, int | float):
            mistakes.append(
                _kn(
                    f"resources[{rid}].error_rate",
                    rid,
                    "Mistakes",
                    rate,
                    "share",
                    True,
                    r.assumed,
                    0,
                    1,
                )
            )
    lane_rate = {lane.id: lane.rate for lane in project.canvas.lanes}
    costly = sorted(project.canvas.steps, key=lambda s: -s.touch.mean * lane_rate.get(s.lane, 0))
    times = [
        _kn(
            f"steps[{s.id}].touch",
            s.name,
            "Hands-on hours",
            [s.touch.low, s.touch.likely, s.touch.high],
            "hours",
            i < 3,
            False,
        )
        for i, s in enumerate(costly)
        if s.touch.high > 0
    ]
    groups = [("People", people), ("Pay rates", rates), ("Mistakes", mistakes), ("Times", times)]
    return [{"group": g, "rows": rows} for g, rows in groups if rows]


def _kn(
    path: str,
    label: str,
    what: str,
    value: Any,
    unit: str,
    key: bool,
    guess: bool,
    low: float | None = None,
    high: float | None = None,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "path": path,
        "label": label,
        "what": what,
        "value": value,
        "unit": unit,
        "key": key,
    }
    if guess:
        out["guess"] = True
    if low is not None:
        out["min"], out["max"] = low, high
    return out


def _process_type(project: Project) -> str:
    kind = project.canvas.process.extra.get("process_type") or project.canvas.extra.get(
        "process_type"
    )
    if isinstance(kind, str) and kind:
        return kind
    if any(r.kind == "machine" for r in project.overlay.resources.values()):
        return "Floor"
    return "Office"


def _client(project: Project) -> dict[str, str] | None:
    label = project.canvas.extra.get("client")
    if not isinstance(label, str) or not label.strip():
        return None
    return {"id": "-".join(label.lower().split()), "label": label.strip()}


def check_project(folder: Path) -> dict[str, Any]:
    """Validate a project folder; facts, key numbers and what-ifs for the projects page."""
    root = Path(folder)
    issues: list[dict[str, Any]] = []
    project: Project | None = None
    try:
        project = load_project(root)
    except ProjectError as exc:
        issues += [_level(i) for i in exc.issues]
    if project is not None:
        raw_twin = _yaml(root / TWIN_FILE) if project.has_twin else None
        found = (
            check_overlay(raw_twin, project.canvas, root)
            if isinstance(raw_twin, Mapping)
            else [
                i
                for sc in project.overlay.scenarios
                for i in resolve_assignments(project.canvas, project.overlay, sc.id)[1]
            ]
        )
        for i in found:
            if i.severity == "warning":
                issue = _issue(i.message, file=TWIN_FILE, path=i.path, fix=i.suggestion or "")
                issues.append(_level(issue, "warning"))
        for rid, r in project.overlay.resources.items():
            if r.assumed:
                issues.append(
                    _level(
                        _issue(
                            f"The numbers for {rid} are guesses.",
                            file=TWIN_FILE,
                            path=f"resources.{rid}",
                            fix="You can run now. Check the numbers when you can.",
                        ),
                        "warning",
                    )
                )
        state = root / STATE_FILE
        if state.is_file():
            try:
                load_state(state, project.canvas, project.overlay)
            except ProjectError as exc:
                issues += [_level(i) for i in exc.issues]
    whatifs, problems = _whatif_rows(root)
    issues += problems
    unit = project.canvas.process.unit if project else "job"
    return {
        "process_type": _process_type(project) if project else "Process",
        "unit": unit,
        "units": unit + "s",
        "client": _client(project) if project else None,
        "issues": issues,
        "file_facts": _file_facts(root, project),
        "key_numbers": _key_numbers(project) if project else [],
        "whatifs": whatifs,
        "suggested": {
            "runs": project.overlay.replications if project else 30,
            "seed": project.overlay.seed if project else 7,
            "horizon_days": int(project.overlay.horizon_days) if project else 60,
            "seconds_per_run": 1,
        },
    }


_FIELD_LABELS: dict[str, tuple[str, str]] = {
    "people": ("People", "people"),
    "hours_per_week": ("Hours a week, each", "hours"),
    "available": ("Share of the week on this work", "share"),
    "rate": ("Cost per hour", "dollars"),
    "days_per_week": ("Days a week", "count"),
    "count": ("How many", "count"),
    "price_per_hour": ("Price per hour", "dollars"),
    "price_per_job": ("Price per job", "dollars"),
    "turnaround": ("Turnaround", "days"),
    "error_rate": ("Mistakes", "share"),
    "handoff_hours": ("Hand-off hours", "hours"),
    "tz_offset_hours": ("Hours ahead", "hours"),
    "question_rate": ("Share with a question", "share"),
    "cost_per_run": ("Cost per run", "dollars"),
    "platform_month": ("Cost a month", "dollars"),
    "run_minutes": ("Minutes per run", "minutes"),
    "run_seconds": ("Seconds per run", "seconds"),
    "concurrency": ("Runs at once", "count"),
    "exception_rate": ("Share sent to a person", "share"),
    "catch_rate": ("Share of mistakes caught", "share"),
    "review_hours": ("Review hours", "hours"),
}


def _fields(prefix: str, values: Mapping[str, Any], guess: bool) -> list[dict[str, Any]]:
    out = []
    for name, (label, unit) in _FIELD_LABELS.items():
        if name not in values or values[name] is None:
            continue
        value = values[name]
        if hasattr(value, "likely"):
            value = [value.low, value.likely, value.high]
        field: dict[str, Any] = {
            "path": f"{prefix}.{name}",
            "label": label,
            "value": value,
            "unit": unit,
        }
        if unit == "share":
            field["min"], field["max"] = 0, 1
        if guess:
            field["guess"] = True
        out.append(field)
    return out


def describe_setup(folder: Path) -> dict[str, Any]:
    """The setup editor model (API-NEEDS B.6): roles, machines, helpers, steps, settings."""
    root = Path(folder)
    try:
        project = load_project(root)
    except ProjectError as exc:
        return {
            "groups": [],
            "steps": [],
            "settings": [],
            "tables": [],
            "issues": [_level(i) for i in exc.issues],
        }
    canvas, overlay = project.canvas, project.overlay
    assign, _ = resolve_assignments(canvas, overlay, TODAY)
    used: dict[str, int] = {}
    for rid in assign.values():
        if rid:
            used[rid] = used.get(rid, 0) + 1
    groups: dict[str, list[dict[str, Any]]] = {"roles": [], "machines": [], "helpers": []}
    lanes = {lane.id: lane for lane in canvas.lanes}
    for rid, r in overlay.resources.items():
        group = (
            "roles"
            if r.kind in ("staff", "part_time")
            else "machines"
            if r.kind == "machine"
            else "helpers"
        )
        prefix = f"lanes[{rid}]" if rid in lanes and r.kind == "staff" else f"resources[{rid}]"
        values = {f: getattr(r, f, None) for f in _FIELD_LABELS}
        guess = r.assumed or bool(lanes[rid].extra.get("assumed")) if rid in lanes else r.assumed
        n = used.get(rid, 0)
        groups[group].append(
            {
                "id": rid,
                "label": lanes[rid].name if rid in lanes else rid,
                "kind": r.kind,
                "used_by": f"Does {n} step{'s' if n != 1 else ''}",
                "fields": _fields(prefix, values, guess),
            }
        )
    labels = {"roles": "People", "machines": "Machines", "helpers": "Helpers"}
    adds = {
        "roles": ["staff", "part_time"],
        "machines": ["machine"],
        "helpers": ["outsourced", "overseas", "agent", "system"],
    }
    steps = []
    for s in canvas.steps:
        rid = assign.get(s.id)
        found = overlay.resources.get(rid or "")
        who = rid if rid else s.lane
        can_use = (
            []
            if rid is None
            else [
                {"id": x, "label": lanes[x].name if x in lanes else x, "kind": y.kind}
                for x, y in overlay.resources.items()
                if not (y.kind == "agent" and s.work == "hands")
            ]
        )
        row: dict[str, Any] = {
            "id": s.id,
            "label": s.name,
            "who": lanes[who].name if who in lanes else who,
            "who_kind": found.kind if found is not None else "outside",
            "can_use": can_use,
            "touch": [s.touch.low, s.touch.likely, s.touch.high],
            "wait_days": s.wait.likely,
            "fpy": 1.0 if s.fpy is None else s.fpy,
        }
        if rid is None:
            row["locked"] = "Someone outside does this step."
        if s.with_hours:
            row["with"] = ", ".join(s.with_hours)
        if s.batch != 1:
            row["batch"] = s.batch
        steps.append(row)
    settings = [
        {
            "path": "settings.runs",
            "label": "Test runs",
            "value": overlay.replications,
            "unit": "count",
            "min": 1,
        },
        {"path": "settings.seed", "label": "Seed", "value": overlay.seed, "unit": "count"},
        {
            "path": "settings.horizon_days",
            "label": "Look-ahead",
            "value": overlay.horizon_days,
            "unit": "days",
            "min": 1,
        },
        {
            "path": "settings.escape_cost",
            "label": "Cost of a mistake that gets out",
            "value": overlay.escape_cost,
            "unit": "dollars",
            "min": 0,
        },
    ]
    tables = []
    data = root / TABLE_DIR
    for p in sorted(data.iterdir()) if data.is_dir() else []:
        kind = _table_kind(p.name)
        if kind:
            facts = _file_facts(root, project).get(p.relative_to(root).as_posix(), "")
            tables.append(
                {
                    "path": p.relative_to(root).as_posix(),
                    "table": kind,
                    "feeds": "state" if kind in ("open_jobs", "calendar_exceptions") else "setup",
                    "facts": facts,
                }
            )
    return {
        "groups": [
            {"id": g, "label": labels[g], "can_add": adds[g], "items": items}
            for g, items in groups.items()
        ],
        "steps": steps,
        "settings": settings,
        "tables": tables,
        "issues": [],
    }


# --- editing YAML with comments kept -----------------------------------------------------------

_SETTING_KEYS = {
    "runs": "replications",
    "seed": "seed",
    "horizon_days": "horizon_days",
    "escape_cost": "escape_cost",
    "warmup_days": "warmup_days",
}
_PATH = re.compile(r"^(?P<group>[a-z_]+)\[(?P<id>[^\]]+)\]\.(?P<field>[a-z_]+)$")


def _flow_map(value: Mapping[str, Any]) -> str:
    parts = [
        f"{k}: {_flow_map(v) if isinstance(v, Mapping) else _scalar_text(v)}"
        for k, v in value.items()
    ]
    return "{" + ", ".join(parts) + "}"


def _scalar_text(value: Any) -> str:
    if isinstance(value, list):
        return json.dumps(value)
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return repr(int(value)) if float(value).is_integer() else repr(float(value))
    text = dump_document(value).strip()
    return text.removesuffix("...").strip() if "\n" in text else text


def set_top_key(text: str, key: str, value: Any) -> str:
    """Set a top-level `key: value` line, keeping its comment; add the line when missing."""
    pattern = re.compile(rf"^{re.escape(key)}:[ \t]*([^#\n]*?)([ \t]*#.*)?$", re.M)
    line = f"{key}: {_scalar_text(value)}"
    if pattern.search(text):
        return pattern.sub(lambda m: line + (m.group(2) or ""), text, count=1)
    return line + "\n" + text


def set_resource_field(text: str, rid: str, field: str, value: Any, kind: str = "staff") -> str:
    """Set `resources.<rid>.<field>` in twin.yaml text. Flow and block entries both work;
    comments and the order of keys stay."""
    lines = text.splitlines(keepends=True)
    start = next((i for i, ln in enumerate(lines) if re.match(r"^resources:", ln)), None)
    if start is None:
        return (
            text.rstrip("\n")
            + f"\nresources:\n  {rid}: {{kind: {kind}, {field}: {_scalar_text(value)}}}\n"
        )
    if re.match(r"^resources:\s*\{\s*\}", lines[start]):
        lines[start] = "resources:\n"
    end = next((i for i in range(start + 1, len(lines)) if re.match(r"^\S", lines[i])), len(lines))
    for i in range(start + 1, end):
        m = re.match(rf"^(\s+){re.escape(rid)}:(.*?)(\s*#.*)?$", lines[i].rstrip("\n"))
        if not m:
            continue
        indent, body, comment = m.group(1), m.group(2).strip(), m.group(3) or ""
        if body.startswith("{"):
            parsed = parse_document(body.encode())
            entry = dict(parsed) if isinstance(parsed, Mapping) else {}
            entry[field] = value
            lines[i] = f"{indent}{rid}: {_flow_map(entry)}{comment}\n"
            return "".join(lines)
        inner = indent + "  "
        j = i + 1
        while j < end and (lines[j].startswith(inner) or not lines[j].strip()):
            fm = re.match(
                rf"^{inner}{re.escape(field)}:[ \t]*([^#\n]*?)([ \t]*#.*)?$", lines[j].rstrip("\n")
            )
            if fm:
                lines[j] = f"{inner}{field}: {_scalar_text(value)}{fm.group(2) or ''}\n"
                return "".join(lines)
            j += 1
        lines.insert(i + 1, f"{inner}{field}: {_scalar_text(value)}\n")
        return "".join(lines)
    lines.insert(end, f"  {rid}: {{kind: {kind}, {field}: {_scalar_text(value)}}}\n")
    return "".join(lines)


def _setup_issue(
    change: Mapping[str, Any], words: str, fix: str = "", file: str = TWIN_FILE
) -> dict[str, Any]:
    return {
        "level": "problem",
        "group": "Setup",
        "file": file,
        "line": 1,
        "path": str(change.get("path", "")),
        "words": words,
        "fix": fix,
    }


def _line_of(text: str, needle: str) -> int:
    for n, line in enumerate(text.splitlines(), start=1):
        if needle in line:
            return n
    return 1


def apply_setup_changes(folder: Path, changes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Write setup edits in process words to twin.yaml (lanes, resources, settings) and the
    canvas (steps). Comments and key order stay. Bad values are not written; each comes back
    as an issue. Returns the issues (empty when all went in)."""
    root = Path(folder)
    try:
        project = load_project(root)
    except ProjectError as exc:
        return [
            {
                "level": "problem",
                "group": "Setup",
                "file": i.get("file") or TWIN_FILE,
                "line": 1,
                "path": i.get("path") or "",
                "words": i["words"],
                "fix": i.get("fix") or "",
            }
            for i in exc.issues
        ]
    twin_path = root / TWIN_FILE
    twin = twin_path.read_text(encoding="utf-8") if twin_path.is_file() else ""
    if not twin:
        from twinflow.process.overlay import overlay_text

        twin = overlay_text(init_overlay(project.canvas, project.canvas_file, root))
    canvas_path = root / project.canvas_file
    canvas_raw = (
        json.loads(canvas_path.read_text(encoding="utf-8"))
        if canvas_path.suffix == ".json"
        else None
    )
    issues: list[dict[str, Any]] = []
    canvas_changed = False
    for change in changes:
        path, value = str(change.get("path", "")), change.get("value")
        if path.startswith("settings."):
            key = _SETTING_KEYS.get(path.split(".", 1)[1])
            if key is None or not isinstance(value, int | float) or value < 0:
                issues.append(
                    _setup_issue(change, f"{path} cannot be {value!r}.", "Type a number.")
                )
                continue
            twin = set_top_key(twin, key, value)
            continue
        try:
            apply_whatifs(
                project.canvas,
                project.overlay,
                [WhatIf("edit", "edit", changes=(_change(path, value),))],
            )
        except ProjectError as exc:
            i = exc.issues[0]
            issues.append(_setup_issue(change, i["words"], i.get("fix") or ""))
            continue
        m = _PATH.match(path)
        if m is None:
            issues.append(_setup_issue(change, f'"{path}" is not a setup number.'))
            continue
        group, item, field = m["group"], m["id"], m["field"]
        if group in ("lanes", "resources"):
            kind = getattr(project.overlay.resources.get(item), "kind", "staff")
            twin = set_resource_field(twin, item, field, value, kind)
        elif group == "steps" and canvas_raw is not None:
            for step in canvas_raw.get("steps", []):
                if step.get("id") == item:
                    step[field] = value
                    canvas_changed = True
        else:
            issues.append(_setup_issue(change, f"{path} cannot be changed here.", "Edit the file."))
    # check the result before writing anything
    try:
        parsed_twin = parse_document(twin.encode())
        raw: Mapping[str, Any] = parsed_twin if isinstance(parsed_twin, Mapping) else {}
        canvas = project.canvas
        if canvas_changed and canvas_raw is not None:
            from twinflow.process.canvas import parse_canvas

            canvas = parse_canvas(canvas_raw)
        parse_overlay(raw, canvas, root)
    except (OverlayError, CanvasError, ValueError) as exc:
        found = getattr(exc, "issues", None) or [type("I", (), {"message": str(exc), "path": ""})()]
        return issues + [
            _setup_issue(
                {"path": getattr(i, "path", "")},
                getattr(i, "message", str(i)),
                "Undo the last change.",
                TWIN_FILE,
            )
            for i in found
        ]
    twin_path.write_text(twin, encoding="utf-8")
    if canvas_changed and canvas_raw is not None:
        canvas_path.write_text(
            json.dumps(canvas_raw, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    for issue in issues:
        m = _PATH.match(issue["path"])
        if m:
            issue["line"] = _line_of(twin, f"{m['id']}:")
    return issues


def _change(path: str, value: Any) -> Any:
    from twinflow.process.whatif import Change

    return Change(path, value)


# --- live builder (DATA-CONTRACT 2.1, 2.2) ------------------------------------------------------


def live_meta(folder: Path) -> dict[str, Any]:
    root = Path(folder)
    project = load_project(root)
    canvas, overlay = project.canvas, project.overlay
    assign, _ = resolve_assignments(canvas, overlay, TODAY)
    xs = project.settings.volume_xs
    steps = []
    for s in canvas.steps:
        rid = assign.get(s.id)
        if rid is None:
            steps.append(
                {"id": s.id, "can_use": [], "warn": {}, "locked": "Someone outside does this step."}
            )
            continue
        can_use = [rid]
        warn: dict[str, str] = {}
        for x, r in overlay.resources.items():
            if x == rid or (r.kind == "agent" and s.work == "hands"):
                continue
            can_use.append(x)
            if r.kind == "agent" and s.work == "mixed":
                warn[x] = "This step is part thinking, part hands. Check the AI's work."
        row: dict[str, Any] = {"id": s.id, "can_use": can_use, "warn": warn, "locked": None}
        steps.append(row)
    return {
        "live": True,
        "max_runs": LIVE_MAX_RUNS,
        "typical_seconds": 6,
        "volume": {
            "min_x": min(xs),
            "max_x": max(xs),
            "step_x": 0.25,
            "jobs_per_month": canvas.economics.jobs_per_month,
        },
        "start_from": [
            {"id": sc.id, "label": sc.name or (TODAY.capitalize() if sc.id == TODAY else sc.id)}
            for sc in overlay.scenarios
        ],
        "steps": steps,
    }


def live_run(
    folder: Path,
    request: dict[str, Any],
    *,
    runs: int,
    seed: int,
    cancelled: Cancelled | None = None,
) -> dict[str, Any]:
    """One custom mix against today (DATA-CONTRACT 2.2). Raises ProjectError (422 issues)."""
    began = time.monotonic()
    root = Path(folder)
    runs = max(1, min(int(runs), LIVE_MAX_RUNS))
    plan = _plan(root, state=None, whatifs=(), runs=runs, seed=seed, horizon_days=None)
    overlay = plan.applied.overlay
    based_on = str(request.get("based_on") or TODAY)
    try:
        base = overlay.scenario(based_on)
    except KeyError:
        raise ProjectError([_issue(f'"{based_on}" is not a scenario.', path="based_on")]) from None
    n = 1 + sum(1 for s in overlay.scenarios if s.id.startswith("custom-"))
    assign = {**base.assign, **{str(k): str(v) for k, v in (request.get("assign") or {}).items()}}
    custom = Scenario(
        id=f"custom-{n}",
        name=str(request.get("label") or f"Your mix {n}"),
        levers=base.levers,
        assign=assign,
        economics=base.economics,
        extra={"based_on": based_on},
        path=f"$.scenarios[{len(overlay.scenarios)}]",
    )
    with_custom = replace(overlay, scenarios=(*overlay.scenarios, custom))
    issues = [
        i
        for i in resolve_assignments(plan.applied.canvas, with_custom, custom.id)[1]
        if i.severity == "error"
    ]
    if issues:
        raise ProjectError(
            [
                {"path": i.path, "step": i.path.rsplit(".", 1)[-1], "words": i.message}
                for i in issues
            ]
        )
    volume = float(request.get("volume_x") or 1.0)
    plan = replace(plan, applied=replace(plan.applied, overlay=with_custom))
    run_fn = make_run_fn(plan, cancelled=cancelled)
    today = run_fn({"scenario": TODAY, "volume_x": volume})
    mine = run_fn({"scenario": custom.id, "volume_x": volume})
    include = set(request.get("include") or ())
    breaks = []
    sweep = None
    from twinflow.process.analysis import analyze

    if "break_even" in include and _helpers(mine):
        breaks = break_evens(
            run_fn,
            analyze(mine),
            analyze(today),
            replications=min(runs, plan.project.settings.break_even_replications),
        )
    if "volume_sweep" in include:
        sweep = volume_sweep(
            run_fn,
            custom.id,
            replications=min(runs, plan.project.settings.sweep_replications),
            settings=plan.project.settings,
        )
    doc = build_results(
        [today, mine], break_even=breaks, sweeps=[sweep] if sweep else [], request="improve"
    )
    scenario = next(s for s in doc["scenarios"] if s["id"] == custom.id)
    scenario["kind"] = "custom"
    scenario["tags"] = ["yours"]
    scenario["based_on"] = based_on
    vs = scenario.get("vs_today") or {}
    ok = bool((scenario.get("qualifies") or {}).get("ok"))
    pick_gain = _pick_gain(root, plan)
    beats = ok and float(vs.get("margin_per_month") or 0) > pick_gain
    entry: dict[str, Any] = {"id": custom.id, "name": custom.name}
    if custom.levers:
        entry["levers"] = list(custom.levers)
    if assign:
        entry["assign"] = assign
    vs_entry = (doc.get("volume_sweep") or {}).get("scenarios") or []
    return {
        "scenario": scenario,
        "break_even": doc.get("break_even") if "break_even" in include else None,
        "volume_sweep": vs_entry[0] if vs_entry and "volume_sweep" in include else None,
        "beats_pick": beats,
        "twin_yaml": "- " + _flow_map(entry) + "\n",
        "seconds": round(time.monotonic() - began, 2),
    }


def _pick_gain(root: Path, plan: _Plan) -> float:
    """The margin gain a month of the saved pick, from the newest results file if one is there."""
    for p in (root / "twin" / "process-results.json",):
        if p.is_file():
            try:
                doc = json.loads(p.read_text(encoding="utf-8"))
            except ValueError:
                return 0.0
            pick = (doc.get("verdict") or {}).get("scenario")
            for sc in doc.get("scenarios") or ():
                if sc.get("id") == pick:
                    return float((sc.get("vs_today") or {}).get("margin_per_month") or 0)
    return 0.0


__all__ = [
    "Project",
    "apply_setup_changes",
    "check_project",
    "describe_setup",
    "live_meta",
    "live_run",
    "load_project",
    "make_run_fn",
    "project_run_fn",
    "run_project",
    "scenario_label",
]
