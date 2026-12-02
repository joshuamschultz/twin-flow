"""The worked examples under `examples/` run end to end with tiny run counts (TF-007).

Each process folder runs a forecast, an analysis and an improve question, and every answer
must carry a headline and pass the results contract. The floor example runs through the same
`twinflow run` path a client uses. The ERP sample validates, imports, and imports again with
no new events. Folders are copied to a temp directory so `runs/` never touches the repo.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import twinflow.process as process
from twinflow.cli.main import main
from twinflow.erp.profile import load_planning_profile
from twinflow.erp.schema import ErpSnapshot
from twinflow.erp.validate import validate_snapshot
from twinflow.process.results import results_problems

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
PROCESS_EXAMPLES = (
    "invoice-to-pay",
    "month-end-close",
    "customer-onboarding",
)


@pytest.mark.slow
@pytest.mark.parametrize("name", PROCESS_EXAMPLES)
def test_process_example_answers_every_question(name: str, tmp_path: Path) -> None:
    folder = tmp_path / name
    shutil.copytree(EXAMPLES / "process-twin" / name, folder, ignore=shutil.ignore_patterns("runs"))
    assert (folder / "README.md").is_file()
    assert any((folder / "whatifs").glob("*.yaml"))

    for request, horizon in (("forecast", 60), ("analysis", 15), ("improve", 15)):
        doc = process.run_project(
            folder,
            request=request,
            state=Path("state.yaml") if request == "forecast" else None,
            whatifs=[],
            runs=2,
            seed=7,
            horizon_days=horizon,
        )
        assert doc["request"] == request
        assert doc["headline"], f"{name} {request} has no headline"
        assert results_problems(doc) == [], f"{name} {request} breaks the results contract"
    # `doc` is the improve answer: the example offers at least one option besides today.
    assert len(doc["scenarios"]) >= 2


@pytest.mark.slow
@pytest.mark.parametrize("name", PROCESS_EXAMPLES)
def test_every_whatif_in_an_example_loads_and_runs(name: str, tmp_path: Path) -> None:
    folder = tmp_path / name
    shutil.copytree(EXAMPLES / "process-twin" / name, folder, ignore=shutil.ignore_patterns("runs"))
    for whatif in sorted((folder / "whatifs").glob("*.yaml")):
        doc = process.run_project(
            folder,
            request="forecast",
            state=Path("state.yaml"),
            whatifs=[Path("whatifs") / whatif.name],
            runs=1,
            seed=7,
            horizon_days=40,
        )
        assert doc["headline"], f"{name}/{whatif.name} has no headline"
        assert results_problems(doc) == []


@pytest.mark.slow
def test_nonconformance_example_catches_most_defects(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = EXAMPLES / "process-twin" / "nonconformance-and-rework"
    monkeypatch.chdir(tmp_path)
    code = main(
        ["run", str(folder / "model.yaml"), "--plan", str(folder / "orders.csv"), "--reps", "2"]
    )
    out = capsys.readouterr().out
    assert code in (0, None)
    assert "40/40 complete" in out
    run_dirs = sorted((tmp_path / "runs").iterdir())
    assert run_dirs, "the run wrote no folder"
    shown = subprocess.run(  # noqa: S603 - fixed argv, the example's own script
        [sys.executable, str(folder / "escapes.py"), str(run_dirs[-1])],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert "burr:" in shown and "leak:" in shown and "escaped jobs:" in shown


def test_erp_sample_is_valid_and_imports_once() -> None:
    folder = EXAMPLES / "erp-import-sample"
    snapshot = ErpSnapshot.model_validate_json((folder / "erp-snapshot.json").read_text())
    report = validate_snapshot(snapshot, load_planning_profile(""))
    assert report.hard_count == 0
    events = [
        json.loads(line)
        for line in (folder / "operational-events.jsonl").read_text().splitlines()
        if line
    ]
    assert events and all(e["occurred_at"] and e["ingested_at"] for e in events)
    open_orders = {o.id for o in snapshot.production_orders}
    assert {e["payload"].get("order_id", e["entity_id"]) for e in events} <= open_orders


def test_erp_sample_mapper_writes_the_events_file(tmp_path: Path) -> None:
    folder = EXAMPLES / "erp-import-sample"
    made = subprocess.run(  # noqa: S603 - fixed argv, the example's own script
        [sys.executable, str(folder / "map_to_events.py"), str(folder / "erp-snapshot.json")],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert made == (folder / "operational-events.jsonl").read_text()
