"""Easy start: model a process from a steps table or a few plain answers (TF-007 REQ-261).

Anyone can begin without the consulting toolkit. Two doors lead to the same canvas:

- `canvas_from_steps_table`: a CSV with `step, who, minutes` and optional columns.
- `canvas_from_answers`: the replies to `QUESTIONS`, asked in order by a CLI or an agent.

`write_new_process` then writes `process.json` and a starter `twin.yaml`. Every number the
person did not give is a guess: it is listed in `economics.assumed` or on the lane, and
`list_guesses` says so in plain words. Errors name the row and the column (`StartError`).
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from twinflow.process.canvas import SCHEMA_VERSION, check_canvas, parse_canvas
from twinflow.process.overlay import init_overlay, write_overlay
from twinflow.process.settings import load_defaults
from twinflow.process.tables import TableError, read_table

REQUIRED_COLUMNS = ("step", "who", "minutes")
OPTIONAL_COLUMNS = (
    "wait_days",
    "after",
    "rate",
    "people",
    "right_first_time",
    "share",
    "outside_days",
    "kind",
)
STEP_KINDS = frozenset(
    "process decision document multidoc input manual database delay start end outside "
    "transport system".split()
)

START_SETTINGS = (
    "jobs_per_month",
    "workdays_per_month",
    "hours_per_day",
    "people",
    "hours_per_week",
)
_PHASE = "main"
_START = "start"
_END = "end"

_EXTERNAL = re.compile(
    r"\b(customers?|clients?|buyers?|vendors?|suppliers?|carriers?|shippers?|freight|"
    r"trucker|trucking|courier|couriers|supplier|subcontractors?)\b",
    re.IGNORECASE,
)
_NUMBER = r"\d+(?:\.\d+)?"
_RANGE = re.compile(rf"^\s*({_NUMBER})(?:\s*-\s*({_NUMBER}))?(?:\s*-\s*({_NUMBER}))?\s*$")

QUESTIONS: tuple[dict[str, str], ...] = (
    {
        "key": "name",
        "ask": "What do you call this process?",
        "example": "Fill a customer order",
    },
    {
        "key": "starts",
        "ask": "What starts it?",
        "example": "A customer sends a purchase order",
    },
    {
        "key": "output",
        "ask": "What comes out at the end?",
        "example": "The order ships and the bill goes out",
    },
    {
        "key": "per_month",
        "ask": "How many of these do you do in a month?",
        "example": "120",
    },
    {
        "key": "steps",
        "ask": (
            "List the steps in order. For each step give: what it is, who does it, "
            "how many minutes it takes, and how many days it waits before it starts."
        ),
        "example": "Enter the order | Sales | 10 | 1   (minutes can be a range: 5-10-30)",
    },
)


class StartError(ValueError):
    """Plain-word problems with the table or the answers. `problems` has one line each."""

    def __init__(self, problems: Sequence[str]) -> None:
        self.problems = list(problems)
        super().__init__("\n".join(self.problems))


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _normal_key(key: Any) -> str:
    return re.sub(r"[\s-]+", "_", str(key).strip().lower())


def _cell(row: Mapping[str, Any], column: str) -> str:
    value = row.get(column)
    return "" if value is None else str(value).strip()


def _number_range(text: str) -> list[float] | float | None:
    """`10` -> 10.0; `5-10-30` -> [5, 10, 30]; anything else -> None."""
    match = _RANGE.match(text)
    if not match:
        return None
    numbers = [float(g) for g in match.groups() if g is not None]
    if len(numbers) == 1:
        return numbers[0]
    if len(numbers) != 3 or not numbers[0] <= numbers[1] <= numbers[2]:
        return None
    return numbers


def _scaled(value: list[float] | float, factor: float) -> list[float] | float:
    if isinstance(value, list):
        return [v * factor for v in value]
    return value * factor


def _share(text: str) -> float | None:
    """`90`, `90%` and `0.9` all mean 90 percent. Above 100 is not a share."""
    plain = text.rstrip("%").strip()
    try:
        number = float(plain)
    except ValueError:
        return None
    if text.endswith("%") or number > 1:
        number /= 100
    return number if 0 <= number <= 1 else None


def _whole(text: str) -> int | None:
    try:
        number = float(text)
    except ValueError:
        return None
    return int(number) if number >= 1 and number == int(number) else None


def _non_negative(text: str) -> float | None:
    try:
        number = float(text)
    except ValueError:
        return None
    return number if number >= 0 else None


def _read_rows(source: str | Path | Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    if isinstance(source, str | Path):
        try:
            source = read_table(source, "steps")
        except TableError as error:
            raise StartError(error.problems) from None
    return [{_normal_key(k): v for k, v in row.items() if k is not None} for row in source]


def start_defaults(project_dir: str | Path | None = None) -> dict[str, float]:
    """The `start:` numbers: the package file with the project's laid over it, checked."""
    block = load_defaults(project_dir).get("start")
    if not isinstance(block, Mapping):
        raise ValueError("process-defaults.yaml: start must be a block of named settings")
    out: dict[str, float] = {}
    for name in START_SETTINGS:
        value = block.get(name)
        if isinstance(value, bool) or not isinstance(value, int | float) or value <= 0:
            raise ValueError(
                f"process-defaults.yaml: start.{name} must be a number above 0, not {value!r}"
            )
        out[name] = value
    return out


