"""Run a compiled process on the DES engine and turn its logs into records (TF-007 COMP-170).

The engine writes one row per job per location (`events.parquet`, `resource_usage.parquet`
with `lot_id`, `visit`, defect tags, catches and escapes). Each row maps back to a step
and a part through `CompiledProcess.nodes`, and becomes an `OpRecord`. Each job becomes a
`JobRecord`. Prices are applied later in analysis (`records.Pricing`).

Clock: the run clock counts working hours on a Monday-to-Friday 24 hour calendar, so 24
clock hours are one working day (`RunFacts.hours_per_day = 24`) and lead times are
working days, like the canvas. Unlimited (check) runs use plain clock time.

Arrivals: Poisson at the canvas volume (divided by the win rate when quotes are lost),
in working time, the same for every scenario of a replication. Draws are keyed by job
(D-168), so the same job gets the same luck in every scenario.
"""

from __future__ import annotations

import hashlib
import math
import multiprocessing
import os
import tempfile
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl

from twinflow.model import load_model
from twinflow.model.loader import dump_document
from twinflow.plan.driver import RunDriver, RunResult
from twinflow.plan.loader import WorkOrder
from twinflow.process.canvas import Canvas
from twinflow.process.compile import (
    ARRIVE,
    DAY,
    ERROR_TAG,
    HOUR,
    JOB,
    LATENCY,
    LOST,
    WORK_DAYS,
    CompiledProcess,
    CompileOptions,
    CompileSettings,
    NodeInfo,
    compile_process,
    set_engine_path,
)
from twinflow.process.overlay import Overlay
from twinflow.process.records import JobRecord, OpRecord, RunFacts, ScenarioRun
from twinflow.process.settings import AnalysisSettings

WORK_DAY = 5  # the default working week: Monday to Friday on the run clock
DAYS_PER_MONTH = 365.25 / 12  # calendar days in an average month
MACHINE_PREFIX = "machine:"  # engine machine name of a `machine` resource (compile.py)
CLOCK_HOURS_PER_DAY = 24.0


@dataclass(frozen=True)
class OpenJob:
    """A job open at the start of the run (state file, REQ-264)."""

    job_id: str
    step: str
    left_h: float | None = None  # hands-on hours left at the step (or days for outside steps)
    due: date | None = None
    priority: int | None = None
    won: bool | None = None


@dataclass(frozen=True)
class RunStart:
    """Where a run starts: an empty process on the default Monday, or a state file."""

    as_of: date | None = None
    jobs: tuple[OpenJob, ...] = ()
    exceptions: Mapping[str, Sequence[Mapping[str, Any]]] = field(default_factory=dict)
    state_id: str | None = None
    rush: Mapping[str, int] = field(default_factory=dict)  # job id -> priority (what-if)
    calendar: RunCalendar | None = None  # working days and holidays (default: Mon-Fri)


class WorkClock:
    """Working seconds on a Monday-to-Friday 24 h calendar, counted from `origin` 00:00."""

    def __init__(self, origin: date, *, plain: bool = False) -> None:
        self.offset = origin.weekday() * DAY  # engine 0 is this far into a Monday week
        self.plain = plain

    def _work(self, t: float) -> float:
        """Working seconds from the Monday before origin to engine time t."""
        t = t + self.offset
        weeks, rest = divmod(t, 7 * DAY)
        return weeks * WORK_DAY * DAY + min(rest, WORK_DAY * DAY)

    def hours(self, a: float, b: float) -> float:
        if self.plain:
            return (b - a) / HOUR
        return (self._work(b) - self._work(a)) / HOUR

    def at(self, t: float) -> float:
        """Run clock hour of engine time t."""
        return self.hours(0.0, t)

    def engine_time(self, work_seconds: float) -> float:
        """Engine time after `work_seconds` of working time from origin."""
        if self.plain:
            return work_seconds
        total = self._work(0.0) + work_seconds
        weeks, rest = divmod(total, WORK_DAY * DAY)
        return weeks * 7 * DAY + rest - self.offset


