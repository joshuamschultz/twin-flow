"""Optimize any process: who does each step, levers, people per lane (TF-007 T-299, REQ-260).

The search space comes from config (`optimize:` in process-defaults.yaml, a project file
overrides it): per step the resources it may take (no agent on hands work, D-162; outside
lanes stay fixed), canvas levers on or off, and people per lane within bounds. A point in
the space uses the shared `LeverSpace` (twinflow.modules.space), with these keys:

- `step:<id>`: a resource id, or "" to keep today's resource;
- `lever:<id>`: true or false;
- `people:<lane>`: people in that lane.

The score is dollars per won job: cost per job (with the pay of people added or taken
away) plus a weight on lead time P90 and on escaped errors per 100. A mix passes the D-169
limits when its slow jobs are at most `slower_limit` slower than today and it lets at most
`escape_limit` more errors in 100 through.

Method: screen with few replications (every mix on the same draws, common random numbers),
then race the best few with more replications, paired with today run for run, and rank
them on t-ranges of the paired gaps. The screen walks every mix when they fit the budget,
else takes greedy steps from today (best one-change neighbour, until none is better). It
has no random choices, so a seed gives one answer. `search` takes any `measure(point,
replications)`, so tests use a fake with a known best; `optimize_project` runs the real
engine on a project folder.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from twinflow.model.loader import dump_document
from twinflow.modules.space import Choice, Domain, IntRange, LeverSpace
from twinflow.process.analysis import KIND_LABELS, Stat, analyze, payback, t_stat
from twinflow.process.canvas import Canvas
from twinflow.process.overlay import TODAY, Overlay, Scenario, resolve_assignments
from twinflow.process.settings import DEFAULTS_FILE, load_analysis_settings, load_defaults

STEP, LEVER, PEOPLE = "step:", "lever:", "people:"
KEEP = ""  # a step keeps today's resource
SCENARIO_ID = "optimized"
METHODS = ("auto", "grid", "greedy")
PEOPLE_SAVINGS = ("process_share", "full")

Point = dict[str, Any]
_PLAIN = re.compile(r"[A-Za-z][A-Za-z0-9_.-]*")  # a YAML word that needs no quotes


# --- settings ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class OptimizeSettings:
    """The `optimize:` block of process-defaults.yaml plus the D-169 limits from `analysis:`."""

    budget: int
    method: str
    screen_replications: int
    race_top: int
    race_replications: int
    volume_x: float
    lead_weight: float
    escape_weight: float
    resource_kinds: tuple[str, ...]
    steps: Mapping[str, tuple[str, ...]]
    levers: str | tuple[str, ...]
    lanes: str | tuple[str, ...]
    people_change: int
    people_min: int
    people_savings: str  # process_share | full
    weeks_per_month: float
    slower_limit: float
    escape_limit: float
    confidence: float

    @classmethod
    def load(cls, project_dir: str | Path | None) -> OptimizeSettings:
        block = load_defaults(project_dir).get("optimize") or {}
        analysis = load_analysis_settings(project_dir)

        def get(path: str, ok: Callable[[Any], bool], rule: str) -> Any:
            node: Any = block
            for key in path.split("."):
                if not isinstance(node, Mapping) or key not in node:
                    raise ValueError(f"optimize.{path} is missing from {DEFAULTS_FILE}")
                node = node[key]
            try:
                good = bool(ok(node))
            except TypeError:
                good = False
            if not good:
                raise ValueError(f"optimize.{path} must be {rule}, not {node!r}")
            return node

        def count(path: str, low: int = 1) -> int:
            return int(
                get(path, lambda v: isinstance(v, int) and v >= low, f"a whole number from {low}")
            )

        def number(path: str) -> float:
            return float(get(path, lambda v: v >= 0, "0 or more"))

        def pick(path: str) -> str | tuple[str, ...]:
            value = get(
                path,
                lambda v: v in ("all", "none") or isinstance(v, list),
                "all, none, or a list of ids",
            )
            return value if isinstance(value, str) else tuple(str(v) for v in value)

        steps = get("space.steps", lambda v: isinstance(v, Mapping), "a map of step id to ids")
        return cls(
            budget=count("budget"),
            method=str(get("method", lambda v: v in METHODS, ", ".join(METHODS))),
            screen_replications=count("screen_replications"),
            race_top=count("race_top", 0),
            race_replications=count("race_replications", 2),
            volume_x=float(get("volume_x", lambda v: v > 0, "above 0")),
            lead_weight=number("weights.lead_p90_day"),
            escape_weight=number("weights.escaped_per_100"),
            resource_kinds=tuple(
                str(k) for k in get("space.resource_kinds", lambda v: isinstance(v, list), "a list")
            ),
            steps={str(k): tuple(str(r) for r in v or ()) for k, v in steps.items()},
            levers=pick("space.levers"),
            lanes=pick("space.lanes"),
            people_change=count("space.people_change", 0),
            people_min=count("space.people_min", 0),
            people_savings=str(
                get("people_savings", lambda v: v in PEOPLE_SAVINGS, " or ".join(PEOPLE_SAVINGS))
            ),
            weeks_per_month=float(get("people_cost.weeks_per_month", lambda v: v > 0, "above 0")),
            slower_limit=analysis.slower_limit,
            escape_limit=analysis.escape_limit,
            confidence=analysis.confidence,
        )


# --- what a measure returns ----------------------------------------------------------------------


@dataclass(frozen=True)
class Numbers:
    cost_per_job: float
    lead_p90: float
    escaped_per_100: float


@dataclass(frozen=True)
class Measured:
    """One mix over some replications: numbers per replication (the CRN pairing key)."""

    per_rep: Mapping[int, Numbers]
    problem: str | None = None


Measure = Callable[[Mapping[str, Any], int], Measured]


@dataclass(frozen=True)
class Candidate:
    point: Point
    label: str
    changes: tuple[str, ...]
    numbers: Numbers | None  # means over replications; None when the mix did not run
    score: float | None
    vs_today: Mapping[str, Stat]  # paired gaps, option minus today
    ok: bool
    reasons: tuple[str, ...]  # why it fails the limits, worst first
    runs: int
    wins: int = 0  # paired runs where the score beat today
    raced: bool = False
    pareto: bool = False


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values)


def _key(point: Mapping[str, Any]) -> tuple[tuple[str, Any], ...]:
    return tuple(sorted(point.items()))


# --- words ---------------------------------------------------------------------------------------


def _money(x: float) -> str:
    return f"${abs(x):,.0f}"


def describe(
    point: Mapping[str, Any], today: Mapping[str, Any], names: Mapping[str, str]
) -> list[str]:
    """The changes from today in plain words, in space order."""

    def name(i: str) -> str:
        return names.get(i, i)

    out = []
    for key, value in point.items():
        if value == today.get(key):
            continue
        kind, _, item = key.partition(":")
        if kind == "step":
            who = "today's team" if value == KEEP else name(str(value))
            out.append(f"{who} does {name(item)}")
        elif kind == "lever":
            out.append(name(item) if value else f"without {name(item)}")
        elif kind == "people":
            out.append(f"{value} people in {name(item)} (today {today.get(key)})")
    return out


@dataclass(frozen=True)
class PeopleFacts:
    """One lane's pay facts: name, loaded rate an hour, hours a week, share on this process."""

    label: str
    rate: float
    hours_per_week: float
    available: float = 1.0


