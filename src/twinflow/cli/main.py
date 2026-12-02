"""COMP-029 Cli, thin argument parsing over validate/run/balance/report.

Holds no logic; every command delegates to a Layer 2/3/4 entry point
(`twinflow.model`, `twinflow.plan`, `twinflow.instrumentation`,
`twinflow.report`, `twinflow.run_stamp`). `main` never raises
`SystemExit`: every parse failure and every delegated failure is converted
to a non-zero return value instead (D-041's "callable in-process" convention,
applied to the CLI boundary itself).
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, NoReturn, cast

if TYPE_CHECKING:
    from twinflow.modules.space import Domain, IntRange

from twinflow.instrumentation import compute_kpis
from twinflow.instrumentation.aggregate import AggregatedKpis, Interval, aggregate_kpis
from twinflow.instrumentation.kpis import KpiSet
from twinflow.instrumentation.sweep import SweepHarness, SweepResult, orders_frame
from twinflow.model import load_model, plan_origin, validate_model
from twinflow.plan.driver import RunDriver
from twinflow.plan.loader import load_plan
from twinflow.plan.replication import ReplicationRunner
from twinflow.report import write_kpi_json, write_run_report, write_sweep_report
from twinflow.report.assumptions import AssumptionsCollector
from twinflow.report.run_detail import labels, shown_path, write_run_detail
from twinflow.run_stamp import RunStamp
from twinflow.scenario import import_legacy
from twinflow.scenario import load as load_capsule
from twinflow.scenario import schema as capsule_schema

_BASE_SEED = 0
_KPI_SCHEMA_VERSION = 1
_INTERVALS_SCHEMA_VERSION = 1
_DELEGATED_COMMANDS = ("schedule", "admin")


class _ArgumentParsingError(Exception):
    """Raised by `_NonExitingArgumentParser.error` instead of `SystemExit`."""


class _NonExitingArgumentParser(argparse.ArgumentParser):
    """An `ArgumentParser` that never calls `sys.exit()` on a parse failure.

    `add_subparsers()` propagates `parser_class=type(self)` to every
    sub-parser it creates, so every subcommand's own required-argument and
    type-conversion errors raise `_ArgumentParsingError` the same way.
    """

    def error(self, message: str) -> NoReturn:
        raise _ArgumentParsingError(message)


def main(argv: list[str] | None = None) -> int:
    """Console-script entry point (`twinflow`). Returns a process exit code."""
    raw = list(sys.argv[1:] if argv is None else argv)
    if raw and raw[0] in _DELEGATED_COMMANDS:
        # Hand the whole tail to the delegated parser untouched. argparse's
        # REMAINDER would otherwise reject a leading `--help` as unrecognized,
        # so `twinflow schedule --help` died silently with exit code 2.
        try:
            return int(_run_delegated(raw[0], raw[1:]))
        except SystemExit as exc:
            return exc.code if isinstance(exc.code, int) else 2
        except Exception as exc:  # the CLI boundary: never let a delegated failure escape
            print(f"error: {exc}", file=sys.stderr)
            return 1
    parser = _build_parser()
    try:
        args = parser.parse_args(argv)
    except _ArgumentParsingError:
        return 2
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 2

    try:
        return int(args.handler(args))
    except Exception as exc:  # the CLI boundary: never let a delegated failure escape
        print(f"error: {exc}", file=sys.stderr)
        return 1


def _build_parser() -> argparse.ArgumentParser:
    parser = _NonExitingArgumentParser(prog="twinflow")
    subparsers = parser.add_subparsers(dest="command", required=True)

    from twinflow.cli.data import add_data_subcommands
    from twinflow.cli.extensions import add_extensions_subcommands
    from twinflow.cli.improve import add_improve_subcommands
    from twinflow.cli.new import add_new_subcommands
    from twinflow.cli.policies import add_policies_subcommands
    from twinflow.cli.process import add_process_subcommands
    from twinflow.cli.states import add_states_subcommands

    add_data_subcommands(subparsers)
    add_extensions_subcommands(subparsers)
    add_improve_subcommands(subparsers)
    add_new_subcommands(subparsers)
    add_policies_subcommands(subparsers)
    add_process_subcommands(subparsers)
    add_states_subcommands(subparsers)
    for command in _DELEGATED_COMMANDS:
        delegated = subparsers.add_parser(command, add_help=False)
        delegated.add_argument("arguments", nargs=argparse.REMAINDER)
        delegated.set_defaults(handler=_handle_delegated)

    validate_parser = subparsers.add_parser("validate")
    validate_parser.add_argument("model")
    validate_parser.set_defaults(handler=_handle_validate)

    run_parser = subparsers.add_parser("run")
    run_parser.add_argument("model")
    run_parser.add_argument("--plan", required=True)
    run_parser.add_argument("--reps", required=True, type=int)
    run_parser.add_argument(
        "--orders", action="store_true", help="print one line per order and the busiest centers"
    )
    run_parser.set_defaults(handler=_handle_run)

    balance_parser = subparsers.add_parser("balance")
    balance_parser.add_argument("model")
    balance_parser.add_argument("--plan", required=True)
    balance_parser.add_argument("--sweep", required=True)
    balance_parser.add_argument("--reps", required=True, type=int)
    balance_parser.add_argument("--run", default=None, help="base run id the sweep belongs to")
    balance_parser.set_defaults(handler=_handle_balance)

    report_parser = subparsers.add_parser("report")
    report_parser.add_argument("run_id")
    report_parser.add_argument("--out", required=True, choices=["html"])
    report_parser.set_defaults(handler=_handle_report)

    optimize_parser = subparsers.add_parser("optimize")
    optimize_parser.add_argument("model")
    optimize_parser.add_argument("--plan", required=True)
    optimize_parser.add_argument(
        "--lever",
        action="append",
        required=True,
        metavar="PATH:MIN:MAX[:STEP]",
        help="a tunable lever and its integer search range, e.g. labor.pools[0].headcount:2:6",
    )
    optimize_parser.add_argument("--objective", default="on_time_pct")
    optimize_parser.add_argument("--optimizer", default="hill_climb")
    optimize_parser.add_argument("--budget", type=int, default=12)
    optimize_parser.add_argument("--reps", type=int, default=12)
    optimize_parser.add_argument("--seed", type=int, default=0)
    optimize_parser.add_argument("--run", default=None, help="base run id the search belongs to")
    optimize_parser.set_defaults(handler=_handle_optimize)

    scenario_parser = subparsers.add_parser("scenario")
    scenario_commands = scenario_parser.add_subparsers(dest="scenario_command", required=True)
    scenario_import = scenario_commands.add_parser("import")
    scenario_import.add_argument("model")
    scenario_import.add_argument("plan")
    scenario_import.add_argument("--out", required=True)
    scenario_import.set_defaults(handler=_handle_scenario_import)
    scenario_validate = scenario_commands.add_parser("validate")
    scenario_validate.add_argument("capsule")
    scenario_validate.set_defaults(handler=_handle_scenario_validate)
    scenario_run = scenario_commands.add_parser("run")
    scenario_run.add_argument("capsule")
    scenario_run.add_argument("--seed", type=int)
    scenario_run.add_argument("--reps", type=int)
    scenario_run.add_argument("--out")
    scenario_run.add_argument(
        "--summary", action="store_true", help="print a few plain lines instead of the JSON"
    )
    scenario_run.set_defaults(handler=_handle_scenario_run)
    scenario_export = scenario_commands.add_parser("export")
    scenario_export.add_argument("capsule")
    scenario_export.add_argument("--out", required=True)
    scenario_export.set_defaults(handler=_handle_scenario_export)
    scenario_schema = scenario_commands.add_parser("schema")
    scenario_schema.set_defaults(handler=_handle_scenario_schema)

    serve_parser = subparsers.add_parser("serve")
    serve_parser.add_argument("--host", default="127.0.0.1")
    serve_parser.add_argument("--port", type=int, default=8000)
    serve_parser.add_argument("--models-root", default="examples")
    serve_parser.add_argument("--workspace-root", default=".twinflow-workspace")
    serve_parser.set_defaults(handler=_handle_serve)

    return parser


def _handle_scenario_import(args: argparse.Namespace) -> int:
    import_legacy(args.model, args.plan).dump(args.out)
    print(args.out)
    return 0


def _issue_line(issue: Any) -> str:
    """`error: $.experiment.policy: what is wrong. Fix: how` for a capsule issue."""
    line = f"{issue.severity}: {issue.path}: {issue.message}"
    suggestion = getattr(issue, "suggestion", None)
    return f"{line} Fix: {suggestion}" if suggestion else line


def _setting_issues(capsule: Any, file: Path) -> list[Any]:
    """Typos and bad values in `experiment:` that a project run would flag (REQ-221).

    The settings table lives with the extensions, which only the CLI may import, so the
    command line adds this check to the capsule's own validation.
    """
    from twinflow.extensions.project import DOMAINS, read_config
    from twinflow.scenario import ValidationIssue

    if capsule.model.get("domain") not in DOMAINS:
        return []
    _, problems = read_config(capsule.experiment, file)
    return [
        ValidationIssue(f"$.{p.field}", p.message, p.severity, p.fix)
        for p in problems
        if p.field is not None
    ]


def _handle_scenario_validate(args: argparse.Namespace) -> int:
    file = _capsule_file(args.capsule)
    capsule = load_capsule(file)
    issues = [*capsule.validate(), *_setting_issues(capsule, file)]
    for issue in issues:
        print(_issue_line(issue))
    return 0 if not any(i.severity == "error" for i in issues) else 1


def _capsule_file(path: str) -> Path:
    """The capsule file: the path itself, or the one `*.twin.yaml` in a folder."""
    target = Path(path)
    if not target.exists():
        raise ValueError(f"{target} was not found. Fix: give the path of a .twin.yaml capsule.")
    if target.is_file():
        return target
    found = sorted(target.glob("*.twin.yaml"))
    if len(found) == 1:
        return found[0]
    reason = "holds no .twin.yaml capsule" if not found else "holds more than one capsule"
    raise ValueError(f"The folder {target} {reason}. Fix: name the capsule file you mean.")


def _handle_scenario_run(args: argparse.Namespace) -> int:
    from twinflow.application.scenarios import evaluate_capsule, validate_capsule
    from twinflow.scenario import CapsuleValidationError

    try:
        # Load from the path, so files the capsule points at (data/products.csv) are read.
        capsule = validate_capsule(load_capsule(str(_capsule_file(args.capsule))))
    except CapsuleValidationError as exc:
        for issue in exc.issues:
            print(_issue_line(issue), file=sys.stderr)
        return 1
    reps = args.reps if args.reps is not None else capsule.experiment.get("replications", 1)
    seed = args.seed if args.seed is not None else capsule.experiment.get("seed", 0)
    if not 1 <= reps <= 50 or not 0 <= seed <= 2**32 - 1:
        raise ValueError("CLI experiments require 1..50 replications and a 32-bit nonnegative seed")
    output = Path(args.out) if args.out else Path("runs") / _new_run_id()
    if output.exists() and any(output.iterdir()):
        raise ValueError("Experiment output directory must be new or empty")
    result = evaluate_capsule(capsule.to_dict(), output, reps, seed, lambda: False)
    if args.summary:
        from twinflow.cli.run_summary import summary_lines

        print("\n".join(summary_lines(result, str(output / "result.json"))))
        return 0
    print(json.dumps({"artifact_dir": str(output.resolve()), **result}, sort_keys=True))
    return 0


def _handle_scenario_export(args: argparse.Namespace) -> int:
    load_capsule(args.capsule).dump(args.out)
    print(args.out)
    return 0


def _handle_scenario_schema(args: argparse.Namespace) -> int:
    print(json.dumps(capsule_schema(), indent=2, sort_keys=True))
    return 0


# ---------------------------------------------------------------------------
# Subcommand handlers, parse-then-delegate only.
# ---------------------------------------------------------------------------


def _handle_validate(args: argparse.Namespace) -> int:
    """`twinflow validate <model>`, no plan argument exists (COMP-017)."""
    if not Path(args.model).is_file():
        print(
            f"error: {args.model} was not found. Fix: give the path of a model.yaml file.",
            file=sys.stderr,
        )
        return 1
    if args.model.endswith(".twin.yaml"):
        print(
            f"error: {args.model} is a capsule. `twinflow validate` checks model.yaml files. "
            f"Fix: run `twinflow scenario validate {args.model}` for a capsule.",
            file=sys.stderr,
        )
        return 1
    errors = validate_model(args.model)
    for error in errors:
        print(f"{error.path}: {error.message}")
    return 0 if not errors else 1


def _handle_run(args: argparse.Namespace) -> int:
    """`twinflow run <model> --plan <plan> --reps N`, writes all four run
    artifacts under a fresh `runs/<run-id>/`."""
    if args.reps < 1:
        print("error: --reps must be a positive integer", file=sys.stderr)
        return 1

    model_path = str(Path(args.model).resolve())
    plan_path = str(Path(args.plan).resolve())

    compiled = load_model(model_path)
    work_orders = load_plan(plan_path, compiled.registry, origin=plan_origin(compiled))

    if args.reps == 1:
        # A single replication runs in-process (no worker pool); RunDriver's
        # own auto-generated `runs/<run-id>/` directory IS the run directory,
        # so no second directory is ever created for it.
        result = RunDriver(compiled).run(work_orders, seed=_BASE_SEED, replication_index=0)
        run_dir = result.event_log_path.parent
        orders = orders_frame(work_orders, compiled, result.event_log_path)
        per_rep = [compute_kpis(result.event_log_path, orders, result.horizon)]
        event_paths = [result.event_log_path]
        horizon = result.horizon
        run_logs = [(result.event_log_path, result.horizon)]
    else:
        # `ReplicationRunner` dispatches one worker process per replication,
        # each of which independently writes its own `runs/<run-id>/` via
        # `RunDriver`: real droppings the CLI does not own. Isolating the
        # dispatch inside a scratch cwd keeps those out of the real `runs/`
        # tree; the CLI's own `run_dir` is an absolute path built up front,
        # so it lands in the right place regardless of the scratch chdir.
        run_dir = Path.cwd() / "runs" / _new_run_id()
        run_dir.mkdir(parents=True, exist_ok=True)
        results = ReplicationRunner(model_path).run(
            work_orders,
            args.reps,
            _BASE_SEED,
            artifact_dir=run_dir / "replications",
        )
        shutil.copyfile(results[0].event_log_path, run_dir / "events.parquet")
        # Per-replication KPIs (one sample of a random floor each), not the
        # pooled log: pooling would multiply every count by the rep count and
        # hide the very variation we are here to measure.
        per_rep = [
            compute_kpis(
                r.event_log_path,
                orders_frame(work_orders, compiled, r.event_log_path),
                r.horizon,
            )
            for r in results
        ]
        event_paths = [r.event_log_path for r in results]
        horizon = results[0].horizon
        run_logs = [(r.event_log_path, r.horizon) for r in results]

    # The first replication is the representative single run for the charts and
    # tables; the whole set becomes the confidence intervals.
    kpis = per_rep[0]
    aggregated = aggregate_kpis(per_rep)

    _write_run_artifacts(run_dir, kpis, aggregated, model_path, plan_path)
    write_run_detail(
        run_dir,
        model=compiled,
        work_orders=work_orders,
        per_rep=per_rep,
        event_paths=event_paths,
        horizon=horizon,
        assumptions=AssumptionsCollector().collect(compiled),
        model_path=model_path,
        plan_path=plan_path,
        reps=args.reps,
    )
    write_run_report(run_dir)
    run_id = run_dir.name
    print(f"run {run_id}")
    for line in _run_summary_lines(kpis, args.reps):
        print(f"  {line}")
    print(f"  dir:    {run_dir}")
    print(f"  report: {run_dir / 'report.html'}")
    print(f"  kpis:   {run_dir / 'kpis.json'}")
    print(f"  view:   twinflow report {run_id} --out html")
    if getattr(args, "orders", False):
        from twinflow.cli.order_table import on_shift_busy, order_lines

        busy = on_shift_busy(compiled, run_logs)
        print()
        print("\n".join(order_lines(work_orders, per_rep, plan_origin(compiled), busy)))
    return 0


def _run_summary_lines(kpis: KpiSet, reps: int) -> list[str]:
    """A short, human-readable KPI headline for `twinflow run`: how many orders
    completed, the on-time figure, how many finished late, and the makespan
    (the wall-clock hour the last order finished). Drawn straight from the
    representative replication's `KpiSet` so it never re-computes anything.
    """
    total = len(kpis.lateness_by_order)
    completed = kpis.completed_order_count
    incomplete = kpis.censored_order_count
    late = sum(1 for v in kpis.lateness_by_order.values() if v is not None and v > 0)
    on_time = sum(1 for v in kpis.lateness_by_order.values() if v is not None and v <= 0)
    finishes = [c for c in kpis.completion_by_order.values() if c is not None]
    makespan_h = (max(finishes) / 3600.0) if finishes else 0.0

    rep_note = "" if reps == 1 else f" (rep 1 of {reps})"
    lines = [
        f"orders:   {completed}/{total} complete  |  "
        f"on-time {on_time} ({kpis.on_time_pct:.0f}%)  |  late {late}{rep_note}",
        f"makespan: {makespan_h:.1f} h",
    ]
    if incomplete:
        lines.append(
            f"WARNING:  {incomplete} order(s) never completed. Causes: a horizon was "
            f"reached, quality-gate scrap left an order short, or a resource deadlock "
            f"(e.g. steps sharing a machine under different setup_keys starve each other)."
        )
    return lines


def _handle_balance(args: argparse.Namespace) -> int:
    """`twinflow balance <model> --plan <plan> --sweep <sweep> --reps N`, the
    sweep spec is plain JSON (never YAML; `model/loader.py` stays the only
    PyYAML importer, D-001), passed straight through to `SweepHarness.run()`.
    """
    if args.reps < 1:
        print("error: --reps must be a positive integer", file=sys.stderr)
        return 1

    model_path = str(Path(args.model).resolve())
    plan_path = str(Path(args.plan).resolve())
    sweep_path = Path(args.sweep).resolve()

    compiled = load_model(model_path)
    work_orders = load_plan(plan_path, compiled.registry, origin=plan_origin(compiled))
    with open(sweep_path, encoding="utf-8") as handle:
        sweep = json.load(handle)

    run_dir = Path.cwd() / "runs" / _new_run_id()
    result = SweepHarness(model_path).run(
        plan=work_orders,
        sweep=sweep,
        reps=args.reps,
        base_seed=_BASE_SEED,
        out_dir=run_dir,
    )
    summary = _sweep_summary(result)
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    _write_sweep_meta(run_dir, args.run, args.reps, list(sweep), model_path, plan_path)
    for line in _sweep_summary_lines(summary):
        print(line)
    print(f"\nsweep {run_dir.name}")
    print(f"  dir:     {run_dir}")
    print(f"  summary: {run_dir / 'summary.json'}")
    _write_sweep_pages(run_dir, args.run)
    return 0


def _write_sweep_pages(sweep_dir: Path, base_run_id: str | None) -> None:
    """B-35: `sweep.html` in the sweep folder, and the linked base run's viewer again so it
    lists the tested changes."""
    print(f"  page:    {write_sweep_report(sweep_dir)}")
    base = sweep_dir.parent / base_run_id if base_run_id else None
    if base is not None and (base / "kpis.json").is_file():
        print(f"  run:     {write_run_report(base)}")
    elif base_run_id:
        print(f"  note:    base run {base_run_id!r} not found next to this sweep")


def _sweep_summary(result: SweepResult) -> list[dict[str, object]]:
    """One row per sweep point: the lever values that define it and the mean
    on-time % / makespan across its replications. Reduces `SweepResult`'s
    per-replication `kpi_table` to the side-by-side comparison a decision
    needs (SweepHarness reports KPIs, it picks no winner, D-035)."""
    kpi = result.kpi_table
    rows: list[dict[str, object]] = []
    for point, point_id in zip(result.points, result.point_ids, strict=True):
        sub = kpi.filter(kpi["sweep_point"] == point_id) if len(kpi) else kpi
        on_time = float(cast(float, sub["on_time_pct"].mean())) if len(sub) else 0.0
        busy_h = float(cast(float, sub["run_hours"].mean())) if len(sub) else 0.0
        late = (
            float(cast(float, sub["late_orders"].mean()))
            if len(sub) and "late_orders" in sub.columns
            else 0.0
        )
        rows.append(
            {
                "sweep_point": point_id,
                "levers": {str(k): v for k, v in point.items()},
                "reps": len(sub),
                "on_time_pct": round(on_time, 1),
                "busy_hours": round(busy_h, 1),
                "late_orders_per_run": round(late, 2),
            }
        )
    return rows


def _write_sweep_meta(
    run_dir: Path,
    base_run_id: str | None,
    reps: int,
    lever_paths: list[str],
    model_path: str,
    plan_path: str,
    extra: dict[str, Any] | None = None,
) -> None:
    """B-26 G6: link the sweep to its base run and keep each lever's value today, so the
    base run's viewer can show the levers measured against what the plant does now."""
    from twinflow.instrumentation.sweep import lever_value
    from twinflow.model.loader import load_raw_model

    data = cast(dict[str, Any], load_raw_model(model_path).data)
    defaults = {"capacity": 1, "dispatch": "fifo"}
    base_values = {
        path: lever_value(data, path, defaults.get(path.rsplit(".", 1)[-1])) for path in lever_paths
    }
    meta = {
        "schema_version": 1,
        "kind": "balance",
        "project": Path(model_path).resolve().parent.name,
        "base_run_id": base_run_id,
        "model_path": shown_path(model_path),
        "plan_path": shown_path(plan_path),
        "reps": reps,
        "base_values": base_values,
        "labels": labels(model_path),
        **(extra or {}),
    }
    (run_dir / "sweep_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")


