"""Forecast from today's state (TF-007 REQ-264, D-177, D-179).

The tiny fixture with `j1` and `j2` open at the start (as of Friday 2026-12-04, 8 clock
hours a working day). j1 is due at hour 18, j2 at hour 60. Finish hours: rep 1 j1 16,
j2 64; rep 2 j1 20, j2 68.
"""

from __future__ import annotations

import json
from dataclasses import replace

import pytest
from process_records_fixture import facts, run

from twinflow.process.analysis import forecast, work_date
from twinflow.process.results import build_results, results_problems
from twinflow.process.settings import config_digest

DUE = {"j1": 18.0, "j2": 60.0}


def state_run(sid: str = "today", whatif: str | None = None):  # type: ignore[no-untyped-def]
    base = run(sid)
    jobs = tuple(
        replace(j, open_at_start=True, due_h=DUE[j.job_id], priority=1 if j.job_id == "j2" else 2)
        if j.job_id in DUE
        else j
        for j in base.jobs
    )
    f = replace(facts(), as_of="2026-12-04", whatif_id=whatif)
    return replace(base, jobs=jobs, facts=f)


def test_open_job_finish_late_chance_and_on_time() -> None:
    fc = forecast(state_run())
    assert fc is not None
    jobs = {j.job_id: j for j in fc.open_jobs}
    assert (jobs["j1"].finish_p50_h, jobs["j1"].finish_p90_h) == (16, 20)
    assert (jobs["j2"].finish_p50_h, jobs["j2"].finish_p90_h) == (64, 68)
    assert jobs["j1"].late_chance == 0.5 and jobs["j2"].late_chance == 1.0
    assert jobs["j2"].priority == 1
    assert fc.on_time_share == pytest.approx(0.25)  # rep 1: 1 of 2, rep 2: 0 of 2
    assert fc.jobs_with_due == 2
    assert fc.late == ("j2", "j1")
    assert (fc.clear_p50_h, fc.clear_p90_h) == (64, 68)
    assert fc.backlog_h == pytest.approx({"sales": 1.4, "ops": (3.15 + 2.4) / 2})


def test_unfinished_open_job_has_no_p90_and_blocks_queue_clear() -> None:
    r = state_run()
    jobs = tuple(
        replace(j, finished_h=None, lead_days=None) if (j.replication, j.job_id) == (2, "j2") else j
        for j in r.jobs
    )
    fc = forecast(replace(r, jobs=jobs))
    assert fc is not None
    j2 = next(j for j in fc.open_jobs if j.job_id == "j2")
    assert j2.finish_p50_h == 64 and j2.finish_p90_h is None
    assert fc.clear_p90_h is None


def test_no_state_means_no_forecast() -> None:
    assert forecast(run()) is None


def test_work_date_skips_weekends_and_holidays() -> None:
    assert work_date("2026-12-04", 0.4) == "2026-12-04"
    assert work_date("2026-12-04", 2) == "2026-12-08"  # Fri + 2 working days: Tue
    assert work_date("2026-12-04", 8.5) == "2026-12-16"
    assert work_date("2026-12-04", 1, holidays=("2026-12-07",)) == "2026-12-08"
    assert work_date("2026-12-05", 0) == "2026-12-07"  # Saturday rolls to Monday


def test_results_carry_the_forecast_block_and_run_names() -> None:
    doc = build_results([state_run(whatif="rush-week")], made_at="2026-12-04")
    assert results_problems(doc) == []
    about = doc["about"]
    assert about["state_as_of"] == "2026-12-04" and about["whatif_id"] == "rush-week"
    base = state_run()
    assert about["config_digest"] == config_digest(base.base, base.overlay, base.settings)
    block = doc["forecast"]
    assert block["as_of"] == "2026-12-04"
    (sc,) = block["scenarios"]
    assert sc["scenario"] == "today" and sc["open_jobs"] == 2
    assert sc["on_time"] == 0.25 and sc["late"] == ["j2", "j1"]
    j1 = next(j for j in sc["jobs"] if j["job"] == "j1")
    assert j1["finish_p50_date"] == "2026-12-08" and j1["due_date"] == "2026-12-08"
    assert sc["queue_clear"] == {
        "p50_days": 8.0,
        "p90_days": 8.5,
        "p50_date": "2026-12-16",
        "p90_date": "2026-12-16",
    }
    assert {b["resource"]: b["hours"] for b in sc["backlog"]} == {"sales": 1.4, "ops": 2.8}
    assert sc["sentence"] == (
        "Of 2 open orders, 2 may be late. The queue clears in about 8 working days, "
        "by 2026-12-16. About 25% of orders with a due date finish on time."
    )


def test_no_state_writes_a_null_forecast() -> None:
    doc = build_results([run()], made_at="2026-12-01")
    assert doc["forecast"] is None and doc["about"]["state_as_of"] is None
    assert results_problems(doc) == []


def test_state_and_whatif_never_change_the_config() -> None:
    r = state_run(whatif="rush-week")
    before = config_digest(r.base, r.overlay, r.settings)
    snapshot = json.dumps(r.overlay.scenarios[0].assign, sort_keys=True)
    build_results([r, state_run("agents", whatif="rush-week")], made_at="2026-12-04")
    assert config_digest(r.base, r.overlay, r.settings) == before
    assert json.dumps(r.overlay.scenarios[0].assign, sort_keys=True) == snapshot


def test_run_facts_carry_run_identity() -> None:
    from twinflow.process.records import with_identity

    r = state_run(whatif="rush-week")
    facts = with_identity(r)
    assert facts.config_digest == config_digest(r.base, r.overlay, r.settings)
    assert (facts.state_as_of, facts.whatif_id) == ("2026-12-04", "rush-week")
    assert r.facts.config_digest is None  # the original facts are not changed
    doc = build_results([replace(r, facts=replace(facts, config_digest="fromcompiler00"))])
    assert doc["about"]["config_digest"] == "fromcompiler00"
