"""Engine records to process answers (TF-007 COMP-172).

`analyze(run)` turns one scenario's records into the numbers the report shows: a summary
(REQ-246), a step table (REQ-247) and a resource table (REQ-248). Numbers stay raw floats;
`results.py` rounds them and adds the words.

Rules, all per won job (lost quotes are spread over the jobs that were won):

- Counted jobs arrived after warm-up and finished (won or lost). Costs are per replication
  (sum of op dollars ÷ won jobs), then averaged over replications with a 95% t-range.
- Lead time P50 and P90 pool the won jobs of all replications.
- Fixed monthly costs (helper platform fees, lever run costs) are spread over the won jobs
  of the month and given to the steps that cause them, so step costs sum to the total.
- Busy = hours used ÷ hours the resource has for this process.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from statistics import mean, stdev

import numpy as np
from scipy import stats as sps  # type: ignore[import-untyped]  # SciPy ships no stubs

from twinflow.process.records import (
    BUCKETS,
    PEOPLE_KINDS,
    JobRecord,
    OpRecord,
    Pricing,
    ScenarioRun,
    counted_jobs,
)
from twinflow.process.settings import AnalysisSettings

KIND_LABELS = {
    "staff": "Staff",
    "part_time": "Part-time helper",
    "outsourced": "Outside firm",
    "overseas": "Overseas team",
    "agent": "AI agent",
    "system": "Software",
    "machine": "Machine",
}


@dataclass(frozen=True)
class Stat:
    mean: float
    low: float
    high: float


def t_stat(values: Sequence[float], confidence: float | None = None) -> Stat:
    """Mean and the t-range on the mean (`confidence` from settings, two-sided)."""
    level = AnalysisSettings.default().confidence if confidence is None else confidence
    m = mean(values)
    if len(values) < 2:
        return Stat(m, m, m)
    quantile = float(sps.t.ppf(1 - (1 - level) / 2, len(values) - 1))
    half = quantile * stdev(values) / len(values) ** 0.5
    return Stat(m, m - half, m + half)


def percentile(values: Sequence[float], q: float) -> float:
    return float(np.percentile(np.asarray(values, dtype=float), q)) if values else 0.0


@dataclass(frozen=True)
class RepNumbers:
    """One replication's numbers, kept for paired deltas."""

    cost_per_job: float
    buckets: Mapping[str, float]
    step_costs: Mapping[str, Mapping[str, float]]
    won: int
    jobs_per_month: float
    leads: tuple[float, ...]
    escaped_per_100: float

    @property
    def lead_p50(self) -> float:
        return percentile(self.leads, 50)

    @property
    def lead_p90(self) -> float:
        return percentile(self.leads, 90)


@dataclass(frozen=True)
class Summary:
    cost_per_job: Stat
    lead_p50: float
    lead_p90: float
    lead_mean: float
    jobs_per_month: float
    jobs_in_flight: float
    touch_hours_per_job: float
    margin_per_job: float | None
    margin_per_month: float
    escaped_per_100: Stat


@dataclass(frozen=True)
class StepStats:
    step: str
    present: bool
    resource: str
    kind: str
    cost: Mapping[str, float]
    touch_hours: float = 0.0
    queue_days: float = 0.0
    wait_days: float = 0.0
    share_of_lead: float = 0.0
    on_longest_chain: float = 0.0
    mistakes_per_100: float = 0.0
    escaped_per_100: float = 0.0

    @property
    def cost_total(self) -> float:
        return sum(self.cost.values())


@dataclass(frozen=True)
class ResourceStats:
    id: str
    label: str
    kind: str
    people: float | None
    hours_per_month: float
    hours_free_per_month: float | None
    busy: float | None
    cost_per_month: float
    queue_days: float
    down_hours_per_month: float | None = None  # machine repair hours; None when it never breaks


@dataclass(frozen=True)
class ScenarioStats:
    run: ScenarioRun
    summary: Summary
    cost_by_bucket: Mapping[str, float]
    steps: tuple[StepStats, ...]
    resources: tuple[ResourceStats, ...]
    per_rep: Mapping[int, RepNumbers] = field(default_factory=dict)

    @property
    def id(self) -> str:
        return self.run.scenario.id