class _Builder:
    """Collects one canvas from table rows. Every problem is kept, not just the first."""

    def __init__(self, defaults: Mapping[str, float]) -> None:
        self.defaults = defaults
        self.problems: list[str] = []
        self.lanes: dict[str, dict[str, Any]] = {}
        self.steps: list[dict[str, Any]] = []
        self.ids: dict[str, str] = {}  # slug of the step name -> step id
        self.taken: set[str] = {_START, _END}

    def problem(self, row: int, column: str, text: str) -> None:
        self.problems.append(f'Row {row}, column "{column}": {text}')

    def lane_for(self, who: str, rate: float | None) -> str:
        lane_id = slugify(who) or "team"
        lane = self.lanes.get(lane_id)
        if lane is None:
            lane = {"id": lane_id, "name": who}
            if _EXTERNAL.search(who):
                lane["external"] = True
            else:
                lane.update(
                    people=self.defaults["people"],
                    hours_per_week=self.defaults["hours_per_week"],
                    available=1,
                    assumed=True,
                )
            self.lanes[lane_id] = lane
        if rate is not None and not lane.get("external") and "rate" not in lane:
            lane["rate"] = rate
        return lane_id

    def step_id(self, name: str) -> str:
        base = slugify(name) or "step"
        step_id, n = base, 1
        while step_id in self.taken:
            n += 1
            step_id = f"{base}-{n}"
        self.taken.add(step_id)
        return step_id

    def range_cell(self, row: int, row_data: Mapping[str, Any], column: str, unit: str) -> Any:
        text = _cell(row_data, column)
        value = _number_range(text)
        if value is None:
            self.problem(
                row,
                column,
                f'"{text}" is not a number of {unit}. Write 10, or low-likely-high like 5-10-30.',
            )
        return value

    def predecessors(self, row: int, text: str, previous: str) -> list[str]:
        if not text:
            return [previous]
        found: list[str] = []
        for name in (part.strip() for part in text.split(";") if part.strip()):
            step_id = self.ids.get(slugify(name))
            if step_id is None:
                self.problem(
                    row,
                    "after",
                    f'"{name}" is not an earlier step. Use the exact name of a step above.',
                )
            else:
                found.append(step_id)
        return found

    def add_row(self, row: int, data: Mapping[str, Any], previous: str) -> str:
        name, who = _cell(data, "step"), _cell(data, "who")
        if not name:
            self.problem(row, "step", "this row has no step name.")
        if not who:
            self.problem(row, "who", "this row says nobody does it. Write a person or a team.")
        rate = self._optional(row, data, "rate", _non_negative, "a pay rate in dollars an hour")
        lane_id = self.lane_for(who or "Team", rate)
        step: dict[str, Any] = {
            "id": self.step_id(name or "step"),
            "name": name or "Step",
            "lane": lane_id,
            "phase": _PHASE,
        }
        minutes = self.range_cell(row, data, "minutes", "minutes")
        step["touch"] = _scaled(minutes, 1 / 60) if minutes is not None else 0
        step["after"] = self.predecessors(row, _cell(data, "after"), previous)
        self._wait_columns(row, data, step)
        self._extra_columns(row, data, step)
        self.steps.append(step)
        self.ids.setdefault(slugify(name), step["id"])
        return str(step["id"])

    def _optional(
        self, row: int, data: Mapping[str, Any], column: str, convert: Any, what: str
    ) -> Any:
        text = _cell(data, column)
        if not text:
            return None
        value = convert(text)
        if value is None:
            self.problem(row, column, f'"{text}" is not {what}.')
        return value

    def _wait_columns(self, row: int, data: Mapping[str, Any], step: dict[str, Any]) -> None:
        for column, field_name in (("wait_days", "wait"), ("outside_days", "elapsed")):
            if _cell(data, column):
                value = self.range_cell(row, data, column, "days")
                if value is not None:
                    step[field_name] = value

    def _extra_columns(self, row: int, data: Mapping[str, Any], step: dict[str, Any]) -> None:
        for column, field_name in (("right_first_time", "fpy"), ("share", "share")):
            value = self._optional(row, data, column, _share, "a share from 0 to 100 percent")
            if value is not None:
                step[field_name] = value
        people = self._optional(row, data, "people", _whole, "a whole number of people, 1 or more")
        if people is not None:
            step["people"] = people
        kind = _cell(data, "kind").lower()
        if kind and kind not in STEP_KINDS:
            self.problem(
                row, "kind", f'"{kind}" is not a step kind. Use one of: {sorted(STEP_KINDS)}.'
            )
        elif kind:
            step["kind"] = kind


