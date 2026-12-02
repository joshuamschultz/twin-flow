"""What-ifs in process words (TF-007 T-302, REQ-265, D-178, D-179).

A what-if is a named change for one question. It changes copies of the config or the state
for that run only; the files on disk and the loaded objects never change.

```yaml
label: CFO out next week, one more engineer
does: Tests the week the CFO is away.
kind: labor                      # quality | downtime | labor | timing | volume | rush | mixed
changes:
  lanes[engineer].people: 4
  steps[invoice].fpy: 0.8
  steps[quote].touch: [0.5, 1, 3]
  resources[order_agent].error_rate: 0.1
  economics.jobs_per_month: 5
  volume_x: 1.5
  out: [{lane: cfo, from: 2026-12-08, to: 2026-12-12}]
  downtime: [{resource: saw, from: 2026-12-03, to: 2026-12-03}]
  rush: [BO-1044, BO-1050]       # these open jobs go first
  locations[quote.work].capacity: 2   # an engine path, applied to the compiled model
```

`changes` may also sit at the top level. Several what-ifs stack in list order; a later
value wins. A plant sweep JSON (`{"locations[x].capacity": [1, 2]}`) loads with the same
loader: every list is a grid axis and each grid point is one what-if.
"""

from __future__ import annotations

import difflib
import itertools
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, fields, replace
from datetime import date
from pathlib import Path
from typing import Any

from twinflow.model.loader import parse_document
from twinflow.process.canvas import (
    ECONOMICS_FIELDS,
    RANGE_FIELDS,
    SHARE_FIELDS,
    Canvas,
    parse_canvas,
    range_issue,
    share_issue,
)
from twinflow.process.compile import set_engine_path
from twinflow.process.overlay import Overlay
from twinflow.process.resources import parse_resource, resource_to_dict
from twinflow.process.state import Absence, ProjectError, _as_date

KINDS = ("quality", "downtime", "labor", "timing", "volume", "rush", "mixed")
_META = frozenset({"id", "label", "does", "kind", "changes"})
_PATH = re.compile(r"^(?P<group>[a-z_]+)\[(?P<id>[^\]]+)\]\.(?P<field>[a-z_]+)$")
_ENGINE_GROUPS = frozenset({"locations", "labor", "stocks", "machines", "defaults"})
_LIST_KEYS = frozenset({"out", "absences", "downtime", "down", "rush"})
_KIND_OF = {
    "fpy": "quality",
    "pca": "quality",
    "error_rate": "quality",
    "catch_rate": "quality",
    "touch": "timing",
    "wait": "timing",
    "elapsed": "timing",
    "people": "labor",
    "hours_per_week": "labor",
    "available": "labor",
}


@dataclass(frozen=True)
class Change:
    path: str
    value: Any


@dataclass(frozen=True)
class WhatIf:
    id: str
    label: str
    does: str = ""
    kind: str = "mixed"
    changes: tuple[Change, ...] = ()
    file: str | None = None


@dataclass(frozen=True)
class Applied:
    """Config and state copies with the what-ifs laid on, plus what changed (for inputs)."""

    canvas: Canvas
    overlay: Overlay
    absences: tuple[Absence, ...] = ()
    volume_x: float = 1.0
    rush: Mapping[str, int] = field(default_factory=dict)
    engine: Mapping[str, Any] = field(default_factory=dict)
    changes: tuple[dict[str, str], ...] = ()  # {path, label, from, to}


def _bad(words: str, file: str | None, path: str, fix: str = "") -> ProjectError:
    return ProjectError([{"words": words, "file": file, "path": path, "fix": fix}])


def _plain(name: str) -> str:
    return name.replace("-", " ").replace("_", " ").strip().capitalize()


def _changes(raw: Mapping[str, Any]) -> list[Change]:
    body = raw.get("changes")
    if isinstance(body, Mapping):
        items = list(body.items())
    elif isinstance(body, list):
        items = [(str(c.get("path")), c.get("value")) for c in body if isinstance(c, Mapping)]
    else:
        items = [(k, v) for k, v in raw.items() if k not in _META]
    return [Change(str(k), v) for k, v in items]


def _kind(changes: Sequence[Change]) -> str:
    kinds = set()
    for c in changes:
        m = _PATH.match(c.path)
        name = m["field"] if m else c.path
        if name in ("volume_x", "jobs_per_month") or c.path.startswith("economics."):
            kinds.add("volume")
        elif name in ("downtime", "down"):
            kinds.add("downtime")
        elif name in ("out", "absences"):
            kinds.add("labor")
        elif name == "rush":
            kinds.add("rush")
        else:
            kinds.add(_KIND_OF.get(name, "mixed"))
    return kinds.pop() if len(kinds) == 1 else "mixed"


