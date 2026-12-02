"""`twinflow process`: start, check, run and compare a process project folder (TF-007 T-286).

Every command works on the one project folder layout (D-181): `twin.yaml`, `process.json`,
`state.yaml`, `data/`, `whatifs/`, and `runs/<run-id>/` for what the CLI writes. Output is
plain words, headline first. Exit codes: 0 ok, 1 a problem the user can fix (the message
says where and how), 2 an internal failure.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any, TypeVar

ParserT = TypeVar("ParserT", bound=argparse.ArgumentParser)

RUNS_DIR = "runs"
QUESTIONS = ("forecast", "analysis", "improve")
TRY_SCENARIO = "try"
_KIND_PREFIXES = ("agent:", "staff:", "outsourced:", "overseas:", "system:", "machine:")

_HELP = {
    "new": "Start a process from a steps table or a few plain questions.",
    "init": "Write a starting twin.yaml next to a process canvas.",
    "check": "Check a project folder and say what to fix.",
    "run": "Run a question on a project and write the results and report.",
    "compare": "Put two or more runs side by side.",
    "try": "Try one change (who does a step) against today.",
    "sweep": "Test more volume, or how many mistakes a helper can make.",
    "portfolio": "Run every process of a client and add them up.",
    "optimize": "Search who does each step, levers and people for the best mix.",
}


class _UserError(Exception):
    """A problem the user can fix. The message says where and how."""


# --- wiring --------------------------------------------------------------------------------


def add_process_subcommands(subparsers: argparse._SubParsersAction[ParserT]) -> None:
    """Attach `process` and its commands to an application's subparser collection."""
    process = subparsers.add_parser(
        "process",
        help="Model any business process from a process canvas.",
        description="Model any business process: start, check, run, compare, try, sweep.",
    )
    commands = process.add_subparsers(dest="process_command", required=True)

    def command(name: str, handler: Callable[[argparse.Namespace], int]) -> Any:
        sub = commands.add_parser(name, help=_HELP[name], description=_HELP[name])
        sub.set_defaults(handler=lambda args: _guarded(handler, args))
        return sub

    new = command("new", _handle_new)
    new.add_argument("dir", help="the new project folder")
    door = new.add_mutually_exclusive_group(required=True)
    door.add_argument("--steps", help="a CSV with step, who, minutes (and wait_days)")
    door.add_argument("--ask", action="store_true", help="answer a few questions instead")
    new.add_argument("--name", help="what you call the process (default: the folder name)")
    new.add_argument("--per-month", type=float, help="how many you do in a month")

    init = command("init", _handle_init)
    init.add_argument("dir", help="the folder that holds process.json")
    init.add_argument("--force", action="store_true", help="replace a twin.yaml that is there")

    check = command("check", _handle_check)
    check.add_argument("dir", help="the project folder")

    run = command("run", _handle_run)
    run.add_argument("dir", help="the project folder")
    run.add_argument("--question", required=True, choices=QUESTIONS, help="what to ask")
    run.add_argument("--state", help="the state file to start from (forecast needs one)")
    run.add_argument(
        "--whatif", action="append", default=[], help="a what-if file; give it more than once"
    )
    run.add_argument("--together", action="store_true", help="stack every what-if into one run")
    _run_settings(run)

    compare = command("compare", _handle_compare)
    compare.add_argument("run_dirs", nargs="+", help="run folders that hold process-results.json")

    trial = command("try", _handle_try)
    trial.add_argument("dir", help="the project folder")
    trial.add_argument(
        "--set",
        action="append",
        required=True,
        metavar="STEP=RESOURCE",
        help="who does a step, e.g. quote=order_agent or quote=agent:order_agent",
    )
    _run_settings(trial)

    sweep = command("sweep", _handle_sweep)
    sweep.add_argument("dir", help="the project folder")
    which = sweep.add_mutually_exclusive_group(required=True)
    which.add_argument("--volume", action="store_true", help="more and more work a month")
    which.add_argument("--errors", action="store_true", help="how many mistakes a helper can make")
    _run_settings(sweep, horizon=False)

    folio = command("portfolio", _handle_portfolio)
    folio.add_argument("client_dir", help="the client folder that holds process-canvas/")
    folio.add_argument(
        "--write", action="store_true", help="also write each report to <canvas>/twin/"
    )
    folio.add_argument("--out", help="where portfolio.json and .html go (default <client>/twin)")
    _run_settings(folio)

    best = command("optimize", _handle_optimize)
    best.add_argument("dir", help="the project folder")
    best.add_argument("--budget", type=int, help="most mixes to try (default from the defaults)")
    best.add_argument("--seed", type=int, help="same seed, same answer (default from twin.yaml)")


