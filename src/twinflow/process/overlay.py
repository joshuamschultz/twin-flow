"""`twin.yaml`: resources, assignments, and scenarios over a canvas (TF-007 COMP-169).

The overlay sits next to `process.json` and never changes it. It names who does each step
and which changes to compare against today.

- Today's staff come from the canvas lanes by id (D-159). An overlay resource with a lane's
  id overrides that lane's numbers.
- Assign keys are a step id, or `lane:<id>` for every step on a lane. A step key beats a
  lane key. Scenario `assign` layers on top of the global `assign`.
- External-lane steps (customer, vendor) have no resource and cannot be reassigned.
- Agents never take `hands` steps; `mixed` steps are allowed with a warning (D-162).

`init_overlay` builds the starting overlay from a canvas (REQ-234): a resource for every
internal lane, one scenario per lever (lever `set.actor` maps to an assignment, D-158), and
an `agents-per-canvas` scenario from the steps' `future_actor`.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from twinflow.domain.registry import DomainIssue
from twinflow.model.loader import dump_document, parse_document
from twinflow.process.canvas import (
    ECONOMICS_FIELDS,
    Canvas,
    Step,
    load_canvas,
    share_issue,
)
from twinflow.process.levers import (
    actor_assignments,
    apply_change,
    apply_levers,
    normalize_actor,
)
from twinflow.process.resources import (
    Resource,
    check_resource,
    default_resource,
    load_resource_defaults,
    parse_resource,
    staff_from_lane,
)

TODAY = "today"
AGENTS_SCENARIO = "agents-per-canvas"
LANE_PREFIX = "lane:"

RUN_DEFAULTS: dict[str, Any] = {
    "seed": 7,
    "replications": 30,
    "horizon_days": 130,
    "warmup_days": 20,
    "escape_cost": 250,
}
_TOP_KEYS = frozenset({"canvas", *RUN_DEFAULTS, "resources", "assign", "scenarios"})
_SCENARIO_KEYS = frozenset({"id", "name", "lever", "levers", "assign", "economics"})
_ECONOMICS_NAMES = ECONOMICS_FIELDS | {"units_per_month", "unit_value", "target_units_per_month"}


class OverlayError(ValueError):
    """The overlay has errors; `issues` lists them with paths."""

    def __init__(self, issues: Sequence[DomainIssue]) -> None:
        self.issues = list(issues)
        lines = [f"{i.path}: {i.message}" for i in self.issues]
        super().__init__("twin.yaml has errors:\n" + "\n".join(lines))


@dataclass(frozen=True)
class Scenario:
    id: str
    name: str | None = None
    levers: tuple[str, ...] = ()
    assign: Mapping[str, str] = field(default_factory=dict)
    economics: Mapping[str, Any] = field(default_factory=dict)
    extra: Mapping[str, Any] = field(default_factory=dict)
    path: str = field(default="", compare=False)  # where it sits in twin.yaml


@dataclass(frozen=True)
class Overlay:
    canvas: str = "process.json"
    seed: int = 7
    replications: int = 30
    horizon_days: float = 130.0
    warmup_days: float = 20.0
    escape_cost: float = 250.0
    resources: Mapping[str, Resource] = field(default_factory=dict)
    assign: Mapping[str, str] = field(default_factory=dict)
    scenarios: tuple[Scenario, ...] = ()
    extra: Mapping[str, Any] = field(default_factory=dict)

    def scenario(self, scenario_id: str) -> Scenario:
        for s in self.scenarios:
            if s.id == scenario_id:
                return s
        raise KeyError(scenario_id)


# --- helpers ---------------------------------------------------------------------------------


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _err(path: str, message: str) -> DomainIssue:
    return DomainIssue(path=path, message=message)


def _warn(path: str, message: str) -> DomainIssue:
    return DomainIssue(path=path, message=message, severity="warning")


def _internal_lane_ids(canvas: Canvas) -> list[str]:
    return [lane.id for lane in canvas.internal_lanes]


def _merged_resources(raw: Mapping[str, Any], canvas: Canvas) -> dict[str, Any]:
    """Lane staff first (D-159); an overlay entry with a lane's id overrides its numbers."""
    merged: dict[str, Any] = {lane.id: staff_from_lane(lane) for lane in canvas.internal_lanes}
    for rid, entry in raw.items():
        base = merged.get(str(rid))
        if (
            base is not None
            and isinstance(entry, Mapping)
            and entry.get("kind") in ("staff", "part_time")
        ):
            merged[str(rid)] = {**base, **entry}
        else:
            merged[str(rid)] = entry
    return merged