class RunCalendar:
    """The run's working days and holidays, from the config (`compile.workdays` and
    `compile.holidays` in process-defaults.yaml). The default week (Monday to Friday, no
    holidays) leaves every number unchanged."""

    def __init__(self, workdays: Sequence[int] = WORK_DAYS, holidays: Sequence[str] = ()) -> None:
        self.workdays = frozenset(int(d) for d in workdays)
        self.holidays = frozenset(str(d) for d in holidays)

    def working(self, day: date) -> bool:
        return day.weekday() in self.workdays and day.isoformat() not in self.holidays

    def work_days_to(self, day: date, as_of: date) -> float:
        """Working days from `as_of` to the end of `day` (as_of counts when it works)."""
        count = 0.0
        step = as_of
        while step <= day:
            if self.working(step):
                count += 1
            step += timedelta(days=1)
        return count

    def date_at(self, as_of: date, hours: float) -> date:
        """The calendar day `hours` working hours after `as_of` (part days land that day;
        a day that does not work counts as none)."""
        day = as_of
        left = float(hours)
        while left > 1e-9:
            day += timedelta(days=1)
            if self.working(day):
                left -= CLOCK_HOURS_PER_DAY
        return day


def arrival_times(
    canvas: Canvas,
    *,
    seed: int,
    replication: int,
    days: float,
    volume_x: float = 1.0,
) -> list[float]:
    """Working seconds of each new job in [0, days): Poisson at jobs a month x volume
    (divided by the win rate when quotes are lost). The same for every scenario."""
    econ = canvas.economics
    win = econ.win_rate if econ.win_rate and econ.win_rate < 1 else 1.0
    per_day = econ.jobs_per_month * volume_x / win / econ.workdays_per_month
    if per_day <= 0:
        return []
    rng = np.random.default_rng(np.random.SeedSequence([seed, replication, 1]))
    gap = DAY / per_day
    out: list[float] = []
    t = float(rng.exponential(gap))
    while t < days * DAY:
        out.append(t)
        t += float(rng.exponential(gap))
    return out


def _orders(
    compiled: CompiledProcess,
    clock: WorkClock,
    arrivals: Sequence[float],
    start: RunStart,
) -> tuple[list[WorkOrder], dict[str, float]]:
    """Work orders for the engine, and each job's arrival time (engine seconds)."""
    orders: list[WorkOrder] = []
    arrived: dict[str, float] = {}
    width = max(4, len(str(len(arrivals))))
    for i, work in enumerate(arrivals, start=1):
        t = clock.engine_time(work)
        job_id = f"N{i:0{width}d}"
        arrived[job_id] = t
        orders.append(WorkOrder(job_id, JOB, 1, repr(t), repr(1e12), priority=0))
    priorities = [j.priority for j in start.jobs if j.priority is not None]
    top = max(priorities, default=0)
    for job in start.jobs:
        location = compiled.step_work.get(job.step) or compiled.step_entry[job.step]
        info = compiled.nodes[location]
        left = _left_seconds(compiled, info, job.left_h)
        due = (
            repr(clock.engine_time(_work_days_to(job.due, start.as_of, start.calendar) * DAY))
            if job.due and start.as_of
            else repr(1e12)
        )
        rank = start.rush.get(job.job_id, job.priority)
        priority = top + 1 - rank if rank is not None else 0
        orders.append(
            WorkOrder(
                job.job_id,
                JOB,
                1,
                "0",
                due,
                initial_wip_location=location,
                initial_wip_qty=1,
                initial_wip_remaining_time=left,
                priority=priority,
            )
        )
        for n, join in enumerate(compiled.wip_tokens(job.step), start=1):
            # the job passed a fork: the other branch's token already waits at the join
            orders.append(
                WorkOrder(
                    f"{job.job_id}~{n}",
                    JOB,
                    1,
                    "0",
                    due,
                    initial_wip_location=join,
                    initial_wip_qty=1,
                    initial_wip_remaining_time=0.0,
                    priority=priority,
                    wip_lot_id=job.job_id,
                )
            )
        arrived[job.job_id] = 0.0
    return orders, arrived


