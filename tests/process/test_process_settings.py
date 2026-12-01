"""Config first (TF-007 REQ-263, D-176, D-179): analysis numbers come from process-defaults.yaml."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from process_records_fixture import canvas, overlay

from twinflow.process.settings import (
    AnalysisSettings,
    config_digest,
    load_analysis_settings,
    load_defaults,
)


def test_package_defaults_hold_the_spec_numbers() -> None:
    s = load_analysis_settings()
    assert s.confidence == 0.95
    assert (s.slower_limit, s.escape_limit) == (0.10, 1.0)
    assert (s.search_top, s.search_runs) == (0.6, 8)
    assert s.volume_xs == (0.5, 0.75, 1, 1.5, 2, 3)
    assert (s.busy_limit, s.busy_cap) == (0.9, 1.5)
    assert s == AnalysisSettings.default()


def test_project_file_overrides_by_key(tmp_path: Path) -> None:
    (tmp_path / "process-defaults.yaml").write_text(
        "analysis:\n  confidence: 0.9\n  verdict: {slower_limit: 0.2}\n"
    )
    s = load_analysis_settings(tmp_path)
    assert s.confidence == 0.9 and s.slower_limit == 0.2
    assert s.escape_limit == 1.0  # untouched key keeps the package value
    assert load_defaults(tmp_path)["analysis"]["sweep"]["busy_limit"] == 0.9


def test_bad_override_is_a_plain_error(tmp_path: Path) -> None:
    (tmp_path / "process-defaults.yaml").write_text("analysis:\n  confidence: 2\n")
    with pytest.raises(ValueError, match="confidence"):
        load_analysis_settings(tmp_path)


def test_config_digest_is_stable_and_moves_with_config() -> None:
    c, s = canvas(), AnalysisSettings.default()
    a = config_digest(c, overlay(c), s)
    assert a == config_digest(canvas(), overlay(canvas()), AnalysisSettings.default())
    assert len(a) == 16
    assert a != config_digest(c, overlay(c), replace(s, confidence=0.9))


def _with(settings: AnalysisSettings, sid: str = "today", **runkw: object):  # type: ignore[no-untyped-def]
    from process_records_fixture import run

    return run(sid, settings=settings, **runkw)


def test_verdict_limits_come_from_the_run_settings() -> None:
    from process_records_fixture import records

    from twinflow.process.analysis import analyze, paired_delta, qualifies

    loose = replace(AnalysisSettings.default(), slower_limit=0.5)
    ops, jobs = records("agents", agent=True, faster=-1.0)
    today = analyze(_with(loose))
    slow = analyze(_with(loose, "agents", ops=tuple(ops), jobs=tuple(jobs)))
    check = qualifies(paired_delta(slow, today), today, unit="order")
    assert check.ok  # 1 day on a 3.8 day P90 is under 50%
    strict = analyze(_with(AnalysisSettings.default()))
    words = qualifies(paired_delta(slow, strict), strict, unit="order").reasons[0]
    assert words == "It is more than 10% slower than today on a slow order."


def test_sweeps_read_xs_and_search_range_from_settings() -> None:
    from test_process_sweeps import rework_runner

    from twinflow.process.sweeps import find_break_even, volume_sweep

    s = replace(AnalysisSettings.default(), volume_xs=(1, 2), search_top=0.3, busy_limit=0.5)
    sweep = volume_sweep(lambda o: _with(s, o.get("scenario", "today")), "today")
    assert [p.x for p in sweep.points] == [1, 2] and sweep.busy_limit == 0.5
    row = find_break_even(
        lambda o: replace(rework_runner()(o), settings=s), "agents", "enter", "order_agent", "agent"
    )
    assert row.tested_up_to == 0.3


def test_replications_and_warm_up_rules_are_settings() -> None:
    s = AnalysisSettings.default()
    assert (s.break_even_replications, s.sweep_replications) == (10, 10)
    assert (s.warmup_count_by, s.count_open_jobs) == ("arrival", False)


def test_warm_up_count_by_finish_and_open_jobs() -> None:
    from twinflow.process.records import JobRecord, RunFacts, counted_jobs

    facts = RunFacts(seed=1, replications=1, horizon_days=10, warmup_days=1, hours_per_day=8)
    jobs = (
        JobRecord(1, "t", "early", arrived_h=0, finished_h=20, won=True),
        JobRecord(1, "t", "ok", arrived_h=16, finished_h=40, won=True),
        JobRecord(1, "t", "open", arrived_h=-5, finished_h=30, won=True, open_at_start=True),
    )
    by_arrival = AnalysisSettings.default()
    assert [j.job_id for j in counted_jobs(jobs, facts, by_arrival)] == ["ok"]
    by_finish = replace(by_arrival, warmup_count_by="finish")
    assert [j.job_id for j in counted_jobs(jobs, facts, by_finish)] == ["early", "ok"]
    with_open = replace(by_finish, count_open_jobs=True)
    assert [j.job_id for j in counted_jobs(jobs, facts, with_open)] == ["early", "ok", "open"]


def test_break_evens_use_settings_replications_when_none_given() -> None:
    from process_records_fixture import run
    from test_process_sweeps import rework_runner

    from twinflow.process.analysis import analyze
    from twinflow.process.sweeps import break_evens

    calls: list[dict[str, object]] = []
    s = replace(AnalysisSettings.default(), break_even_replications=3)
    now = analyze(replace(run("agents"), settings=s))
    break_evens(rework_runner(calls=calls), now, analyze(run()))
    assert calls and all(c["replications"] == 3 for c in calls)