@dataclass(frozen=True)
class PeopleChange:
    lane: str
    label: str
    change: int  # people, mix minus today
    freed_hours_per_week: float  # process hours a week given up (negative: added)
    cash_per_month: float  # pay saved a month by `people_savings` (negative: costs more)
    caution: str

    def to_json(self) -> dict[str, Any]:
        return {
            "lane": self.lane,
            "label": self.label,
            "change": self.change,
            "freed_hours_per_week": self.freed_hours_per_week,
            "cash_per_month": self.cash_per_month,
            "caution": self.caution,
        }


def people_changes(
    people: Mapping[str, int],
    today: Mapping[str, int],
    lanes: Mapping[str, PeopleFacts],
    settings: OptimizeSettings,
) -> list[PeopleChange]:
    """Cash and freed hours for each lane whose people count changes. Cash counts only the
    process share of the week unless `people_savings` is `full`; freed hours are the
    process share either way. A cut saves cash only if those hours go to other paid work."""
    out = []
    for lane, n in people.items():
        facts = lanes.get(lane)
        if facts is None:
            continue
        change = int(n) - int(today[lane])
        share = 1.0 if settings.people_savings == "full" else facts.available
        freed = -change * facts.hours_per_week * facts.available
        cash = -change * facts.hours_per_week * share * facts.rate * settings.weeks_per_month
        if change < 0:
            caution = (
                f"Saves {_money(cash)} a month only if the {freed:g} freed hours a week "
                f"in {facts.label} go to other paid work."
            )
        else:
            caution = (
                f"Costs {_money(cash)} a month: {-freed:g} more paid hours a week in {facts.label}."
            )
        out.append(PeopleChange(lane, facts.label, change, freed, cash, caution))
    return out


