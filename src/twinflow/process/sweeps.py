"""Break-even error rate and volume sweep (TF-007 COMP-173, REQ-250, REQ-251).

Both re-run the model through an injected `run_fn(overrides) -> ScenarioRun`, so they test
with a fake runner today and use the real compiler later. Overrides the runner must honour:

- `scenario`: scenario id from twin.yaml (`today` included).
- `replications`: test runs for this call (fewer than the main run, for speed).
- `volume_x`: multiple of today's jobs a month.
- `error_rates`: resource id -> absolute error rate per run of that resource's work
  (for overseas teams it replaces step error x `error_factor`).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from twinflow.process.analysis import ScenarioStats, analyze
from twinflow.process.records import HELPER_KINDS, ScenarioRun

RunFn = Callable[[Mapping[str, Any]], ScenarioRun]

SEARCH_TOP = 0.6  # top of the error-rate search (SDD)
SEARCH_RUNS = 8  # model runs per break-even row, the two ends included
VOLUME_XS: tuple[float, ...] = (0.5, 0.75, 1, 1.5, 2, 3)
BUSY_LIMIT = 0.9
BUSY_CAP = 1.5


# --- break-even ------------------------------------------------------------------------------


@dataclass(frozen=True)
class BreakEvenRow:
    scenario: str
    step: str
    resource: str
    kind: str  # agent | outsourced | overseas
    error_rate_now: float
    break_even: float | None  # set only when status is pays_under
    status: str  # pays_under | always_pays | never_pays
    saves_per_job_now: float  # today's step cost minus this step's cost now
    tested_up_to: float = SEARCH_TOP


def helper_steps(run: ScenarioRun) -> list[tuple[str, str, str]]:
    """(step, resource, kind) for every present step a helper does, in process order."""
    out = []
    for step in run.canvas.steps:
        rid = run.assign.get(step.id)
        resource = run.overlay.resources.get(rid or "")
        if resource is not None and resource.kind in HELPER_KINDS:
            out.append((step.id, str(rid), resource.kind))
    return out


def _step_cost(stats: ScenarioStats, step_id: str) -> float:
    return next((s.cost_total for s in stats.steps if s.step == step_id), 0.0)


def _overrides(scenario: str, replications: int | None, **more: Any) -> dict[str, Any]:
    out: dict[str, Any] = {"scenario": scenario, **more}
    if replications is not None:
        out["replications"] = replications
    return out


def find_break_even(
    run_fn: RunFn,
    scenario: str,
    step: str,
    resource: str,
    kind: str,
    *,
    replications: int | None = None,
    today_step_cost: float | None = None,
    runs: int = SEARCH_RUNS,
    top: float = SEARCH_TOP,
) -> BreakEvenRow:
    """Bisect the helper's error rate on [0, top] until the step costs what it costs today."""
    if today_step_cost is None:
        today = analyze(run_fn(_overrides("today", replications)))
        today_step_cost = _step_cost(today, step)

    def gap(rate: float) -> float:
        stats = analyze(run_fn(_overrides(scenario, replications, error_rates={resource: rate})))
        return _step_cost(stats, step) - today_step_cost

    def row(status: str, at: float | None) -> BreakEvenRow:
        return BreakEvenRow(scenario, step, resource, kind, 0.0, at, status, 0.0, top)

    if gap(0.0) >= 0:
        return row("never_pays", None)
    if gap(top) < 0:
        return row("always_pays", None)
    low, high = 0.0, top
    for _ in range(max(runs - 2, 1)):
        mid = (low + high) / 2
        if gap(mid) < 0:
            low = mid
        else:
            high = mid
    return row("pays_under", (low + high) / 2)


def error_rate_now(run: ScenarioRun, step: str, resource: str) -> float:
    """The helper's set error rate, or the rate seen in the run when it has none: mistakes
    recorded at the step (on any part, rework and escape fixes included) per main run."""
    rate = getattr(run.overlay.resources.get(resource), "error_rate", None)
    if isinstance(rate, int | float):
        return float(rate)
    at_step = [o for o in run.ops if o.step_id == step]
    mains = sum(1 for o in at_step if o.resource_id == resource and o.part == "main")
    return sum(o.errors_made for o in at_step) / mains if mains else 0.0


def break_evens(
    run_fn: RunFn,
    now: ScenarioStats,
    today: ScenarioStats,
    *,
    replications: int | None = None,
    runs: int = SEARCH_RUNS,
) -> list[BreakEvenRow]:
    """One break-even row per helper step of a scenario (REQ-250)."""
    sid = now.run.scenario.id
    small_today = analyze(run_fn(_overrides("today", replications)))
    out = []
    for step, resource, kind in helper_steps(now.run):
        found = find_break_even(
            run_fn,
            sid,
            step,
            resource,
            kind,
            replications=replications,
            today_step_cost=_step_cost(small_today, step),
            runs=runs,
        )
        out.append(
            BreakEvenRow(
                scenario=sid,
                step=step,
                resource=resource,
                kind=kind,
                error_rate_now=error_rate_now(now.run, step, resource),
                break_even=found.break_even,
                status=found.status,
                saves_per_job_now=_step_cost(today, step) - _step_cost(now, step),
                tested_up_to=found.tested_up_to,
            )
        )
    return out


# --- volume sweep --------------------------------------------------------------------------------


@dataclass(frozen=True)
class SweepPoint:
    x: float
    jobs_per_month: float
    cost_per_job: float
    lead_p50: float
    lead_p90: float
    busy: Mapping[str, float]  # limited resource id -> busy, capped at 1.5


@dataclass(frozen=True)
class SweepBreak:
    resource: str
    label: str
    at_x: float | None
    at_jobs_per_month: float | None


@dataclass(frozen=True)
class ScenarioSweep:
    scenario: str
    points: tuple[SweepPoint, ...]
    breaks: tuple[SweepBreak, ...]


def volume_sweep(
    run_fn: RunFn,
    scenario: str,
    *,
    xs: Sequence[float] = VOLUME_XS,
    replications: int | None = None,
    busy_limit: float = BUSY_LIMIT,
) -> ScenarioSweep:
    """Cost per job, lead time and busy at each volume multiple; the volume where each
    limited resource is full (REQ-251)."""
    points: list[SweepPoint] = []
    labels: dict[str, str] = {}
    for x in xs:
        stats = analyze(run_fn(_overrides(scenario, replications, volume_x=x)))
        busy = {r.id: min(r.busy, BUSY_CAP) for r in stats.resources if r.busy is not None}
        labels.update({r.id: r.label for r in stats.resources if r.busy is not None})
        today_volume = stats.run.base.economics.jobs_per_month
        points.append(
            SweepPoint(
                x=x,
                jobs_per_month=today_volume * x,
                cost_per_job=stats.summary.cost_per_job.mean,
                lead_p50=stats.summary.lead_p50,
                lead_p90=stats.summary.lead_p90,
                busy=busy,
            )
        )
    breaks = []
    for rid, label in labels.items():
        hit = next((p for p in points if p.busy.get(rid, 0.0) >= busy_limit), None)
        breaks.append(
            SweepBreak(rid, label, hit.x if hit else None, hit.jobs_per_month if hit else None)
        )
    return ScenarioSweep(scenario, tuple(points), tuple(breaks))