def _check_columns(rows: list[dict[str, Any]]) -> list[str]:
    present = set().union(*(row.keys() for row in rows))
    return [
        f'The table has no column "{column}". Add it to the first row.'
        for column in REQUIRED_COLUMNS
        if column not in present
    ]


def _ends(builder: _Builder) -> None:
    """Add the start and end steps; the end waits on every step nothing else waits on."""
    first_lane, last_lane = builder.steps[0]["lane"], builder.steps[-1]["lane"]
    used = {before for step in builder.steps for before in step["after"]}
    tails = [s["id"] for s in builder.steps if s["id"] not in used]
    base = {"touch": 0, "phase": _PHASE}
    builder.steps.insert(
        0, {"id": _START, "name": "Start", "lane": first_lane, "after": [], "kind": "start", **base}
    )
    builder.steps.append(
        {"id": _END, "name": "Done", "lane": last_lane, "after": tails, "kind": "end", **base}
    )


def canvas_from_steps_table(
    path_or_rows: str | Path | Iterable[Mapping[str, Any]],
    name: str,
    unit: str = "job",
    jobs_per_month: float | None = None,
    hours_per_day: float | None = None,
    *,
    trigger: str | None = None,
    output: str | None = None,
    project_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Turn a steps table into a canvas dict that passes `check_canvas`.

    Columns: `step, who, minutes` (required) and `wait_days, after, rate, people,
    right_first_time, share, outside_days, kind` (optional). `minutes` is `10` or
    `5-10-30`. A blank `after` means the row above; otherwise earlier step names split
    by `;`. Raises `StartError` listing every bad row and column. Guessed numbers come from
    `process-defaults.yaml` (`start:`), and a copy in `project_dir` overrides them by key.
    """
    rows = [r for r in _read_rows(path_or_rows) if any(_cell(r, k) for k in r)]
    if not rows:
        raise StartError(["The table has no steps. Add one row for each step."])
    problems = _check_columns(rows)
    if problems:
        raise StartError(problems)
    defaults = start_defaults(project_dir)
    builder = _Builder(defaults)
    previous = _START
    for number, data in enumerate(rows, start=2):  # row 1 is the header
        previous = builder.add_row(number, data, previous)
    if builder.problems:
        raise StartError(builder.problems)
    _ends(builder)
    return _canvas(builder, name, unit, jobs_per_month, hours_per_day, trigger, output)


def _canvas(
    builder: _Builder,
    name: str,
    unit: str,
    jobs_per_month: float | None,
    hours_per_day: float | None,
    trigger: str | None,
    output: str | None,
) -> dict[str, Any]:
    assumed = ["workdays_per_month"]
    if jobs_per_month is None:
        jobs_per_month = builder.defaults["jobs_per_month"]
        assumed.insert(0, "jobs_per_month")
    process: dict[str, Any] = {"id": slugify(name) or "process", "name": name, "unit": unit}
    if trigger:
        process["trigger"] = trigger
    if output:
        process["output"] = output
    return {
        "schema_version": SCHEMA_VERSION,
        "process": process,
        "economics": {
            "jobs_per_month": jobs_per_month,
            "hours_per_day": hours_per_day or builder.defaults["hours_per_day"],
            "workdays_per_month": builder.defaults["workdays_per_month"],
            "assumed": assumed,
        },
        "phases": [{"id": _PHASE, "name": name}],
        "lanes": list(builder.lanes.values()),
        "steps": builder.steps,
    }


def list_guesses(canvas: Mapping[str, Any]) -> list[str]:
    """Plain-word lines for every number the person did not give."""
    econ = canvas.get("economics") or {}
    unit = (canvas.get("process") or {}).get("unit", "job")
    guesses: list[str] = []
    if "jobs_per_month" in econ.get("assumed", []):
        guesses.append(
            f"Volume: {econ['jobs_per_month']} {unit}s a month is a guess. Give the real number."
        )
    if "workdays_per_month" in econ.get("assumed", []):
        guesses.append(f"Working days a month: {econ['workdays_per_month']} is a standard guess.")
    for lane in canvas.get("lanes", []):
        if lane.get("external") or not lane.get("assumed"):
            continue
        guesses.append(
            f"{lane['name']}: {lane.get('people')} person, {lane.get('hours_per_week')} hours "
            "a week is a guess."
        )
        if "rate" not in lane:
            guesses.append(f"{lane['name']}: no hourly rate, so its hours cost nothing yet.")
    return guesses


def canvas_from_answers(
    answers: Mapping[str, Any], project_dir: str | Path | None = None
) -> dict[str, Any]:
    """The same canvas from the replies to `QUESTIONS`, keyed by each question's `key`."""
    asks = {q["key"]: q["ask"] for q in QUESTIONS}
    missing = [
        f'I need an answer for "{key}": {asks[key]}'
        for key in ("name", "steps")
        if not answers.get(key)
    ]
    if missing:
        raise StartError(missing)
    volume = answers.get("per_month")
    jobs: float | None = None
    if volume not in (None, ""):
        jobs = _non_negative(str(volume))
        if jobs is None:
            raise StartError(
                [f'"{volume}" is not a number. Question "how many a month": {asks["per_month"]}']
            )
    return canvas_from_steps_table(
        answers["steps"],
        str(answers["name"]).strip(),
        jobs_per_month=jobs,
        trigger=_text(answers.get("starts")),
        output=_text(answers.get("output")),
        project_dir=project_dir,
    )


def _text(value: Any) -> str | None:
    return str(value).strip() or None if value is not None else None


def write_new_process(directory: str | Path, canvas: Mapping[str, Any]) -> tuple[Path, Path]:
    """Write `process.json` and a starter `twin.yaml`. Never overwrites; writes both or neither."""
    errors = [i for i in check_canvas(canvas) if i.severity == "error"]
    if errors:
        raise StartError([f"{i.message} ({i.path})" for i in errors])
    target = Path(directory)
    process_file, twin_file = target / "process.json", target / "twin.yaml"
    for path in (process_file, twin_file):
        if path.exists():
            raise FileExistsError(f"{path} already exists")
    overlay = init_overlay(parse_canvas(canvas), process_file.name, project_dir=target)
    target.mkdir(parents=True, exist_ok=True)
    process_file.write_text(json.dumps(canvas, indent=2) + "\n", encoding="utf-8")
    write_overlay(twin_file, overlay)
    return process_file, twin_file