def people_cost_per_job(changes: Sequence[PeopleChange], jobs_per_month: float) -> float:
    """The pay change spread over a month's jobs: what ranks a mix (added cost is positive)."""
    if jobs_per_month <= 0:
        return 0.0
    return -sum(c.cash_per_month for c in changes) / jobs_per_month


# --- the search ----------------------------------------------------------------------------------


@dataclass
class _Judge:
    today: Point
    settings: OptimizeSettings
    names: Mapping[str, str]
    unit: str

    def score(self, n: Numbers) -> float:
        s = self.settings
        return n.cost_per_job + s.lead_weight * n.lead_p90 + s.escape_weight * n.escaped_per_100

    def candidate(
        self, point: Point, got: Measured, base: Measured, raced: bool = False
    ) -> Candidate:
        changes = tuple(describe(point, self.today, self.names))
        label = "; ".join(changes) or "Today"
        reps = sorted(set(got.per_rep) & set(base.per_rep))
        if got.problem or not reps:
            words = got.problem or "It shares no test runs with today."
            return Candidate(point, label, changes, None, None, {}, False, (words,), 0, raced=raced)
        mine = [got.per_rep[r] for r in reps]
        theirs = [base.per_rep[r] for r in reps]
        level = self.settings.confidence

        def gap(get: Callable[[Numbers], float]) -> Stat:
            return t_stat([get(a) - get(b) for a, b in zip(mine, theirs, strict=True)], level)

        vs = {
            "cost_per_job": gap(lambda n: n.cost_per_job),
            "lead_p90": gap(lambda n: n.lead_p90),
            "escaped_per_100": gap(lambda n: n.escaped_per_100),
            "score": gap(self.score),
        }
        numbers = Numbers(
            _mean([n.cost_per_job for n in mine]),
            _mean([n.lead_p90 for n in mine]),
            _mean([n.escaped_per_100 for n in mine]),
        )
        today_lead = _mean([n.lead_p90 for n in theirs])
        reasons = []
        s = self.settings
        if vs["lead_p90"].mean > s.slower_limit * today_lead:
            reasons.append(
                f"It is more than {s.slower_limit * 100:g}% slower than today "
                f"on a slow {self.unit}."
            )
        if vs["escaped_per_100"].mean > s.escape_limit:
            more = max(1, round(vs["escaped_per_100"].mean))
            reasons.append(f"About {more} more wrong {self.unit}s in 100 get through.")
        wins = sum(1 for a, b in zip(mine, theirs, strict=True) if self.score(a) < self.score(b))
        return Candidate(
            point,
            label,
            changes,
            numbers,
            self.score(numbers),
            vs,
            not reasons,
            tuple(reasons),
            len(reps),
            wins,
            raced,
        )


