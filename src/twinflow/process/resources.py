"""Who or what does a step: seven resource kinds and their defaults (TF-007 COMP-168).

Kinds (REQ-235..240): `staff`, `part_time`, `outsourced`, `overseas`, `agent`, `system`,
`machine`. Each has its own cost and time numbers, all tunable in `twin.yaml`. Today's staff
come from the canvas lanes by id (D-159); `staff_from_lane` and `default_resource` build them.

The starting numbers per kind, their source notes, the rule limits, and the fallbacks for a
missing setting all live in `process-defaults.yaml` under `resources:` (REQ-263, D-176). A project
file of that name next to `twin.yaml` overrides by key. They are assumptions (D-161): every dict
`default_resource` returns carries `assumed: true`.
"""

from __future__ import annotations

import difflib
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, fields
from functools import cache
from pathlib import Path
from typing import Any, ClassVar

from twinflow.domain.registry import DomainIssue
from twinflow.process.canvas import Lane, Range, range_issue
from twinflow.process.settings import load_defaults

KINDS = ("staff", "part_time", "outsourced", "overseas", "agent", "system", "machine")
REVIEW_MODES = ("none", "human_approves", "sample")


# --- the kinds -------------------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class Staff:
    """Employees: loaded rate per hour, people, and the share of their week on this process."""

    kind: ClassVar[str] = "staff"
    id: str
    rate: float = 0.0
    people: float = 1.0
    hours_per_week: float
    available: float = 1.0
    speed_factor: float = 1.0
    error_factor: float = 1.0
    assumed: bool = False
    extra: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, kw_only=True)
class PartTime:
    """Staff who work `days_per_week` of 5 days."""

    kind: ClassVar[str] = "part_time"
    id: str
    rate: float = 0.0
    people: float = 1.0
    hours_per_week: float
    days_per_week: int
    available: float = 1.0
    speed_factor: float = 1.0
    error_factor: float = 1.0
    assumed: bool = False
    extra: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, kw_only=True)
class Outsourced:
    """An outside firm: a price, a turnaround in days, and in-house handoff hours."""

    kind: ClassVar[str] = "outsourced"
    id: str
    price_per_hour: float | None = None
    price_per_job: float | None = None
    turnaround: Range
    error_rate: float
    handoff_hours: float
    handoff_lane: str | None = None
    capacity: int | None = None
    assumed: bool = False
    extra: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, kw_only=True)
class Overseas:
    """A team in another time zone: work sent today returns the next in-house morning."""

    kind: ClassVar[str] = "overseas"
    id: str
    rate: float = 0.0
    people: float = 1.0
    hours_per_week: float
    tz_offset_hours: float
    question_rate: float
    speed_factor: float = 1.0
    error_factor: float
    handoff_hours: float
    handoff_lane: str | None = None
    assumed: bool = False
    extra: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, kw_only=True)
class Agent:
    """An AI agent: cost per run, errors, exceptions kicked to a human, and review."""

    kind: ClassVar[str] = "agent"
    id: str
    cost_per_run: float
    platform_month: float
    run_minutes: Range
    concurrency: int
    error_rate: float
    exception_rate: float
    exception_lane: str | None = None
    review: str = "none"
    review_hours: Range | None = None
    review_touch_share: float
    review_lane: str | None = None
    catch_rate: float
    sample_rate: float
    assumed: bool = False
    extra: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, kw_only=True)
class System:
    """Software automation: cost per transaction, monthly cost, seconds per run."""

    kind: ClassVar[str] = "system"
    id: str
    cost_per_run: float
    platform_month: float
    run_seconds: Range
    error_rate: float
    assumed: bool = False
    extra: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, kw_only=True)
class Machine:
    """Floor equipment (compiles to an engine machine): cost per hour and how many."""

    kind: ClassVar[str] = "machine"
    id: str
    rate: float = 0.0
    count: int = 1
    hours_per_week: float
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