def whatif_from_dict(raw: Mapping[str, Any], wid: str, file: str | None = None) -> WhatIf:
    changes = _changes(raw)
    kind = str(raw.get("kind") or _kind(changes))
    if kind not in KINDS:
        raise _bad(
            f'"{kind}" is not a what-if kind.', file, "kind", f"Use one of {', '.join(KINDS)}."
        )
    return WhatIf(
        id=str(raw.get("id") or wid),
        label=str(raw.get("label") or _plain(wid)),
        does=str(raw.get("does") or ""),
        kind=kind,
        changes=tuple(changes),
        file=file,
    )


def _is_grid(raw: Mapping[str, Any]) -> bool:
    return (
        bool(raw)
        and all(
            isinstance(k, str) and _PATH.match(k) and isinstance(v, list) for k, v in raw.items()
        )
        and all(k.split("[")[0] in _ENGINE_GROUPS for k in raw)
    )


def load_whatifs(path: str | Path) -> list[WhatIf]:
    """One what-if from YAML; a plant sweep JSON grid gives one per grid point."""
    target = Path(path)
    try:
        raw = parse_document(target.read_bytes())
    except (OSError, ValueError) as exc:
        raise _bad(f"{target.name} cannot be read: {exc}", target.name, "$") from exc
    if not isinstance(raw, Mapping):
        raise _bad(f"{target.name} must be a list of changes.", target.name, "$")
    if _is_grid(raw):
        keys = list(raw)
        out = []
        for i, combo in enumerate(itertools.product(*(raw[k] for k in keys)), start=1):
            changes = tuple(Change(k, v) for k, v in zip(keys, combo, strict=True))
            label = ", ".join(f"{k} = {v}" for k, v in zip(keys, combo, strict=True))
            out.append(
                WhatIf(f"{target.stem}-{i}", label, kind="mixed", changes=changes, file=target.name)
            )
        return out
    return [whatif_from_dict(raw, target.stem, target.name)]


def load_whatif(path: str | Path) -> WhatIf:
    found = load_whatifs(path)
    if len(found) != 1:
        raise _bad(f"{Path(path).name} is a sweep of {len(found)} runs.", Path(path).name, "$")
    return found[0]


def stacked(whatifs: Sequence[WhatIf]) -> WhatIf | None:
    """Many what-ifs as one, applied in list order (D-183a)."""
    if not whatifs:
        return None
    if len(whatifs) == 1:
        return whatifs[0]
    changes = tuple(c for w in whatifs for c in w.changes)
    return WhatIf(
        id="+".join(w.id for w in whatifs),
        label=" + ".join(w.label for w in whatifs),
        does=" ".join(w.does for w in whatifs if w.does),
        kind=_kind(changes),
        changes=changes,
    )


# --- apply ------------------------------------------------------------------------------------


def _show(value: Any) -> str:
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, list | tuple):
        return (
            " to ".join(_show(v) for v in value)
            if len(value) == 3
            else ", ".join(map(_show, value))
        )
    return str(value)


