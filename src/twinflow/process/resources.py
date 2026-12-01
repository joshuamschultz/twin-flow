"""Who or what does a step: seven resource kinds and their defaults (TF-007 COMP-168).

Kinds (REQ-235..240): `staff`, `part_time`, `outsourced`, `overseas`, `agent`, `system`,
`machine`. Each has its own cost and time numbers, all tunable in `twin.yaml`. Today's staff
come from the canvas lanes by id (D-159); `staff_from_lane` and `default_resource` build them.

`DEFAULTS` holds the starting numbers per kind with a source note. They are assumptions
(D-161): every dict `default_resource` returns carries `assumed: true`.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, fields
from typing import Any, ClassVar

from twinflow.domain.registry import DomainIssue
from twinflow.process.canvas import Lane, Range, range_issue

KINDS = ("staff", "part_time", "outsourced", "overseas", "agent", "system", "machine")
REVIEW_MODES = ("none", "human_approves", "sample")


# --- the kinds -------------------------------------------------------------------------------


@dataclass(frozen=True)
class Staff:
    """Employees: loaded rate per hour, people, and the share of their week on this process."""

    kind: ClassVar[str] = "staff"
    id: str
    rate: float = 0.0
    people: float = 1.0
    hours_per_week: float = 40.0
    available: float = 1.0
    speed_factor: float = 1.0
    error_factor: float = 1.0
    assumed: bool = False
    extra: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PartTime:
    """Staff who work `days_per_week` of 5 days."""

    kind: ClassVar[str] = "part_time"
    id: str
    rate: float = 0.0
    people: float = 1.0
    hours_per_week: float = 20.0
    days_per_week: int = 3
    available: float = 1.0
    speed_factor: float = 1.0
    error_factor: float = 1.0
    assumed: bool = False
    extra: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Outsourced:
    """An outside firm: a price, a turnaround in days, and in-house handoff hours."""

    kind: ClassVar[str] = "outsourced"
    id: str
    price_per_hour: float | None = None
    price_per_job: float | None = None
    turnaround: Range = Range(1.0, 2.0, 5.0)
    error_rate: float = 0.03
    handoff_hours: float = 0.25
    handoff_lane: str | None = None
    capacity: int | None = None
    assumed: bool = False
    extra: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Overseas:
    """A team in another time zone: work sent today returns the next in-house morning."""

    kind: ClassVar[str] = "overseas"
    id: str
    rate: float = 0.0
    people: float = 1.0
    hours_per_week: float = 40.0
    tz_offset_hours: float = 11.0
    question_rate: float = 0.2
    speed_factor: float = 1.0
    error_factor: float = 1.5
    handoff_hours: float = 0.2
    handoff_lane: str | None = None
    assumed: bool = False
    extra: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Agent:
    """An AI agent: cost per run, errors, exceptions kicked to a human, and review."""

    kind: ClassVar[str] = "agent"
    id: str
    cost_per_run: float = 0.25
    platform_month: float = 200.0
    run_minutes: Range = Range(0.5, 2.0, 6.0)
    concurrency: int = 5
    error_rate: float = 0.06
    exception_rate: float = 0.12
    exception_lane: str | None = None
    review: str = "none"
    review_hours: Range | None = None
    review_touch_share: float = 0.15
    review_lane: str | None = None
    catch_rate: float = 0.85
    sample_rate: float = 0.2
    assumed: bool = False
    extra: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class System:
    """Software automation: cost per transaction, monthly cost, seconds per run."""

    kind: ClassVar[str] = "system"
    id: str
    cost_per_run: float = 0.01
    platform_month: float = 50.0
    run_seconds: Range = Range(5.0, 5.0, 5.0)
    error_rate: float = 0.002
    assumed: bool = False
    extra: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Machine:
    """Floor equipment (compiles to an engine machine): cost per hour and how many."""

    kind: ClassVar[str] = "machine"
    id: str
    rate: float = 0.0
    count: int = 1
    hours_per_week: float = 40.0
    available: float = 1.0
    speed_factor: float = 1.0
    error_rate: float = 0.0
    assumed: bool = False
    extra: Mapping[str, Any] = field(default_factory=dict)


Resource = Staff | PartTime | Outsourced | Overseas | Agent | System | Machine

CLASSES: dict[str, type[Resource]] = {
    "staff": Staff,
    "part_time": PartTime,
    "outsourced": Outsourced,
    "overseas": Overseas,
    "agent": Agent,
    "system": System,
    "machine": Machine,
}

# --- field rules -----------------------------------------------------------------------------

# How each field is checked and read: non_negative, positive, share, int_pos, days, tz,
# range, lane, review, flag.
_RULES: dict[str, str] = {
    "rate": "non_negative",
    "people": "non_negative",
    "hours_per_week": "non_negative",
    "available": "share",
    "speed_factor": "positive",
    "error_factor": "positive",
    "days_per_week": "days",
    "price_per_hour": "non_negative",
    "price_per_job": "non_negative",
    "turnaround": "range",
    "error_rate": "share",
    "handoff_hours": "non_negative",
    "handoff_lane": "lane",
    "capacity": "int_pos",
    "tz_offset_hours": "tz",
    "question_rate": "share",
    "cost_per_run": "non_negative",
    "platform_month": "non_negative",
    "run_minutes": "range",
    "concurrency": "int_pos",
    "exception_rate": "share",
    "exception_lane": "lane",
    "review": "review",
    "review_hours": "range",
    "review_touch_share": "share",
    "review_lane": "lane",
    "catch_rate": "share",
    "sample_rate": "share",
    "run_seconds": "range",
    "count": "int_pos",
    "assumed": "flag",
}


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _rule_problem(rule: str, value: Any, lane_ids: set[str] | None) -> str | None:
    checks: dict[str, Callable[[Any], str | None]] = {
        "non_negative": lambda v: None if _is_number(v) and v >= 0 else "must be 0 or more",
        "positive": lambda v: None if _is_number(v) and v > 0 else "must be above 0",
        "share": lambda v: None if _is_number(v) and 0 <= v <= 1 else "must be between 0 and 1",
        "int_pos": lambda v: (
            None if _is_number(v) and v >= 1 and float(v).is_integer() else "must be 1 or more"
        ),
        "days": lambda v: (
            None
            if _is_number(v) and 1 <= v <= 5 and float(v).is_integer()
            else "must be a whole number of days from 1 to 5"
        ),
        "tz": lambda v: None if _is_number(v) and -14 <= v <= 14 else "must be -14 to 14 hours",
        "range": range_issue,
        "review": lambda v: (
            None if v in REVIEW_MODES else "must be one of " + ", ".join(REVIEW_MODES)
        ),
        "flag": lambda v: None if isinstance(v, bool) else "must be true or false",
        "lane": lambda v: (
            None
            if lane_ids is None or v in lane_ids
            else f'names lane "{v}", which is not an internal lane'
        ),
    }
    return checks[rule](value)


def _kind_fields(kind: str) -> list[str]:
    return [f.name for f in fields(CLASSES[kind]) if f.name not in ("id", "extra")]


def check_resource(
    resource_id: str,
    raw: Any,
    *,
    path: str | None = None,
    lane_ids: Iterable[str] | None = None,
) -> list[DomainIssue]:
    """Plain-word issues for one resource. `lane_ids` (internal lanes) checks lane names."""
    where = path or f"$.resources.{resource_id}"
    label = f'resource "{resource_id}"'
    if not isinstance(raw, Mapping):
        return [DomainIssue(where, f"{label} must be an object with a kind")]
    kind = raw.get("kind")
    if kind not in CLASSES:
        return [
            DomainIssue(
                f"{where}.kind",
                f"{label}: kind must be one of {', '.join(KINDS)}",
                suggestion="staff" if kind is None else None,
            )
        ]
    lanes = None if lane_ids is None else set(lane_ids)
    known = set(_kind_fields(kind))
    issues: list[DomainIssue] = []
    for name, value in raw.items():
        if name == "kind":
            continue
        if name not in known:
            issues.append(
                DomainIssue(
                    f"{where}.{name}",
                    f"{label}: {name} is not a {kind} setting, so it is not used",
                    severity="warning",
                )
            )
            continue
        if value is None:
            continue
        problem = _rule_problem(_RULES[name], value, lanes)
        if problem:
            issues.append(DomainIssue(f"{where}.{name}", f"{label}: {name} {problem}"))
    if kind == "outsourced" and raw.get("price_per_hour") is None and not raw.get("price_per_job"):
        issues.append(
            DomainIssue(
                f"{where}.price_per_hour",
                f"{label}: an outsourced resource needs price_per_hour or price_per_job",
            )
        )
    if kind == "agent" and raw.get("review", "none") != "none" and not raw.get("review_lane"):
        issues.append(
            DomainIssue(
                f"{where}.review_lane",
                f"{label}: review {raw['review']} needs a review_lane (who reviews)",
            )
        )
    return issues


# --- read and write --------------------------------------------------------------------------


def _read(rule: str, value: Any) -> Any:
    if rule == "range":
        return Range.of(value)
    if rule in ("int_pos", "days"):
        return int(value)
    if rule in ("lane", "review"):
        return str(value)
    if rule == "flag":
        return bool(value)
    return float(value)


def parse_resource(resource_id: str, raw: Mapping[str, Any]) -> Resource:
    """Check then build one resource. Raises ValueError when the check finds an error."""
    errors = [i for i in check_resource(resource_id, raw) if i.severity == "error"]
    if errors:
        raise ValueError("; ".join(i.message for i in errors))
    kind = str(raw["kind"])
    known = set(_kind_fields(kind))
    values = {
        name: _read(_RULES[name], value)
        for name, value in raw.items()
        if name in known and value is not None
    }
    extra = {k: v for k, v in raw.items() if k != "kind" and k not in known}
    return CLASSES[kind](id=resource_id, extra=extra, **values)


def _tidy(value: Any) -> Any:
    if isinstance(value, Range):
        return _tidy(value.to_json())
    if isinstance(value, list):
        return [_tidy(v) for v in value]
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def resource_to_dict(resource: Resource) -> dict[str, Any]:
    """The resource as a twin.yaml dict, without its id."""
    out: dict[str, Any] = {"kind": resource.kind}
    for f in fields(resource):
        if f.name in ("id", "extra"):
            continue
        value = getattr(resource, f.name)
        if value is None or (f.name == "assumed" and not value):
            continue
        out[f.name] = _tidy(value)
    out.update(resource.extra)
    return out


# --- defaults (D-161) ------------------------------------------------------------------------


@dataclass(frozen=True)
class KindDefaults:
    """Starting numbers for one kind. `rate_factors` scale the lane's rate."""

    values: Mapping[str, Any]
    source: str
    rate_factors: Mapping[str, float] = field(default_factory=dict)
    lane_fields: tuple[str, ...] = ()