def _left_seconds(compiled: CompiledProcess, info: NodeInfo, left_h: float | None) -> float:
    if left_h is None or left_h <= 0:
        return 0.0
    if info.skill == LATENCY:
        return left_h * DAY  # outside steps: days left
    if compiled.options.unlimited:
        return left_h * DAY / compiled.hours_per_day
    return left_h * HOUR / max(info.people, 1.0)


def _work_days_to(day: date, as_of: date | None, calendar: RunCalendar | None = None) -> float:
    """Working days from as_of to the end of `day`, over the run calendar."""
    if as_of is None:
        return 0.0
    cal = calendar or RunCalendar()
    count = 0.0
    step = as_of
    while step <= day:
        if cal.working(step):
            count += 1
        step += timedelta(days=1)
    return count


# --- records --------------------------------------------------------------------------------


def _rows(result_dir: Path) -> pl.DataFrame:
    events = pl.read_parquet(result_dir / "events.parquet")
    usage = pl.read_parquet(result_dir / "resource_usage.parquet")
    if events.height != usage.height or not events["lot_id"].equals(usage["lot_id"]):
        raise RuntimeError("engine logs do not line up row by row")
    return usage.with_columns(events["queue_arrival_time"].alias("queue_arrival_time"))


@dataclass
class _JobFacts:
    first: float = math.inf
    last: float = 0.0
    lost_at: float | None = None
    step_end: dict[str, float] = field(default_factory=dict)
    caught: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    escaped: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    ended: bool = False


def _records(
    compiled: CompiledProcess,
    rows: pl.DataFrame,
    clock: WorkClock,
    arrived: Mapping[str, float],
    *,
    replication: int,
    scenario_id: str,
    start: RunStart,
) -> tuple[list[OpRecord], list[JobRecord]]:
    nodes = compiled.nodes
    labor_scale = (compiled.hours_per_day / 24.0) if compiled.options.unlimited else 1.0
    end_done = {f"{s}.done" for s in compiled.end_steps}
    facts: dict[str, _JobFacts] = defaultdict(_JobFacts)
    raw_ops: list[dict[str, Any]] = []
    for row in rows.iter_rows(named=True):
        loc = row["location_id"]
        info = nodes.get(loc)
        job = str(row["lot_id"])
        f = facts[job]
        release = float(row["release_time"])
        f.last = max(f.last, release)
        if info is None:
            continue
        if loc == LOST:
            f.lost_at = release
        if loc in end_done:
            f.ended = True
        if info.step_id is not None:
            f.step_end[info.step_id] = max(f.step_end.get(info.step_id, 0.0), release)
        for tag in _tags(row.get("caught")):
            f.caught[tag] += 1
        if row.get("escape"):
            for tag in _tags(row.get("defects")):
                f.escaped[tag] += 1
        if info.part == "flow" or info.step_id is None:
            continue
        queue_at = float(row["queue_arrival_time"])
        run_start, run_end = float(row["run_start"]), float(row["run_end"])
        span = clock.hours(run_start, run_end)
        is_wait = info.skill == LATENCY and info.kind in ("outside", "outsourced")
        labor_h: dict[str, float] = {}
        if info.skill not in (None, LATENCY) and info.resource_id and info.kind != "overseas":
            hours = float(row["labor_seconds"]) / HOUR * labor_scale * info.people
            if hours:
                labor_h[info.resource_id] = hours
        vendor_h = info.vendor_h
        if info.kind == "overseas":
            vendor_h = float(row["labor_seconds"]) / HOUR * labor_scale * info.people
        raw_ops.append(
            {
                "replication": replication,
                "scenario_id": scenario_id,
                "job_id": job,
                "step_id": info.step_id,
                "part": info.part,
                "resource_id": info.resource_id if info.part != "latency" else None,
                "resource_kind": info.kind if info.part != "latency" else "outside",
                "lane_id": info.lane_id,
                "queue_h": clock.hours(queue_at, run_start),
                "wait_h": span if (is_wait or info.part == "latency") else 0.0,
                "work_h": 0.0 if (is_wait or info.part == "latency") else span,
                "start_h": clock.at(run_start),
                "end_h": clock.at(run_end),
                "labor_h": labor_h,
                "runs": info.runs,
                "vendor_h": vendor_h,
                "vendor_jobs": info.vendor_jobs,
                "errors_made": 1 if info.rework_gate else 0,
                "errors_caught": 1 if info.rework_gate else 0,
                "errors_escaped": 0,
            }
        )
    ops = _with_tags(raw_ops, facts, compiled, replication, scenario_id)
    jobs = _job_records(compiled, facts, clock, arrived, replication, scenario_id, start)
    return ops, jobs


