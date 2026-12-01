"""A process port for tests and the browser flow, driven by the design examples (TF-007 T-310).

Use it with the service:

    PYTHONPATH=<repo> TWINFLOW_PROCESS_PORT=tests.fakes.process_port:FakeProcessPort \
        uv run twinflow serve

It answers from `docs/design/workspace-process/example.workspace.json`,
`example.forecast.json` and `docs/design/process-report/example.process-results.json`. It
reads the folder it is given, so uploads, saved what-ifs and setup edits change its answers:

- a table cell that says `Post payment` is a problem (the example's bad step);
- `assumed: true` in `twin.yaml` is a warning;
- setup changes are kept in a `setup_edits:` block at the end of `twin.yaml`;
- every metric moves a little with the what-ifs and setup edits, so a changed number shows.

`TWINFLOW_FAKE_SECONDS_PER_RUN` slows each test run down (default 0.005 seconds).
"""

from __future__ import annotations

import copy
import csv
import hashlib
import json
import os
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
DESIGN = ROOT / "docs" / "design"
EDITS = "setup_edits:"


def _example(name: str) -> dict[str, Any]:
    folder = (
        "process-report"
        if name.startswith("example.process") or "live" in name
        else ("workspace-process")
    )
    return json.loads((DESIGN / folder / name).read_text(encoding="utf-8"))


WORKSPACE = _example("example.workspace.json")
FORECAST = _example("example.forecast.json")
IMPROVE = _example("example.process-results.json")
LIVE_META = json.loads((DESIGN / "process-report" / "example.live-meta.json").read_text())
LIVE_RUN = json.loads((DESIGN / "process-report" / "example.live-run.json").read_text())

SHARE_SUFFIXES = (".fpy", ".available", ".error_rate")


def read_edits(folder: Path) -> dict[str, Any]:
    """The `setup_edits:` block of `twin.yaml`, path to value."""
    twin = folder / "twin.yaml"
    if not twin.is_file():
        return {}
    data = yaml.safe_load(twin.read_text(encoding="utf-8")) or {}
    edits = data.get("setup_edits") if isinstance(data, dict) else None
    return dict(edits) if isinstance(edits, dict) else {}


def write_edits(folder: Path, edits: Mapping[str, Any]) -> None:
    twin = folder / "twin.yaml"
    text = twin.read_text(encoding="utf-8") if twin.is_file() else ""
    head = text.split(EDITS, 1)[0].rstrip("\n")
    lines = [f"  {json.dumps(path)}: {json.dumps(value)}" for path, value in edits.items()]
    block = "\n".join([EDITS, *lines]) if lines else ""
    twin.write_text("\n".join(part for part in (head, block) if part) + "\n", encoding="utf-8")


def _people_list(folder: Path) -> dict[str, int]:
    """`lanes[<lane>].people` from `data/labor.csv`, when it has a `lane` column."""
    path = folder / "data" / "labor.csv"
    if not path.is_file():
        return {}
    counts: dict[str, int] = {}
    for row in csv.DictReader(path.read_text(encoding="utf-8").splitlines()):
        if row.get("lane"):
            counts[f"lanes[{row['lane']}].people"] = (
                counts.get(f"lanes[{row['lane']}].people", 0) + 1
            )
    return counts


def _whatif_files(folder: Path) -> list[Path]:
    return sorted((folder / "whatifs").glob("*.yaml")) if (folder / "whatifs").is_dir() else []


def _table_issues(folder: Path) -> list[dict[str, Any]]:
    issues = []
    for path in sorted((folder / "data").glob("*.csv")) if (folder / "data").is_dir() else []:
        rows = path.read_text(encoding="utf-8").splitlines()
        header = rows[0].split(",") if rows else []
        for number, row in enumerate(rows[1:], start=2):
            cells = row.split(",")
            if "Post payment" not in cells:
                continue
            column = header[cells.index("Post payment")] if len(header) == len(cells) else "step"
            issues.append(
                {
                    "level": "problem",
                    "file": path.relative_to(folder).as_posix(),
                    "row": number,
                    "column": column,
                    "words": '"Post payment" is not a step in this process.',
                    "fix": 'Did you mean "Post the payment"? Change the cell and replace the file.',
                    "peek": {
                        "columns": header,
                        "rows": [{"row": number, "cells": cells}],
                        "bad_column": column,
                    },
                }
            )
    return issues


def _config_issues(folder: Path) -> list[dict[str, Any]]:
    twin = folder / "twin.yaml"
    if not twin.is_file() or "assumed: true" not in twin.read_text(encoding="utf-8"):
        return []
    return [
        {
            "level": "warning",
            "file": "twin.yaml",
            "path": "resources.engineer.rate",
            "words": "The engineers' $75 an hour is a guess.",
            "fix": "You can import now. Check the number when you can.",
        }
    ]