# --- labels ----------------------------------------------------------------------------------


def resource_kind(run: ScenarioRun, resource_id: str) -> str:
    resource = run.overlay.resources.get(resource_id)
    if resource is not None:
        return resource.kind
    return "outside" if run.base.is_external(resource_id) else "staff"


def resource_label(run: ScenarioRun, resource_id: str) -> str:
    """Plain name: the lane name, a `label` or `name` in twin.yaml, else the kind's name."""
    lanes = {lane.id: lane.name for lane in run.base.lanes}
    if resource_id in lanes:
        return lanes[resource_id]
    resource = run.overlay.resources.get(resource_id)
    extra = getattr(resource, "extra", {}) or {}
    for key in ("label", "name"):
        if isinstance(extra.get(key), str) and extra[key]:
            return str(extra[key])
    kind = resource.kind if resource is not None else "staff"
    twins = [
        rid
        for rid, r in run.overlay.resources.items()
        if r.kind == kind and rid != resource_id and rid not in lanes
    ]
    if twins:
        return f"{KIND_LABELS[kind]} ({resource_id.replace('_', ' ').replace('-', ' ')})"
    return KIND_LABELS[kind]


# --- grouping --------------------------------------------------------------------------------


def _job_key(record: OpRecord | JobRecord) -> tuple[int, str]:
    return record.replication, record.job_id


@dataclass(frozen=True)
class _Counted:
    jobs: tuple[JobRecord, ...]
    ops: tuple[OpRecord, ...]
    won: Mapping[int, int]

    @property
    def won_jobs(self) -> list[JobRecord]:
        return [j for j in self.jobs if j.won]


def _counted(run: ScenarioRun) -> _Counted:
    jobs = counted_jobs(run.jobs, run.facts, run.settings)
    keys = {_job_key(j) for j in jobs}
    present = set(run.canvas.step_ids)
    ops = tuple(o for o in run.ops if _job_key(o) in keys and o.step_id in present)
    won: dict[int, int] = {rep: 0 for rep in run.replications}
    for job in jobs:
        won[job.replication] = won.get(job.replication, 0) + int(job.won)
    for rep, n in won.items():
        if n == 0:
            raise ValueError(f"No won jobs finished in run {rep} of {run.scenario.id}.")
    return _Counted(tuple(jobs), ops, won)


# --- fixed cost --------------------------------------------------------------------------------


def _fixed_weights(run: ScenarioRun, ops: Iterable[OpRecord], source: str) -> dict[str, float]:
    """How one monthly fixed cost splits over steps: by the helper's runs, the lever's steps,
    or evenly over the present internal steps."""
    present = [s.id for s in run.canvas.steps if not run.canvas.is_external(s.lane)]
    if source.startswith("lever:"):
        lever = next((lv for lv in run.base.levers if lv.id == source[6:]), None)
        changed = [c.get("step") for c in (lever.changes if lever else ())]
        steps = [s for s in present if s in changed] or present
        return {s: 1.0 for s in steps}
    if source != "scenario":
        weights: dict[str, float] = defaultdict(float)
        for o in ops:
            if o.resource_id == source:
                weights[o.step_id] += o.runs or 1.0
        if weights:
            return dict(weights)
    return {s: 1.0 for s in present}


# --- per replication ---------------------------------------------------------------------------


