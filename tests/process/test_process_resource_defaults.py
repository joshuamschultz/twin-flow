"""Resource defaults live in process-defaults.yaml, not code (TF-007 T-300, REQ-263, D-176)."""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

import pytest

from twinflow.process import resources
from twinflow.process.canvas import Lane, parse_canvas
from twinflow.process.overlay import init_overlay
from twinflow.process.resources import KINDS, default_resource, load_resource_defaults

LANE = Lane(id="cfo", name="CFO", people=1, hours_per_week=45, available=0.1, rate=100)
ALLOWED = {0, 1}


def test_resources_py_holds_no_number_but_zero_and_one() -> None:
    tree = ast.parse(Path(resources.__file__).read_text(encoding="utf-8"))
    bad = sorted(
        {
            (n.lineno, n.value)
            for n in ast.walk(tree)
            if isinstance(n, ast.Constant)
            and isinstance(n.value, int | float)
            and not isinstance(n.value, bool)
            and n.value not in ALLOWED
        }
    )
    assert bad == []


def test_yaml_has_every_kind_with_a_source() -> None:
    table = load_resource_defaults()
    assert set(table) == set(KINDS)
    assert all(entry.source for entry in table.values())


def _project(tmp_path: Path, text: str) -> Path:
    (tmp_path / "process-defaults.yaml").write_text(text, encoding="utf-8")
    return tmp_path


def test_project_file_overrides_by_key(tmp_path: Path) -> None:
    project = _project(
        tmp_path, "resources:\n  kinds:\n    agent:\n      values:\n        cost_per_run: 0.9\n"
    )
    assert default_resource("agent", LANE)["cost_per_run"] == 0.25
    got = default_resource("agent", LANE, project_dir=project)
    assert got["cost_per_run"] == 0.9
    assert got["platform_month"] == 200  # untouched keys keep the package value


def test_project_override_changes_init_overlay(
    tmp_path: Path, tiny: dict[str, Any], edit: Any
) -> None:
    project = _project(
        tmp_path, "resources:\n  kinds:\n    agent:\n      values:\n        cost_per_run: 0.9\n"
    )
    cnv = parse_canvas(edit(tiny, ["steps", 1, "future_actor"], "agent"))
    base = init_overlay(cnv)["resources"]
    over = init_overlay(cnv, project_dir=project)["resources"]
    agents = [rid for rid, r in base.items() if r["kind"] == "agent"]
    assert agents, "fixture canvas should give at least one agent resource"
    for rid in agents:
        assert base[rid]["cost_per_run"] == 0.25
        assert over[rid]["cost_per_run"] == 0.9


@pytest.mark.parametrize(
    ("text", "key"),
    [
        ("resources:\n  kinds:\n    agent:\n      values:\n        catch_rate: 4\n", "catch_rate"),
        ("resources:\n  kinds:\n    agent:\n      values:\n        bogus: 4\n", "bogus"),
        ("resources:\n  kinds:\n    part_time:\n      rate_factors:\n        rate: -2\n", "rate"),
        ("resources:\n  limits:\n    timezone_hours: zero\n", "timezone_hours"),
    ],
)
def test_bad_values_name_the_key(tmp_path: Path, text: str, key: str) -> None:
    with pytest.raises(ValueError, match=key):
        load_resource_defaults(_project(tmp_path, text))