def _rank(c: Candidate) -> tuple[bool, float]:
    return (not c.ok, c.score if c.score is not None else float("inf"))


def _pareto(cands: Sequence[Candidate]) -> list[Candidate]:
    """Mark the mixes no other mix beats on both cost and lead time."""
    ran = [c for c in cands if c.numbers is not None]
    out = []
    for c in cands:
        n = c.numbers
        front = n is not None and not any(
            o.numbers.cost_per_job <= n.cost_per_job
            and o.numbers.lead_p90 <= n.lead_p90
            and (o.numbers.cost_per_job < n.cost_per_job or o.numbers.lead_p90 < n.lead_p90)
            for o in ran
            if o.numbers is not None
        )
        out.append(replace(c, pareto=front))
    return out


@dataclass(frozen=True)
class OptimizeResult:
    method: str
    settings: OptimizeSettings
    space: LeverSpace
    today: Candidate
    screened: tuple[Candidate, ...]  # every mix in the screen, best first
    options: tuple[Candidate, ...]  # the race, best first
    recommended: Candidate | None
    runs_used: int
    unit: str = "job"
    notes: tuple[str, ...] = field(default=())
    lanes: Mapping[str, PeopleFacts] = field(default_factory=dict)

    def to_json(self) -> dict[str, Any]:
        return _result_json(self)

    def people_of(self, c: Candidate) -> list[PeopleChange]:
        """Pay and freed hours of a mix's people changes against today."""
        people = scenario_parts(c.point, self.today.point)[2]
        today = {
            k[len(PEOPLE) :]: int(v) for k, v in self.today.point.items() if k.startswith(PEOPLE)
        }
        return people_changes(people, today, self.lanes, self.settings)


def search(
    space: LeverSpace,
    today: Mapping[str, Any],
    measure: Measure,
    settings: OptimizeSettings,
    *,
    names: Mapping[str, str] | None = None,
    unit: str = "job",
    lanes: Mapping[str, PeopleFacts] | None = None,
) -> OptimizeResult:
    """Screen the space, race the best few against today, pick one (or keep today)."""
    s = settings
    base_point = dict(today)
    judge = _Judge(base_point, s, names or {}, unit)
    base = measure(base_point, s.screen_replications)
    if base.problem or not base.per_rep:
        raise ValueError(f"Today does not run: {base.problem or 'no finished jobs'}")
    today_c = judge.candidate(base_point, base, base)
    seen: dict[tuple[tuple[str, Any], ...], Candidate] = {_key(base_point): today_c}
    used = 0

    def screen(point: Point) -> Candidate | None:
        nonlocal used
        key = _key(point)
        if key in seen:
            return seen[key]
        if used >= s.budget:
            return None
        used += 1
        seen[key] = judge.candidate(point, measure(point, s.screen_replications), base)
        return seen[key]

    size = space.grid_size() - 1
    method = s.method if s.method != "auto" else ("grid" if size <= s.budget else "greedy")
    if method == "grid":
        for point in space.grid():
            if used >= s.budget:
                break
            screen(point)
    else:
        current = today_c
        while used < s.budget:
            near = [c for p in space.neighbors(current.point) if (c := screen(p)) is not None]
            step_to = min([current, *near], key=_rank)
            if step_to is current or _rank(step_to) >= _rank(current):
                break
            current = step_to
    screened = sorted((c for k, c in seen.items() if k != _key(base_point)), key=_rank)
    finalists = [c for c in screened if c.ok and c.numbers is not None][: s.race_top]
    options: list[Candidate] = []
    if finalists:
        race_base = measure(base_point, s.race_replications)
        for c in finalists:
            got = measure(c.point, s.race_replications)
            options.append(judge.candidate(c.point, got, race_base, raced=True))
        options.sort(key=lambda c: (not c.ok, c.vs_today["score"].mean if c.vs_today else 0.0))
    best = next((c for c in options if c.ok and c.vs_today and c.vs_today["score"].mean < 0), None)
    marked = _pareto([today_c, *screened])
    return OptimizeResult(
        method=method,
        settings=s,
        space=space,
        today=marked[0],
        screened=tuple(marked[1:]),
        options=tuple(options),
        recommended=best,
        runs_used=used,
        unit=unit,
        lanes=dict(lanes or {}),
    )