def _tags(text: Any) -> list[str]:
    if not text:
        return []
    return [t for t in str(text).split(",") if t.startswith(ERROR_TAG)]


def _with_tags(
    raw_ops: list[dict[str, Any]],
    facts: Mapping[str, _JobFacts],
    compiled: CompiledProcess,
    replication: int,
    scenario_id: str,
) -> list[OpRecord]:
    """Helper mistakes: caught and escaped tags count on the step's main op; each escape
    adds an `escape_fix` op priced at the step's escape cost (D-166)."""
    main_seen: set[tuple[str, str]] = set()
    for op in raw_ops:
        if op["part"] not in ("main", "outside"):
            continue
        key = (op["job_id"], op["step_id"])
        if key in main_seen:
            continue
        main_seen.add(key)
        f = facts[op["job_id"]]
        tag = ERROR_TAG + op["step_id"]
        caught = f.caught.get(tag, 0)
        escaped = 0 if f.lost_at is not None else f.escaped.get(tag, 0)
        op["errors_made"] += caught + escaped
        op["errors_caught"] += caught
    for op in raw_ops:
        op["won"] = facts[op["job_id"]].lost_at is None
    out = [OpRecord(**op) for op in raw_ops]
    for job, f in facts.items():
        if f.lost_at is not None:
            continue  # a lost quote's mistakes never reach anyone
        for tag, n in f.escaped.items():
            step = tag[len(ERROR_TAG) :]
            rid = compiled.assign.get(step)
            resource = None if rid is None else compiled.nodes.get(f"{step}.work")
            out.append(
                OpRecord(
                    replication=replication,
                    scenario_id=scenario_id,
                    job_id=job,
                    won=f.lost_at is None,
                    step_id=step,
                    part="escape_fix",
                    resource_id=rid,
                    resource_kind=resource.kind if resource is not None else "outside",
                    errors_escaped=n,
                )
            )
    return out


def _critical_path(compiled: CompiledProcess, f: _JobFacts) -> tuple[str, ...]:
    if not f.step_end:
        return ()
    ends = [s for s in compiled.end_steps if s in f.step_end]
    current = max(ends or f.step_end, key=lambda s: f.step_end[s])
    chain = [current]
    while True:
        before = [a for a in compiled.after.get(current, ()) if a in f.step_end]
        if not before:
            break
        current = max(before, key=lambda s: f.step_end[s])
        chain.append(current)
    return tuple(reversed(chain))


def _job_records(
    compiled: CompiledProcess,
    facts: Mapping[str, _JobFacts],
    clock: WorkClock,
    arrived: Mapping[str, float],
    replication: int,
    scenario_id: str,
    start: RunStart,
) -> list[JobRecord]:
    open_jobs = {j.job_id: j for j in start.jobs}
    out: list[JobRecord] = []
    for job_id, t0 in arrived.items():
        f = facts.get(job_id, _JobFacts())
        won = f.lost_at is None
        done_at: float | None
        if not won:
            done_at = f.lost_at
        elif f.ended:
            done_at = f.last
        else:
            done_at = None
        is_open = job_id in open_jobs
        due_h = None
        priority = None
        if is_open:
            oj = open_jobs[job_id]
            priority = start.rush.get(job_id, oj.priority)
            if oj.due and start.as_of:
                due_h = _work_days_to(oj.due, start.as_of, start.calendar) * CLOCK_HOURS_PER_DAY
        out.append(
            JobRecord(
                replication=replication,
                scenario_id=scenario_id,
                job_id=job_id,
                arrived_h=clock.at(t0),
                finished_h=None if done_at is None else clock.at(done_at),
                won=won,
                lead_days=None if done_at is None else clock.hours(t0, done_at) / 24.0,
                critical_path=_critical_path(compiled, f) if won else (),
                due_h=due_h,
                open_at_start=is_open,
                priority=priority,
            )
        )
    return out