def _scenario_levers(raw: Mapping[str, Any]) -> tuple[str, ...]:
    names: list[str] = []
    if raw.get("lever"):
        names.append(str(raw["lever"]))
    for name in raw.get("levers") or ():
        if str(name) not in names:
            names.append(str(name))
    return tuple(names)


def scenario_canvas(canvas: Canvas, scenario: Scenario) -> Canvas:
    """The canvas with the scenario's levers and economics applied."""
    out = apply_levers(canvas, scenario.levers).canvas
    if scenario.economics:
        out = apply_change(out, {"economics": dict(scenario.economics)}).canvas
    return out


# --- assignments -----------------------------------------------------------------------------


def _fit_issue(step: Step, resource: Resource | None, path: str) -> DomainIssue | None:
    if resource is None or resource.kind != "agent":
        return None
    if step.work == "hands":
        return _err(
            path,
            f'step "{step.id}" is hands work; an agent cannot do it (give it to a person '
            "or a machine)",
        )
    if step.work == "mixed":
        return _warn(path, f'step "{step.id}" is mixed work; an agent may do only part of it')
    return None


def _check_entry(
    key: str,
    rid: str,
    path: str,
    base: Canvas,
    scen: Canvas,
    resources: Mapping[str, Resource],
) -> list[DomainIssue]:
    issues: list[DomainIssue] = []
    resource = resources.get(rid)
    if resource is None:
        issues.append(_err(path, f'assigns "{rid}", which is not a resource'))
    if key.startswith(LANE_PREFIX):
        lane_id = key[len(LANE_PREFIX) :]
        if lane_id not in {lane.id for lane in base.lanes}:
            return [*issues, _err(path, f'lane "{lane_id}" is not in the canvas')]
        if base.is_external(lane_id):
            return [
                *issues,
                _err(path, f'lane "{lane_id}" is external; its steps cannot be reassigned'),
            ]
        for step in scen.steps:
            if step.lane == lane_id:
                fit = _fit_issue(step, resource, path)
                if fit:
                    issues.append(fit)
        return issues
    if key not in base.step_ids:
        return [*issues, _err(path, f'"{key}" is not a step in the canvas')]
    if key not in scen.step_ids:
        return [
            *issues,
            _warn(path, f'step "{key}" is removed by a lever in this scenario, so this is ignored'),
        ]
    step = scen.step(key)
    if scen.is_external(step.lane):
        return [
            *issues,
            _err(
                path,
                f'step "{key}" is on the external lane "{step.lane}"; it cannot be reassigned',
            ),
        ]
    fit = _fit_issue(step, resource, path)
    return [*issues, fit] if fit else issues


def _resolve(
    canvas: Canvas,
    resources: Mapping[str, Resource],
    layers: Sequence[tuple[str, Mapping[str, str]]],
    scen: Canvas,
) -> tuple[dict[str, str | None], list[DomainIssue]]:
    assigned: dict[str, str | None] = {
        s.id: None if scen.is_external(s.lane) else s.lane for s in scen.steps
    }
    lane_keys: dict[str, str] = {}
    step_keys: dict[str, str] = {}
    issues: list[DomainIssue] = []
    for path, mapping in layers:
        for key, rid in mapping.items():
            issues.extend(_check_entry(key, rid, f"{path}.{key}", canvas, scen, resources))
            if key.startswith(LANE_PREFIX):
                lane_keys[key[len(LANE_PREFIX) :]] = rid
            else:
                step_keys[key] = rid
    for step in scen.steps:
        if scen.is_external(step.lane):
            continue
        if step.lane in lane_keys:
            assigned[step.id] = lane_keys[step.lane]
        if step.id in step_keys:
            assigned[step.id] = step_keys[step.id]
    return assigned, issues


