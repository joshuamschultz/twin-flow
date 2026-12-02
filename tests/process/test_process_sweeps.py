"""Break-even error rate and volume sweep against an injected runner (TF-007 T-284, REQ-250, 251).

The fake runner builds records from the hand fixture, so every answer is known in closed form.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from typing import Any

import pytest
from process_records_fixture import op, run

from twinflow.process.analysis import analyze
from twinflow.process.records import ScenarioRun
from twinflow.process.settings import AnalysisSettings
from twinflow.process.sweeps import (
    break_evens,
    error_rate_now,
    find_break_even,
    helper_steps,
    volume_sweep,
)

VOLUME_XS = AnalysisSettings.default().volume_xs


def rework_runner(per_error_hours: float = 2.0, calls: list[Any] | None = None):  # type: ignore[no-untyped-def]
    """Agent mistakes at `enter` cost `per_error_hours` sales hours per job per unit of error
    rate: rework per won job = 150 x rate dollars (rep 1: 3 x 120e / 3, rep 2: 3 x 120e / 2)."""

    def run_fn(overrides: Mapping[str, Any]) -> ScenarioRun:
        if calls is not None:
            calls.append(dict(overrides))
        sid = overrides.get("scenario", "today")
        base = run(sid)
        rate = overrides.get("error_rates", {}).get("order_agent", 0.05)
        if sid == "today":
            return base
        extra = [
            op(
                rep,
                sid,
                job,
                "enter",
                part="rework",
                resource_id="sales",
                resource_kind="staff",
                labor_h={"sales": rate * per_error_hours},
                won=not (rep == 2 and job == "j3"),
            )
            for rep in (1, 2)
            for job in ("j1", "j2", "j3")
        ]
        return replace(base, ops=base.ops + tuple(extra))

    return run_fn


def test_helper_steps_lists_agent_outsourced_and_overseas_steps() -> None:
    assert helper_steps(run("agents")) == [("enter", "order_agent", "agent")]
    assert helper_steps(run()) == []


def test_break_even_within_a_cent_of_rate_of_the_constructed_case() -> None:
    calls: list[Any] = []
    row = find_break_even(
        rework_runner(calls=calls), "agents", "enter", "order_agent", "agent", replications=2
    )
    # agent step: $0.625 runs + $7.50 review + $12.50 fee + 150e; today's step: $37.50
    assert row.status == "pays_under"
    assert row.break_even == pytest.approx(16.875 / 150, abs=0.01)
    assert len([c for c in calls if c.get("scenario") == "agents"]) <= 8
    assert all(c.get("replications") == 2 for c in calls)


def test_break_even_always_and_never_pays() -> None:
    always = find_break_even(rework_runner(0.01), "agents", "enter", "order_agent", "agent")
    assert (always.status, always.break_even) == ("always_pays", None)
    assert always.tested_up_to == 0.6

    def pricey(overrides: Mapping[str, Any]) -> ScenarioRun:
        r = rework_runner()(overrides)
        if overrides.get("scenario") == "today":
            return r
        slow = [replace(o, labor_h={"sales": 1.0}) if o.part == "review" else o for o in r.ops]
        return replace(r, ops=tuple(slow))

    never = find_break_even(pricey, "agents", "enter", "order_agent", "agent")
    assert (never.status, never.break_even) == ("never_pays", None)


def test_break_evens_fill_rate_now_and_saving_now() -> None:
    today = analyze(run())
    now = analyze(rework_runner()({"scenario": "agents", "error_rates": {"order_agent": 0.05}}))
    rows = break_evens(rework_runner(), now, today, replications=2)
    assert len(rows) == 1
    row = rows[0]
    assert (row.scenario, row.step, row.resource, row.kind) == (
        "agents",
        "enter",
        "order_agent",
        "agent",
    )
    assert row.error_rate_now == pytest.approx(0.05)
    assert row.saves_per_job_now == pytest.approx(37.5 - (20.625 + 150 * 0.05))


def volume_runner(overrides: Mapping[str, Any]) -> ScenarioRun:
    """Labor grows 40 x the volume multiple: sales busy 0.5 x, ops busy 0.84375 x."""
    x = float(overrides.get("volume_x", 1.0))
    base = run(overrides.get("scenario", "today"))
    ops = tuple(replace(o, labor_h={k: v * 40 * x for k, v in o.labor_h.items()}) for o in base.ops)
    return replace(base, ops=ops, volume_x=x)


def test_volume_sweep_points_and_break_volumes() -> None:
    sweep = volume_sweep(volume_runner, "today")
    assert [p.x for p in sweep.points] == list(VOLUME_XS)
    assert [p.jobs_per_month for p in sweep.points] == pytest.approx([3 * x for x in VOLUME_XS])
    one = sweep.points[2]
    assert one.busy["sales"] == pytest.approx(0.5)
    assert one.busy["ops"] == pytest.approx(3.375 * 40 / 160)
    assert sweep.points[-1].busy["ops"] == 1.5  # capped
    breaks = {b.resource: b for b in sweep.breaks}
    assert (breaks["ops"].at_x, breaks["ops"].at_jobs_per_month) == (1.5, 4.5)
    assert (breaks["sales"].at_x, breaks["sales"].at_jobs_per_month) == (2, 6)
    assert breaks["sales"].label == "Sales"
    assert one.cost_per_job > 0 and one.lead_p90 >= one.lead_p50


def test_volume_sweep_break_is_none_when_never_full() -> None:
    sweep = volume_sweep(lambda o: run(o.get("scenario", "today")), "today")
    assert all(b.at_x is None and b.at_jobs_per_month is None for b in sweep.breaks)


def test_error_rate_now_is_measured_when_the_helper_has_none() -> None:
    from twinflow.process.overlay import parse_overlay

    base = run()
    ov = parse_overlay({"resources": {"manila": {"kind": "overseas", "rate": 12}}}, base.canvas)
    mains = [
        op(1, "x", f"j{i}", "pick", part="main", resource_id="manila", resource_kind="overseas")
        for i in range(4)
    ]
    redo = op(
        1,
        "x",
        "j0",
        "pick",
        part="rework",
        resource_id="manila",
        resource_kind="overseas",
        errors_made=1,
        errors_caught=1,
    )
    r = replace(base, overlay=ov, ops=(*mains, redo))
    assert error_rate_now(r, "pick", "manila") == 0.25
    assert error_rate_now(run("agents"), "enter", "order_agent") == 0.05