def _sweep_summary_lines(summary: list[dict[str, object]]) -> list[str]:
    """A plain-text comparison table for `twinflow balance`, one row per point,
    the swept lever values against on-time % and total machine-busy hours."""
    lines = ["sweep comparison (mean across replications):", ""]
    header = f"  {'point':<12} {'on_time_pct':>11} {'busy_hours':>11}  levers"
    lines.append(header)
    lines.append(f"  {'-' * 12} {'-' * 11:>11} {'-' * 11:>11}  {'-' * 6}")
    for row in summary:
        levers = ", ".join(f"{k}={v}" for k, v in cast("dict[str, object]", row["levers"]).items())
        lines.append(
            f"  {row['sweep_point']:<12} {row['on_time_pct']:>11} {row['busy_hours']:>11}  {levers}"
        )
    return lines


def _handle_report(args: argparse.Namespace) -> int:
    """`twinflow report <run-id> --out html`, (re)writes `report.html`, the run viewer,
    from the run folder alone; `kpis.json` is the "run completed" marker (COMP-027).
    A sweep linked to the run since it was made shows up as its levers."""
    run_dir = Path("runs") / args.run_id
    if not (run_dir / "kpis.json").is_file():
        print(f"error: no completed run found at {run_dir}", file=sys.stderr)
        return 1
    print(f"report: {write_run_report(run_dir)}")
    return 0