def _rep_numbers(run: ScenarioRun, counted: _Counted, pricing: Pricing) -> dict[int, RepNumbers]:
    hpd = run.facts.hours_per_day
    by_rep_ops: dict[int, list[OpRecord]] = defaultdict(list)
    for o in counted.ops:
        by_rep_ops[o.replication].append(o)
    out: dict[int, RepNumbers] = {}
    for rep, won in counted.won.items():
        steps: dict[str, dict[str, float]] = defaultdict(lambda: dict.fromkeys(BUCKETS, 0.0))
        escaped = 0
        for o in by_rep_ops[rep]:
            escaped += o.errors_escaped
            for bucket, dollars in pricing.op_dollars(o).items():
                steps[o.step_id][bucket] += dollars / won
        for source, per_month in pricing.fixed_month().items():
            weights = _fixed_weights(run, by_rep_ops[rep], source)
            total = sum(weights.values())
            for step, w in weights.items():
                steps[step]["fixed"] += per_month * run.months / won * w / total
        buckets = {b: sum(s[b] for s in steps.values()) for b in BUCKETS}
        leads = tuple(
            lead
            for j in counted.won_jobs
            if j.replication == rep and (lead := j.lead(hpd)) is not None
        )
        out[rep] = RepNumbers(
            cost_per_job=sum(buckets.values()),
            buckets=buckets,
            step_costs={k: dict(v) for k, v in steps.items()},
            won=won,
            jobs_per_month=won / run.months,
            leads=leads,
            escaped_per_100=escaped / won * 100,
        )
    return out


# --- step table ----------------------------------------------------------------------------------


def _who(run: ScenarioRun, step_id: str) -> tuple[str, str]:
    rid = run.assign.get(step_id)
    if rid is None:
        lane = next(s.lane for s in run.base.steps if s.id == step_id)
        return lane, "outside" if run.base.is_external(lane) else resource_kind(run, lane)
    return rid, resource_kind(run, rid)


def _is_people(run: ScenarioRun, resource_id: str) -> bool:
    return resource_kind(run, resource_id) in PEOPLE_KINDS


def _step_rows(
    run: ScenarioRun, counted: _Counted, reps: Mapping[int, RepNumbers]
) -> tuple[StepStats, ...]:
    hpd = run.facts.hours_per_day
    won_total = sum(counted.won.values())
    won_keys = {_job_key(j) for j in counted.won_jobs}
    lead_total = sum(lead for j in counted.won_jobs if (lead := j.lead(hpd)) is not None)
    chains = {_job_key(j): set(j.critical_path) for j in counted.won_jobs}
    by_step: dict[str, list[OpRecord]] = defaultdict(list)
    for o in counted.ops:
        by_step[o.step_id].append(o)
    present = set(run.canvas.step_ids)
    rows: list[StepStats] = []
    for step in run.base.steps:
        resource, kind = _who(run, step.id)
        if step.id not in present:
            rows.append(StepStats(step.id, False, resource, kind, dict.fromkeys(BUCKETS, 0.0)))
            continue
        ops = by_step.get(step.id, [])
        cost = {
            b: mean(r.step_costs.get(step.id, {}).get(b, 0.0) for r in reps.values())
            for b in BUCKETS
        }
        touch = mean(
            sum(
                h
                for o in ops
                if o.replication == rep
                for rid, h in o.labor_h.items()
                if _is_people(run, rid)
            )
            / r.won
            for rep, r in reps.items()
        )
        passed = {_job_key(o) for o in ops} or {(0, "")}
        on_chain = [k for k in won_keys if step.id in chains.get(k, ())]
        chain_days = sum(o.days_h for o in ops if _job_key(o) in set(on_chain)) / hpd
        rows.append(
            StepStats(
                step=step.id,
                present=True,
                resource=resource,
                kind=kind,
                cost=cost,
                touch_hours=touch,
                queue_days=sum(o.queue_h for o in ops) / hpd / len(passed),
                wait_days=sum(o.wait_h for o in ops) / hpd / len(passed),
                share_of_lead=chain_days / lead_total if lead_total else 0.0,
                on_longest_chain=len(on_chain) / won_total,
                mistakes_per_100=sum(o.errors_made for o in ops) / won_total * 100,
                escaped_per_100=sum(o.errors_escaped for o in ops) / won_total * 100,
            )
        )
    return tuple(rows)


# --- resource table ------------------------------------------------------------------------------