class _Work:
    def __init__(self, canvas: Canvas, overlay: Overlay, file: str | None) -> None:
        self.raw = canvas.to_dict()
        self.resources = dict(overlay.resources)
        self.overlay = overlay
        self.file = file
        self.absences: list[Absence] = []
        self.volume_x = 1.0
        self.rush: list[str] = []
        self.engine: dict[str, Any] = {}
        self.log: list[dict[str, str]] = []

    def note(self, path: str, label: str, old: Any, new: Any) -> None:
        self.log.append({"path": path, "label": label, "from": _show(old), "to": _show(new)})

    def find(self, group: str, item: str, path: str) -> dict[str, Any]:
        for entry in self.raw[group]:
            if entry["id"] == item:
                return dict(entry)
        ids = [e["id"] for e in self.raw[group]]
        close = difflib.get_close_matches(item, ids, n=1)
        word = group[:-1]
        fix = f'Did you mean "{close[0]}"?' if close else f"Use a {word} id from the canvas."
        raise _bad(f'"{item}" is not a {word} in the canvas.', self.file, path, fix)

    def put(self, group: str, entry: dict[str, Any]) -> None:
        self.raw[group] = [entry if e["id"] == entry["id"] else e for e in self.raw[group]]

    def step(self, item: str, name: str, value: Any, path: str) -> None:
        entry = self.find("steps", item, path)
        problem = None
        if name in RANGE_FIELDS:
            problem = range_issue(value)
        elif name in SHARE_FIELDS:
            problem = share_issue(value)
        elif name not in ("people", "batch", "per_quote", "lane"):
            raise _bad(
                f'"{name}" is not a step setting a what-if can change.',
                self.file,
                path,
                f"Use one of {', '.join((*RANGE_FIELDS, *SHARE_FIELDS, 'people'))}.",
            )
        if problem:
            raise _bad(f"{path}: {problem}", self.file, path)
        self.note(path, f"{entry.get('name', item)}: {name}", entry.get(name), value)
        entry[name] = value
        self.put("steps", entry)

    def lane(self, item: str, name: str, value: Any, path: str) -> None:
        entry = self.find("lanes", item, path)
        if name not in ("people", "hours_per_week", "available", "rate"):
            raise _bad(
                f'"{name}" is not a lane setting.',
                self.file,
                path,
                "Use people, hours_per_week, available or rate.",
            )
        self.note(path, f"{entry.get('name', item)}: {name}", entry.get(name), value)
        entry[name] = value
        self.put("lanes", entry)
        if item in self.resources:
            self.resource(item, name, value, path, note=False)

    def resource(self, item: str, name: str, value: Any, path: str, *, note: bool = True) -> None:
        current = self.resources.get(item)
        if current is None:
            close = difflib.get_close_matches(item, list(self.resources), n=1)
            fix = f'Did you mean "{close[0]}"?' if close else "Use a resource id from twin.yaml."
            raise _bad(f'"{item}" is not a resource in twin.yaml.', self.file, path, fix)
        if name not in {f.name for f in fields(current)} - {"id", "extra"}:
            raise _bad(f'A {current.kind} has no setting "{name}".', self.file, path)
        entry = resource_to_dict(current)
        if note:
            self.note(path, f"{item}: {name}", entry.get(name), value)
        entry[name] = value
        try:
            self.resources[item] = parse_resource(item, entry)
        except ValueError as exc:
            raise _bad(str(exc), self.file, path) from exc

    def economics(self, name: str, value: Any, path: str) -> None:
        if name not in ECONOMICS_FIELDS:
            raise _bad(f'"{name}" is not an economics setting.', self.file, path)
        self.note(path, name, self.raw["economics"].get(name), value)
        self.raw["economics"] = {**self.raw["economics"], name: value}

    def absence_list(self, value: Any, kind: str, path: str) -> None:
        for i, entry in enumerate(value or ()):
            p = f"{path}[{i}]"
            who = None
            if isinstance(entry, Mapping):
                who = entry.get("lane") or entry.get("resource") or entry.get("who")
            if who is None or str(who) not in self.resources:
                raise _bad(f'"{who}" is not a lane or resource in twin.yaml.', self.file, p)
            start = _as_date(entry.get("from"), f"{p}.from", self.file or "what-if")
            end = _as_date(entry.get("to", entry.get("from")), f"{p}.to", self.file or "what-if")
            people = entry.get("people")
            self.absences.append(
                Absence(str(who), kind, start, end, None if people is None else float(people))
            )
            self.note(p, f"{who} {kind}", "", f"{start} to {end}")

    def apply(self, change: Change) -> None:
        path, value = change.path, change.value
        if path == "volume_x":
            if not isinstance(value, int | float) or value <= 0:
                raise _bad("volume_x must be a number above 0.", self.file, path)
            self.note(path, "Volume", self.volume_x, value)
            self.volume_x = float(value)
            return
        if path in ("out", "absences"):
            return self.absence_list(value, "out", path)
        if path in ("downtime", "down"):
            return self.absence_list(value, "down", path)
        if path == "rush":
            self.rush += [str(v) for v in value or ()]
            self.note(path, "Rush", "", ", ".join(map(str, value or ())))
            return
        if path.startswith("economics."):
            return self.economics(path.split(".", 1)[1], value, path)
        m = _PATH.match(path)
        if m is None:
            raise _bad(
                f'"{path}" is not a setting a what-if can change.',
                self.file,
                path,
                "Write it like steps[invoice].fpy or lanes[cfo].people.",
            )
        group, item, name = m["group"], m["id"], m["field"]
        if group == "steps":
            return self.step(item, name, value, path)
        if group == "lanes":
            return self.lane(item, name, value, path)
        if group == "resources":
            return self.resource(item, name, value, path)
        if group in _ENGINE_GROUPS:
            self.engine[path] = value
            self.note(path, path, "", value)
            return None
        raise _bad(
            f'"{group}" is not something a what-if can change.',
            self.file,
            path,
            "Use steps, lanes, resources, economics, volume_x, out, downtime or rush.",
        )


def apply_whatifs(canvas: Canvas, overlay: Overlay, whatifs: Sequence[WhatIf]) -> Applied:
    """Copies of the config with every what-if applied in order. Raises ProjectError with
    plain words for unknown paths and bad values. The inputs are never changed."""
    work = _Work(canvas, overlay, None)
    for w in whatifs:
        work.file = w.file
        for change in w.changes:
            work.apply(change)
    new_canvas = parse_canvas(work.raw)
    rush = {job: i for i, job in enumerate(work.rush, start=1)}
    return Applied(
        canvas=new_canvas,
        overlay=replace(overlay, resources=work.resources),
        absences=tuple(work.absences),
        volume_x=work.volume_x,
        rush=rush,
        engine=dict(work.engine),
        changes=tuple(work.log),
    )


def as_json(whatif: WhatIf) -> str:
    return json.dumps({c.path: c.value for c in whatif.changes}, default=str)


__all__ = [
    "Applied",
    "Change",
    "WhatIf",
    "apply_whatifs",
    "date",
    "load_whatif",
    "load_whatifs",
    "set_engine_path",
]