def resolve_assignments(
    canvas: Canvas, overlay: Overlay, scenario_id: str
) -> tuple[dict[str, str | None], list[DomainIssue]]:
    """Step id -> resource id for a scenario (None for external steps), plus issues."""
    scenario = overlay.scenario(scenario_id)
    layers: list[tuple[str, Mapping[str, str]]] = [("$.assign", overlay.assign)]
    if scenario.path:
        layers.append((f"{scenario.path}.assign", scenario.assign))
    scen = scenario_canvas(canvas, scenario)
    return _resolve(canvas, overlay.resources, layers, scen)


# --- check and parse -------------------------------------------------------------------------


def _check_run_numbers(raw: Mapping[str, Any]) -> list[DomainIssue]:
    issues: list[DomainIssue] = []
    rules: dict[str, tuple[Callable[[Any], bool], str]] = {
        "seed": (lambda v: isinstance(v, int) and v >= 0, "must be a whole number, 0 or more"),
        "replications": (lambda v: isinstance(v, int) and v >= 1, "must be a whole number, 1+"),
        "horizon_days": (lambda v: _is_number(v) and v > 0, "must be above 0"),
        "warmup_days": (lambda v: _is_number(v) and v >= 0, "must be 0 or more"),
        "escape_cost": (lambda v: _is_number(v) and v >= 0, "must be 0 or more"),
    }
    for name, (ok, words) in rules.items():
        if name in raw and (isinstance(raw[name], bool) or not ok(raw[name])):
            issues.append(_err(f"$.{name}", f"{name} {words}"))
    if "canvas" in raw and not isinstance(raw["canvas"], str):
        issues.append(_err("$.canvas", "canvas must be the canvas file name"))
    return issues


def _check_assign_map(value: Any, path: str) -> list[DomainIssue]:
    if value is None:
        return []
    if not isinstance(value, Mapping) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in value.items()
    ):
        return [_err(path, "assign must map a step id or lane:<id> to a resource id")]
    return []


def _check_economics(value: Any, path: str) -> list[DomainIssue]:
    if value is None:
        return []
    if not isinstance(value, Mapping):
        return [_err(path, "economics must map names to numbers")]
    issues: list[DomainIssue] = []
    for name, number in value.items():
        where = f"{path}.{name}"
        if name not in _ECONOMICS_NAMES:
            issues.append(_err(where, f"{name} is not an economics field"))
        elif name == "contribution_pct" and share_issue(number):
            issues.append(_err(where, "contribution_pct must be between 0 and 1"))
        elif name == "win_rate" and not (_is_number(number) and 0 < number <= 1):
            issues.append(_err(where, "win_rate must be above 0 and at most 1"))
        elif not _is_number(number) or number < 0:
            issues.append(_err(where, f"{name} must be 0 or more"))
    return issues


def _check_scenarios(raw: Any, canvas: Canvas) -> list[DomainIssue]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        return [_err("$.scenarios", "scenarios must be a list")]
    lever_ids = {lever.id for lever in canvas.levers}
    seen: set[str] = set()
    issues: list[DomainIssue] = []
    for i, entry in enumerate(raw):
        path = f"$.scenarios[{i}]"
        if not isinstance(entry, Mapping) or not entry.get("id"):
            issues.append(_err(f"{path}.id", "scenario has no id"))
            continue
        sid = str(entry["id"])
        if sid in seen:
            issues.append(_err(f"{path}.id", f'scenario id "{sid}" is used more than once'))
        seen.add(sid)
        lever = entry.get("lever")
        if lever is not None and lever not in lever_ids:
            issues.append(_err(f"{path}.lever", f'no lever "{lever}" in the canvas'))
        levers = entry.get("levers")
        if levers is not None and not isinstance(levers, list):
            issues.append(_err(f"{path}.levers", "levers must be a list of lever ids"))
        for j, name in enumerate(levers if isinstance(levers, list) else ()):
            if name not in lever_ids:
                issues.append(_err(f"{path}.levers[{j}]", f'no lever "{name}" in the canvas'))
        issues.extend(_check_assign_map(entry.get("assign"), f"{path}.assign"))
        issues.extend(_check_economics(entry.get("economics"), f"{path}.economics"))
    return issues