def _handle_optimize(args: argparse.Namespace) -> int:
    """`twinflow optimize <model> --plan <plan> --lever PATH:MIN:MAX[:STEP] ...`.

    Searches the declared integer lever space for the scenario a named objective
    prefers, via a named optimizer, and prints the winner with its confidence
    band. The twin scores; it proposes no commit, the decision stays with you.
    """
    from twinflow.modules import LeverSpace
    from twinflow.modules import optimize as run_optimize
    from twinflow.modules.objectives import OBJECTIVES
    from twinflow.modules.optimizers import OPTIMIZERS

    if args.reps < 1 or args.budget < 1:
        print("error: --reps and --budget must be positive integers", file=sys.stderr)
        return 1
    if args.objective not in OBJECTIVES:
        print(
            f"error: unknown objective {args.objective!r}; try {OBJECTIVES.names()}",
            file=sys.stderr,
        )
        return 1
    if args.optimizer not in OPTIMIZERS:
        print(
            f"error: unknown optimizer {args.optimizer!r}; try {OPTIMIZERS.names()}",
            file=sys.stderr,
        )
        return 1

    model_path = str(Path(args.model).resolve())
    plan_path = str(Path(args.plan).resolve())
    compiled = load_model(model_path)
    work_orders = load_plan(plan_path, compiled.registry, origin=plan_origin(compiled))

    domains: dict[str, Domain] = {}
    for spec in args.lever:
        path, domain = _parse_lever(spec)
        domains[path] = domain
    space = LeverSpace(domains)

    result = run_optimize(
        model_path,
        work_orders,
        space,
        OBJECTIVES.create(args.objective),
        OPTIMIZERS.create(args.optimizer),
        budget=args.budget,
        reps=args.reps,
        seed=args.seed,
    )

    band = result.best.intervals.on_time_pct
    print(
        f"objective {result.objective_name} ({result.direction}) "
        f"-> best score {result.best_score:.2f}"
    )
    print(f"  levers:   {result.best.scenario.levers}")
    print(f"  on-time%: {band.mean:.1f}  (band {band.lo:.1f}-{band.hi:.1f}, {band.n} reps)")
    print(f"  evals:    {result.evaluations_used} of budget {args.budget}")
    print("  (the twin scores the options; the decision stays yours)")
    out_dir = Path.cwd() / "runs" / _new_run_id()
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "summary.json").write_text(
        json.dumps(_optimize_summary(result, args.reps), indent=2), encoding="utf-8"
    )
    _write_sweep_meta(
        out_dir,
        args.run,
        args.reps,
        list(domains),
        model_path,
        plan_path,
        {"kind": "optimize", "objective": result.objective_name},
    )
    print(f"\noptimize {out_dir.name}")
    print(f"  dir:     {out_dir}")
    _write_sweep_pages(out_dir, args.run)
    return 0