def hours_free_per_month(run: ScenarioRun, resource_id: str) -> float | None:
    """Hours a month the resource has for this process; None when it has no limit."""
    weeks = run.canvas.economics.workdays_per_month / 5.0
    resource = run.overlay.resources.get(resource_id)
    if resource is None:
        return None
    count = getattr(resource, "people", None) or getattr(resource, "count", None)
    if resource.kind not in ("staff", "part_time", "overseas", "machine") or count is None:
        return None
    share = float(getattr(resource, "available", 1.0))
    return float(count) * float(getattr(resource, "hours_per_week", 40.0)) * share * weeks


def _resource_ids(run: ScenarioRun, ops: Iterable[OpRecord]) -> list[str]:
    ids = [lane.id for lane in run.canvas.internal_lanes]
    for o in ops:
        for rid in (o.resource_id, *o.labor_h):
            if rid and rid not in ids and not run.base.is_external(rid):
                ids.append(rid)
    return ids


def _resource_rows(
    run: ScenarioRun, counted: _Counted, pricing: Pricing
) -> tuple[ResourceStats, ...]:
    hpd = run.facts.hours_per_day
    reps = list(counted.won)
    hours: dict[str, dict[int, float]] = defaultdict(lambda: dict.fromkeys(reps, 0.0))
    dollars: dict[str, dict[int, float]] = defaultdict(lambda: dict.fromkeys(reps, 0.0))
    queues: dict[str, list[float]] = defaultdict(list)
    for o in counted.ops:
        for rid, h in o.labor_h.items():
            hours[rid][o.replication] += h
            dollars[rid][o.replication] += h * pricing.rate(rid)
        if o.resource_id is None:
            continue
        queues[o.resource_id].append(o.queue_h / hpd)
        if o.resource_kind in ("outsourced", "overseas"):
            hours[o.resource_id][o.replication] += o.vendor_h
        elif o.resource_kind in ("agent", "system"):
            hours[o.resource_id][o.replication] += o.work_h
        if o.resource_kind not in PEOPLE_KINDS:
            priced = pricing.op_dollars(o)
            labor = sum(h * pricing.rate(rid) for rid, h in o.labor_h.items())
            escapes = o.errors_escaped * pricing.escape_cost(o.step_id)
            dollars[o.resource_id][o.replication] += sum(priced.values()) - labor - escapes
    fees = pricing.fixed_month()
    rows = []
    for rid in _resource_ids(run, counted.ops):
        kind = resource_kind(run, rid)
        per_month = mean(hours[rid][r] for r in reps) / run.months
        free = hours_free_per_month(run, rid)
        resource = run.overlay.resources.get(rid)
        people = getattr(resource, "people", None) or getattr(resource, "count", None)
        q = queues.get(rid, [])
        rows.append(
            ResourceStats(
                id=rid,
                label=resource_label(run, rid),
                kind=kind,
                people=float(people) if people is not None and free is not None else None,
                hours_per_month=per_month,
                hours_free_per_month=free,
                busy=per_month / free if free else None,
                cost_per_month=mean(dollars[rid][r] for r in reps) / run.months + fees.get(rid, 0),
                queue_days=sum(q) / len(q) if q else 0.0,
                down_hours_per_month=run.down_hours_per_month.get(rid),
            )
        )
    return tuple(rows)


# --- scenario ------------------------------------------------------------------------------------


def contribution_per_job(run: ScenarioRun) -> float | None:
    econ = run.canvas.economics
    return econ.job_value * econ.contribution_pct if econ.job_value else None