# --- the answer as JSON --------------------------------------------------------------------------


def _stat_json(x: Stat) -> dict[str, float]:
    return {"mean": x.mean, "low": x.low, "high": x.high}


def _numbers_json(c: Candidate) -> dict[str, Any]:
    n = c.numbers
    return {
        "cost_per_job": None if n is None else n.cost_per_job,
        "lead_p90": None if n is None else n.lead_p90,
        "escaped_per_100": None if n is None else n.escaped_per_100,
        "score": c.score,
    }


def _sure(score: Stat) -> str:
    if score.high < 0:
        return "very_likely_better"
    if score.low > 0:
        return "very_likely_worse"
    return "maybe_better" if score.mean < 0 else "maybe_worse"


def scenario_parts(
    point: Mapping[str, Any], today: Mapping[str, Any]
) -> tuple[list[str], dict[str, str], dict[str, int]]:
    """Levers on, step assignments, and people changes of a point."""
    levers = [k[len(LEVER) :] for k, v in point.items() if k.startswith(LEVER) and v]
    assign = {k[len(STEP) :]: str(v) for k, v in point.items() if k.startswith(STEP) and v != KEEP}
    people = {
        k[len(PEOPLE) :]: int(v)
        for k, v in point.items()
        if k.startswith(PEOPLE) and v != today.get(k)
    }
    return levers, assign, people