# --- runs -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class EngineModel:
    compiled: CompiledProcess
    driver: RunDriver


def load_engine(compiled: CompiledProcess, workdir: Path) -> EngineModel:
    """Validate and compile the model dict through the plant loader."""
    workdir.mkdir(parents=True, exist_ok=True)
    path = workdir / "model.yaml"
    path.write_text(dump_document(compiled.model), encoding="utf-8")
    return EngineModel(compiled, RunDriver(load_model(str(path))))


def run_replication(
    engine: EngineModel,
    *,
    seed: int,
    replication: int,
    days: float,
    drain_days: float,
    scenario_id: str,
    volume_x: float = 1.0,
    start: RunStart | None = None,
    workdir: Path,
) -> RepResult:
    """One replication: ops, jobs, whether the run ended before every job was done, and
    each machine's repair hours a month (breakdowns from `mtbf_hours`, `repair_hours`)."""
    compiled = engine.compiled
    start = start or RunStart()
    clock = WorkClock(compiled.origin, plain=compiled.options.unlimited)
    arrivals = arrival_times(
        compiled.canvas, seed=seed, replication=replication, days=days, volume_x=volume_x
    )
    orders, arrived = _orders(compiled, clock, arrivals, start)
    limit = clock.engine_time((days + drain_days) * DAY)
    result = engine.driver.run(
        orders, seed=seed, replication_index=replication, artifact_dir=workdir, max_sim_time=limit
    )
    run_dir = result.artifact_dir or result.event_log_path.parent
    ops, jobs = _records(
        compiled,
        _rows(run_dir),
        clock,
        arrived,
        replication=replication,
        scenario_id=scenario_id,
        start=start,
    )
    return ops, jobs, any(j.finished_h is None for j in jobs), _down_hours(result)


def _down_hours(result: RunResult) -> dict[str, float]:
    """Repair hours a month per machine resource id, over the whole run (calendar time)."""
    seconds = result.run_meta.get("downtime_seconds_by_machine") or {}
    months = result.horizon / DAY / DAYS_PER_MONTH
    if not isinstance(seconds, Mapping) or months <= 0:
        return {}
    return {
        str(name).removeprefix(MACHINE_PREFIX): float(down) / HOUR / months
        for name, down in seconds.items()
        if str(name).startswith(MACHINE_PREFIX)
    }


def fitted_window(
    canvas: Canvas, warmup: float, horizon: float, volume_x: float, s: CompileSettings
) -> tuple[float, float, str | None]:
    """Warm-up and window (working days) sized to the volume: long enough that a run
    finishes about `min_won_jobs` won jobs (up to `max_days`), short enough that a busy
    process sees about `max_jobs` new jobs. Returns a plain note when it changed them."""
    econ = canvas.economics
    win = econ.win_rate if econ.win_rate and econ.win_rate < 1 else 1.0
    won_per_day = econ.jobs_per_month * volume_x / econ.workdays_per_month
    if won_per_day <= 0:
        return warmup, horizon, None
    jobs_per_day = won_per_day / win
    need = s.min_won_jobs / won_per_day
    cap = max(s.max_jobs / jobs_per_day, need)
    new_horizon = min(max(min(horizon, cap), need), s.max_days)
    new_warmup = min(warmup, s.max_jobs / jobs_per_day)
    if (new_warmup, new_horizon) == (warmup, horizon):
        return warmup, horizon, None
    note = f"The run looked at {new_horizon:,.0f} working days so each run has enough jobs."
    if need > s.max_days:
        expect = won_per_day * s.max_days
        note = (
            f"This process runs about {expect:.0f} times in {s.max_days:,.0f} working days, "
            "so the numbers rest on few jobs."
        )
    return new_warmup, new_horizon, note


@dataclass(frozen=True)
class _RepTask:
    compiled: CompiledProcess
    seed: int
    days: float
    scenario_id: str
    volume_x: float
    start: RunStart


RepResult = tuple[list[OpRecord], list[JobRecord], bool, dict[str, float]]
_ENGINES: dict[str, tuple[EngineModel, Path]] = {}  # per worker: model digest -> engine
_POOL: ProcessPoolExecutor | None = None
_POOL_SIZE = 0


