"""State: where the work stands today (TF-007 T-301, REQ-264, D-177, D-179).

`state.yaml` holds the date (`as_of`), who is out, what is down, and the open jobs, inline
or in a table (`open_jobs: data/open-jobs.csv`, read by `tables.py`). Loading it gives a
`RunStart`: each open job starts at the compiled location of its step with the work it
has left (initial WIP on the plan driver), with its due date and priority; absences and
downtime become calendar exceptions on that resource's pool. Config is never changed.

```yaml
as_of: 2026-12-01
open_jobs: data/open-jobs.csv   # or jobs: [{id, step, left_h | done_share, due, priority, won}]
calendar_exceptions: data/calendar-exceptions.csv   # optional: who, from, to
out:  [{lane: cfo, from: 2026-12-08, to: 2026-12-12}]     # `people: 1` for one of several
down: [{resource: saw, from: 2026-12-03, to: 2026-12-03}]
```
"""

from __future__ import annotations

import difflib
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from twinflow.model.loader import parse_document
from twinflow.process.canvas import Canvas, Step
from twinflow.process.compile import CompileSettings, attention_mode
from twinflow.process.overlay import Overlay
from twinflow.process.simulate import WORK_DAY, OpenJob, RunCalendar, RunStart
from twinflow.process.tables import TableError, read_table

STATE_FILE = "state.yaml"
_STATE_KEYS = frozenset({"as_of", "jobs", "open_jobs", "out", "down", "calendar_exceptions"})
_PROBLEM = re.compile(
    r'^(?P<file>[^,]+), row (?P<row>\d+), column "(?P<column>[^"]+)": (?P<words>.*)$'
)


class ProjectError(ValueError):
    """Plain-word problems with a project's files: `issues` lists
    `{file, row, column, path, words, fix}` (D-193)."""

    def __init__(self, issues: Sequence[Mapping[str, Any]]) -> None:
        self.issues = [_issue(**dict(i)) for i in issues]
        super().__init__(" ".join(i["words"] for i in self.issues))


def _issue(
    words: str,
    file: str | None = None,
    row: int | None = None,
    column: str | None = None,
    path: str | None = None,
    fix: str = "",
    step: str | None = None,
) -> dict[str, Any]:
    out = {"file": file, "row": row, "column": column, "path": path, "words": words, "fix": fix}
    if step is not None:
        out["step"] = step  # the live builder shows the step the issue is on
    return out


def table_issues(exc: TableError, file: str) -> list[dict[str, Any]]:
    """A table's problems as issues with file, row and column."""
    out = []
    for line in exc.problems:
        m = _PROBLEM.match(line)
        if m:
            out.append(
                _issue(
                    m["words"],
                    file=file,
                    row=int(m["row"]),
                    column=m["column"],
                    fix="Fix the cell and load the table again.",
                )
            )
        else:
            out.append(_issue(line, file=file, fix="Fix the table and load it again."))
    return out


@dataclass(frozen=True)
class Absence:
    """Someone out or something down, in process words (for the run's inputs)."""

    who: str
    kind: str  # out | down
    start: date
    end: date
    people: float | None = None


@dataclass(frozen=True)
class LoadedState:
    """A state file read against one config."""

    id: str
    as_of: date
    jobs: tuple[OpenJob, ...]
    absences: tuple[Absence, ...] = ()
    file: str = STATE_FILE
    issues: tuple[Mapping[str, Any], ...] = field(default_factory=tuple)  # warnings

    def start(
        self,
        canvas: Canvas,
        overlay: Overlay,
        *,
        project_dir: str | Path | None = None,
        rush: Mapping[str, int] | None = None,
    ) -> RunStart:
        """The run start: open jobs plus calendar exceptions for absences and downtime."""
        settings = CompileSettings.load(project_dir)
        return RunStart(
            as_of=self.as_of,
            jobs=self.jobs,
            exceptions=calendar_exceptions(self.absences, overlay, settings),
            state_id=self.id,
            rush=dict(rush or {}),
            calendar=RunCalendar(settings.workdays, settings.holidays),
        )

    def with_absences(self, more: Sequence[Absence]) -> LoadedState:
        return replace(self, absences=(*self.absences, *more))