def _optimize_summary(result: Any, reps: int) -> list[dict[str, object]]:
    """Each scenario the optimizer scored, as `summary.json` rows (same shape as balance).
    Late orders per run are not kept per test run here, so that field is null."""
    rows: list[dict[str, object]] = []
    seen: set[str] = set()
    for i, evaluation in enumerate(result.evaluations):
        key = json.dumps(evaluation.scenario.levers, sort_keys=True, default=str)
        if key in seen:
            continue
        seen.add(key)
        rows.append(
            {
                "sweep_point": f"eval-{i:04d}",
                "levers": {str(k): v for k, v in evaluation.scenario.levers.items()},
                "reps": evaluation.intervals.reps or reps,
                "on_time_pct": round(evaluation.intervals.on_time_pct.mean, 1),
                "busy_hours": round(evaluation.kpis.run_hours, 1),
                "late_orders_per_run": None,
            }
        )
    return rows


def _parse_lever(spec: str) -> tuple[str, IntRange]:
    """`PATH:MIN:MAX[:STEP]` -> (path, IntRange). Paths never contain a colon
    (they use dots + `[selector]`), so colon-splitting is unambiguous."""
    from twinflow.modules import IntRange

    parts = spec.split(":")
    if len(parts) not in (3, 4):
        raise ValueError(f"malformed --lever {spec!r}; expected PATH:MIN:MAX[:STEP]")
    path = parts[0]
    low, high = int(parts[1]), int(parts[2])
    step = int(parts[3]) if len(parts) == 4 else 1
    return path, IntRange(low, high, step)