def _engine_for(compiled: CompiledProcess) -> tuple[EngineModel, Path]:
    text = dump_document(compiled.model)
    key = hashlib.sha256(text.encode()).hexdigest()
    if key not in _ENGINES:
        if len(_ENGINES) > 16:
            _ENGINES.clear()
        folder = Path(tempfile.mkdtemp(prefix="twinflow-process-"))
        _ENGINES[key] = (load_engine(compiled, folder), folder)
    return _ENGINES[key]


def _one_rep(task: _RepTask, rep: int, workdir: str | None) -> RepResult:
    engine, folder = _engine_for(task.compiled)
    with tempfile.TemporaryDirectory(prefix="rep-", dir=workdir or folder) as tmp:
        return run_replication(
            engine,
            seed=task.seed,
            replication=rep,
            days=task.days,
            drain_days=task.compiled.settings.drain_days,
            scenario_id=task.scenario_id,
            volume_x=task.volume_x,
            start=task.start,
            workdir=Path(tmp),
        )


def _workers(task: _RepTask, reps: int) -> int:
    s = task.compiled.settings
    if reps < 2 or s.workers == 1:
        return 1
    econ = task.compiled.canvas.economics
    win = econ.win_rate if econ.win_rate and econ.win_rate < 1 else 1.0
    jobs = econ.jobs_per_month * task.volume_x / win / econ.workdays_per_month * task.days
    if jobs + len(task.start.jobs) < s.parallel_min_jobs:
        return 1
    return min(reps, s.workers or os.cpu_count() or 1)


def _pool(size: int) -> ProcessPoolExecutor:
    global _POOL, _POOL_SIZE
    if _POOL is None or _POOL_SIZE < size:
        if _POOL is not None:
            _POOL.shutdown(cancel_futures=True)
        _POOL = ProcessPoolExecutor(size, mp_context=multiprocessing.get_context("spawn"))
        _POOL_SIZE = size
    return _POOL


def _reset_pool() -> None:
    global _POOL, _POOL_SIZE
    if _POOL is not None:
        _POOL.shutdown(wait=False, cancel_futures=True)
    _POOL, _POOL_SIZE = None, 0


def _side_by_side(
    task: _RepTask,
    reps: int,
    size: int,
    folder: str | None,
    out: dict[int, RepResult],
    progress: Callable[[int], None] | None,
    cancelled: Callable[[], bool] | None,
) -> None:
    pool = _pool(size)
    futures = {pool.submit(_one_rep, task, rep, folder): rep for rep in range(reps)}
    pending = set(futures)
    while pending:
        done, pending = wait(pending, timeout=0.5, return_when=FIRST_COMPLETED)
        for f in done:
            out[futures[f]] = f.result()
            if progress is not None:
                progress(len(out))
        if pending and cancelled is not None and cancelled():
            for f in pending:
                f.cancel()
            raise InterruptedError("The run was cancelled.")


def _run_reps(
    task: _RepTask,
    reps: int,
    progress: Callable[[int], None] | None,
    cancelled: Callable[[], bool] | None,
    workdir: str | Path | None,
) -> list[RepResult]:
    """Every replication, in order. Side by side when big enough; same numbers either way."""
    folder = None if workdir is None else str(workdir)
    size = _workers(task, reps)
    out: dict[int, RepResult] = {}
    if size == 1:
        for rep in range(reps):
            if cancelled is not None and cancelled():
                raise InterruptedError("The run was cancelled.")
            out[rep] = _one_rep(task, rep, folder)
            if progress is not None:
                progress(rep + 1)
        return [out[r] for r in range(reps)]
    if cancelled is not None and cancelled():
        raise InterruptedError("The run was cancelled.")
    try:
        _side_by_side(task, reps, size, folder, out, progress, cancelled)
    except (BrokenProcessPool, OSError, RuntimeError):
        _reset_pool()  # workers could not start (no main guard, no fork); run here instead
        for rep in range(reps):
            if rep not in out:
                if cancelled is not None and cancelled():
                    raise InterruptedError("The run was cancelled.") from None
                out[rep] = _one_rep(task, rep, folder)
                if progress is not None:
                    progress(len(out))
    return [out[r] for r in range(reps)]