def _days(start: date, end: date) -> list[date]:
    out, day = [], start
    while day <= end:
        if day.weekday() < WORK_DAY:
            out.append(day)
        day += timedelta(days=1)
    return out


def calendar_exceptions(
    absences: Sequence[Absence], overlay: Overlay, settings: CompileSettings
) -> dict[str, list[dict[str, Any]]]:
    """Pool skill -> engine calendar exceptions. Everyone out closes the day; some of
    several people out shortens it by their share."""
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for a in absences:
        resource = overlay.resources.get(a.who)
        heads = float(getattr(resource, "people", None) or getattr(resource, "count", None) or 1)
        share_left = 0.0 if a.people is None else max(0.0, 1 - a.people / heads)
        hours = float(getattr(resource, "hours_per_week", 40.0)) / 5
        if attention_mode(resource, settings) == "daily_window":
            hours *= float(getattr(resource, "available", 1.0))  # the window is the share
        for day in _days(a.start, a.end):
            entry: dict[str, Any] = {"date": day.isoformat(), "closed": True}
            if share_left > 0:
                start = settings.day_start_h
                end = start + hours * share_left
                entry = {"date": day.isoformat(), "start": _clock(start), "end": _clock(end)}
            out.setdefault(a.who, {})[day.isoformat()] = entry
    return {who: list(days.values()) for who, days in out.items()}


def _clock(hours: float) -> str:
    minutes = round(hours * 60)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _as_date(value: Any, path: str, file: str) -> date:
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise ProjectError(
            [
                _issue(
                    f"{value!r} is not a date.", file=file, path=path, fix="Write it as 2026-12-01."
                )
            ]
        ) from None


def find_step(canvas: Canvas, text: str) -> Step | None:
    """A step by id, name or short name, case and spaces ignored."""
    key = " ".join(str(text).lower().split())
    for s in canvas.steps:
        names = (s.id, s.name, str(s.extra.get("short") or ""))
        if key in {" ".join(n.lower().split()) for n in names}:
            return s
    return None


def _step_fix(canvas: Canvas, text: str) -> str:
    names = [s.id for s in canvas.steps] + [s.name for s in canvas.steps]
    close = difflib.get_close_matches(str(text), names, n=1)
    if close:
        return f'Did you mean "{close[0]}"?'
    return "Use a step id or name from the canvas."


def _job(
    canvas: Canvas, raw: Mapping[str, Any], *, file: str, row: int | None, path: str
) -> tuple[OpenJob | None, list[dict[str, Any]]]:
    job_id = raw.get("job_id") or raw.get("id")
    step_text = raw.get("step")
    if not job_id or not step_text:
        words = "An open job needs an id and a step."
        return None, [_issue(words, file=file, row=row, path=path, fix="Fill both cells.")]
    step = find_step(canvas, str(step_text))
    if step is None:
        return None, [
            _issue(
                f'Job {job_id} is at step "{step_text}", which is not in the canvas.',
                file=file,
                row=row,
                column="step",
                path=f"{path}.step",
                fix=_step_fix(canvas, str(step_text)),
            )
        ]
    left = raw.get("left_hours", raw.get("left_h"))
    done = raw.get("done_share")
    if left is None and done is not None:
        share = float(done) / 100 if float(done) > 1 else float(done)
        left = step.touch.mean * (1 - share)
    due = raw.get("due_date", raw.get("due"))
    priority = raw.get("priority")
    won = raw.get("won")
    return (
        OpenJob(
            job_id=str(job_id),
            step=step.id,
            left_h=None if left is None else float(left),
            due=None if due in (None, "") else _as_date(due, f"{path}.due", file),
            priority=None if priority in (None, "") else int(priority),
            won=None if won is None else bool(won),
        ),
        [],
    )


