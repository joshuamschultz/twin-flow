"""Engine records in, dollars out: the input boundary of process analysis (TF-007 T-282).

The compiler (COMP-170) turns engine logs into these records. Analysis never reads the
engine, so it can be tested with hand-built records and stays the same when the engine
changes.

- `OpRecord`: one piece of work on one job at one step. A step can make several: the main
  work, a hand-off, a review, an exception done by hand, rework, latency, outside work, and
  the fix for a mistake that escaped. Times are clock hours on the run calendar
  (`RunFacts.hours_per_day` clock hours = one working day). Labor is real effort hours.
- `JobRecord`: one job (or quote). Lost quotes have `won=False` and a `finished_h` when
  they dropped out.
- `ScenarioRun`: the records of one scenario plus what made them.

Pricing happens here, after the run (spike: cost does not need to live in the engine).
Rates come from `twin.yaml` resources (lanes are staff resources by id, D-159). Fixed
monthly costs (helper platform fees, lever `run_cost_month`) are spread over jobs later.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace

from twinflow.process.canvas import Canvas
from twinflow.process.overlay import Overlay, Scenario
from twinflow.process.resources import Resource
from twinflow.process.settings import AnalysisSettings, config_digest

PARTS = ("main", "handoff", "review", "exception", "rework", "latency", "outside", "escape_fix")
BUCKETS = ("people", "vendor", "agent", "review", "rework", "escapes", "fixed")
KINDS = ("staff", "part_time", "outsourced", "overseas", "agent", "system", "machine", "outside")
HELPER_KINDS = ("agent", "outsourced", "overseas")
PEOPLE_KINDS = ("staff", "part_time")
LIMITED_KINDS = ("staff", "part_time", "overseas", "machine")
_PART_BUCKET = {"review": "review", "rework": "rework", "escape_fix": "escapes"}
_FREE_PARTS = ("latency", "outside")


@dataclass(frozen=True)
class OpRecord:
    """One piece of work on one job at one step."""

    replication: int
    scenario_id: str
    job_id: str
    won: bool
    step_id: str
    part: str = "main"
    resource_id: str | None = None  # None for latency and outside steps
    resource_kind: str = "outside"
    lane_id: str | None = None  # the canvas lane the work sits on, when it has one
    queue_h: float = 0.0  # clock hours waiting for a busy resource
    wait_h: float = 0.0  # clock hours of latency: canvas wait, elapsed, turnaround
    work_h: float = 0.0  # clock hours from start to end of the work
    start_h: float = 0.0
    end_h: float = 0.0
    labor_h: Mapping[str, float] = field(default_factory=dict)  # in-house resource id -> hours
    runs: float = 0.0  # agent or system runs
    vendor_h: float = 0.0  # hours billed by an outside firm or overseas team
    vendor_jobs: float = 0.0  # jobs billed per job by an outside firm
    errors_made: int = 0
    errors_caught: int = 0
    errors_escaped: int = 0

    def __post_init__(self) -> None:
        if self.part not in PARTS:
            raise ValueError(f"part must be one of {', '.join(PARTS)}, not {self.part!r}")
        if self.resource_kind not in KINDS:
            raise ValueError(f"resource_kind must be one of {', '.join(KINDS)}")

    @property
    def days_h(self) -> float:
        """Clock hours this op adds to the job: queue, latency, and work."""
        return self.queue_h + self.wait_h + self.work_h


@dataclass(frozen=True)
class JobRecord:
    """One job or quote through the process."""

    replication: int
    scenario_id: str
    job_id: str
    arrived_h: float
    finished_h: float | None
    won: bool
    lead_days: float | None = None  # working days; the compiler fills it from the calendar
    critical_path: tuple[str, ...] = ()  # step ids on this job's longest chain
    due_h: float | None = None  # due time on the run clock, when the job has a due date
    open_at_start: bool = False  # loaded from a state file, not a new arrival (REQ-264)
    priority: int | None = None  # from the state file; lower runs first

    def lead(self, hours_per_day: float) -> float | None:
        if self.lead_days is not None:
            return self.lead_days
        if self.finished_h is None:
            return None
        return (self.finished_h - self.arrived_h) / hours_per_day


@dataclass(frozen=True)
class RunFacts:
    seed: int
    replications: int
    horizon_days: float
    warmup_days: float
    hours_per_day: float = 24.0  # clock hours in one working day on the run calendar
    incomplete: bool = False
    notes: tuple[str, ...] = ()
    as_of: str | None = None  # state date (ISO); None when the run starts empty (D-179)
    start_h: float = 0.0  # run clock hour of `as_of`
    workdays: tuple[int, ...] = (0, 1, 2, 3, 4)  # weekday numbers that are working days
    holidays: tuple[str, ...] = ()  # ISO dates that are not working days
    whatif_id: str | None = None  # the what-if this run answers (D-179)
    config_digest: str | None = None  # stable name of canvas + twin.yaml + defaults (D-179)

    @property
    def state_as_of(self) -> str | None:
        """The state date the run started from (D-179); None when it started empty."""
        return self.as_of


@dataclass(frozen=True, kw_only=True)
class ScenarioRun:
    """The records of one scenario and what made them."""

    scenario: Scenario
    canvas: Canvas  # with the scenario's levers and economics applied
    overlay: Overlay
    assign: Mapping[str, str | None]  # step id -> resource id (None for outside steps)
    facts: RunFacts
    ops: tuple[OpRecord, ...] = ()
    jobs: tuple[JobRecord, ...] = ()
    base_canvas: Canvas | None = None  # today's canvas; the step list comes from it
    volume_x: float = 1.0
    problem: str | None = None  # set when the scenario failed; then there are no records
    settings: AnalysisSettings = field(default_factory=AnalysisSettings.default)
    down_hours_per_month: Mapping[str, float] = field(default_factory=dict)  # machine repairs

    @property
    def base(self) -> Canvas:
        return self.base_canvas or self.canvas

    @property
    def replications(self) -> tuple[int, ...]:
        return tuple(sorted({j.replication for j in self.jobs}))

    @property
    def months(self) -> float:
        return self.facts.horizon_days / self.canvas.economics.workdays_per_month


def counted_jobs(
    jobs: Iterable[JobRecord], facts: RunFacts, settings: AnalysisSettings | None = None
) -> list[JobRecord]:
    """Finished jobs (won or lost) inside the counted window: by arrival or by finish after
    warm-up (`analysis.warmup.count_by`). Jobs open at the start count only when
    `analysis.warmup.count_open_jobs` says so."""
    s = settings or AnalysisSettings.default()
    start = facts.start_h + facts.warmup_days * facts.hours_per_day
    stop = start + facts.horizon_days * facts.hours_per_day

    def counts(j: JobRecord) -> bool:
        if j.finished_h is None or (j.open_at_start and not s.count_open_jobs):
            return False
        at = j.finished_h if s.warmup_count_by == "finish" or j.open_at_start else j.arrived_h
        return start <= at < stop

    return [j for j in jobs if counts(j)]


@dataclass(frozen=True)
class Pricing:
    """Prices for one scenario: rates, run costs, vendor prices, escape costs, fixed fees."""

    resources: Mapping[str, Resource]
    lane_rates: Mapping[str, float]
    escape_default: float
    escape_by_step: Mapping[str, float]
    fixed: Mapping[str, float]

    @classmethod
    def of(cls, run: ScenarioRun) -> Pricing:
        resources = run.overlay.resources
        used = {o.resource_id for o in run.ops if o.resource_id}
        fixed: dict[str, float] = {}
        for rid in sorted(used):
            fee = float(getattr(resources.get(rid), "platform_month", 0.0) or 0.0)
            if fee:
                fixed[rid] = fee
        for lever_id in run.scenario.levers:
            lever = next((lv for lv in run.base.levers if lv.id == lever_id), None)
            if lever is not None and lever.run_cost_month:
                fixed[f"lever:{lever_id}"] = float(lever.run_cost_month)
        extra = float(run.scenario.extra.get("run_cost_month", 0) or 0)
        if extra:
            fixed["scenario"] = extra
        escapes = {
            s.id: float(s.extra["escape_cost"])
            for s in run.canvas.steps
            if isinstance(s.extra.get("escape_cost"), int | float)
        }
        return cls(
            resources=resources,
            lane_rates={lane.id: lane.rate for lane in run.canvas.lanes},
            escape_default=run.overlay.escape_cost,
            escape_by_step=escapes,
            fixed=fixed,
        )

    def rate(self, resource_id: str) -> float:
        """Loaded hourly rate of an in-house resource (staff, part-time, machine, overseas)."""
        resource = self.resources.get(resource_id)
        rate = getattr(resource, "rate", None)
        if isinstance(rate, int | float):
            return float(rate)
        return float(self.lane_rates.get(resource_id, 0.0))

    def escape_cost(self, step_id: str) -> float:
        return self.escape_by_step.get(step_id, self.escape_default)

    def _vendor(self, op: OpRecord) -> float:
        resource = self.resources.get(op.resource_id or "")
        if resource is None:
            return 0.0
        if resource.kind == "overseas":
            return op.vendor_h * self.rate(op.resource_id or "")
        per_hour = float(getattr(resource, "price_per_hour", 0.0) or 0.0)
        per_job = float(getattr(resource, "price_per_job", 0.0) or 0.0)
        return op.vendor_h * per_hour + op.vendor_jobs * per_job

    def op_dollars(self, op: OpRecord) -> dict[str, float]:
        """Dollars of one op by cost bucket. Buckets with no dollars are left out."""
        if op.part in _FREE_PARTS and not op.errors_escaped:
            return {}
        override = _PART_BUCKET.get(op.part)
        out: dict[str, float] = {}

        def add(bucket: str, dollars: float) -> None:
            if dollars:
                key = override or bucket
                out[key] = out.get(key, 0.0) + dollars

        add("people", sum(h * self.rate(rid) for rid, h in op.labor_h.items()))
        add("vendor", self._vendor(op))
        run_price = float(
            getattr(self.resources.get(op.resource_id or ""), "cost_per_run", 0.0) or 0.0
        )
        add("agent", op.runs * run_price)
        if op.errors_escaped:
            out["escapes"] = out.get("escapes", 0.0) + op.errors_escaped * self.escape_cost(
                op.step_id
            )
        return out

    def fixed_month(self) -> dict[str, float]:
        """Monthly fixed costs: helper platform fees by resource id, lever run costs."""
        return dict(self.fixed)


def with_identity(run: ScenarioRun) -> RunFacts:
    """The run's facts with `config_digest` filled from its resolved config. A new object:
    state and what-ifs never change config or the facts they came with (D-179)."""
    if run.facts.config_digest:
        return run.facts
    digest = config_digest(run.base, run.overlay, run.settings)
    return replace(run.facts, config_digest=digest)