def simulate(
    canvas: Canvas,
    overlay: Overlay,
    scenario_id: str = "today",
    *,
    replications: int | None = None,
    seed: int | None = None,
    horizon_days: float | None = None,
    warmup_days: float | None = None,
    volume_x: float = 1.0,
    error_rates: Mapping[str, float] | None = None,
    options: CompileOptions | None = None,
    start: RunStart | None = None,
    project_dir: str | Path | None = None,
    settings: AnalysisSettings | None = None,
    whatif_id: str | None = None,
    engine_changes: Mapping[str, Any] | None = None,
    progress: Callable[[int], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
    workdir: str | Path | None = None,
    fit_window: bool = False,
) -> ScenarioRun:
    """Compile one scenario and run it for every replication. Raises InterruptedError
    when `cancelled()` turns true. `fit_window` sizes the window to the volume
    (`fitted_window`). Replications run side by side in worker processes when they are
    big enough; each has its own seed stream, so the numbers are the same either way."""
    start = start or RunStart()
    compiled = compile_process(
        canvas,
        overlay,
        scenario_id,
        options=options,
        error_rates=error_rates,
        project_dir=project_dir,
        calendar_exceptions=start.exceptions,
        origin=start.as_of,
    )
    if start.calendar is None:
        start = replace(
            start,
            calendar=RunCalendar(compiled.settings.workdays, compiled.settings.holidays),
        )
    for path, value in (engine_changes or {}).items():
        set_engine_path(compiled.model, path, value)
    reps = overlay.replications if replications is None else replications
    seed = overlay.seed if seed is None else seed
    horizon = overlay.horizon_days if horizon_days is None else horizon_days
    warmup = overlay.warmup_days if warmup_days is None else warmup_days
    if start.as_of is not None and warmup_days is None:
        warmup = 0.0  # a state file is the warm start (D-179)
    window_note = None
    if fit_window:
        warmup, horizon, window_note = fitted_window(
            compiled.canvas, warmup, horizon, volume_x, compiled.settings
        )
    task = _RepTask(compiled, seed, warmup + horizon, scenario_id, volume_x, start)
    results = _run_reps(task, reps, progress, cancelled, workdir)
    ops: list[OpRecord] = [o for r in results for o in r[0]]
    jobs: list[JobRecord] = [j for r in results for j in r[1]]
    incomplete = any(r[2] for r in results)
    down = _mean_down(r[3] for r in results)
    notes = list(compiled.warnings)
    if window_note:
        notes.append(window_note)
    if incomplete:
        notes.append("Some jobs were not done when the run stopped.")
    cal = start.calendar or RunCalendar()
    facts = RunFacts(
        seed=seed,
        replications=reps,
        horizon_days=horizon,
        warmup_days=warmup,
        hours_per_day=CLOCK_HOURS_PER_DAY,
        incomplete=incomplete,
        notes=tuple(notes),
        as_of=start.as_of.isoformat() if start.as_of else None,
        whatif_id=whatif_id,
        workdays=tuple(sorted(cal.workdays)),
        holidays=tuple(sorted(cal.holidays)),
    )
    return ScenarioRun(
        scenario=overlay.scenario(scenario_id),
        canvas=compiled.canvas,
        overlay=overlay,
        assign=compiled.assign,
        facts=facts,
        ops=tuple(ops),
        jobs=tuple(jobs),
        base_canvas=canvas,
        volume_x=volume_x,
        settings=settings or AnalysisSettings.default(),
        down_hours_per_month=down,
    )


def _mean_down(per_rep: Iterable[Mapping[str, float]]) -> dict[str, float]:
    """Mean repair hours a month per machine over the replications (0 where none broke)."""
    reps = list(per_rep)
    names = {name for rep in reps for name in rep}
    return {name: sum(rep.get(name, 0.0) for rep in reps) / len(reps) for name in sorted(names)}


__all__ = [
    "ARRIVE",
    "OpenJob",
    "RunStart",
    "WorkClock",
    "arrival_times",
    "simulate",
]