def _who(raw: Mapping[str, Any]) -> str | None:
    for key in ("lane", "resource", "who"):
        if raw.get(key):
            return str(raw[key])
    return None


def _absences(
    raw: Any, kind: str, overlay: Overlay, file: str, path: str
) -> tuple[list[Absence], list[dict[str, Any]]]:
    out: list[Absence] = []
    issues: list[dict[str, Any]] = []
    for i, entry in enumerate(raw or ()):
        p = f"{path}[{i}]"
        if not isinstance(entry, Mapping):
            issues.append(_issue("Each entry needs who, from and to.", file=file, path=p))
            continue
        who = _who(entry)
        if who is None or who not in overlay.resources:
            close = difflib.get_close_matches(str(who), list(overlay.resources), n=1)
            fix = f'Did you mean "{close[0]}"?' if close else "Use a lane or resource id."
            words = f'"{who}" is not a lane or resource in twin.yaml.'
            issues.append(_issue(words, file=file, path=p, fix=fix))
            continue
        start = _as_date(entry.get("from"), f"{p}.from", file)
        end = _as_date(entry.get("to", entry.get("from")), f"{p}.to", file)
        people = entry.get("people")
        out.append(Absence(who, kind, start, end, None if people is None else float(people)))
    return out, issues


def load_state(
    path: str | Path, canvas: Canvas, overlay: Overlay, *, state_id: str | None = None
) -> LoadedState:
    """Read a state file against a config. Raises ProjectError with every problem."""
    target = Path(path)
    file = target.name
    try:
        raw = parse_document(target.read_bytes())
    except (OSError, ValueError) as exc:
        raise ProjectError([_issue(f"{file} cannot be read: {exc}", file=file)]) from exc
    if not isinstance(raw, Mapping) or "as_of" not in raw:
        words = f"{file} needs an as_of date."
        raise ProjectError([_issue(words, file=file, path="as_of", fix="Add as_of: 2026-12-01.")])
    issues: list[dict[str, Any]] = [
        _issue(f'"{k}" is not a state setting.', file=file, path=k, fix="Remove it.")
        for k in raw
        if k not in _STATE_KEYS
    ]
    as_of = _as_date(raw["as_of"], "as_of", file)
    jobs: list[OpenJob] = []
    for i, entry in enumerate(raw.get("jobs") or ()):
        job, problems = _job(canvas, entry, file=file, row=None, path=f"jobs[{i}]")
        issues += problems
        if job:
            jobs.append(job)
    table = raw.get("open_jobs")
    if table:
        source = target.parent / str(table)
        try:
            rows = read_table(source, "open_jobs")
        except TableError as exc:
            issues += table_issues(exc, str(table))
            rows = []
        except OSError:
            issues.append(_issue(f"{table} is missing.", file=file, path="open_jobs"))
            rows = []
        for n, row in enumerate(rows, start=2):
            job, problems = _job(canvas, row, file=str(table), row=n, path=f"open_jobs[{n}]")
            issues += problems
            if job:
                jobs.append(job)
    absences, problems = _absences(raw.get("out"), "out", overlay, file, "out")
    issues += problems
    down, problems = _absences(raw.get("down"), "down", overlay, file, "down")
    issues += problems
    absences += down
    cal = raw.get("calendar_exceptions")
    if cal:
        try:
            rows = read_table(target.parent / str(cal), "calendar_exceptions")
            more, problems = _absences(rows, "out", overlay, str(cal), "calendar_exceptions")
            absences += more
            issues += problems
        except TableError as exc:
            issues += table_issues(exc, str(cal))
    ids = [j.job_id for j in jobs]
    for dup in sorted({i for i in ids if ids.count(i) > 1}):
        issues.append(_issue(f"Job {dup} is listed twice.", file=file, fix="Keep one row."))
    if issues:
        raise ProjectError(issues)
    return LoadedState(
        id=state_id or as_of.isoformat(),
        as_of=as_of,
        jobs=tuple(jobs),
        absences=tuple(absences),
        file=file,
    )
