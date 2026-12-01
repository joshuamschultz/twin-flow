"""Small plant models for the TF-007 engine additions (T-277..T-279).

Every helper builds a plain `model.yaml` dict, so a test reads like the YAML a modeler
writes. `run_plant` writes it, loads it through the real validator and compiler, runs
one replication on `RunDriver`, and returns the event and resource rows.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import polars as pl
import yaml

from twinflow.model import load_model, validate_model
from twinflow.model.validate import ValidationError
from twinflow.plan.driver import RunDriver, RunResult
from twinflow.plan.loader import WorkOrder


def location(
    name: str,
    *,
    consumes: str = "job",
    emits: Sequence[str] = ("job",),
    skill: str | None = "op",
    seconds: float = 60.0,
    time_model: dict[str, Any] | None = None,
    capacity: int = 1,
    **extra: Any,
) -> dict[str, Any]:
    """One location: consumes one `job`, emits one `job`, a fixed hold time."""
    loc: dict[str, Any] = {
        "name": name,
        "consumes": [{"thing": consumes, "qty": 1, "uom": "job"}],
        "emits": [{"thing": thing, "qty": 1, "uom": "job"} for thing in emits],
        "setup_key": "g",
        "time_model": time_model or {"kind": "batch_hold", "seconds": seconds},
        "machine": f"{name}_m",
        "capacity": capacity,
        "labor_skill": skill,
    }
    loc.update(extra)
    return loc


def triangular(low: float, mode: float, high: float) -> dict[str, Any]:
    return {"kind": "distribution", "dist": "triangular", "low": low, "mode": mode, "high": high}


def plant(
    locations: list[dict[str, Any]],
    routing: list[dict[str, Any]],
    *,
    things: Iterable[str] = ("req", "job"),
    headcount: int = 50,
    extra_pools: Sequence[dict[str, Any]] = (),
    **top: Any,
) -> dict[str, Any]:
    """A whole model: one crew pool with skill `op`, one machine per location.

    The first location should consume `req` (the released raw thing) and emit `job`;
    a location that consumes and emits the same thing has no raw input to release.
    """
    return {
        "stocks": [],
        "part_types": [{"name": thing, "uom": "job", "attributes": {}} for thing in things],
        "machines": [{"name": loc["machine"]} for loc in locations],
        "labor": {
            "pools": [{"name": "crew", "headcount": headcount, "skills": ["op"]}, *extra_pools]
        },
        "locations": locations,
        "routing": routing,
        "processes": [],
        "bom": [],
        **top,
    }


def orders(starts: Sequence[float], part: str = "job") -> list[WorkOrder]:
    """One qty-1 order per start time, ids J000, J001, ... in list order."""
    return [WorkOrder(f"J{i:03d}", part, 1, str(start), "1e12") for i, start in enumerate(starts)]


@dataclass(frozen=True)
class PlantRun:
    result: RunResult
    events: pl.DataFrame
    resources: pl.DataFrame

    def at(self, location_id: str) -> pl.DataFrame:
        return self.events.filter(pl.col("location_id") == location_id)

    def used_at(self, location_id: str) -> pl.DataFrame:
        return self.resources.filter(pl.col("location_id") == location_id)


def run_plant(
    tmp_path: Path,
    model: dict[str, Any],
    plan: list[WorkOrder],
    *,
    seed: int = 1,
    replication_index: int = 0,
    name: str = "model",
) -> PlantRun:
    path = tmp_path / f"{name}.yaml"
    path.write_text(yaml.safe_dump(model, sort_keys=False), encoding="utf-8")
    compiled = load_model(str(path))
    result = RunDriver(compiled).run(
        plan, seed=seed, replication_index=replication_index, artifact_dir=tmp_path / name
    )
    events = pl.read_parquet(result.event_log_path)
    resources = pl.read_parquet(result.resource_usage_path or "")
    return PlantRun(result=result, events=events, resources=resources)


def check(tmp_path: Path, model: dict[str, Any]) -> list[ValidationError]:
    path = tmp_path / "check.yaml"
    path.write_text(yaml.safe_dump(model, sort_keys=False), encoding="utf-8")
    return validate_model(str(path))


def paths(errors: list[ValidationError]) -> list[str]:
    return [error.path for error in errors]