def _check_shape(
    raw: Mapping[str, Any], canvas: Canvas, project_dir: Path | None = None
) -> list[DomainIssue]:
    issues = [
        _warn(f"$.{key}", f"{key} is not a twin.yaml setting, so it is not used")
        for key in raw
        if key not in _TOP_KEYS
    ]
    issues.extend(_check_run_numbers(raw))
    resources = raw.get("resources") or {}
    if not isinstance(resources, Mapping):
        issues.append(_err("$.resources", "resources must map ids to resources"))
    else:
        lanes = _internal_lane_ids(canvas)
        for rid, entry in _merged_resources(resources, canvas).items():
            issues.extend(
                check_resource(
                    rid, entry, path=f"$.resources.{rid}", lane_ids=lanes, project_dir=project_dir
                )
            )
    issues.extend(_check_assign_map(raw.get("assign"), "$.assign"))
    issues.extend(_check_scenarios(raw.get("scenarios"), canvas))
    return issues


def _build(raw: Mapping[str, Any], canvas: Canvas, project_dir: Path | None = None) -> Overlay:
    resources = {
        rid: parse_resource(rid, entry, project_dir)
        for rid, entry in _merged_resources(raw.get("resources") or {}, canvas).items()
    }
    scenarios: list[Scenario] = []
    for i, entry in enumerate(raw.get("scenarios") or ()):
        scenarios.append(
            Scenario(
                id=str(entry["id"]),
                name=entry.get("name"),
                levers=_scenario_levers(entry),
                assign=dict(entry.get("assign") or {}),
                economics=dict(entry.get("economics") or {}),
                extra={k: v for k, v in entry.items() if k not in _SCENARIO_KEYS},
                path=f"$.scenarios[{i}]",
            )
        )
    if TODAY not in {s.id for s in scenarios}:
        scenarios.insert(0, Scenario(id=TODAY))
    return Overlay(
        canvas=str(raw.get("canvas", "process.json")),
        seed=int(raw.get("seed", RUN_DEFAULTS["seed"])),
        replications=int(raw.get("replications", RUN_DEFAULTS["replications"])),
        horizon_days=float(raw.get("horizon_days", RUN_DEFAULTS["horizon_days"])),
        warmup_days=float(raw.get("warmup_days", RUN_DEFAULTS["warmup_days"])),
        escape_cost=float(raw.get("escape_cost", RUN_DEFAULTS["escape_cost"])),
        resources=resources,
        assign=dict(raw.get("assign") or {}),
        scenarios=tuple(scenarios),
        extra={k: v for k, v in raw.items() if k not in _TOP_KEYS},
    )


def _dedupe(issues: Iterable[DomainIssue]) -> list[DomainIssue]:
    return list(dict.fromkeys(issues))


def check_overlay(raw: Any, canvas: Canvas, project_dir: Path | None = None) -> list[DomainIssue]:
    """Every problem in a raw twin.yaml against its canvas, with paths."""
    if not isinstance(raw, Mapping):
        return [_err("$", "twin.yaml must be a mapping of settings")]
    issues = _check_shape(raw, canvas, project_dir)
    if any(i.severity == "error" for i in issues):
        return _dedupe(issues)
    overlay = _build(raw, canvas, project_dir)
    for scenario in overlay.scenarios:
        issues.extend(resolve_assignments(canvas, overlay, scenario.id)[1])
    return _dedupe(issues)