def analyze(run: ScenarioRun) -> ScenarioStats:
    """Summary, step table and resource table for one scenario. Raises ValueError when a
    replication has no won job (the scenario then fails with that sentence)."""
    if run.problem:
        raise ValueError(run.problem)
    counted = _counted(run)
    pricing = Pricing.of(run)
    reps = _rep_numbers(run, counted, pricing)
    steps = _step_rows(run, counted, reps)
    leads = [x for r in reps.values() for x in r.leads]
    level = run.settings.confidence
    cost = t_stat([r.cost_per_job for r in reps.values()], level)
    jobs_per_month = mean(r.jobs_per_month for r in reps.values())
    contribution = contribution_per_job(run)
    margin_job = contribution - cost.mean if contribution is not None else None
    lead_mean = mean(leads) if leads else 0.0
    summary = Summary(
        cost_per_job=cost,
        lead_p50=percentile(leads, 50),
        lead_p90=percentile(leads, 90),
        lead_mean=lead_mean,
        jobs_per_month=jobs_per_month,
        jobs_in_flight=jobs_per_month * lead_mean / run.canvas.economics.workdays_per_month,
        touch_hours_per_job=sum(s.touch_hours for s in steps),
        margin_per_job=margin_job,
        margin_per_month=(margin_job if margin_job is not None else -cost.mean) * jobs_per_month,
        escaped_per_100=t_stat([r.escaped_per_100 for r in reps.values()], level),
    )
    return ScenarioStats(
        run=run,
        summary=summary,
        cost_by_bucket={b: mean(r.buckets[b] for r in reps.values()) for b in BUCKETS},
        steps=steps,
        resources=_resource_rows(run, counted, pricing),
        per_rep=reps,
    )


# --- against today (T-283) -----------------------------------------------------------------------

SURE_LEVELS = ("very_likely_better", "maybe_better", "maybe_worse", "very_likely_worse")


@dataclass(frozen=True)
class Delta:
    """Option minus today, paired by replication (same random draws, REQ-245)."""

    cost_per_job: Stat
    lead_p50: Stat
    lead_p90: Stat
    escaped_per_100: Stat
    margin_per_month: float
    gaps: tuple[float, ...]  # cost per job, option minus today, one per replication
    wins: int  # replications where the option was cheaper
    runs: int

    @property
    def level(self) -> str:
        return sure_level(self.cost_per_job)


def sure_level(cost_delta: Stat) -> str:
    """How sure we are on cost per job: the 95% range clear of zero, or not."""
    if cost_delta.high < 0:
        return "very_likely_better"
    if cost_delta.low > 0:
        return "very_likely_worse"
    return "maybe_better" if cost_delta.mean < 0 else "maybe_worse"


def paired_delta(option: ScenarioStats, today: ScenarioStats) -> Delta:
    reps = sorted(set(option.per_rep) & set(today.per_rep))
    if not reps:
        raise ValueError("The option and today share no test runs, so they cannot be paired.")

    def diff(get: str) -> list[float]:
        return [getattr(option.per_rep[r], get) - getattr(today.per_rep[r], get) for r in reps]

    gaps = diff("cost_per_job")
    level = today.run.settings.confidence
    return Delta(
        cost_per_job=t_stat(gaps, level),
        lead_p50=t_stat(diff("lead_p50"), level),
        lead_p90=t_stat(diff("lead_p90"), level),
        escaped_per_100=t_stat(diff("escaped_per_100"), level),
        margin_per_month=option.summary.margin_per_month - today.summary.margin_per_month,
        gaps=tuple(gaps),
        wins=sum(1 for g in gaps if g < 0),
        runs=len(reps),
    )


@dataclass(frozen=True)
class Check:
    ok: bool
    reasons: tuple[str, ...]


def qualifies(delta: Delta, today: ScenarioStats, *, unit: str) -> Check:
    """The D-169 checks in plain sentences, worst first. Limits come from today's settings."""
    s = today.run.settings
    reasons: list[str] = []
    if delta.lead_p90.mean > s.slower_limit * today.summary.lead_p90:
        reasons.append(
            f"It is more than {s.slower_limit * 100:g}% slower than today on a slow {unit}."
        )
    if delta.escaped_per_100.mean > s.escape_limit:
        more = max(1, round(delta.escaped_per_100.mean))
        reasons.append(f"About {more} more wrong {unit}s in 100 get through.")
    if delta.margin_per_month <= 0:
        if delta.cost_per_job.mean > 0:
            reasons.append(
                f"It costs ${round(delta.cost_per_job.mean):,} more per {unit} than today."
            )
        else:
            reasons.append("It does not add money each month.")
    return Check(not reasons, tuple(reasons))


@dataclass(frozen=True)
class Payback:
    months: float | None  # None: it never pays back
    gain_per_month: float