def _rule_problem(
    rule: str,
    value: Any,
    lane_ids: set[str] | None,
    limits: Mapping[str, Any],
) -> str | None:
    cap = limits
    tz_max, days_max = cap["timezone_hours"], cap["days_per_week_max"]
    checks: dict[str, Callable[[Any], str | None]] = {
        "non_negative": lambda v: None if _is_number(v) and v >= 0 else "must be 0 or more",
        "positive": lambda v: None if _is_number(v) and v > 0 else "must be above 0",
        "share": lambda v: None if _is_number(v) and 0 <= v <= 1 else "must be between 0 and 1",
        "int_pos": lambda v: (
            None if _is_number(v) and v >= 1 and float(v).is_integer() else "must be 1 or more"
        ),
        "days": lambda v: (
            None
            if _is_number(v) and 1 <= v <= days_max and float(v).is_integer()
            else f"must be a whole number of days from 1 to {days_max:g}"
        ),
        "tz": lambda v: (
            None
            if _is_number(v) and -tz_max <= v <= tz_max
            else f"must be -{tz_max:g} to {tz_max:g} hours"
        ),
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


# Settings a kind reads beyond its dataclass fields (kept in `extra`): machine breakdowns
# and setups, and how a role's `available` share works (D-167 revised). Name -> rule.
EXTRA_FIELDS: dict[str, dict[str, str]] = {
    "machine": {
        "mtbf_hours": "positive",
        "repair_hours": "non_negative",
        "setup_minutes": "non_negative",
    },
    "staff": {"attention": "attention"},
    "part_time": {"attention": "attention"},
}
_ATTENTION = ("rolling_budget", "daily_window")


def _extra_problem(rule: str, value: Any) -> str | None:
    if rule == "attention":
        return None if value in _ATTENTION else f"must be one of {', '.join(_ATTENTION)}"
    if not _is_number(value):
        return "must be a number"
    if rule == "positive" and value <= 0:
        return "must be above 0"
    if value < 0:
        return "must be 0 or more"
    return None


def check_resource(
    resource_id: str,
    raw: Any,
    *,
    path: str | None = None,
    lane_ids: Iterable[str] | None = None,
    project_dir: str | Path | None = None,
) -> list[DomainIssue]:
    """Plain-word issues for one resource. `lane_ids` (internal lanes) checks lane names.

    `project_dir` holds a `process-defaults.yaml` whose `limits` replace the package ones.
    """
    limits = _limits(project_dir)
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
    extras = EXTRA_FIELDS.get(str(kind), {})
    known = set(_kind_fields(kind))
    issues: list[DomainIssue] = []
    for name, value in raw.items():
        if name == "kind":
            continue
        if name in extras:
            problem = _extra_problem(extras[name], value)
            if problem:
                issues.append(DomainIssue(f"{where}.{name}", f"{label}: {name} {problem}"))
            continue
        if name not in known:
            close = difflib.get_close_matches(str(name), [*known, *extras], n=1)
            issues.append(
                DomainIssue(
                    f"{where}.{name}",
                    f"{label}: {name} is not a {kind} setting, so it is not used",
                    severity="warning",
                    suggestion=f'Did you mean "{close[0]}"?' if close else None,
                )
            )
            continue
        if value is None:
            continue
        problem = _rule_problem(_RULES[name], value, lanes, limits)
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


def parse_resource(
    resource_id: str, raw: Mapping[str, Any], project_dir: str | Path | None = None
) -> Resource:
    """Check then build one resource. Raises ValueError when the check finds an error."""
    issues = check_resource(resource_id, raw, project_dir=project_dir)
    errors = [i for i in issues if i.severity == "error"]
    if errors:
        raise ValueError("; ".join(i.message for i in errors))
    kind = str(raw["kind"])
    known = set(_kind_fields(kind))
    given = {name: value for name, value in raw.items() if name in known and value is not None}
    values = {
        name: _read(_RULES[name], value)
        for name, value in {**_fallbacks(kind, project_dir), **given}.items()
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


def _bad(path: str, rule: str, value: Any) -> ValueError:
    return ValueError(f"process-defaults.yaml: {path} {rule}, not {value!r}")


def _check_block(block: Any, path: str) -> Mapping[str, Any]:
    if not isinstance(block, Mapping):
        raise _bad(path, "must be a block of named settings", block)
    return block


def _check_settings(
    kind: str, values: Mapping[str, Any], path: str, project_dir: str | Path | None
) -> None:
    known = set(_kind_fields(kind))
    for name, value in values.items():
        if name not in known:
            raise ValueError(f"process-defaults.yaml: {path}.{name} is not a {kind} setting")
        problem = _rule_problem(_RULES[name], value, None, _limits(project_dir))
        if problem:
            raise _bad(f"{path}.{name}", problem, value)


def _check_factors(factors: Mapping[str, Any], path: str) -> None:
    for name, value in factors.items():
        if not _is_number(value) or value <= 0:
            raise _bad(f"{path}.{name}", "must be a number above 0", value)


def _kind_defaults(
    kind: str, entry: Any, path: str, project_dir: str | Path | None
) -> KindDefaults:
    body = _check_block(entry, path)
    source = body.get("source")
    if not isinstance(source, str) or not source:
        raise _bad(
            f"{path}.source", "must be a sentence saying where the numbers come from", source
        )
    values = _check_block(body.get("values") or {}, f"{path}.values")
    factors = _check_block(body.get("rate_factors") or {}, f"{path}.rate_factors")
    lanes = body.get("lane_fields") or []
    _check_settings(kind, values, f"{path}.values", project_dir)
    _check_factors(factors, f"{path}.rate_factors")
    if not isinstance(lanes, list) or any(_RULES.get(str(n)) != "lane" for n in lanes):
        raise _bad(f"{path}.lane_fields", "must be a list of lane settings", lanes)
    return KindDefaults(values, source, factors, tuple(str(n) for n in lanes))


def _check_limits(limits: Mapping[str, Any]) -> None:
    for name in ("timezone_hours", "days_per_week_max", "rate_decimals"):
        value: Any = limits.get(name)
        if not _is_number(value) or value < 0:
            raise _bad(f"resources.limits.{name}", "must be a number of 0 or more", value)


def _resources_block(project_dir: str | Path | None) -> Mapping[str, Any]:
    block = _check_block(load_defaults(project_dir).get("resources"), "resources")
    _check_limits(_check_block(block.get("limits"), "resources.limits"))
    return block


@cache
def _package_limits() -> Mapping[str, Any]:
    limits: Mapping[str, Any] = _resources_block(None)["limits"]
    return limits


def _limits(project_dir: str | Path | None = None) -> Mapping[str, Any]:
    if project_dir is None:
        return _package_limits()
    limits: Mapping[str, Any] = _resources_block(project_dir)["limits"]
    return limits


def _fallbacks(kind: str, project_dir: str | Path | None = None) -> Mapping[str, Any]:
    """Settings a resource of `kind` takes when twin.yaml leaves them out."""
    table = _check_block(_resources_block(project_dir).get("fallbacks"), "resources.fallbacks")
    values = table.get(kind) or {}
    path = f"resources.fallbacks.{kind}"
    _check_settings(kind, _check_block(values, path), path, project_dir)
    return values


def load_resource_defaults(project_dir: str | Path | None = None) -> dict[str, KindDefaults]:
    """Starting numbers per kind: the package file with the project's laid over it, checked."""
    kinds = _check_block(_resources_block(project_dir).get("kinds"), "resources.kinds")
    unknown = [str(k) for k in kinds if k not in CLASSES]
    if unknown:
        raise ValueError(f"process-defaults.yaml: resources.kinds.{unknown[0]} is not a kind")
    missing = [k for k in KINDS if k not in kinds]
    if missing:
        raise ValueError(f"process-defaults.yaml: resources.kinds.{missing[0]} is missing")
    return {k: _kind_defaults(k, kinds[k], f"resources.kinds.{k}", project_dir) for k in KINDS}


def staff_from_lane(lane: Lane) -> dict[str, Any]:
    """Today's staff resource for an internal lane (D-159)."""
    return {
        "kind": "staff",
        "rate": _tidy(lane.rate),
        "people": _tidy(lane.people),
        "hours_per_week": _tidy(lane.hours_per_week),
        "available": _tidy(lane.available),
    }


def default_resource(
    kind: str, lane: Lane | None = None, project_dir: str | Path | None = None
) -> dict[str, Any]:
    """A twin.yaml dict for `kind` with default numbers, marked `assumed: true`.

    With a lane, rates scale from the lane's rate and handoff, exception, and review lanes
    point at it. Without one, an agent gets no review (there is nobody named to review).
    """
    if kind not in CLASSES:
        raise ValueError(f"kind must be one of {', '.join(KINDS)}")
    entry = load_resource_defaults(project_dir)[kind]
    places = int(_resources_block(project_dir)["limits"]["rate_decimals"])
    out: dict[str, Any] = {"kind": kind}
    if kind == "staff" and lane is not None:
        out.update(staff_from_lane(lane))
    out.update(entry.values)
    if lane is not None:
        for name, factor in entry.rate_factors.items():
            out[name] = round(lane.rate * factor, places)
        for name in entry.lane_fields:
            out[name] = lane.id
    elif kind == "agent":
        out["review"] = "none"
    out["assumed"] = True
    return {k: _tidy(v) for k, v in out.items()}
