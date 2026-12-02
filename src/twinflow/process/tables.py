"""One table reader for CSV, JSON, and Excel (TF-007 T-304, D-180).

`read_table(path, kind)` returns typed rows. The format comes from the file extension:

- `.csv`: the first row is the header.
- `.json`: a list of objects, or `{"rows": [...]}`.
- `.xlsx`: the first sheet, or `path.xlsx#Sheet name`.

Column names are the same in every format. A header matches its column when case, spaces,
dashes, and underscores are ignored (`Job ID` is `job_id`). Dates are ISO text or Excel dates;
times are hours; a share is `90`, `90%`, or `0.9`. Every problem is collected, then one
`TableError` lists each as `file, row N, column "x": problem` (the header is row 1).

`TABLE_KINDS` declares the columns. It holds no default values: a blank cell reads as `None`.
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

from openpyxl import load_workbook  # type: ignore[import-untyped]  # no stub package

from twinflow.process.resources import _RULES, CLASSES, KINDS, REVIEW_MODES

_EXCEL_EPOCH = dt.date(1899, 12, 30)
_TRUE = frozenset({"true", "yes", "y", "1", "x"})
_FALSE = frozenset({"false", "no", "n", "0"})
_RANGE = re.compile(
    r"^\s*(\d+(?:\.\d+)?)(?:\s*-\s*(\d+(?:\.\d+)?))?(?:\s*-\s*(\d+(?:\.\d+)?))?\s*$"
)
WHO_KINDS = ("lane", "resource", "person")


class TableError(ValueError):
    """Plain-word problems with a table. `problems` has one line each."""

    def __init__(self, problems: Sequence[str]) -> None:
        self.problems = list(problems)
        super().__init__("\n".join(self.problems))


@dataclass(frozen=True)
class Column:
    """One declared column: its type, unit, and whether the table must have it."""

    name: str
    type: str  # text, number, int, share, date, bool, range, enum
    unit: str = ""
    required: bool = False
    aliases: tuple[str, ...] = ()
    choices: tuple[str, ...] = ()
    minimum: float | None = None
    maximum: float | None = None


@dataclass(frozen=True)
class TableKind:
    """A table kind: its columns, and groups where at least one column must be filled."""

    name: str
    columns: tuple[Column, ...]
    one_of: tuple[tuple[str, ...], ...] = ()
    text_only: bool = False  # rows are read as plain text; the caller checks the cells


def _col(name: str, type_: str, unit: str = "", **kw: Any) -> Column:
    return Column(name, type_, unit, **kw)


_OPEN_JOBS = TableKind(
    "open_jobs",
    (
        _col("job_id", "text", required=True, aliases=("work_order_id", "order_id", "work_order")),
        _col("step", "text", required=True),
        _col("left_hours", "number", "hours", aliases=("left_h", "hours_left"), minimum=0),
        _col("done_share", "share", "share", aliases=("done", "percent_done")),
        _col("due_date", "date", aliases=("due",)),
        _col("priority", "int"),
        _col("won", "bool"),
        _col("qty", "number", "units", minimum=0),
    ),
    one_of=(("left_hours", "done_share"),),
)

_LABOR = TableKind(
    "labor",
    (
        _col("person", "text", required=True),
        _col("lane", "text", required=True),
        _col("rate", "number", "dollars per hour", minimum=0),
        _col("hours_per_week", "number", "hours", minimum=0),
        _col("days_per_week", "int", "days", minimum=1, maximum=7),
        _col("available", "share", "share"),
        _col("start_date", "date"),
        _col("end_date", "date"),
    ),
)

_RULE_TYPES: dict[str, dict[str, Any]] = {
    "non_negative": {"type": "number", "minimum": 0},
    "positive": {"type": "number"},
    "share": {"type": "share"},
    "int_pos": {"type": "int", "minimum": 1},
    "days": {"type": "int", "minimum": 1, "maximum": 7},
    "tz": {"type": "number", "minimum": -14, "maximum": 14},
    "range": {"type": "range"},
    "lane": {"type": "text"},
    "review": {"type": "enum", "choices": REVIEW_MODES},
    "flag": {"type": "bool"},
}
_UNITS = {
    "rate": "dollars per hour",
    "hours_per_week": "hours",
    "handoff_hours": "hours",
    "review_hours": "hours",
    "turnaround": "days",
    "run_minutes": "minutes",
    "run_seconds": "seconds",
    "tz_offset_hours": "hours",
    "price_per_hour": "dollars per hour",
    "price_per_job": "dollars",
    "cost_per_run": "dollars",
    "platform_month": "dollars per month",
}


def _resource_columns() -> tuple[Column, ...]:
    """The per-kind fields come from `resources.py`: one column for each field."""
    names = {f.name for cls in CLASSES.values() for f in fields(cls)} - {"id", "extra"}
    columns = [
        _col("resource_id", "text", required=True, aliases=("id", "resource")),
        _col("kind", "enum", required=True, choices=KINDS),
    ]
    for name in sorted(names):
        spec = dict(_RULE_TYPES[_RESOURCE_RULES.get(name, "flag")])
        columns.append(Column(name, unit=_UNITS.get(name, ""), **spec))
    return tuple(columns)


_RESOURCE_RULES = _RULES

_RESOURCES = TableKind("resources", _resource_columns())

_CALENDAR = TableKind(
    "calendar_exceptions",
    (
        _col("who", "text", required=True),
        _col("who_kind", "enum", choices=WHO_KINDS),
        _col("from", "date", required=True),
        _col("to", "date", required=True),
        _col("reason", "text"),
    ),
)

_STEPS = TableKind(
    "steps",
    (
        _col("step", "text", required=True),
        _col("who", "text", required=True),
        _col("minutes", "text", "minutes (10 or low-likely-high)", required=True),
        _col("wait_days", "text", "days"),
        _col("after", "text"),
        _col("rate", "text", "dollars per hour"),
        _col("people", "text"),
        _col("right_first_time", "text", "share"),
        _col("share", "text", "share"),
        _col("outside_days", "text", "days"),
        _col("kind", "text"),
    ),
    text_only=True,
)

TABLE_KINDS: Mapping[str, TableKind] = {
    k.name: k for k in (_OPEN_JOBS, _LABOR, _RESOURCES, _CALENDAR, _STEPS)
}

# Resource fields that belong to each resource kind (a cell for another kind is a mistake).
_FIELDS_OF: dict[str, frozenset[str]] = {
    name: frozenset(f.name for f in fields(cls)) for name, cls in CLASSES.items()
}


# --- cell conversion -------------------------------------------------------------------------


class _Bad(Exception):
    """A cell that does not fit its column. The text is a plain-word problem."""


def fold(name: Any) -> str:
    """`Job ID`, `job-id`, and `JOB_ID` all fold to `job_id`."""
    return re.sub(r"[\s_-]+", "_", str(name).strip().lower())


def _plain(value: Any) -> Any:
    """Blank cells are None; text is stripped."""
    if value is None:
        return None
    if isinstance(value, str):
        text = value.strip()
        return text or None
    return value


def _as_text(value: Any) -> str:
    if isinstance(value, dt.datetime):
        return value.date().isoformat()
    if isinstance(value, dt.date):
        return value.isoformat()
    if isinstance(value, float) and value == int(value):
        return str(int(value))
    return str(value)


def _as_float(value: Any, unit: str) -> float:
    if isinstance(value, bool):
        raise _Bad(f'"{value}" is not a number{_in(unit)}.')
    if isinstance(value, int | float):
        return float(value)
    try:
        return float(str(value).replace(",", ""))
    except ValueError:
        raise _Bad(f'"{value}" is not a number{_in(unit)}.') from None


def _in(unit: str) -> str:
    return f" of {unit}" if unit else ""


def _as_share(value: Any) -> float:
    """`90`, `90%`, and `0.9` all mean 90 percent; above 100 percent is not a share."""
    text = _as_text(value).strip()
    percent = text.endswith("%")
    try:
        number = float(text.rstrip("%").strip())
    except ValueError:
        raise _Bad(f'"{text}" is not a share. Write 90, 90%, or 0.9.') from None
    if percent or number > 1:
        number /= 100
    if not 0 <= number <= 1:
        raise _Bad(f'"{text}" is not a share from 0 to 100 percent.')
    return number


def _as_date(value: Any) -> dt.date:
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if isinstance(value, int | float) and not isinstance(value, bool) and 20000 < value < 80000:
        return _EXCEL_EPOCH + dt.timedelta(days=int(value))
    text = str(value).strip()
    try:
        return (
            dt.date.fromisoformat(text[:10])
            if re.match(r"^\d{4}-\d{2}-\d{2}\b", text)
            else _bad_date(text)
        )
    except ValueError:
        return _bad_date(text)


def _bad_date(text: str) -> dt.date:
    raise _Bad(f'"{text}" is not a date. Write it as year-month-day, like 2026-12-31.')


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    text = _as_text(value).lower()
    if text in _TRUE:
        return True
    if text in _FALSE:
        return False
    raise _Bad(f'"{text}" is not yes or no.')


def _as_range(value: Any, unit: str) -> tuple[float, float, float]:
    """`2` -> (2, 2, 2); `1-2-5` -> (1, 2, 5)."""
    match = _RANGE.match(_as_text(value))
    numbers = [float(g) for g in match.groups() if g is not None] if match else []
    if len(numbers) == 1:
        return (numbers[0], numbers[0], numbers[0])
    if len(numbers) == 3 and numbers[0] <= numbers[1] <= numbers[2]:
        return (numbers[0], numbers[1], numbers[2])
    raise _Bad(
        f'"{_as_text(value)}" is not a number{_in(unit)}. Write 2, or low-likely-high like 1-2-5.'
    )


def _convert(column: Column, value: Any) -> Any:
    kind = column.type
    if kind == "text":
        return _as_text(value)
    if kind == "enum":
        text = _as_text(value).lower()
        if text not in column.choices:
            raise _Bad(f'"{text}" is not allowed. Use one of: {", ".join(column.choices)}.')
        return text
    if kind == "date":
        return _as_date(value)
    if kind == "bool":
        return _as_bool(value)
    if kind == "share":
        return _as_share(value)
    if kind == "range":
        return _as_range(value, column.unit)
    number = _as_float(value, column.unit)
    if kind == "int":
        if number != int(number):
            raise _Bad(f'"{_as_text(value)}" is not a whole number.')
        number = int(number)
    _check_limits(column, number)
    return number


def _check_limits(column: Column, number: float) -> None:
    if column.minimum is not None and number < column.minimum:
        raise _Bad(
            f'"{_as_text(number)}" is too low. The lowest allowed is {_as_text(column.minimum)}.'
        )
    if column.maximum is not None and number > column.maximum:
        raise _Bad(
            f'"{_as_text(number)}" is too high. The highest allowed is {_as_text(column.maximum)}.'
        )


# --- file formats ----------------------------------------------------------------------------


def _split_sheet(source: str | Path) -> tuple[Path, str | None]:
    text = str(source)
    path_text, hash_, sheet = text.rpartition("#")
    if hash_ and path_text.lower().endswith((".xlsx", ".xlsm")):
        return Path(path_text), sheet
    return Path(text), None


def _csv_rows(path: Path) -> list[dict[str, Any]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def _json_rows(path: Path) -> list[dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as error:
        raise TableError(
            [f"{path.name}: this is not valid JSON ({error.msg}, line {error.lineno})."]
        ) from None
    if isinstance(data, dict):
        data = data.get("rows")
    if not isinstance(data, list) or not all(isinstance(r, dict) for r in data):
        raise TableError(
            [f'{path.name}: write a list of rows, or {{"rows": [...]}}, each row an object.']
        )
    return data


def _xlsx_rows(path: Path, sheet: str | None) -> list[dict[str, Any]]:
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        if sheet is not None and sheet not in book.sheetnames:
            names = ", ".join(book.sheetnames)
            raise TableError([f'{path.name}: no sheet named "{sheet}". The sheets are: {names}.'])
        grid = list(book[sheet] if sheet is not None else book.worksheets[0]).copy()
        values = [[cell.value for cell in row] for row in grid]
    finally:
        book.close()
    if not values:
        return []
    header = [None if h is None else str(h) for h in values[0]]
    return [
        {h: v for h, v in zip(header, row, strict=False) if h is not None} for row in values[1:]
    ]


_READERS: dict[str, Callable[[Path, str | None], list[dict[str, Any]]]] = {
    ".csv": lambda path, _sheet: _csv_rows(path),
    ".json": lambda path, _sheet: _json_rows(path),
    ".xlsx": _xlsx_rows,
    ".xlsm": _xlsx_rows,
}


def _raw_rows(source: str | Path) -> tuple[Path, list[dict[str, Any]]]:
    path, sheet = _split_sheet(source)
    reader = _READERS.get(path.suffix.lower())
    if reader is None:
        raise TableError([f"{path.name}: I read CSV, JSON, or XLSX tables only."])
    if not path.is_file():
        raise TableError([f"{path.name}: I cannot find this table at {path}."])
    return path, reader(path, sheet)


# --- the reader ------------------------------------------------------------------------------


def _header_map(kind: TableKind) -> dict[str, Column]:
    names: dict[str, Column] = {}
    for column in kind.columns:
        for name in (column.name, *column.aliases):
            names[fold(name)] = column
    return names


def _fold_rows(
    rows: Iterable[Mapping[str, Any]], names: Mapping[str, Column]
) -> tuple[set[str], list[dict[str, Any]]]:
    """Keep known columns under their declared names. Returns the names seen and the rows."""
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for row in rows:
        kept: dict[str, Any] = {}
        for header, value in row.items():
            column = names.get(fold(header)) if header is not None else None
            if column is not None:
                seen.add(column.name)
                kept[column.name] = _plain(value)
        out.append(kept)
    return seen, out


def read_table(source: str | Path, kind: str) -> list[dict[str, Any]]:
    """Read a CSV, JSON, or XLSX table of the given kind into typed rows.

    Every row has every declared column; a blank cell is `None`. Raises `TableError` listing
    each problem as `file, row N, column "x": ...`.
    """
    spec = TABLE_KINDS.get(kind)
    if spec is None:
        raise TableError([f'"{kind}" is not a table kind. Use one of: {", ".join(TABLE_KINDS)}.'])
    path, raw = _raw_rows(source)
    seen, rows = _fold_rows(raw, _header_map(spec))
    problems = [
        f'{path.name}, row 1, column "{c.name}": the table has no column "{c.name}". '
        "Add it to the first row."
        for c in spec.columns
        if c.required and c.name not in seen
    ]
    if problems:
        raise TableError(problems)
    result: list[dict[str, Any]] = []
    for number, row in enumerate(rows, start=2):  # row 1 is the header
        if not any(v is not None for v in row.values()):
            continue
        result.append(_read_row(spec, row, number, path.name, problems))
    if problems:
        raise TableError(problems)
    return result


def _read_row(
    spec: TableKind, row: Mapping[str, Any], number: int, file: str, problems: list[str]
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for column in spec.columns:
        value = row.get(column.name)
        if value is None:
            out[column.name] = None
            if column.required:
                problems.append(
                    f'{file}, row {number}, column "{column.name}": this cell is empty.'
                )
        elif spec.text_only:
            out[column.name] = _as_text(value)
        else:
            try:
                out[column.name] = _convert(column, value)
            except _Bad as bad:
                out[column.name] = None
                problems.append(f'{file}, row {number}, column "{column.name}": {bad}')
    if not spec.text_only:
        _check_row(spec, out, number, file, problems)
    return out


def _check_row(
    spec: TableKind, row: Mapping[str, Any], number: int, file: str, problems: list[str]
) -> None:
    for group in spec.one_of:
        if all(
            row.get(name) is None and name not in _bad_columns(problems, number, file)
            for name in group
        ):
            first = group[0]
            others = " or ".join(group)
            problems.append(f'{file}, row {number}, column "{first}": fill in {others}.')
    if spec.name == "resources" and row.get("kind"):
        allowed = _FIELDS_OF[row["kind"]]
        for column in spec.columns:
            if (
                column.name not in ("resource_id", "kind")
                and row.get(column.name) is not None
                and column.name not in allowed
            ):
                problems.append(
                    f'{file}, row {number}, column "{column.name}": '
                    f"this does not apply to a {row['kind']} resource."
                )
    if (
        spec.name == "calendar_exceptions"
        and row.get("from")
        and row.get("to")
        and row["to"] < row["from"]
    ):
        problems.append(f'{file}, row {number}, column "to": this date is before "from".')


def _bad_columns(problems: Sequence[str], number: int, file: str) -> set[str]:
    prefix = f"{file}, row {number}, column "
    return {p[len(prefix) :].split('"')[1] for p in problems if p.startswith(prefix)}