def payback(build_cost: float, gain_per_month: float) -> Payback:
    """Months to earn back the set-up cost (REQ-252). 0 when there is nothing to set up."""
    if build_cost <= 0:
        return Payback(0.0, gain_per_month)
    if gain_per_month <= 0:
        return Payback(None, gain_per_month)
    return Payback(build_cost / gain_per_month, gain_per_month)


def build_cost(run: ScenarioRun) -> float:
    """Lever build costs plus any scenario set-up cost."""
    levers = {lv.id: lv for lv in run.base.levers}
    total = sum(levers[i].build_cost for i in run.scenario.levers if i in levers)
    extra = run.scenario.extra.get("build_cost", 0)
    return float(total) + float(extra if isinstance(extra, int | float) else 0)


def run_cost_month(run: ScenarioRun) -> float:
    """Lever run costs and helper monthly fees, a month."""
    return sum(Pricing.of(run).fixed_month().values())


@dataclass(frozen=True)
class Option:
    """One scenario that is not today, ready to judge."""

    id: str
    label: str
    stats: ScenarioStats
    delta: Delta
    eligible: bool = True  # live mixes are never the pick (D-174)


@dataclass(frozen=True)
class NotPicked:
    scenario: str
    label: str
    reason: str


@dataclass(frozen=True)
class Pick:
    kind: str  # switch | switch_maybe | keep_today | only_today | incomplete
    scenario: str | None
    checks: Mapping[str, Check]
    not_picked: tuple[NotPicked, ...]


def choose(today: ScenarioStats | None, options: Sequence[Option], *, unit: str) -> Pick:
    """D-169: the option with the most money a month whose slow jobs are at most
    `slower_limit` slower than today and that lets at most `escape_limit` more mistakes in
    100 through (both from settings)."""
    if today is None:
        return Pick("incomplete", None, {}, ())
    checks = {o.id: qualifies(o.delta, today, unit=unit) for o in options}
    if not options:
        return Pick("only_today", None, checks, ())
    good = [o for o in options if o.eligible and checks[o.id].ok]
    best = max(good, key=lambda o: o.delta.margin_per_month) if good else None
    not_picked = []
    for o in options:
        if best is not None and o.id == best.id:
            continue
        if checks[o.id].reasons:
            reason = checks[o.id].reasons[0]
        elif not o.eligible:
            reason = "It is a mix you built here. Copy it into twin.yaml to make it a choice."
        else:
            reason = f"It adds less money: ${round(o.delta.margin_per_month):,} a month."
        not_picked.append(NotPicked(o.id, o.label, reason))
    if best is None:
        return Pick("keep_today", None, checks, tuple(not_picked))
    kind = "switch" if best.delta.level == "very_likely_better" else "switch_maybe"
    return Pick(kind, best.id, checks, tuple(not_picked))


# --- forecast from today's state (REQ-264) --------------------------------------------------------


@dataclass(frozen=True)
class OpenJobForecast:
    """One job open at the start. Hours count from `as_of` on the run clock."""

    job_id: str
    priority: int | None
    due_h: float | None
    finish_p50_h: float | None  # None: not done inside the horizon in that share of runs
    finish_p90_h: float | None
    late_chance: float | None  # None when the job has no due date
    days_late: tuple[float, float] = (0.0, 0.0)  # working days late, P50 and P90 (0 when on time)


@dataclass(frozen=True)
class Forecast:
    as_of: str | None
    open_jobs: tuple[OpenJobForecast, ...]
    on_time_share: float | None  # over jobs with a due date; None when none could be judged
    jobs_with_due: int
    late: tuple[str, ...]  # open jobs at or over the late chance, worst first
    clear_p50_h: float | None  # when the last open job is done
    clear_p90_h: float | None
    backlog_h: Mapping[str, float]  # in-house resource id -> hours of work in the open jobs


