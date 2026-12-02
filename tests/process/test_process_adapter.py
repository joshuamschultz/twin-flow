"""The `process` domain adapter: capsules run a process project (TF-007 T-287, REQ-254)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from twinflow.domain import registry
from twinflow.model.loader import parse_document
from twinflow.scenario import ScenarioCapsule
from twinflow.scenario.capsule import KNOWN_CAPABILITIES

FIXTURE = Path(__file__).parent / "fixtures" / "project"


def _capsule(model: dict[str, Any], **experiment: Any) -> ScenarioCapsule:
    return ScenarioCapsule.from_dict(
        {
            "schema_version": "0.1",
            "required_capabilities": ["process.basic"],
            "model": model,
            "snapshot": {"id": "s1", "as_of": "2026-12-01T08:00:00-05:00", "model_revision": "1"},
            "experiment": {"id": "e1", "replications": 1, "seed": 7, **experiment},
            "assumptions": [],
            "provenance": {"source": "test"},
        }
    )


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    shutil.copytree(FIXTURE, tmp_path / "blanket-orders")
    monkeypatch.setenv("TWINFLOW_PROCESS_ROOT", str(tmp_path))
    return tmp_path


def _plain(path: Path) -> Any:
    """A YAML file as JSON values (dates as text), as a capsule holds it."""
    return json.loads(json.dumps(parse_document(path.read_bytes()), default=str))


def _inline() -> dict[str, Any]:
    twin = _plain(FIXTURE / "twin.yaml")
    return {
        "domain": "process",
        "canvas": json.loads((FIXTURE / "process.json").read_text()),
        "twin": {**twin, "replications": 2, "horizon_days": 30},
        "whatifs": {"cfo-out": _plain(FIXTURE / "whatifs" / "cfo-out.yaml")},
    }


def test_registered_with_its_capability() -> None:
    assert registry.capabilities()["process"] == frozenset({"process.basic"})
    assert "process.basic" in KNOWN_CAPABILITIES


def test_folder_reference_validates_describes_and_evaluates(root: Path) -> None:
    capsule = _capsule({"domain": "process", "project": "blanket-orders"}, runs=2, horizon_days=30)
    assert [i for i in capsule.validate() if i.severity == "error"] == []
    described = registry.describe("process", capsule.model, capsule.snapshot)
    assert described["process"] == {"id": "blanket-orders", "name": "Blanket orders"}
    assert described["edges"] and "today" in described["scenarios"]
    result = capsule.evaluate(seed=7)
    assert isinstance(result, dict) and result["status"] == "completed"
    assert result["request"] == "analysis"
    assert result["metrics"]["cost_per_job"] > 0
    assert all(isinstance(v, float) for v in result["metrics"].values())
    assert not (root / "blanket-orders" / "runs").exists()


def test_inline_model_runs_each_request(tmp_path: Path) -> None:
    capsule = _capsule(_inline(), request="improve")
    assert [i for i in capsule.validate() if i.severity == "error"] == []
    result = capsule.evaluate(seed=7, artifact_dir=str(tmp_path / "rep"))
    assert isinstance(result, dict) and result["status"] == "completed"
    assert result["results"]["request"] == "improve"
    assert "margin_month_vs_today" in result["metrics"]
    assert (tmp_path / "rep" / "process-results.json").is_file()


def test_forecast_reads_the_snapshot_state_and_tables() -> None:
    capsule = ScenarioCapsule.from_dict(
        {
            **_capsule(_inline(), request="forecast", whatifs=["cfo-out"]).to_dict(),
            "snapshot": {
                "id": "s1",
                "as_of": "2026-12-01T08:00:00-05:00",
                "model_revision": "1",
                "state": {"open_jobs": "data/open-jobs.csv"},
                "tables": {"data/open-jobs.csv": (FIXTURE / "data" / "open-jobs.csv").read_text()},
            },
        }
    )
    result = capsule.evaluate(seed=7)
    assert isinstance(result, dict) and result["status"] == "completed", result
    assert result["metrics"]["on_time_of"] == 4
    assert result["results"]["inputs"]["whatif"]["id"] == "cfo-out"


def test_bad_request_and_missing_canvas_are_named() -> None:
    issues = _capsule(_inline(), request="guess").validate()
    assert any(i.path == "$.experiment.request" for i in issues)
    issues = _capsule({"domain": "process"}).validate()
    assert any(i.path == "$.canvas" for i in issues)


def test_folder_outside_the_root_is_refused(root: Path) -> None:
    issues = _capsule({"domain": "process", "project": "../elsewhere"}).validate()
    assert [i.path for i in issues if i.severity == "error"] == ["$.project"]


def test_table_names_stay_in_data() -> None:
    capsule = _capsule(_inline())
    snapshot = {**capsule.snapshot, "tables": {"../escape.csv": "x"}}
    issues = registry.validate("process", capsule.model, snapshot)
    assert issues and issues[0].path.startswith("$.snapshot.tables")


def test_workspace_graph_has_steps_and_flows(root: Path) -> None:
    model = {"domain": "process", "project": "blanket-orders"}
    snapshot = {"id": "s1", "as_of": "2026-12-01T08:00:00-05:00", "model_revision": "1"}
    description = registry.describe("process", model, snapshot)
    graph = registry.describe_graph("process", model, snapshot, description)
    assert graph["nodes"] and graph["edges"]
    assert {e["label"] for e in graph["edges"]} == {"then"}


def test_improve_can_carry_the_optimizer(root: Path) -> None:
    (root / "blanket-orders" / "process-defaults.yaml").write_text(
        "optimize:\n  budget: 2\n  screen_replications: 2\n  race_top: 1\n  race_replications: 2\n"
    )
    model = {"domain": "process", "project": "blanket-orders"}
    capsule = _capsule(model, request="improve", runs=2, horizon_days=30, optimize=True)
    assert [i for i in capsule.validate() if i.severity == "error"] == []
    result = capsule.evaluate(seed=7)
    assert isinstance(result, dict) and result["status"] == "completed", result
    block = result["results"]["optimize"]
    assert block["runs_used"] == 2 and block["headline"]
    issues = _capsule(model, request="analysis", optimize=True).validate()
    assert any(i.path == "$.experiment.optimize" for i in issues)
    issues = _capsule(model, request="improve", optimize="yes").validate()
    assert any(i.path == "$.experiment.optimize" for i in issues)