def _flow(value: Any) -> str:
    if isinstance(value, Mapping):
        return "{" + ", ".join(f"{k}: {_flow(v)}" for k, v in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ", ".join(_flow(v) for v in value) + "]"
    text = str(value)
    return text if _PLAIN.fullmatch(text) else json.dumps(text)


def _space_json(space: LeverSpace) -> dict[str, Any]:
    steps: dict[str, list[str]] = {}
    levers: list[str] = []
    lanes: dict[str, list[int]] = {}
    for key, domain in space.domains.items():
        kind, _, item = key.partition(":")
        values = domain.values()
        if kind == "step":
            steps[item] = [str(v) for v in values if v != KEEP]
        elif kind == "lever":
            levers.append(item)
        elif kind == "people":
            lanes[item] = [int(min(values)), int(max(values))]
    return {"size": space.grid_size(), "steps": steps, "levers": levers, "lanes": lanes}


def _reasons(r: OptimizeResult, best: Candidate) -> list[str]:
    unit, s = r.unit, r.settings
    vs = best.vs_today
    cost, lead, esc = vs["cost_per_job"], vs["lead_p90"], vs["escaped_per_100"]
    word = "less" if cost.mean < 0 else "more"
    out = [
        f"{_money(cost.mean)} {word} per {unit} than today "
        f"(95% range {cost.low:+,.0f} to {cost.high:+,.0f}).",
        f"Slow {unit}s (9 in 10 finish within): {abs(lead.mean):.1f} working days "
        f"{'faster' if lead.mean <= 0 else 'slower'} (limit {s.slower_limit * 100:g}% slower).",
        f"Escaped errors: {esc.mean:+.1f} in 100 {unit}s (limit +{s.escape_limit:g}).",
        f"Better than today in {best.wins} of {best.runs} paired runs.",
    ]
    out += [c.caution for c in r.people_of(best)]
    if scenario_parts(best.point, r.today.point)[2]:
        out.append(
            "People per lane is not a twin.yaml scenario setting; save that part as the "
            "what-if below."
        )
    return out


def _headline(r: OptimizeResult) -> str:
    best = r.recommended
    tried = len(r.screened)
    if best is None:
        return f"Keep today: none of the {tried} mixes tried beat it within the limits."
    cost, lead = best.vs_today["cost_per_job"], best.vs_today["lead_p90"]
    money = f"{_money(cost.mean)} {'less' if cost.mean < 0 else 'more'} per {r.unit}"
    days = (
        f"{abs(lead.mean):.0f} days {'faster' if lead.mean <= 0 else 'slower'} on a slow {r.unit}"
    )
    return f"Use {best.label}: {money}, {days}."


def _result_json(r: OptimizeResult) -> dict[str, Any]:
    s = r.settings
    options = []
    for rank, c in enumerate(r.options, start=1):
        options.append(
            {
                "id": f"option-{rank}",
                "rank": rank,
                "label": c.label,
                "changes": list(c.changes),
                **_numbers_json(c),
                "vs_today": {k: _stat_json(v) for k, v in c.vs_today.items()},
                "sure": _sure(c.vs_today["score"]) if c.vs_today else None,
                "ok": c.ok,
                "reasons": list(c.reasons),
                "runs": c.runs,
                "wins": c.wins,
                "people": [p.to_json() for p in r.people_of(c)],
                "cautions": [p.caution for p in r.people_of(c)],
            }
        )
    best = r.recommended
    rec_id = twin_yaml = whatif_yaml = None
    scenario: dict[str, Any] | None = None
    whatif: dict[str, Any] | None = None
    reasons: list[str] = []
    if best is not None:
        rec_id = options[r.options.index(best)]["id"]
        levers, assign, people = scenario_parts(best.point, r.today.point)
        scenario = {"id": SCENARIO_ID, "name": best.label}
        if levers:
            scenario["levers"] = levers
        if assign:
            scenario["assign"] = assign
        twin_yaml = "- " + _flow(scenario) + "\n"
        if people:
            changes = {f"lanes[{lane}].people": n for lane, n in people.items()}
            whatif = {"label": "People the search picked", "kind": "labor", "changes": changes}
            whatif_yaml = dump_document(whatif)
        reasons = _reasons(r, best)
    return {
        "method": r.method,
        "budget": s.budget,
        "runs_used": r.runs_used,
        "screen_replications": s.screen_replications,
        "race_replications": s.race_replications,
        "volume_x": s.volume_x,
        "unit": r.unit,
        "weights": {"lead_p90_day": s.lead_weight, "escaped_per_100": s.escape_weight},
        "limits": {"slower_limit": s.slower_limit, "escape_limit": s.escape_limit},
        "space": _space_json(r.space),
        "today": _numbers_json(r.today),
        "options": options,
        "screened": [
            {"label": c.label, **_numbers_json(c), "ok": c.ok, "pareto": c.pareto}
            for c in r.screened
        ],
        "pareto": [
            {"label": c.label, **_numbers_json(c)}
            for c in sorted(
                (c for c in (r.today, *r.screened) if c.pareto and c.numbers is not None),
                key=lambda c: c.numbers.cost_per_job if c.numbers else 0.0,
            )
        ],
        "recommended": rec_id,
        "scenario": scenario,
        "twin_yaml": twin_yaml,
        "whatif": whatif,
        "whatif_yaml": whatif_yaml,
        "headline": _headline(r),
        "reasons": [*reasons, *r.notes],
    }


# --- a project folder on the real engine ---------------------------------------------------------


def _choices(value: str | tuple[str, ...], every: Sequence[str], what: str) -> list[str]:
    if value == "all":
        return list(every)
    if value == "none":
        return []
    missing = [v for v in value if v not in every]
    if missing:
        raise ValueError(f'optimize: "{missing[0]}" is not a {what} in this project')
    return list(value)


def build_space(
    canvas: Canvas, overlay: Overlay, settings: OptimizeSettings
) -> tuple[dict[str, Domain], Point]:
    """The search space and today's point, from config. Outside lanes stay fixed; an agent
    never takes hands work (D-162)."""
    domains: dict[str, Domain] = {}
    today: Point = {}
    lane_ids = {lane.id for lane in canvas.lanes}
    for step in canvas.steps:
        if canvas.is_external(step.lane):
            continue
        listed = settings.steps.get(step.id)
        if listed is None:
            listed = tuple(
                rid
                for rid, r in overlay.resources.items()
                if r.kind in settings.resource_kinds and rid not in lane_ids
            )
        allowed = []
        for rid in listed:
            resource = overlay.resources.get(rid)
            if resource is None:
                raise ValueError(f'optimize.space.steps.{step.id}: "{rid}" is not a resource')
            if rid == step.lane or (resource.kind == "agent" and step.work == "hands"):
                continue
            allowed.append(rid)
        if allowed:
            domains[STEP + step.id] = Choice((KEEP, *allowed))
            today[STEP + step.id] = KEEP
    on = (
        set(overlay.scenario(TODAY).levers)
        if any(s.id == TODAY for s in overlay.scenarios)
        else set()
    )
    for lever_id in _choices(settings.levers, [lv.id for lv in canvas.levers], "lever"):
        domains[LEVER + lever_id] = Choice((False, True))
        today[LEVER + lever_id] = lever_id in on
    internal = [lane.id for lane in canvas.lanes if not lane.external]
    for lane_id in _choices(settings.lanes, internal, "lane"):
        people = getattr(overlay.resources.get(lane_id), "people", None)
        if not isinstance(people, int | float) or not float(people).is_integer():
            continue
        now = int(people)
        low = max(settings.people_min, now - settings.people_change)
        high = now + settings.people_change
        if low < high:
            domains[PEOPLE + lane_id] = IntRange(low, high)
            today[PEOPLE + lane_id] = now
    return domains, today


def _lane_facts(canvas: Canvas, overlay: Overlay) -> dict[str, PeopleFacts]:
    """Pay facts of every lane whose people the search may change (its staff resource)."""
    out = {}
    for lane in canvas.lanes:
        r = overlay.resources.get(lane.id)
        if r is None or lane.external:
            continue
        out[lane.id] = PeopleFacts(
            lane.name,
            float(getattr(r, "rate", 0.0) or 0.0),
            float(getattr(r, "hours_per_week", 0.0) or 0.0),
            float(getattr(r, "available", 1.0)),
        )
    return out


def _names(canvas: Canvas, overlay: Overlay) -> dict[str, str]:
    names = {s.id: s.name for s in canvas.steps}
    names.update({lv.id: lv.name for lv in canvas.levers})
    lanes = {lane.id: lane.name for lane in canvas.lanes}
    for rid, r in overlay.resources.items():
        extra = getattr(r, "extra", {}) or {}
        label = extra.get("label") or extra.get("name")
        names[rid] = str(label) if label else f"{KIND_LABELS.get(r.kind, r.kind)} ({rid})"
    names.update(lanes)
    return names


class _ProcessMeasure:
    """Runs one mix on the real engine: people as a what-if copy, levers and assignments as
    an extra scenario. Every mix uses the project seed, so run i shares its draws (CRN)."""

    def __init__(
        self, plan: Any, settings: OptimizeSettings, today: Point, lanes: Mapping[str, PeopleFacts]
    ) -> None:
        self.plan = plan
        self.settings = settings
        self.today = today
        self.lanes = lanes

    def _people_cost(self, people: Mapping[str, int]) -> float:
        today = {k[len(PEOPLE) :]: int(v) for k, v in self.today.items() if k.startswith(PEOPLE)}
        changes = people_changes(people, today, self.lanes, self.settings)
        jobs = self.plan.applied.canvas.economics.jobs_per_month * self.settings.volume_x
        return people_cost_per_job(changes, jobs)

    def __call__(self, point: Mapping[str, Any], replications: int) -> Measured:
        from twinflow.process.compile import CompileError
        from twinflow.process.run import make_run_fn
        from twinflow.process.state import ProjectError
        from twinflow.process.whatif import Change, WhatIf, apply_whatifs

        levers, assign, people = scenario_parts(point, self.today)
        applied = self.plan.applied
        try:
            if people:
                changes = tuple(Change(f"lanes[{k}].people", v) for k, v in people.items())
                more = apply_whatifs(
                    applied.canvas,
                    applied.overlay,
                    [WhatIf("optimize", "People", "", "labor", changes)],
                )
                applied = replace(applied, canvas=more.canvas, overlay=more.overlay)
            overlay = applied.overlay
            base = next((s for s in overlay.scenarios if s.id == TODAY), Scenario(TODAY))
            mix = Scenario(
                id=SCENARIO_ID,
                name="Optimizer mix",
                levers=tuple(levers),
                assign={**base.assign, **assign},
                economics=base.economics,
                path=f"$.scenarios[{len(overlay.scenarios)}]",
            )
            overlay = replace(overlay, scenarios=(*overlay.scenarios, mix))
            errors = [
                i.message
                for i in resolve_assignments(applied.canvas, overlay, SCENARIO_ID)[1]
                if i.severity == "error"
            ]
            if errors:
                return Measured({}, errors[0])
            plan = replace(self.plan, applied=replace(applied, overlay=overlay))
            run = make_run_fn(plan)(
                {
                    "scenario": SCENARIO_ID,
                    "replications": replications,
                    "volume_x": self.settings.volume_x,
                }
            )
            stats = analyze(run)
        except (CompileError, ProjectError, ValueError) as exc:
            return Measured({}, str(exc).splitlines()[0] or "The mix did not run.")
        extra = self._people_cost(people)
        return Measured(
            {
                rep: Numbers(n.cost_per_job + extra, n.lead_p90, n.escaped_per_100)
                for rep, n in stats.per_rep.items()
            }
        )


def optimize_project(
    folder: str | Path,
    *,
    budget: int | None = None,
    seed: int | None = None,
    settings: OptimizeSettings | None = None,
) -> dict[str, Any]:
    """Search a project folder's mixes and return the `optimize` block (no state, no what-if).
    Raises ProjectError when there is nothing to search."""
    from twinflow.process.run import _issue, _plan, load_project
    from twinflow.process.state import ProjectError

    root = Path(folder)
    project = load_project(root)
    s = settings or OptimizeSettings.load(root)
    if budget is not None:
        s = replace(s, budget=budget)
    plan = _plan(
        root,
        state=None,
        whatifs=(),
        runs=s.race_replications,
        seed=project.overlay.seed if seed is None else seed,
        horizon_days=None,
    )
    canvas, overlay = plan.applied.canvas, plan.applied.overlay
    try:
        domains, today = build_space(canvas, overlay, s)
    except ValueError as exc:
        raise ProjectError([_issue(str(exc), file=DEFAULTS_FILE, path="optimize")]) from exc
    if not domains:
        raise ProjectError(
            [
                _issue(
                    "There is nothing to change: no helper can take a step, no lever, no lane.",
                    file=DEFAULTS_FILE,
                    path="optimize.space",
                    fix="Add a helper resource to twin.yaml or a lever to the canvas.",
                )
            ]
        )
    lanes = _lane_facts(canvas, overlay)
    result = search(
        LeverSpace(domains),
        today,
        _ProcessMeasure(plan, s, today, lanes),
        s,
        names=_names(canvas, overlay),
        unit=canvas.process.unit,
        lanes=lanes,
    )
    best = result.recommended
    if best is not None:
        levers = scenario_parts(best.point, today)[0]
        cost = sum(lv.build_cost for lv in canvas.levers if lv.id in levers)
        if cost > 0:
            gain = (
                -best.vs_today["cost_per_job"].mean * canvas.economics.jobs_per_month * s.volume_x
            )
            back = payback(cost, gain)
            when = "never" if back.months is None else f"in {back.months:.1f} months"
            result = replace(result, notes=(f"Set-up costs {_money(cost)}; it pays back {when}.",))
    return result.to_json()


__all__ = [
    "Measured",
    "Numbers",
    "OptimizeResult",
    "OptimizeSettings",
    "PeopleChange",
    "PeopleFacts",
    "build_space",
    "optimize_project",
    "people_changes",
    "scenario_parts",
    "search",
]