def parse_overlay(
    raw: Mapping[str, Any], canvas: Canvas, project_dir: Path | None = None
) -> Overlay:
    """Check then build the overlay. Raises OverlayError when the check finds an error."""
    errors = [i for i in check_overlay(raw, canvas, project_dir) if i.severity == "error"]
    if errors:
        raise OverlayError(errors)
    return _build(raw, canvas, project_dir)


def load_overlay(path: str | Path, canvas: Canvas | None = None) -> tuple[Canvas, Overlay]:
    """Read twin.yaml and its canvas (the `canvas` file next to it unless one is given)."""
    target = Path(path)
    raw = parse_document(target.read_bytes()) or {}
    if not isinstance(raw, Mapping):
        raise OverlayError([_err("$", "twin.yaml must be a mapping of settings")])
    if canvas is None:
        canvas = load_canvas(target.parent / str(raw.get("canvas", "process.json")))
    return canvas, parse_overlay(raw, canvas, target.parent)


# --- init ------------------------------------------------------------------------------------


def _agent_resource(
    step: Step,
    actor: str | None,
    canvas: Canvas,
    resources: dict[str, Any],
    project_dir: Path | None = None,
) -> str | None:
    """The resource id an actor maps to, adding it to `resources` when new."""
    if actor == "agent":
        resources.setdefault("agent", default_resource("agent", project_dir=project_dir))
        return "agent"
    if actor == "human_approves_agent":
        lane = canvas.lane(step.lane)
        rid = f"agent-approved-{lane.id}"
        resources.setdefault(rid, default_resource("agent", lane, project_dir))
        return rid
    return None


def _agent_assign(
    canvas: Canvas,
    actors: Mapping[str, str],
    resources: dict[str, Any],
    project_dir: Path | None = None,
) -> tuple[dict[str, str], list[str]]:
    assign: dict[str, str] = {}
    skipped: list[str] = []
    for step in canvas.steps:
        actor = actors.get(step.id)
        if actor not in ("agent", "human_approves_agent"):
            continue
        if step.work == "hands" or canvas.is_external(step.lane):
            skipped.append(step.id)
            continue
        rid = _agent_resource(step, actor, canvas, resources, project_dir)
        if rid:
            assign[step.id] = rid
    return assign, skipped


def _skip_note(skipped: Sequence[str]) -> str:
    return (
        "left with people (hands work or an outside party): " + ", ".join(skipped)
        if skipped
        else ""
    )


def init_overlay(
    canvas: Canvas, canvas_file: str = "process.json", project_dir: Path | None = None
) -> dict[str, Any]:
    """The starting twin.yaml for a canvas (REQ-234). Defaults carry `assumed: true`.

    `project_dir` holds a `process-defaults.yaml` that overrides the package numbers by key.
    """
    resources: dict[str, Any] = {}
    for lane in canvas.internal_lanes:
        entry = staff_from_lane(lane)
        if lane.extra.get("assumed"):
            entry["assumed"] = True
        resources[lane.id] = entry
    scenarios: list[dict[str, Any]] = [{"id": TODAY}]
    for lever in canvas.levers:
        scen = apply_levers(canvas, [lever.id]).canvas
        assign, skipped = _agent_assign(scen, actor_assignments(scen), resources, project_dir)
        entry = {"id": lever.id, "name": lever.name, "lever": lever.id}
        if assign:
            entry["assign"] = assign
        if skipped:
            entry["note"] = _skip_note(skipped)
        scenarios.append(entry)
    future = {
        s.id: actor for s in canvas.steps if (actor := normalize_actor(s.future_actor)) is not None
    }
    assign, skipped = _agent_assign(canvas, future, resources, project_dir)
    if assign:
        entry = {"id": AGENTS_SCENARIO, "name": "Agents where the canvas says so", "assign": assign}
        if skipped:
            entry["note"] = _skip_note(skipped)
        scenarios.append(entry)
    return {
        "canvas": canvas_file,
        **RUN_DEFAULTS,
        "resources": resources,
        "assign": {},
        "scenarios": scenarios,
    }