DEFAULTS: dict[str, KindDefaults] = {
    "staff": KindDefaults(
        values={},
        source="the canvas lane: rate, people, hours a week, and share of week (D-159)",
    ),
    "part_time": KindDefaults(
        values={"people": 1, "hours_per_week": 20, "days_per_week": 3, "available": 1.0},
        rate_factors={"rate": 0.9},
        source="assumed: part-time loaded rate a little under full-time (lane rate x 0.9)",
    ),
    "outsourced": KindDefaults(
        values={"turnaround": [1, 2, 5], "error_rate": 0.03, "handoff_hours": 0.25},
        rate_factors={"price_per_hour": 1.3},
        lane_fields=("handoff_lane",),
        source="assumed: outside firm bills about 1.3x the in-house loaded rate",
    ),
    "overseas": KindDefaults(
        values={
            "people": 1,
            "hours_per_week": 40,
            "tz_offset_hours": 11,
            "question_rate": 0.2,
            "error_factor": 1.5,
            "handoff_hours": 0.2,
        },
        rate_factors={"rate": 0.3},
        lane_fields=("handoff_lane",),
        source="assumed: offshore team at about 0.3x the in-house rate, 11 hours ahead",
    ),
    "agent": KindDefaults(
        values={
            "cost_per_run": 0.25,
            "platform_month": 200,
            "run_minutes": [0.5, 2, 6],
            "concurrency": 5,
            "error_rate": 0.06,
            "exception_rate": 0.12,
            "review": "human_approves",
            "review_touch_share": 0.15,
            "catch_rate": 0.85,
        },
        lane_fields=("exception_lane", "review_lane"),
        source="assumed: hosted LLM agent; review takes 15% of the step's touch time",
    ),
    "system": KindDefaults(
        values={"cost_per_run": 0.01, "platform_month": 50, "run_seconds": 5, "error_rate": 0.002},
        source="assumed: off-the-shelf automation or integration",
    ),
    "machine": KindDefaults(
        values={"rate": 50, "count": 1, "hours_per_week": 40, "available": 1.0, "error_rate": 0.01},
        source="assumed: typical shop machine burden rate",
    ),
}