def nearest_rank(values: Sequence[float], q: float) -> float | None:
    """The q-th percentile by nearest rank; None when it falls on an unfinished run (inf)."""
    if not values:
        return None
    ordered = sorted(values)
    rank = max(0, -int(-q / 100 * len(ordered) // 1) - 1)
    value = ordered[min(rank, len(ordered) - 1)]
    return None if value == float("inf") else value


def _late(job: JobRecord, horizon_end: float) -> bool | None:
    """True late, False on time, None when the run ended before it could tell."""
    if job.due_h is None:
        return None
    if job.finished_h is None:
        return True if job.due_h <= horizon_end else None
    return job.finished_h > job.due_h


def forecast(run: ScenarioRun) -> Forecast | None:
    """Finish P50/P90 and late chance per open job, on-time share, the late list, when the
    queue clears, and backlog hours at the start. None when the run has no state."""
    jobs = [j for j in run.jobs if j.won or j.open_at_start]
    open_jobs = [j for j in jobs if j.open_at_start]
    if not open_jobs and not any(j.due_h is not None for j in jobs):
        return None
    f, s = run.facts, run.settings
    start = f.start_h
    horizon_end = start + (f.warmup_days + f.horizon_days) * f.hours_per_day
    inf = float("inf")

    def done(j: JobRecord) -> float:
        return inf if j.finished_h is None else j.finished_h - start

    by_job: dict[str, list[JobRecord]] = defaultdict(list)
    for j in open_jobs:
        by_job[j.job_id].append(j)
    hpd = f.hours_per_day
    rows = []
    for job_id, runs in by_job.items():
        finishes = [done(j) for j in runs]
        judged = [x for j in runs if (x := _late(j, horizon_end)) is not None]
        due_h = None if runs[0].due_h is None else runs[0].due_h - start
        late_days = (
            [max(finish - due_h, 0.0) / hpd for finish in finishes] if due_h is not None else None
        )
        rows.append(
            OpenJobForecast(
                job_id=job_id,
                priority=runs[0].priority,
                due_h=due_h,
                finish_p50_h=nearest_rank(finishes, 50),
                finish_p90_h=nearest_rank(finishes, 90),
                late_chance=sum(judged) / len(judged) if judged else None,
                days_late=(
                    (percentile(late_days, 50), percentile(late_days, 90))
                    if late_days is not None
                    else (0.0, 0.0)
                ),
            )
        )
    shares = []
    for rep in run.replications:
        judged = [
            x for j in jobs if j.replication == rep and (x := _late(j, horizon_end)) is not None
        ]
        if judged:
            shares.append(1 - sum(judged) / len(judged))
    late = sorted(
        (r for r in rows if r.late_chance is not None and r.late_chance >= s.late_chance),
        key=lambda r: (-(r.late_chance or 0), -(r.finish_p90_h or inf)),
    )
    clears = [
        max((done(j) for j in open_jobs if j.replication == rep), default=0.0)
        for rep in run.replications
    ]
    open_keys = {(j.replication, j.job_id) for j in open_jobs}
    backlog: dict[str, float] = defaultdict(float)
    for o in run.ops:
        if (o.replication, o.job_id) in open_keys:
            for rid, h in o.labor_h.items():
                backlog[rid] += h / len(run.replications)
    return Forecast(
        as_of=f.as_of,
        open_jobs=tuple(rows),
        on_time_share=mean(shares) if shares else None,
        jobs_with_due=len({j.job_id for j in jobs if j.due_h is not None}),
        late=tuple(r.job_id for r in late[: s.late_list_max]),
        clear_p50_h=nearest_rank(clears, 50) if open_jobs else None,
        clear_p90_h=nearest_rank(clears, 90) if open_jobs else None,
        backlog_h=dict(backlog),
    )


def work_date(
    as_of: str,
    days: float,
    *,
    workdays: Sequence[int] = (0, 1, 2, 3, 4),
    holidays: Sequence[str] = (),
) -> str:
    """The working day `days` working days after `as_of` (part days finish that day)."""
    off = set(holidays)
    day = date.fromisoformat(as_of[:10])

    def working(d: date) -> bool:
        return d.weekday() in workdays and d.isoformat() not in off

    while not working(day):
        day += timedelta(days=1)
    for _ in range(int(days)):
        day += timedelta(days=1)
        while not working(day):
            day += timedelta(days=1)
    return day.isoformat()