def _handle_serve(args: argparse.Namespace) -> int:
    """`twinflow serve`, start the local REST API (needs the `api` extra)."""
    from twinflow.service.serve import main as serve_main

    return serve_main(
        [
            "--host",
            args.host,
            "--port",
            str(args.port),
            "--models-root",
            args.models_root,
            "--workspace-root",
            args.workspace_root,
        ]
    )


# ---------------------------------------------------------------------------
# Shared plumbing
# ---------------------------------------------------------------------------


def _write_run_artifacts(
    run_dir: Path,
    kpis: KpiSet,
    aggregated: AggregatedKpis,
    model_path: str,
    plan_path: str,
) -> None:
    """Write `kpis.json`, `intervals.json` and `run_meta.json`. `report.html` is written
    after `run_detail.json`, from the run folder (B-34)."""
    stamp = RunStamp.create(model_path, plan_path, base_seed=_BASE_SEED)
    write_kpi_json(kpis, _KPI_SCHEMA_VERSION, run_dir / "kpis.json")
    (run_dir / "intervals.json").write_text(
        json.dumps(_intervals_to_dict(aggregated), indent=2), encoding="utf-8"
    )
    (run_dir / "run_meta.json").write_text(json.dumps(stamp.to_dict(), indent=2), encoding="utf-8")