def _file_facts(folder: Path) -> dict[str, Any]:
    facts: dict[str, Any] = {}
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        relative = path.relative_to(folder).as_posix()
        if relative.endswith(".csv"):
            rows = len(path.read_text(encoding="utf-8").splitlines()) - 1
            table = (
                "open_jobs" if "open" in path.name else "labor" if "labor" in path.name else None
            )
            facts[relative] = {"facts": f"{max(rows, 0)} rows", "table": table}
        elif path.name == "state.yaml":
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            facts[relative] = f"As of {data.get('as_of', 'no date')}"
        elif path.name == "process.json":
            facts[relative] = "19 steps · 7 lanes"
        elif path.name == "twin.yaml":
            facts[relative] = "7 roles and helpers · 13 options"
    return facts


def _key_numbers(edits: Mapping[str, Any]) -> list[dict[str, Any]]:
    groups = copy.deepcopy(WORKSPACE["project"]["key_numbers"])
    for group in groups:
        for row in group["rows"]:
            row.pop("new", None)
            row["key"] = True
            if row["path"] in edits:
                row["value"] = edits[row["path"]]
    return groups


def _whatifs(folder: Path) -> list[dict[str, Any]]:
    found = []
    for path in _whatif_files(folder):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        found.append(
            {
                "id": path.stem,
                "label": str(data.get("label") or path.stem),
                "does": str(data.get("does") or ""),
                "kind": str(data.get("kind") or "mixed"),
                "file": f"whatifs/{path.name}",
            }
        )
    return found


def _wiggle(folder: Path, whatifs: Sequence[Path]) -> float:
    """A small factor from the setup edits and the what-ifs, the same for the same inputs."""
    seed = json.dumps(read_edits(folder), sort_keys=True)
    seed += "".join(p.read_text(encoding="utf-8") for p in whatifs)
    if not seed.strip("{}"):
        return 1.0
    number = int(hashlib.sha256(seed.encode()).hexdigest()[:8], 16)
    return 1.0 + (((number % 21) - 10) or 3) / 100


def _improve_metrics(doc: Mapping[str, Any], wiggle: float) -> dict[str, Any]:
    pick = doc["verdict"].get("scenario") or "today"
    scenario = next(s for s in doc["scenarios"] if s["id"] == pick)
    summary = scenario["summary"]
    return {
        "cost_per_job": round(summary["cost_per_job"]["mean"] * wiggle, 2),
        "lead_days_p50": round(summary["lead_days"]["p50"] * wiggle, 1),
        "lead_days_p90": round(summary["lead_days"]["p90"] * wiggle, 1),
        "escapes_per_100": round(summary["escaped_per_100"]["mean"] * wiggle, 1),
        "jobs_per_month": summary["jobs_per_month"],
        "busiest_util": 0.82,
        "busiest_lane": "cfo",
        "margin_month_vs_today": round(1200 / wiggle),
    }


def _forecast_metrics(doc: Mapping[str, Any], wiggle: float) -> dict[str, Any]:
    block = doc["forecast"]
    of = block["on_time"]["of"]
    on_time = max(0, min(of, round(block["on_time"]["count"]["mean"] / wiggle)))
    return {
        "on_time_count": on_time,
        "on_time_of": of,
        "on_time_pct": round(on_time / of, 3) if of else None,
        "likely_late": block["late"]["likely"],
        "at_risk": block["late"]["at_risk"],
        "clears_days": round((block["clears"]["working_days_p50"] or 0) * wiggle),
        "clears_days_p90": round((block["clears"]["working_days_p90"] or 0) * wiggle),
        "clears_date": block["clears"]["p50"],
        "clears_date_p90": block["clears"]["p90"],
        "busiest_weeks": 2.4,
        "busiest_lane": "cfo",
    }


