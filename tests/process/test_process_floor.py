"""Floor canvases import and run: machines, breakdowns, changeovers (TF-007 T-298, REQ-262).

The proof is the floor example, `examples/process-twin/valve-cell`: a routing made with
`twinflow process new`, machine resources in twin.yaml, open work orders in a state file.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

import twinflow.process as process
from twinflow.process.compile import compile_process
from twinflow.process.run import load_project

ROOT = Path(__file__).resolve().parents[2]
VALVE_CELL = ROOT / "examples" / "process-twin" / "valve-cell"


@pytest.fixture
def valve_cell(tmp_path: Path) -> Path:
    target = tmp_path / "valve-cell"
    shutil.copytree(VALVE_CELL, target, ignore=shutil.ignore_patterns("runs"))
    return target


def _resources(doc: dict, scenario: str = "today") -> dict[str, dict]:
    block = next(s for s in doc["scenarios"] if s["id"] == scenario)
    return {r["id"]: r for r in block["resources"]}


def test_floor_canvas_imports_with_machines_and_changeovers(valve_cell: Path) -> None:
    checked = process.check_project(valve_cell)
    assert checked["process_type"] == "Floor"
    assert not [i for i in checked["issues"] if i.get("level") == "problem"]
    project = load_project(valve_cell)
    kinds = {rid: r.kind for rid, r in project.overlay.resources.items()}
    assert kinds["mill"] == kinds["lathe"] == kinds["saw"] == "machine"
    turn = next(s for s in project.canvas.steps if s.id == "turn-the-body")
    assert turn.changeover.likely == 1.0
    compiled = compile_process(project.canvas, project.overlay, "today")
    mill = next(loc for loc in compiled.model["locations"] if loc.get("machine") == "machine:mill")
    assert mill["breakdown"]["mtbf"] == 60 * 3600


def test_breakdowns_show_as_downtime_in_results(valve_cell: Path) -> None:
    doc = process.run_project(
        valve_cell, request="analysis", state=None, whatifs=[], runs=2, seed=11
    )
    rows = _resources(doc)
    assert rows["mill"]["down_hours_per_month"] > 0
    assert rows["lathe"]["down_hours_per_month"] > 0
    assert rows["test-stand"]["down_hours_per_month"] is None  # no breakdowns set
    assert rows["operators"]["down_hours_per_month"] is None  # people do not break down
    # The mill breaks down more often (every 60 h, 6 h to fix) than the lathe (120 h, 4 h).
    assert rows["mill"]["down_hours_per_month"] > rows["lathe"]["down_hours_per_month"]