def staff_from_lane(lane: Lane) -> dict[str, Any]:
    """Today's staff resource for an internal lane (D-159)."""
    return {
        "kind": "staff",
        "rate": _tidy(lane.rate),
        "people": _tidy(lane.people),
        "hours_per_week": _tidy(lane.hours_per_week),
        "available": _tidy(lane.available),
    }


def default_resource(kind: str, lane: Lane | None = None) -> dict[str, Any]:
    """A twin.yaml dict for `kind` with default numbers, marked `assumed: true`.

    With a lane, rates scale from the lane's rate and handoff, exception, and review lanes
    point at it. Without one, an agent gets no review (there is nobody named to review).
    """
    if kind not in DEFAULTS:
        raise ValueError(f"kind must be one of {', '.join(KINDS)}")
    entry = DEFAULTS[kind]
    out: dict[str, Any] = {"kind": kind}
    if kind == "staff" and lane is not None:
        out.update(staff_from_lane(lane))
    out.update(entry.values)
    if lane is not None:
        for name, factor in entry.rate_factors.items():
            out[name] = round(lane.rate * factor, 2)
        for name in entry.lane_fields:
            out[name] = lane.id
    elif kind == "agent":
        out["review"] = "none"
    out["assumed"] = True
    return {k: _tidy(v) for k, v in out.items()}