def _intervals_to_dict(aggregated: AggregatedKpis) -> dict[str, Any]:
    """The confidence intervals as machine-readable JSON (schema-versioned)."""

    def iv(interval: Interval) -> dict[str, float | int]:
        return {
            "mean": interval.mean,
            "lo": interval.lo,
            "hi": interval.hi,
            "p50": interval.p50,
            "n": interval.n,
        }

    return {
        "schema_version": _INTERVALS_SCHEMA_VERSION,
        "reps": aggregated.reps,
        "level": aggregated.level,
        "on_time_pct": iv(aggregated.on_time_pct),
        "lateness_by_order": {k: iv(v) for k, v in aggregated.lateness_by_order.items()},
        "completion_by_order": {k: iv(v) for k, v in aggregated.completion_by_order.items()},
        "utilization_by_cell": {k: iv(v) for k, v in aggregated.utilization_by_cell.items()},
    }


def _new_run_id() -> str:
    """A fresh, unique id following structure.md's own run-folder convention:
    `<utc-timestamp>-<short-hash>`."""
    stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H-%M-%SZ")
    return f"{stamp}-{uuid.uuid4().hex[:8]}"


def _run_delegated(command: str, arguments: list[str]) -> int:
    if command == "schedule":
        from twinflow.cli.schedule import main as delegated
    else:
        from twinflow.cli.admin import main as delegated
    return delegated(arguments)


def _handle_delegated(args: argparse.Namespace) -> int:
    return _run_delegated(args.command, args.arguments)