# --- write -----------------------------------------------------------------------------------

_HEADER = """\
# twin.yaml: how twinflow runs the process canvas next to it (TF-007).
# The canvas file is never changed. Numbers marked `assumed: true` are starting guesses;
# replace them with real ones. Resource kinds: staff, part_time, outsourced, overseas,
# agent, system, machine.
"""

_RUN_COMMENTS = {
    "canvas": "the canvas file, next to this one",
    "seed": "same seed, same answer",
    "replications": "runs per scenario",
    "horizon_days": "working days simulated after warm-up",
    "warmup_days": "working days dropped at the start",
    "escape_cost": "$ per escaped error found downstream",
}


_PLAIN = re.compile(r"[A-Za-z_][A-Za-z0-9_./-]*")
_YAML_WORDS = frozenset({"true", "false", "yes", "no", "on", "off", "null", "y", "n", "~"})


def _scalar(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return json.dumps(value)
    text = str(value)
    if _PLAIN.fullmatch(text) and text.lower() not in _YAML_WORDS and not text.endswith(":"):
        return text
    return json.dumps(text, ensure_ascii=False)  # a JSON string is a YAML double-quoted one


def _flow(value: Any) -> str:
    """One-line YAML flow text (YAML goes through model.loader only; this writes plain text)."""
    if isinstance(value, Mapping):
        return "{" + ", ".join(f"{_scalar(k)}: {_flow(v)}" for k, v in value.items()) + "}"
    if isinstance(value, list | tuple):
        return "[" + ", ".join(_flow(v) for v in value) + "]"
    return _scalar(value)


def _line(key: str, value: Any) -> str:
    return f"{_scalar(key)}: {_flow(value)}"


def _resource_comment(entry: Mapping[str, Any]) -> str | None:
    kind = entry.get("kind")
    if kind == "staff":
        return None
    table = load_resource_defaults()
    if entry.get("assumed") and kind in table:
        return table[str(kind)].source
    return None


def overlay_text(data: Mapping[str, Any]) -> str:
    """twin.yaml text with comments for a plain overlay dict."""
    out = [_HEADER]
    for key in ("canvas", *RUN_DEFAULTS):
        if key in data:
            out.append(f"{_line(key, data[key])}  # {_RUN_COMMENTS[key]}\n")
    out.append("\n# Who does the work. Lane resources come from the canvas lanes (same id).\n")
    resources = data.get("resources") or {}
    out.append("resources:" + (" {}\n" if not resources else "\n"))
    for rid, entry in resources.items():
        note = _resource_comment(entry)
        if note:
            out.append(f"  # {note}\n")
        out.append(f"  {_line(str(rid), entry)}\n")
    out.append(
        "\n# Today: every step on its canvas lane. Add `step_id: resource` or\n"
        "# `lane:<id>: resource` here to change every scenario.\n"
    )
    out.append(f"assign: {_flow(dict(data.get('assign') or {}))}\n")
    out.append("\n# Scenarios to compare against today. Each can use levers, assign, economics.\n")
    out.append("scenarios:\n")
    for entry in data.get("scenarios") or ():
        out.append(f"  - {_flow(dict(entry))}\n")
    extra = {k: v for k, v in data.items() if k not in _TOP_KEYS}
    if extra:
        out.append("\n" + dump_document(extra))
    return "".join(out)


def write_overlay(path: str | Path, data: Mapping[str, Any], *, overwrite: bool = False) -> Path:
    """Write twin.yaml with comments. Never overwrites unless asked; never writes a canvas."""
    target = Path(path)
    if target.suffix == ".json" or target.name == "process.json":
        raise ValueError("write_overlay writes twin.yaml, never the canvas file")
    if target.exists() and not overwrite:
        raise FileExistsError(f"{target} already exists")
    target.write_text(overlay_text(data), encoding="utf-8")
    return target
