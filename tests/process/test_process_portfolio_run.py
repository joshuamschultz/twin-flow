"""Run a whole client folder and roll it up (TF-007 T-288, REQ-255)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from twinflow.process.portfolio import find_canvases, run_portfolio
from twinflow.process.portfolio_results import portfolio_problems
from twinflow.process.state import ProjectError

FIXTURE = Path(__file__).parent / "fixtures" / "project"


def two_process_client(root: Path) -> Path:
    """`acme/process-canvas/{blanket-orders,repair-orders}`; the second has no twin.yaml."""
    client = root / "acme"
    first = client / "process-canvas" / "blanket-orders"
    second = client / "process-canvas" / "repair-orders"
    shutil.copytree(FIXTURE, first)
    shutil.copytree(FIXTURE, second)
    canvas = json.loads((second / "process.json").read_text())
    canvas["process"] = {**canvas["process"], "id": "repair-orders", "name": "Repair orders"}
    (second / "process.json").write_text(json.dumps(canvas))
    (second / "twin.yaml").unlink()
    return client


def _files(folder: Path) -> set[str]:
    return {p.relative_to(folder).as_posix() for p in folder.rglob("*")}


def test_two_processes_roll_up_and_shared_lanes_are_summed(tmp_path: Path) -> None:
    client = two_process_client(tmp_path)
    before = {f: _files(f) for f in find_canvases(client)}
    result = run_portfolio(client, runs=2, seed=7, horizon_days=30, made_at="2026-12-01")
    doc = result.doc
    assert portfolio_problems(doc) == []
    assert {p["id"] for p in doc["processes"]} == {"blanket-orders", "repair-orders"}
    assert doc["about"]["client"] == "Acme"
    assert doc["about"]["processes_run"] == 2
    shared = next(r for r in doc["roles"] if len(r["by_process"]) == 2)
    assert shared["hours_per_month"] == pytest.approx(
        sum(p["hours"] for p in shared["by_process"]), abs=0.2
    )
    assert result.json_path == client / "twin" / "portfolio.json"
    assert json.loads(result.json_path.read_text())["view"] == "portfolio"
    page = result.html_path.read_text()
    assert "/*__TWINFLOW_DATA__*/" not in page and '"view":"portfolio"' in page
    for folder, files in before.items():
        assert _files(folder) == files, "a canvas folder was written without --write"


def test_write_puts_each_report_in_the_canvas_twin_folder(tmp_path: Path) -> None:
    client = two_process_client(tmp_path)
    result = run_portfolio(client, runs=2, seed=7, horizon_days=30, write=True)
    for folder in result.folders:
        assert (folder / "twin" / "process-results.json").is_file()
        assert (folder / "twin" / "report.html").is_file()
        assert not (folder / "twin.yaml").exists() or folder.name == "blanket-orders"
    hrefs = {p["id"]: p["report_href"] for p in result.doc["processes"]}
    assert hrefs["repair-orders"] == "../process-canvas/repair-orders/twin/report.html"


def test_a_broken_canvas_is_listed_not_fatal(tmp_path: Path) -> None:
    client = two_process_client(tmp_path)
    (client / "process-canvas" / "repair-orders" / "process.json").write_text("{not json")
    doc = run_portfolio(client, runs=2, seed=7, horizon_days=30).doc
    assert doc["about"]["status"] == "incomplete"
    assert [p["status"] for p in doc["processes"] if p["id"] == "repair-orders"] == ["failed"]


def test_no_canvas_says_where_to_put_one(tmp_path: Path) -> None:
    with pytest.raises(ProjectError, match="No process canvas"):
        run_portfolio(tmp_path)
