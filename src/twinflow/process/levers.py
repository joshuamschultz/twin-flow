"""Canvas lever change ops (TF-007 COMP-167).

A lever is a list of change ops. Applying them gives a new Canvas; the input is never
changed. The ops and their order are ported from the canvas viewer's `scenario()`
(client-os process-canvas `templates/process.js`) so twinflow and the viewer agree:

- levers apply in canvas order, whatever order the ids are given in;
- inside one op: `economics` first, then `remove`, then `step` with `set`, `lane`, `after`;
- `remove` deletes the step and its successors inherit its `after` (no repeats);
- `after` keeps only steps that still exist;
- an op on a step that is gone is skipped.

One addition: a `rework_to` that names a removed step is cleared, so rework stays on the
step itself. The viewer never reads `rework_to` for time, so its numbers do not change.

`set.actor` is kept on the step as data (D-158); `actor_assignments` exposes it so the
overlay can map an actor to a resource.
"""

from __future__ import annotations

import copy
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from typing import Any

from twinflow.process.canvas import (
    Canvas,
    Step,
    economics_to_dict,
    parse_economics,
    parse_step,
    step_to_dict,
)

ACTORS = ("human", "agent", "human_approves_agent")


@dataclass(frozen=True)
class ChangeResult:
    canvas: Canvas
    removed: str | None = None


@dataclass(frozen=True)
class LeverResult:
    canvas: Canvas
    removed: Mapping[str, str] = field(default_factory=dict)  # step id -> lever id


def _set_fields(step: Step, values: Mapping[str, Any]) -> Step:
    data = step_to_dict(step)
    data.update(copy.deepcopy(dict(values)))
    return parse_step(data)


def _remove(canvas: Canvas, step_id: str) -> ChangeResult:
    gone = next((s for s in canvas.steps if s.id == step_id), None)
    if gone is None:
        return ChangeResult(canvas)
    steps = []
    for s in canvas.steps:
        if s is gone:
            continue
        if s.rework_to == step_id:
            s = replace(s, rework_to=None)
        if step_id in s.after:
            inherited: list[str] = []
            for before in s.after:
                for name in gone.after if before == step_id else (before,):
                    if name not in inherited:
                        inherited.append(name)
            s = replace(s, after=tuple(inherited))
        steps.append(s)
    return ChangeResult(replace(canvas, steps=tuple(steps)), removed=step_id)


def _change_step(canvas: Canvas, op: Mapping[str, Any]) -> Canvas:
    step_id = op["step"]
    if step_id not in canvas.step_ids:
        return canvas
    step = canvas.step(step_id)
    if "set" in op:
        step = _set_fields(step, op["set"])
    if op.get("lane"):
        step = replace(step, lane=str(op["lane"]))
    if "after" in op:
        alive = set(canvas.step_ids)
        step = replace(step, after=tuple(a for a in op["after"] if a in alive))
    steps = tuple(step if s.id == step_id else s for s in canvas.steps)
    return replace(canvas, steps=steps)


def apply_change(canvas: Canvas, op: Mapping[str, Any]) -> ChangeResult:
    """Apply one change op. Returns the new canvas and the id of a removed step, if any."""
    if "economics" in op:
        econ = economics_to_dict(canvas.economics)
        econ.update(op["economics"])
        canvas = replace(canvas, economics=parse_economics(econ))
    removed: str | None = None
    if op.get("remove"):
        result = _remove(canvas, str(op["remove"]))
        canvas, removed = result.canvas, result.removed
    if op.get("step"):
        canvas = _change_step(canvas, op)
    return ChangeResult(canvas, removed)


def apply_levers(canvas: Canvas, lever_ids: Iterable[str]) -> LeverResult:
    """Apply the named levers in canvas order. Raises ValueError for an unknown id."""
    wanted = set(lever_ids)
    known = {lever.id for lever in canvas.levers}
    missing = sorted(wanted - known)
    if missing:
        raise ValueError(", ".join(f'no lever "{m}" in this canvas' for m in missing))
    removed: dict[str, str] = {}
    current = canvas
    for lever in canvas.levers:
        if lever.id not in wanted:
            continue
        for op in lever.changes:
            result = apply_change(current, op)
            current = result.canvas
            if result.removed:
                removed[result.removed] = lever.id
    return LeverResult(current, removed)


def normalize_actor(text: str | None) -> str | None:
    """Canvas actor words to one of ACTORS: "human approves agent" and
    "human-approves-agent" both mean `human_approves_agent`. Unknown words give None."""
    if text is None:
        return None
    key = "_".join(str(text).lower().replace("-", " ").split())
    return key if key in ACTORS else None


def actor_assignments(canvas: Canvas) -> dict[str, str]:
    """Steps whose actor a lever set (D-158), as step id -> normalized actor."""
    out: dict[str, str] = {}
    for step in canvas.steps:
        actor = normalize_actor(step.actor)
        if actor is not None:
            out[step.id] = actor
    return out