def _run_settings(parser: argparse.ArgumentParser, *, horizon: bool = True) -> None:
    parser.add_argument("--runs", type=int, help="runs per scenario (default from twin.yaml)")
    parser.add_argument("--seed", type=int, help="same seed, same answer (default from twin.yaml)")
    if horizon:
        parser.add_argument("--days", type=int, dest="horizon_days", help="working days to play")


def _guarded(handler: Callable[[argparse.Namespace], int], args: argparse.Namespace) -> int:
    from twinflow.process.start import StartError
    from twinflow.process.state import ProjectError

    try:
        return int(handler(args))
    except ProjectError as exc:
        _say_issues(exc.issues)
        return 1
    except (_UserError, StartError, FileExistsError) as exc:
        print(f"Problem: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Stopped.", file=sys.stderr)
        return 1
    except Exception as exc:  # an internal failure: say so and use exit code 2
        print(f"internal error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


def _say_issues(issues: Sequence[Mapping[str, Any]]) -> None:
    n = len(issues)
    print(f"{n} problem{'s' if n != 1 else ''} to fix before this can run.", file=sys.stderr)
    for issue in issues:
        print(f"  - {_issue_line(issue)}", file=sys.stderr)


def _issue_line(issue: Mapping[str, Any]) -> str:
    where = [str(issue[k]) for k in ("file", "path") if issue.get(k)]
    if issue.get("row"):
        where.append(f"row {issue['row']}")
    line = f"{' '.join(where)}: {issue.get('words', '')}" if where else str(issue.get("words"))
    if issue.get("fix"):
        line += f" Fix: {issue['fix']}"
    return line


def _folder(path: str) -> Path:
    folder = Path(path)
    if not folder.is_dir():
        raise _UserError(f"{folder} is not a folder. Give the project folder.")
    return folder


# --- new and init --------------------------------------------------------------------------


def _plain_name(folder: Path) -> str:
    return folder.resolve().name.replace("-", " ").replace("_", " ").strip().capitalize()


def _step_rows(lines: Sequence[str]) -> list[dict[str, str]]:
    rows = []
    for line in lines:
        parts = [p.strip() for p in line.split("|")]
        row = dict(zip(("step", "who", "minutes", "wait_days"), parts, strict=False))
        rows.append(row)
    return rows


def _ask() -> dict[str, Any]:
    from twinflow.process.start import QUESTIONS as ASK

    answers: dict[str, Any] = {}
    for q in ASK:
        print(f"{q['ask']}\n  Example: {q['example']}")
        if q["key"] == "steps":
            print("  One step a line. Leave a line empty when you are done.")
            lines = []
            while (line := input("  > ").strip()) != "":
                lines.append(line)
            answers["steps"] = _step_rows(lines)
        else:
            answers[q["key"]] = input("  > ").strip()
    return answers


def _handle_new(args: argparse.Namespace) -> int:
    from twinflow.process.start import (
        canvas_from_answers,
        canvas_from_steps_table,
        list_guesses,
        write_new_process,
    )

    target = Path(args.dir)
    if args.ask:
        answers = _ask()
        if args.name and not answers.get("name"):
            answers["name"] = args.name
        canvas = canvas_from_answers(answers)
    else:
        table = Path(args.steps)
        if not table.is_file():
            raise _UserError(f"{table} is missing. Give a CSV with step, who, minutes.")
        canvas = canvas_from_steps_table(
            table, args.name or _plain_name(target), jobs_per_month=args.per_month
        )
    process_file, twin_file = write_new_process(target, canvas)
    steps = len([s for s in canvas["steps"] if s.get("kind") not in ("start", "end")])
    print(f"Made {canvas['process']['name']}: {steps} steps.")
    print(f"  Canvas: {process_file}")
    print(f"  Setup:  {twin_file}")
    guesses = list_guesses(canvas)
    if guesses:
        print(f"{len(guesses)} numbers are guesses. Check them when you can:")
        for line in guesses:
            print(f"  - {line}")
    print(f"Next: twinflow process run {target} --question analysis")
    return 0


def _handle_init(args: argparse.Namespace) -> int:
    from twinflow.process.canvas import CanvasError, load_canvas
    from twinflow.process.overlay import init_overlay, write_overlay
    from twinflow.process.run import CANVAS_FILES, TWIN_FILE

    folder = _folder(args.dir)
    canvas_path = next((folder / n for n in CANVAS_FILES if (folder / n).is_file()), None)
    if canvas_path is None:
        raise _UserError(f"{folder} has no process.json. Put the canvas in this folder.")
    twin = folder / TWIN_FILE
    if twin.exists() and not args.force:
        raise _UserError(f"{twin} is already there. Add --force to replace it.")
    try:
        canvas = load_canvas(canvas_path)
    except CanvasError as exc:
        lines = [f"{i.path}: {i.message}" for i in exc.issues]
        raise _UserError("the canvas has problems:\n  " + "\n  ".join(lines)) from exc
    data = init_overlay(canvas, canvas_path.name, folder)
    write_overlay(twin, data, overwrite=args.force)
    guessed = sum(1 for r in data["resources"].values() if r.get("assumed"))
    print(f"Wrote {twin}.")
    print(f"  {len(data['resources'])} resources, {len(data['scenarios'])} scenarios to compare.")
    if guessed:
        print(f"  {guessed} resources use guessed numbers. Check them in twin.yaml.")
    print(f"Next: twinflow process check {folder}")
    return 0


# --- check ---------------------------------------------------------------------------------


def _handle_check(args: argparse.Namespace) -> int:
    from twinflow.process.run import check_project

    folder = _folder(args.dir)
    found = check_project(folder)
    problems = [i for i in found["issues"] if i.get("level") == "problem"]
    warnings = [i for i in found["issues"] if i.get("level") == "warning"]
    if problems:
        print(f"{len(problems)} problem{'s' if len(problems) != 1 else ''} to fix first.")
    else:
        print(f"Ready to run. {found['process_type']} process, counted in {found['units']}.")
    for issue in problems:
        print(f"  - {_issue_line(issue)}")
    if warnings:
        print(f"{len(warnings)} thing{'s' if len(warnings) != 1 else ''} to check later:")
        for issue in warnings:
            print(f"  - {_issue_line(issue)}")
    guesses = sum(1 for g in found["key_numbers"] for r in g["rows"] if r.get("guess"))
    if guesses:
        print(f"{guesses} key numbers are guesses. Run setup in the workspace or edit twin.yaml.")
    if found["whatifs"]:
        print(f"What-ifs: {', '.join(w['id'] for w in found['whatifs'])}")
    return 1 if problems else 0


# --- run and its output --------------------------------------------------------------------


def _money(x: float) -> str:
    return f"-${abs(x):,.0f}" if x < 0 else f"${x:,.0f}"


def _unit(doc: Mapping[str, Any]) -> str:
    return str((doc.get("about") or {}).get("process", {}).get("unit") or "job")


def _metric_lines(doc: Mapping[str, Any]) -> list[str]:
    m = doc.get("metrics") or {}
    unit = _unit(doc)
    lines = []
    if "cost_per_job" in m:
        lines.append(f"Cost per {unit}: {_money(m['cost_per_job'])}")
    if "lead_days_p50" in m:
        p90 = f" (9 in 10 within {m['lead_days_p90']:.0f})" if "lead_days_p90" in m else ""
        lines.append(f"Working days start to end: {m['lead_days_p50']:.0f}{p90}")
    if "margin_month_vs_today" in m:
        lines.append(f"Gain a month vs today: {_money(m['margin_month_vs_today'])}")
    if "on_time_of" in m:
        lines.append(f"On time: {m.get('on_time_count', 0)} of {m['on_time_of']}")
    if m.get("likely_late"):
        lines.append(f"Likely late: {m['likely_late']}")
    if "clears_date" in m:
        lines.append(f"Queue clears about {m['clears_date']}")
    if "busiest_util" in m:
        lines.append(f"Busiest: {m.get('busiest_lane')} at {m['busiest_util']:.0%}")
    elif "busiest_lane" in m:
        lines.append(f"Most work waiting: {m['busiest_lane']}")
    return lines


def _run_id(folder: Path, question: str, tag: str | None = None) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    base = f"{stamp}-{question}" + (f"-{tag}" if tag else "")
    target = folder / RUNS_DIR / base
    n = 2
    while target.exists():
        target = folder / RUNS_DIR / f"{base}-{n}"
        n += 1
    return target


def write_run(run_dir: Path, doc: Mapping[str, Any]) -> tuple[Path, Path]:
    """Write `process-results.json` and `report.html` into one run folder."""
    from twinflow.process.report import REPORT_FILE, RESULTS_FILE, write_page

    run_dir.mkdir(parents=True, exist_ok=True)
    results = run_dir / RESULTS_FILE
    results.write_text(json.dumps(doc, indent=1, allow_nan=False) + "\n", encoding="utf-8")
    return results, write_page(run_dir / REPORT_FILE, doc)


def _say_run(doc: Mapping[str, Any], run_dir: Path, label: str | None = None) -> None:
    if label:
        print(f"[{label}]")
    print(doc.get("headline") or "The run finished.")
    for line in _metric_lines(doc):
        print(f"  {line}")
    for warning in (doc.get("warnings") or [])[:3]:
        print(f"  Note: {warning}")
    print(f"  Saved: {run_dir}")


def _settings(folder: Path, args: argparse.Namespace) -> tuple[int, int]:
    from twinflow.process.run import load_project

    project = load_project(folder)
    runs = args.runs if args.runs is not None else project.overlay.replications
    seed = args.seed if args.seed is not None else project.overlay.seed
    if runs < 1:
        raise _UserError("--runs must be 1 or more.")
    return runs, seed


def _handle_run(args: argparse.Namespace) -> int:
    from twinflow.process.run import run_project

    folder = _folder(args.dir)
    runs, seed = _settings(folder, args)
    state = Path(args.state) if args.state else None
    if args.question == "forecast" and state is None:
        if not (folder / "state.yaml").is_file():
            raise _UserError("A forecast needs a state file. Add --state state.yaml.")
        state = Path("state.yaml")
    whatifs = [Path(w) for w in args.whatif]
    groups: list[list[Path]] = [whatifs] if args.together or not whatifs else [[w] for w in whatifs]
    for group in groups:
        doc = run_project(
            folder,
            request=args.question,
            state=state,
            whatifs=group,
            runs=runs,
            seed=seed,
            horizon_days=args.horizon_days,
        )
        tag = "+".join(w.stem for w in group) or None
        run_dir = _run_id(folder, args.question, tag)
        write_run(run_dir, doc)
        _say_run(doc, run_dir, tag if len(groups) > 1 else None)
    if len(groups) > 1:
        print(f"Compare them: twinflow process compare {folder / RUNS_DIR}/<run> ...")
    return 0


# --- compare -------------------------------------------------------------------------------

_COMPARE = (
    ("cost_per_job", "Cost each", _money),
    ("lead_days_p50", "Days, typical", lambda x: f"{x:.0f}"),
    ("lead_days_p90", "Days, 9 in 10", lambda x: f"{x:.0f}"),
    ("margin_month_vs_today", "Gain a month", _money),
    ("on_time_pct", "On time", lambda x: f"{x:.0%}"),
    ("clears_days", "Queue clears, days", lambda x: f"{x:.0f}"),
)


def _read_run(path: str) -> tuple[str, dict[str, Any]]:
    from twinflow.process.report import RESULTS_FILE

    target = Path(path)
    file = target / RESULTS_FILE if target.is_dir() else target
    if not file.is_file():
        raise _UserError(f"{target} has no {RESULTS_FILE}. Give a folder from runs/.")
    try:
        doc = json.loads(file.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise _UserError(f"{file} cannot be read: {exc}") from exc
    name = target.name if target.is_dir() else target.parent.name
    return name, doc


def _handle_compare(args: argparse.Namespace) -> int:
    if len(args.run_dirs) < 2:
        raise _UserError("Give two or more run folders to compare.")
    runs = [_read_run(p) for p in args.run_dirs]
    costed = [(d["metrics"]["cost_per_job"], n) for n, d in runs if "cost_per_job" in d["metrics"]]
    if costed:
        cost, name = min(costed)
        unit = next((_unit(d) for n, d in runs if n == name), "job")
        print(f"{name} costs the least: {_money(cost)} per {unit}.")
    else:
        late = [(d["metrics"].get("likely_late", 0), n) for n, d in runs]
        count, name = min(late)
        print(f"{name} has the fewest likely late: {count}.")
    rows = [k for k in _COMPARE if any(k[0] in d["metrics"] for _, d in runs)]
    width = max(len(label) for _, label, _ in rows) if rows else 10
    names = [n for n, _ in runs]
    col = max(12, *(len(n) for n in names))
    print(" " * (width + 2) + "".join(n.ljust(col + 2) for n in names))
    print(" " * (width + 2) + "".join(d.get("request", "?").ljust(col + 2) for _, d in runs))
    for key, label, show in rows:
        cells = [show(d["metrics"][key]) if key in d["metrics"] else "-" for _, d in runs]
        print(label.ljust(width + 2) + "".join(c.ljust(col + 2) for c in cells))
    for name, doc in runs:
        print(f"  {name}: {doc.get('headline', '')}")
    return 0


# --- try -----------------------------------------------------------------------------------


def _assignments(items: Sequence[str]) -> dict[str, str]:
    assign: dict[str, str] = {}
    for item in items:
        step, sep, who = item.partition("=")
        if not sep or not step.strip() or not who.strip():
            raise _UserError(f'"{item}" is not STEP=RESOURCE. Write it like quote=order_agent.')
        who = who.strip()
        for prefix in _KIND_PREFIXES:
            who = who.removeprefix(prefix)
        assign[step.strip()] = who
    return assign


def _base_twin(folder: Path) -> dict[str, Any]:
    from twinflow.model.loader import parse_document
    from twinflow.process.overlay import init_overlay
    from twinflow.process.run import TWIN_FILE, load_project

    project = load_project(folder)
    twin = folder / TWIN_FILE
    if twin.is_file():
        raw = parse_document(twin.read_bytes())
        return dict(raw) if isinstance(raw, Mapping) else {}
    return init_overlay(project.canvas, project.canvas_file, folder)


def _handle_try(args: argparse.Namespace) -> int:
    from twinflow.process.overlay import write_overlay
    from twinflow.process.run import TWIN_FILE, load_project, run_project

    folder = _folder(args.dir)
    runs, seed = _settings(folder, args)
    assign = _assignments(args.set)
    project = load_project(folder)
    twin = _base_twin(folder)
    words = ", ".join(f"{step} by {who}" for step, who in assign.items())
    twin["scenarios"] = [
        {"id": "today"},
        {"id": TRY_SCENARIO, "name": f"Try {words}", "assign": assign},
    ]
    with tempfile.TemporaryDirectory(prefix="twinflow-try-") as tmp:
        copy = Path(tmp) / folder.resolve().name
        shutil.copytree(folder, copy, ignore=shutil.ignore_patterns(RUNS_DIR, "twin"))
        write_overlay(copy / TWIN_FILE, twin, overwrite=True)
        doc = run_project(
            copy,
            request="improve",
            state=None,
            whatifs=(),
            runs=runs,
            seed=seed,
            horizon_days=args.horizon_days,
            labels={"project": {"id": folder.resolve().name, "label": project.canvas.process.name}},
        )
    run_dir = _run_id(folder, TRY_SCENARIO)
    write_run(run_dir, doc)
    _say_run(doc, run_dir)
    by_id = {sc["id"]: sc for sc in doc.get("scenarios") or ()}
    tried, today = by_id.get(TRY_SCENARIO), by_id.get("today")
    if tried and today and tried.get("status") == "ok":
        unit = _unit(doc)
        cost = (tried["summary"].get("cost_per_job") or {}).get("mean")
        base = (today["summary"].get("cost_per_job") or {}).get("mean")
        if isinstance(cost, int | float) and isinstance(base, int | float):
            print(f"  The change: {_money(cost)} per {unit}, today {_money(base)}.")
    elif tried:
        print(f"  The change could not run: {tried.get('problem') or 'see the report'}")
    return 0


# --- sweep ---------------------------------------------------------------------------------


def _handle_sweep(args: argparse.Namespace) -> int:
    from twinflow.process.analysis import analyze
    from twinflow.process.run import load_project, project_run_fn
    from twinflow.process.sweeps import break_evens, helper_steps, volume_sweep

    folder = _folder(args.dir)
    runs, seed = _settings(folder, args)
    run_fn = project_run_fn(folder, runs=runs, seed=seed)
    project = load_project(folder)
    unit = project.canvas.process.unit
    out: dict[str, Any]
    if args.volume:
        sweep = volume_sweep(run_fn, "today", replications=runs, settings=project.settings)
        full = [b for b in sweep.breaks if b.at_x is not None]
        if full:
            first = min(full, key=lambda b: b.at_x or 0)
            print(
                f"{first.label} fills up first, at about {first.at_jobs_per_month:.0f} "
                f"{unit}s a month ({first.at_x:g} times today)."
            )
        else:
            top = sweep.points[-1].x if sweep.points else 1
            print(f"Nobody fills up, even at {top:g} times today's work.")
        for p in sweep.points:
            print(
                f"  {p.x:g}x ({p.jobs_per_month:.0f} a month): {_money(p.cost_per_job)} per "
                f"{unit}, {p.lead_p50:.0f} days typical, {p.lead_p90:.0f} days for 9 in 10"
            )
        out = {"kind": "volume", **asdict(sweep)}
    else:
        today = analyze(run_fn({"scenario": "today", "replications": runs}))
        rows = []
        for sc in project.overlay.scenarios:
            if sc.id == "today":
                continue
            now = analyze(run_fn({"scenario": sc.id, "replications": runs}))
            if helper_steps(now.run):
                rows += break_evens(run_fn, now, today, replications=runs)
        if not rows:
            print("No scenario gives a step to an agent or an outside team, so there is nothing")
            print("to test. Add one in twin.yaml, or use: twinflow process try --set step=agent")
        else:
            print(f"{len(rows)} helper step{'s' if len(rows) != 1 else ''} tested.")
        for r in rows:
            if r.status == "pays_under" and r.break_even is not None:
                verdict = f"still pays with up to {r.break_even:.0%} mistakes"
            elif r.status == "always_pays":
                verdict = f"pays even at {r.tested_up_to:.0%} mistakes"
            else:
                verdict = "does not pay, even with no mistakes"
            print(
                f"  {r.scenario}: {r.step} by {r.resource} {verdict} (now {r.error_rate_now:.0%})."
            )
        out = {"kind": "errors", "rows": [asdict(r) for r in rows]}
    run_dir = _run_id(folder, "sweep", "volume" if args.volume else "errors")
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "sweep.json").write_text(
        json.dumps(out, indent=1, default=str) + "\n", encoding="utf-8"
    )
    print(f"  Saved: {run_dir}")
    return 0


# --- optimize ------------------------------------------------------------------------------


def _handle_optimize(args: argparse.Namespace) -> int:
    from twinflow.process.optimize import optimize_project

    folder = _folder(args.dir)
    if args.budget is not None and args.budget < 1:
        raise _UserError("--budget must be 1 or more.")
    doc = optimize_project(folder, budget=args.budget, seed=args.seed)
    unit = doc["unit"]
    print(doc["headline"])
    raced = len(doc["options"])
    print(f"  Tried {doc['runs_used']} mixes ({doc['method']}); raced the best {raced}.")
    for option in doc["options"]:
        cost = option["vs_today"]["cost_per_job"]["mean"]
        word = "less" if cost < 0 else "more"
        print(f"  {option['rank']}. {option['label']}: {_money(abs(cost))} {word} per {unit}")
    for reason in doc["reasons"]:
        print(f"  {reason}")
    run_dir = _run_id(folder, "optimize")
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "optimize.json").write_text(
        json.dumps(doc, indent=1, allow_nan=False) + "\n", encoding="utf-8"
    )
    if doc["twin_yaml"]:
        text = "# Paste under `scenarios:` in twin.yaml.\n" + doc["twin_yaml"]
        if doc["whatif_yaml"]:
            text += "\n# Save as whatifs/optimized-people.yaml (people per lane).\n"
            text += doc["whatif_yaml"]
        (run_dir / "scenario.yaml").write_text(text, encoding="utf-8")
        print("  Add it to twin.yaml under scenarios:")
        print("    " + doc["twin_yaml"].rstrip().replace("\n", "\n    "))
    print(f"  Saved: {run_dir}")
    return 0


# --- portfolio -----------------------------------------------------------------------------


def _handle_portfolio(args: argparse.Namespace) -> int:
    from twinflow.process.portfolio import run_portfolio

    client = _folder(args.client_dir)

    def progress(name: str, index: int, total: int) -> None:
        print(f"Running {name} ({index + 1} of {total})...", file=sys.stderr)

    result = run_portfolio(
        client,
        runs=args.runs,
        seed=args.seed,
        horizon_days=args.horizon_days,
        write=args.write,
        out_dir=args.out,
        progress=progress,
    )
    doc = result.doc
    print(doc["sentence"])
    for change in doc["changes"][: doc["totals"]["top_n"]]:
        print(
            f"  {change['rank']}. {change['process_label']}: {change['label']}. "
            f"About {_money(change['gain_per_month'])} a month."
        )
    for problem in doc["problems"]:
        print(f"  Could not run {problem['process']}: {problem['words']}")
    print(f"  Saved: {result.html_path}")
    return 0


__all__ = ["add_process_subcommands", "write_run"]