class FakeProcessPort:
    """Every port method, answered from the design examples and the folder."""

    def __init__(self, seconds_per_run: float | None = None) -> None:
        configured = os.environ.get("TWINFLOW_FAKE_SECONDS_PER_RUN", "0.005")
        self.seconds_per_run = float(configured) if seconds_per_run is None else seconds_per_run
        self.calls: list[dict[str, Any]] = []

    # Projects -----------------------------------------------------------------------

    def check_project(self, folder: Path) -> dict[str, Any]:
        canvas_path = folder / "process.json"
        canvas = json.loads(canvas_path.read_text()) if canvas_path.is_file() else {}
        client = canvas.get("client")
        return {
            "process_type": "Front office",
            "unit": "order",
            "units": "orders",
            "client": {"id": str(client).lower(), "label": client} if client else None,
            "issues": _table_issues(folder) + _config_issues(folder),
            "file_facts": _file_facts(folder),
            "key_numbers": _key_numbers(read_edits(folder)),
            "whatifs": _whatifs(folder),
            "suggested": {"runs": 30, "seed": 7, "horizon_days": 60, "seconds_per_run": 0.2},
        }

    # Setup ----------------------------------------------------------------------------

    def describe_setup(self, folder: Path) -> dict[str, Any]:
        setup = copy.deepcopy(WORKSPACE["setup"])
        # the people list (`data/labor.csv`, person and lane) sets how many people a lane has
        edits = {**_people_list(folder), **read_edits(folder)}
        for group in setup["groups"]:
            for item in group["items"]:
                for field in item["fields"]:
                    if "was" in field:  # the example shows a draft; start from before it
                        field["value"] = field.pop("was")
                    field.pop("problem", None)
                    if field["path"] in edits:
                        field["value"] = edits[field["path"]]
        for step in setup["steps"]:
            if "who_was" in step:
                step["who"] = step.pop("who_was")
        return {
            "groups": setup["groups"],
            "steps": setup["steps"],
            "settings": [
                {"path": "settings.runs", "label": "Test runs", "value": 30, "unit": "count"},
                {"path": "settings.seed", "label": "Seed", "value": 7, "unit": "count"},
            ],
            "tables": setup["tables"],
            "issues": [],
        }

    def apply_setup_changes(
        self, folder: Path, changes: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        edits = read_edits(folder)
        issues = []
        for change in changes:
            path, value = str(change["path"]), change.get("value")
            if path.endswith(SHARE_SUFFIXES) and isinstance(value, int | float) and value > 1:
                issues.append(
                    {
                        "level": "problem",
                        "group": "Setup",
                        "file": "twin.yaml",
                        "line": 1,
                        "path": path,
                        "words": "The share of the week must be between 0% and 100%.",
                        "fix": "Type a number from 0 to 1.",
                    }
                )
            if value is None:
                edits.pop(path, None)
            else:
                edits[path] = value
        write_edits(folder, edits)
        return issues

    # Runs ----------------------------------------------------------------------------

    def run_project(
        self,
        folder: Path,
        *,
        request: str,
        state: Path | None,
        whatifs: Sequence[Path],
        runs: int,
        seed: int,
        horizon_days: int | None = None,
        labels: Mapping[str, Any] | None = None,
        progress: Callable[[int, int], None] | None = None,
        cancelled: Callable[[], bool] | None = None,
    ) -> dict[str, Any]:
        self.calls.append({"request": request, "state": state, "whatifs": list(whatifs)})
        for done in range(1, runs + 1):
            if cancelled is not None and cancelled():
                raise InterruptedError("Run stopped")
            time.sleep(self.seconds_per_run)
            if progress is not None:
                progress(done, runs)
        wiggle = _wiggle(folder, whatifs)
        if request == "forecast":
            doc = copy.deepcopy(FORECAST)
            metrics = _forecast_metrics(doc, wiggle)
            headline = doc["forecast"]["headline"]
            level = "most_on_time"
        else:
            doc = copy.deepcopy(IMPROVE)
            metrics = _improve_metrics(doc, wiggle)
            headline = doc["verdict"]["sentence"]
            level = "very_likely_better" if request == "improve" else "same"
        labels = dict(labels or {})
        doc.update(
            {
                "request": request,
                "metrics": metrics,
                "headline": headline,
                "level": level,
                "inputs": {
                    "project": labels.get("project"),
                    "config": labels.get("config"),
                    "state": labels.get("state"),
                    "whatif": labels.get("whatif"),
                    "settings": {"runs": runs, "seed": seed, "horizon_days": horizon_days},
                },
            }
        )
        doc.setdefault("forecast", None)
        return doc

    # Live builder (T-291) -------------------------------------------------------------

    def live_meta(self, folder: Path) -> dict[str, Any]:
        return copy.deepcopy(LIVE_META)

    def live_run(
        self,
        folder: Path,
        request: dict[str, Any],
        *,
        runs: int,
        seed: int,
        cancelled: Callable[[], bool] | None = None,
    ) -> dict[str, Any]:
        response = copy.deepcopy(LIVE_RUN["response"])
        response["runs"] = runs
        response["seed"] = seed
        return response


def build() -> FakeProcessPort:
    """A factory, for `TWINFLOW_PROCESS_PORT=tests.fakes.process_port:build`."""
    return FakeProcessPort()
