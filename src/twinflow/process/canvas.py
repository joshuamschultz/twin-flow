"""Read and check a process canvas `process.json` (TF-007 COMP-166, REQ-232, REQ-233).

The canvas contract is owned by the client-os process-canvas skill (`knowledge/schema.md`).
twinflow reads every canvas as is and never writes the canvas file. Fields it does not use
are kept in `extra` so nothing is lost (D-157). `schema_version` is optional; a missing one
means version 1 (REQ-262).

`check_canvas` gives plain-word issues with a JSON path. `parse_canvas` runs the check and
then builds frozen dataclasses; it raises `CanvasError` when the check finds an error.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from twinflow.domain.registry import DomainIssue

SCHEMA_VERSION = 1

RANGE_FIELDS = ("touch", "wait", "elapsed", "rework", "rework_wait", "changeover")
SHARE_FIELDS = ("fpy", "pca", "share")
WORK_KINDS = frozenset({"brain", "computer", "mixed", "hands"})
END_KIND = "end"

# Economics names the canvas viewer reads under a second name (process.js, top of file).
_ECONOMICS_ALIASES = (
    ("units_per_month", "jobs_per_month"),
    ("unit_value", "job_value"),
    ("target_units_per_month", "target_jobs_per_month"),
)

_STEP_FIELDS = frozenset(
    {
        "id",
        "name",
        "lane",
        "phase",
        "after",
        *RANGE_FIELDS,
        "batch",
        "people",
        *SHARE_FIELDS,
        "rework_to",
        "per_quote",
        "value",
        "work",
        "kind",
        "with",
        "future_actor",
        "actor",
    }
)
_LANE_FIELDS = frozenset(
    {"id", "name", "external", "people", "hours_per_week", "available", "rate", "proposed"}
)
_LEVER_FIELDS = frozenset(
    {"id", "name", "tag", "group", "changes", "effort", "build_cost", "run_cost_month", "actor"}
)
ECONOMICS_FIELDS = frozenset(
    {
        "jobs_per_month",
        "target_jobs_per_month",
        "job_value",
        "contribution_pct",
        "win_rate",
        "hours_per_day",
        "workdays_per_month",
    }
)
_PROCESS_FIELDS = frozenset({"id", "name", "unit"})
_CANVAS_FIELDS = frozenset(
    {"schema_version", "process", "economics", "lanes", "steps", "levers", "constraint_lane"}
)


class CanvasError(ValueError):
    """The canvas has errors; `issues` lists them with JSON paths."""

    def __init__(self, issues: Sequence[DomainIssue]) -> None:
        self.issues = list(issues)
        lines = [f"{i.path}: {i.message}" for i in self.issues]
        super().__init__("the canvas has errors:\n" + "\n".join(lines))


# --- values ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Range:
    """A `[low, likely, high]` estimate. A single number means no spread."""

    low: float
    likely: float
    high: float

    @classmethod
    def of(cls, value: Any) -> Range:
        if value is None:
            return ZERO
        if isinstance(value, list | tuple):
            low, likely, high = (float(v) for v in value)
            return cls(low, likely, high)
        number = float(value)
        return cls(number, number, number)

    @property
    def mean(self) -> float:
        return (self.low + self.likely + self.high) / 3.0

    def scaled(self, factor: float) -> Range:
        return Range(self.low * factor, self.likely * factor, self.high * factor)

    def to_json(self) -> float | list[float]:
        if self.low == self.likely == self.high:
            return self.likely
        return [self.low, self.likely, self.high]


ZERO = Range(0.0, 0.0, 0.0)


@dataclass(frozen=True)
class ProcessInfo:
    id: str
    name: str
    unit: str = "job"
    extra: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Economics:
    """Volume and money. Defaults follow the canvas viewer (process.js)."""

    jobs_per_month: float = 1.0
    target_jobs_per_month: float = 1.0
    job_value: float = 0.0
    contribution_pct: float = 1.0
    win_rate: float | None = None
    hours_per_day: float = 8.0
    workdays_per_month: float = 21.7
    extra: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Lane:
    """A role. External lanes (customer, vendor) have no capacity and no cost."""

    id: str
    name: str
    external: bool = False
    people: float = 1.0
    hours_per_week: float = 40.0
    available: float = 1.0
    rate: float = 0.0
    proposed: bool = False
    extra: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Step:
    id: str
    name: str
    lane: str
    phase: str | None = None
    after: tuple[str, ...] = ()
    touch: Range = ZERO
    wait: Range = ZERO
    elapsed: Range = ZERO
    changeover: Range = ZERO
    batch: float = 1.0
    people: float = 1.0
    pca: float | None = None
    fpy: float | None = None
    rework: Range = ZERO
    rework_wait: Range = ZERO
    rework_to: str | None = None
    share: float | None = None
    per_quote: bool = False
    value: str | None = None
    work: str | None = None
    kind: str | None = None
    with_hours: Mapping[str, Range] = field(default_factory=dict)
    future_actor: str | None = None
    actor: str | None = None
    extra: Mapping[str, Any] = field(default_factory=dict)

    @property
    def rework_chance(self) -> float:
        """q = 1 - fpy x pca: the share of passes that go wrong."""
        fpy = 1.0 if self.fpy is None else self.fpy
        pca = 1.0 if self.pca is None else self.pca
        return 1.0 - fpy * pca


@dataclass(frozen=True)
class Lever:
    id: str
    name: str
    tag: str | None = None
    group: str | None = None
    changes: tuple[Mapping[str, Any], ...] = ()
    effort: int | None = None
    build_cost: float = 0.0
    run_cost_month: float = 0.0
    actor: str | None = None
    extra: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Canvas:
    process: ProcessInfo
    economics: Economics
    lanes: tuple[Lane, ...]
    steps: tuple[Step, ...]
    levers: tuple[Lever, ...] = ()
    constraint_lane: str | None = None
    schema_version: int = SCHEMA_VERSION
    extra: Mapping[str, Any] = field(default_factory=dict)

    def step(self, step_id: str) -> Step:
        for s in self.steps:
            if s.id == step_id:
                return s
        raise KeyError(step_id)

    def lane(self, lane_id: str) -> Lane:
        for lane in self.lanes:
            if lane.id == lane_id:
                return lane
        raise KeyError(lane_id)

    def lever(self, lever_id: str) -> Lever:
        for lever in self.levers:
            if lever.id == lever_id:
                return lever
        raise KeyError(lever_id)

    @property
    def step_ids(self) -> tuple[str, ...]:
        return tuple(s.id for s in self.steps)

    @property
    def internal_lanes(self) -> tuple[Lane, ...]:
        return tuple(lane for lane in self.lanes if not lane.external)

    def is_external(self, lane_id: str) -> bool:
        return any(lane.id == lane_id and lane.external for lane in self.lanes)

    def to_dict(self) -> dict[str, Any]:
        """The canvas as a plain dict in the canvas contract (unknown fields kept)."""
        out: dict[str, Any] = dict(self.extra)
        if self.schema_version != SCHEMA_VERSION or "schema_version" in self.extra:
            out["schema_version"] = self.schema_version
        out["process"] = {
            **self.process.extra,
            "id": self.process.id,
            "name": self.process.name,
            "unit": self.process.unit,
        }
        out["economics"] = economics_to_dict(self.economics)
        if self.constraint_lane is not None:
            out["constraint_lane"] = self.constraint_lane
        out["lanes"] = [lane_to_dict(lane) for lane in self.lanes]
        out["steps"] = [step_to_dict(s) for s in self.steps]
        out["levers"] = [lever_to_dict(lever) for lever in self.levers]
        return out


# --- parse -----------------------------------------------------------------------------------


def _extra(raw: Mapping[str, Any], known: frozenset[str]) -> dict[str, Any]:
    return {k: v for k, v in raw.items() if k not in known}


def _opt_float(value: Any) -> float | None:
    return None if value is None else float(value)


def parse_economics(raw: Mapping[str, Any] | None) -> Economics:
    data = dict(raw or {})
    for alias, name in _ECONOMICS_ALIASES:
        if alias in data and name not in data:
            data[name] = data.pop(alias)
        elif alias in data:
            data.pop(alias)
    jobs = float(data.get("jobs_per_month", 1.0))
    return Economics(
        jobs_per_month=jobs,
        target_jobs_per_month=float(data.get("target_jobs_per_month", jobs)),
        job_value=float(data.get("job_value") or 0.0),
        contribution_pct=float(data.get("contribution_pct", 1.0)),
        win_rate=_opt_float(data.get("win_rate")),
        hours_per_day=float(data.get("hours_per_day") or 8.0),
        workdays_per_month=float(data.get("workdays_per_month") or 21.7),
        extra=_extra(data, ECONOMICS_FIELDS),
    )


def parse_lane(raw: Mapping[str, Any]) -> Lane:
    return Lane(
        id=str(raw["id"]),
        name=str(raw.get("name", raw["id"])),
        external=bool(raw.get("external", False)),
        people=float(raw.get("people") or 1.0),
        hours_per_week=float(raw.get("hours_per_week") or 40.0),
        available=float(1.0 if raw.get("available") is None else raw["available"]),
        rate=float(raw.get("rate") or 0.0),
        proposed=bool(raw.get("proposed", False)),
        extra=_extra(raw, _LANE_FIELDS),
    )


def parse_step(raw: Mapping[str, Any]) -> Step:
    with_raw = raw.get("with") or {}
    return Step(
        id=str(raw["id"]),
        name=str(raw.get("name", raw["id"])),
        lane=str(raw["lane"]),
        phase=raw.get("phase"),
        after=tuple(str(a) for a in raw.get("after") or ()),
        touch=Range.of(raw.get("touch")),
        wait=Range.of(raw.get("wait")),
        elapsed=Range.of(raw.get("elapsed")),
        changeover=Range.of(raw.get("changeover")),
        batch=float(raw.get("batch") or 1.0),
        people=float(raw.get("people") or 1.0),
        pca=_opt_float(raw.get("pca")),
        fpy=_opt_float(raw.get("fpy")),
        rework=Range.of(raw.get("rework")),
        rework_wait=Range.of(raw.get("rework_wait")),
        rework_to=raw.get("rework_to") or None,
        share=_opt_float(raw.get("share")),
        per_quote=bool(raw.get("per_quote", False)),
        value=raw.get("value"),
        work=raw.get("work"),
        kind=raw.get("kind"),
        with_hours={str(k): Range.of(v) for k, v in with_raw.items()},
        future_actor=raw.get("future_actor"),
        actor=raw.get("actor"),
        extra=_extra(raw, _STEP_FIELDS),
    )


def parse_lever(raw: Mapping[str, Any]) -> Lever:
    effort = raw.get("effort")
    return Lever(
        id=str(raw["id"]),
        name=str(raw.get("name", raw["id"])),
        tag=raw.get("tag"),
        group=raw.get("group"),
        changes=tuple(dict(op) for op in raw.get("changes") or ()),
        effort=None if effort is None else int(effort),
        build_cost=float(raw.get("build_cost") or 0.0),
        run_cost_month=float(raw.get("run_cost_month") or 0.0),
        actor=raw.get("actor"),
        extra=_extra(raw, _LEVER_FIELDS),
    )


def parse_canvas(raw: Mapping[str, Any]) -> Canvas:
    """Check then build a Canvas. Raises CanvasError when the check finds an error."""
    errors = [i for i in check_canvas(raw) if i.severity == "error"]
    if errors:
        raise CanvasError(errors)
    process = dict(raw.get("process") or {})
    process_id = str(process.get("id", "process"))
    return Canvas(
        process=ProcessInfo(
            id=process_id,
            name=str(process.get("name", process_id)),
            unit=str(process.get("unit") or "job"),
            extra=_extra(process, _PROCESS_FIELDS),
        ),
        economics=parse_economics(raw.get("economics")),
        lanes=tuple(parse_lane(lane) for lane in raw["lanes"]),
        steps=tuple(parse_step(s) for s in raw["steps"]),
        levers=tuple(parse_lever(lever) for lever in raw.get("levers") or ()),
        constraint_lane=raw.get("constraint_lane"),
        schema_version=int(raw.get("schema_version", SCHEMA_VERSION)),
        extra=_extra(raw, _CANVAS_FIELDS),
    )


def load_canvas(path: str | Path) -> Canvas:
    """Read `process.json` (or a folder that holds one). The file is never written."""
    target = Path(path)
    if target.is_dir():
        target = target / "process.json"
    return parse_canvas(json.loads(target.read_text(encoding="utf-8")))


# --- back to dicts ---------------------------------------------------------------------------


def economics_to_dict(econ: Economics) -> dict[str, Any]:
    out: dict[str, Any] = dict(econ.extra)
    out.update(
        jobs_per_month=econ.jobs_per_month,
        target_jobs_per_month=econ.target_jobs_per_month,
        job_value=econ.job_value,
        contribution_pct=econ.contribution_pct,
        hours_per_day=econ.hours_per_day,
        workdays_per_month=econ.workdays_per_month,
    )
    if econ.win_rate is not None:
        out["win_rate"] = econ.win_rate
    return out


def lane_to_dict(lane: Lane) -> dict[str, Any]:
    out: dict[str, Any] = {"id": lane.id, "name": lane.name, **lane.extra}
    if lane.external:
        out["external"] = True
        return out
    out.update(
        people=lane.people,
        hours_per_week=lane.hours_per_week,
        available=lane.available,
        rate=lane.rate,
    )
    if lane.proposed:
        out["proposed"] = True
    return out


def step_to_dict(step: Step) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": step.id,
        "name": step.name,
        "lane": step.lane,
        "after": list(step.after),
        "touch": step.touch.to_json(),
        "wait": step.wait.to_json(),
    }
    for name in ("elapsed", "changeover", "rework", "rework_wait"):
        value: Range = getattr(step, name)
        if value != ZERO:
            out[name] = value.to_json()
    for name, default in (("batch", 1.0), ("people", 1.0)):
        if getattr(step, name) != default:
            out[name] = getattr(step, name)
    if step.per_quote:
        out["per_quote"] = True
    if step.with_hours:
        out["with"] = {k: v.to_json() for k, v in step.with_hours.items()}
    for name in (
        "phase",
        "pca",
        "fpy",
        "rework_to",
        "share",
        "value",
        "work",
        "kind",
        "future_actor",
        "actor",
    ):
        if getattr(step, name) is not None:
            out[name] = getattr(step, name)
    out.update(step.extra)
    return out


def lever_to_dict(lever: Lever) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": lever.id,
        "name": lever.name,
        "changes": [dict(op) for op in lever.changes],
        "build_cost": lever.build_cost,
        "run_cost_month": lever.run_cost_month,
    }
    for name in ("tag", "group", "effort", "actor"):
        if getattr(lever, name) is not None:
            out[name] = getattr(lever, name)
    out.update(lever.extra)
    return out


# --- check -----------------------------------------------------------------------------------


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def range_issue(value: Any) -> str | None:
    """Plain words for what is wrong with a range value, or None when it is fine."""
    if _is_number(value):
        return "is below zero" if value < 0 else None
    if isinstance(value, list | tuple):
        if len(value) != 3 or not all(_is_number(v) for v in value):
            return "must be a number or three numbers [low, likely, high]"
        if any(v < 0 for v in value):
            return "has a number below zero"
        if not value[0] <= value[1] <= value[2]:
            return "must be in order [low, likely, high], low first"
        return None
    return "must be a number or three numbers [low, likely, high]"


def share_issue(value: Any) -> str | None:
    if not _is_number(value) or not 0 <= value <= 1:
        return "must be between 0 and 1"
    return None


def _non_negative_issue(value: Any) -> str | None:
    if not _is_number(value):
        return "must be a number"
    return "is below zero" if value < 0 else None


def _err(path: str, message: str, suggestion: str | None = None) -> DomainIssue:
    return DomainIssue(path=path, message=message, severity="error", suggestion=suggestion)


def _warn(path: str, message: str) -> DomainIssue:
    return DomainIssue(path=path, message=message, severity="warning")


def check_step_fields(
    values: Mapping[str, Any], path: str, label: str, lane_ids: Iterable[str]
) -> list[DomainIssue]:
    """Number, share, and lane checks for step fields; shared with lever `set` ops."""
    lanes = set(lane_ids)
    issues: list[DomainIssue] = []
    for name in RANGE_FIELDS:
        if name in values and values[name] is not None:
            problem = range_issue(values[name])
            if problem:
                issues.append(_err(f"{path}.{name}", f"{label}: {name} {problem}"))
    for name in SHARE_FIELDS:
        if name in values and values[name] is not None:
            problem = share_issue(values[name])
            if problem:
                issues.append(_err(f"{path}.{name}", f"{label}: {name} {problem}"))
    for name in ("people", "batch"):
        value = values.get(name)
        if value is not None and (not _is_number(value) or value < 1):
            issues.append(_err(f"{path}.{name}", f"{label}: {name} must be 1 or more"))
    work = values.get("work")
    if work is not None and work not in WORK_KINDS:
        issues.append(
            _err(f"{path}.work", f"{label}: work must be one of {', '.join(sorted(WORK_KINDS))}")
        )
    if "lane" in values and values["lane"] not in lanes:
        issues.append(
            _err(
                f"{path}.lane",
                f'{label} is on lane "{values["lane"]}", which is not in lanes',
            )
        )
    with_hours = values.get("with")
    if with_hours is not None:
        if not isinstance(with_hours, Mapping):
            issues.append(_err(f"{path}.with", f"{label}: with must map lane ids to hours"))
        else:
            for lane_id, hours in with_hours.items():
                if lane_id not in lanes:
                    issues.append(
                        _err(
                            f"{path}.with.{lane_id}",
                            f'{label}: with names lane "{lane_id}", which is not in lanes',
                        )
                    )
                problem = range_issue(hours)
                if problem:
                    issues.append(_err(f"{path}.with.{lane_id}", f"{label}: with hours {problem}"))
    return issues


def _check_top(raw: Mapping[str, Any]) -> list[DomainIssue]:
    issues: list[DomainIssue] = []
    for name in ("lanes", "steps"):
        if not isinstance(raw.get(name), list):
            issues.append(_err(f"$.{name}", f"the canvas needs a list of {name}"))
    version = raw.get("schema_version")
    if version is not None and (not isinstance(version, int) or isinstance(version, bool)):
        issues.append(_err("$.schema_version", "schema_version must be a whole number"))
    elif version is not None and version > SCHEMA_VERSION:
        issues.append(
            _err(
                "$.schema_version",
                f"this canvas is schema version {version}; this twinflow reads up to "
                f"version {SCHEMA_VERSION}",
                "upgrade twinflow",
            )
        )
    if "date" in raw:
        when = raw["date"]
        if not isinstance(when, str) or not _iso_date(when):
            issues.append(
                _err("$.date", "date must be an ISO day like 2026-12-01", "Use YYYY-MM-DD.")
            )
    kind = raw.get("process_type")
    if kind is not None and not (isinstance(kind, str) and kind.strip()):
        issues.append(
            _err(
                "$.process_type",
                "process_type must be a plain word like Floor, Front office or Back office",
            )
        )
    return issues


def _iso_date(value: str) -> bool:
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _check_economics(raw: Mapping[str, Any], has_quotes: bool) -> list[DomainIssue]:
    econ = raw.get("economics")
    if econ is None:
        return [_warn("$.economics", "no economics, so volume is 1 job a month")]
    if not isinstance(econ, Mapping):
        return [_err("$.economics", "economics must be an object")]
    issues: list[DomainIssue] = []
    for name in (
        "jobs_per_month",
        "units_per_month",
        "target_jobs_per_month",
        "target_units_per_month",
        "job_value",
        "unit_value",
        "hours_per_day",
        "workdays_per_month",
    ):
        if econ.get(name) is not None:
            problem = _non_negative_issue(econ[name])
            if problem:
                issues.append(_err(f"$.economics.{name}", f"economics: {name} {problem}"))
    if econ.get("contribution_pct") is not None:
        problem = share_issue(econ["contribution_pct"])
        if problem:
            issues.append(
                _err("$.economics.contribution_pct", f"economics: contribution_pct {problem}")
            )
    win = econ.get("win_rate")
    if win is not None and (not _is_number(win) or not 0 < win <= 1):
        issues.append(
            _err("$.economics.win_rate", "economics: win_rate must be above 0 and at most 1")
        )
    if "jobs_per_month" not in econ and "units_per_month" not in econ:
        issues.append(_warn("$.economics", "economics: no jobs_per_month, so volume is 1"))
    if has_quotes and win is None:
        issues.append(
            _warn("$.economics", "economics: per_quote steps but no win_rate, so every quote wins")
        )
    return issues


def _check_lanes(lanes: list[Any]) -> list[DomainIssue]:
    issues: list[DomainIssue] = []
    seen: set[str] = set()
    for i, lane in enumerate(lanes):
        path = f"$.lanes[{i}]"
        if not isinstance(lane, Mapping) or not lane.get("id"):
            issues.append(_err(f"{path}.id", "lane has no id"))
            continue
        lane_id = str(lane["id"])
        if lane_id in seen:
            issues.append(_err(f"{path}.id", f'lane id "{lane_id}" is used more than once'))
        seen.add(lane_id)
        for name in ("people", "hours_per_week", "rate"):
            if lane.get(name) is not None:
                problem = _non_negative_issue(lane[name])
                if problem:
                    issues.append(_err(f"{path}.{name}", f'lane "{lane_id}": {name} {problem}'))
        if lane.get("available") is not None:
            problem = share_issue(lane["available"])
            if problem:
                issues.append(_err(f"{path}.available", f'lane "{lane_id}": available {problem}'))
        if not lane.get("external") and not lane.get("rate"):
            issues.append(
                _warn(f"{path}.rate", f'lane "{lane_id}" has no rate, so its hours cost nothing')
            )
    return issues


def _check_steps(
    steps: list[Any], lane_ids: set[str], phase_ids: set[str] | None
) -> list[DomainIssue]:
    issues: list[DomainIssue] = []
    seen: set[str] = set()
    ids = {str(s["id"]) for s in steps if isinstance(s, Mapping) and s.get("id")}
    for i, step in enumerate(steps):
        path = f"$.steps[{i}]"
        if not isinstance(step, Mapping) or not step.get("id"):
            issues.append(_err(f"{path}.id", "step has no id"))
            continue
        step_id = str(step["id"])
        label = f'step "{step_id}"'
        if step_id in seen:
            issues.append(_err(f"{path}.id", f'step id "{step_id}" is used more than once'))
        seen.add(step_id)
        if "lane" not in step:
            issues.append(_err(f"{path}.lane", f"{label} has no lane"))
        after = step.get("after", [])
        if not isinstance(after, list):
            issues.append(_err(f"{path}.after", f"{label}: after must be a list of step ids"))
            after = []
        for j, before in enumerate(after):
            if before not in ids:
                issues.append(
                    _err(
                        f"{path}.after[{j}]",
                        f'{label} waits on "{before}", which is not a step',
                    )
                )
        target = step.get("rework_to")
        if target and target not in ids:
            issues.append(_err(f"{path}.rework_to", f'{label}: rework_to "{target}" is not a step'))
        phase = step.get("phase")
        if phase_ids is not None and phase is not None and phase not in phase_ids:
            issues.append(_warn(f"{path}.phase", f'{label}: phase "{phase}" is not in phases'))
        issues.extend(check_step_fields(step, path, label, lane_ids))
    return issues


def _step_index(steps: list[Any]) -> dict[str, int]:
    index: dict[str, int] = {}
    for i, step in enumerate(steps):
        if isinstance(step, Mapping) and step.get("id") and str(step["id"]) not in index:
            index[str(step["id"])] = i
    return index


def _afters(step: Mapping[str, Any], index: Mapping[str, int]) -> list[str]:
    after = step.get("after", [])
    return [a for a in after if a in index] if isinstance(after, list) else []


def _check_loops(steps: list[Any]) -> list[DomainIssue]:
    index = _step_index(steps)
    state: dict[str, int] = {}  # 1 = on the path, 2 = done
    for start in index:
        if state.get(start):
            continue
        stack: list[tuple[str, int]] = [(start, 0)]
        trail: list[str] = [start]
        state[start] = 1
        while stack:
            node, pos = stack[-1]
            afters = _afters(steps[index[node]], index)
            if pos < len(afters):
                stack[-1] = (node, pos + 1)
                nxt = afters[pos]
                if state.get(nxt) == 1:
                    loop = [*trail[trail.index(nxt) :], nxt]
                    return [
                        _err(
                            f"$.steps[{index[nxt]}].after",
                            "steps loop through after: "
                            + " waits on ".join(f'"{s}"' for s in loop)
                            + ". Use rework_to for rework, not after.",
                        )
                    ]
                if not state.get(nxt):
                    state[nxt] = 1
                    stack.append((nxt, 0))
                    trail.append(nxt)
            else:
                state[node] = 2
                stack.pop()
                trail.pop()
    return []


def _check_ends(steps: list[Any]) -> list[DomainIssue]:
    index = _step_index(steps)
    if not index:
        return []
    ends = {sid for sid, i in index.items() if steps[i].get("kind") == END_KIND}
    if not ends:
        return [_warn("$.steps", 'no step has kind "end", so the finish is the last steps')]
    reaches = set(ends)
    frontier = list(ends)
    preds = {sid: _afters(steps[i], index) for sid, i in index.items()}
    while frontier:
        node = frontier.pop()
        for before in preds[node]:
            if before not in reaches:
                reaches.add(before)
                frontier.append(before)
    return [
        _warn(f"$.steps[{i}]", f'step "{sid}" never reaches an end step')
        for sid, i in index.items()
        if sid not in reaches
    ]


def _check_levers(levers: Any, step_ids: set[str], lane_ids: set[str]) -> list[DomainIssue]:
    if levers is None:
        return []
    if not isinstance(levers, list):
        return [_err("$.levers", "levers must be a list")]
    issues: list[DomainIssue] = []
    seen: set[str] = set()
    for i, lever in enumerate(levers):
        path = f"$.levers[{i}]"
        if not isinstance(lever, Mapping) or not lever.get("id"):
            issues.append(_err(f"{path}.id", "lever has no id"))
            continue
        lever_id = str(lever["id"])
        label = f'lever "{lever_id}"'
        if lever_id in seen:
            issues.append(_err(f"{path}.id", f'lever id "{lever_id}" is used more than once'))
        seen.add(lever_id)
        for name in ("build_cost", "run_cost_month"):
            if lever.get(name) is not None:
                problem = _non_negative_issue(lever[name])
                if problem:
                    issues.append(_err(f"{path}.{name}", f"{label}: {name} {problem}"))
        changes = lever.get("changes", [])
        if not isinstance(changes, list):
            issues.append(_err(f"{path}.changes", f"{label}: changes must be a list"))
            continue
        for j, op in enumerate(changes):
            issues.extend(_check_change(op, f"{path}.changes[{j}]", label, step_ids, lane_ids))
    return issues


def _check_change(
    op: Any, path: str, label: str, step_ids: set[str], lane_ids: set[str]
) -> list[DomainIssue]:
    if not isinstance(op, Mapping) or not ({"step", "remove", "economics"} & set(op)):
        return [_err(path, f"{label}: a change needs step, remove, or economics")]
    issues: list[DomainIssue] = []
    for key in ("step", "remove"):
        if key in op and op[key] not in step_ids:
            issues.append(_err(f"{path}.{key}", f'{label}: {key} names "{op[key]}", not a step'))
    if "lane" in op and op["lane"] not in lane_ids:
        issues.append(_err(f"{path}.lane", f'{label}: lane "{op["lane"]}" is not in lanes'))
    after = op.get("after")
    if after is not None:
        if not isinstance(after, list):
            issues.append(_err(f"{path}.after", f"{label}: after must be a list of step ids"))
        else:
            for k, before in enumerate(after):
                if before not in step_ids:
                    issues.append(
                        _err(f"{path}.after[{k}]", f'{label}: after names "{before}", not a step')
                    )
    if "set" in op:
        if not isinstance(op["set"], Mapping):
            issues.append(_err(f"{path}.set", f"{label}: set must be an object"))
        else:
            issues.extend(check_step_fields(op["set"], f"{path}.set", label, lane_ids))
            target = op["set"].get("rework_to")
            if target and target not in step_ids:
                issues.append(
                    _err(f"{path}.set.rework_to", f'{label}: rework_to "{target}" is not a step')
                )
    if "economics" in op and not isinstance(op["economics"], Mapping):
        issues.append(_err(f"{path}.economics", f"{label}: economics must be an object"))
    return issues


def check_canvas(raw: Mapping[str, Any]) -> list[DomainIssue]:
    """Every problem in a raw canvas, errors and warnings, each with a JSON path."""
    if not isinstance(raw, Mapping):
        return [_err("$", "the canvas must be a JSON object")]
    issues = _check_top(raw)
    lanes: list[Any] = raw["lanes"] if isinstance(raw.get("lanes"), list) else []
    steps: list[Any] = raw["steps"] if isinstance(raw.get("steps"), list) else []
    phases = raw.get("phases")
    phase_ids = (
        {str(p.get("id")) for p in phases if isinstance(p, Mapping)}
        if isinstance(phases, list)
        else None
    )
    lane_ids = {str(lane["id"]) for lane in lanes if isinstance(lane, Mapping) and lane.get("id")}
    step_ids = set(_step_index(steps))
    has_quotes = any(isinstance(s, Mapping) and s.get("per_quote") for s in steps)
    issues.extend(_check_lanes(lanes))
    issues.extend(_check_steps(steps, lane_ids, phase_ids))
    issues.extend(_check_loops(steps))
    issues.extend(_check_ends(steps))
    issues.extend(_check_economics(raw, has_quotes))
    issues.extend(_check_levers(raw.get("levers"), step_ids, lane_ids))
    return issues
