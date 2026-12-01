"""State file: open jobs, absences, downtime (TF-007 T-301, REQ-264, D-177)."""

from __future__ import annotations

import copy
from datetime import date
from pathlib import Path

import pytest
from tests.process.conftest import fixture_canvas

from twinflow.process.canvas import parse_canvas
from twinflow.process.overlay import parse_overlay
from twinflow.process.simulate import simulate
from twinflow.process.state import ProjectError, load_state


@pytest.fixture
def config() -> tuple:
    canvas = parse_canvas(fixture_canvas())
    return canvas, parse_overlay({}, canvas)


def _write(tmp_path: Path, text: str, table: str | None = None) -> Path:
    (tmp_path / "data").mkdir()
    if table is not None:
        (tmp_path / "data" / "open-jobs.csv").write_text(table)
    path = tmp_path / "state.yaml"
    path.write_text(text)
    return path


def test_state_table_becomes_open_jobs_at_their_steps(tmp_path: Path, config: tuple) -> None:
    canvas, overlay = config
    path = _write(
        tmp_path,
        "as_of: 2026-12-01\nopen_jobs: data/open-jobs.csv\n"
        "out: [{lane: cfo, from: 2026-12-02, to: 2026-12-04}]\n",
        "job_id,step,left_hours,done_share,due_date,priority\n"
        'BO-1,"invoice, FULL prepay under 10k",0.2,,2026-12-10,1\n'
        "BO-2,label,,50%,2026-12-20,2\n",
    )
    state = load_state(path, canvas, overlay)
    assert state.as_of == date(2026, 12, 1)
    assert [j.step for j in state.jobs] == ["invoice", "label"]
    assert state.jobs[1].left_h == pytest.approx(canvas.step("label").touch.mean / 2)
    start = state.start(canvas, overlay)
    assert [e["date"] for e in start.exceptions["cfo"]] == [
        "2026-12-02",
        "2026-12-03",
        "2026-12-04",
    ]
    before = copy.deepcopy(overlay)
    run = simulate(canvas, overlay, replications=3, horizon_days=30, start=start)
    assert overlay == before
    open_jobs = [j for j in run.jobs if j.open_at_start]
    assert {j.job_id for j in open_jobs} == {"BO-1", "BO-2"}
    assert all(j.due_h is not None for j in open_jobs)
    bo1 = next(j for j in open_jobs if j.job_id == "BO-1")
    assert bo1.priority == 1 and bo1.due_h == 8 * 24  # Dec 1..10 is 8 working days


def test_cfo_out_makes_the_invoice_later(tmp_path: Path, config: tuple) -> None:
    canvas, overlay = config
    base = "as_of: 2026-12-01\njobs: [{id: BO-1, step: invoice, left_h: 0.4}]\n"
    a = load_state(_write(tmp_path, base), canvas, overlay)
    b_dir = tmp_path / "b"
    b_dir.mkdir()
    b = load_state(
        _write(b_dir, base + "out: [{lane: cfo, from: 2026-12-01, to: 2026-12-11}]\n"),
        canvas,
        overlay,
    )

    def invoice_end(state) -> float:
        run = simulate(
            canvas, overlay, replications=1, horizon_days=10, start=state.start(canvas, overlay)
        )
        return max(o.end_h for o in run.ops if o.job_id == "BO-1" and o.step_id == "invoice")

    assert invoice_end(b) >= 9 * 24 > invoice_end(a)


def test_bad_rows_name_file_row_column_and_a_fix(tmp_path: Path, config: tuple) -> None:
    canvas, overlay = config
    path = _write(
        tmp_path,
        "as_of: 2026-12-01\nopen_jobs: data/open-jobs.csv\nout: [{lane: cf0, from: 2026-12-02}]\n",
        "job_id,step,left_hours\nBO-1,invoise,1\nBO-2,label,2\n",
    )
    with pytest.raises(ProjectError) as err:
        load_state(path, canvas, overlay)
    issues = err.value.issues
    (tmp_path / "data" / "open-jobs.csv").write_text("job_id,step,left_hours\nBO-2,label,lots\n")
    with pytest.raises(ProjectError) as err:
        load_state(path, canvas, overlay)
    issues += err.value.issues
    step = next(i for i in issues if i["column"] == "step")
    assert step["file"] == "data/open-jobs.csv" and step["row"] == 2
    assert "invoice" in step["fix"]
    assert any(i["column"] == "left_hours" and i["row"] == 2 for i in issues)
    assert any('"cfo"' in i["fix"] for i in issues)
