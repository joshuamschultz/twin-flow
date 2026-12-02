"""Engine records and pricing (TF-007 T-282). Pricing lives here, not in the engine."""

from __future__ import annotations

import pytest
from process_records_fixture import op, run

from twinflow.process.records import (
    BUCKETS,
    PARTS,
    JobRecord,
    OpRecord,
    Pricing,
    RunFacts,
    counted_jobs,
)


def test_op_record_rejects_an_unknown_part() -> None:
    with pytest.raises(ValueError, match="part"):
        OpRecord(1, "today", "j1", True, "enter", part="lunch")


def test_parts_and_buckets_are_the_contract_lists() -> None:
    assert PARTS == (
        "main",
        "handoff",
        "review",
        "exception",
        "rework",
        "latency",
        "outside",
        "escape_fix",
    )
    assert BUCKETS == ("people", "vendor", "agent", "review", "rework", "escapes", "fixed")


def test_job_lead_days_from_clock_when_not_given() -> None:
    job = JobRecord(1, "today", "j1", arrived_h=8, finished_h=32, won=True)
    assert job.lead(hours_per_day=8) == 3.0
    assert JobRecord(1, "today", "j1", arrived_h=8, finished_h=None, won=True).lead(8) is None


def test_staff_main_op_is_people_at_the_lane_rate() -> None:
    pricing = Pricing.of(run())
    dollars = pricing.op_dollars(
        op(
            1,
            "today",
            "j1",
            "bill",
            part="main",
            resource_id="sales",
            resource_kind="staff",
            labor_h={"sales": 0.2, "ops": 0.2},
        )
    )
    assert dollars == {"people": pytest.approx(0.2 * 60 + 0.2 * 40)}


def test_review_rework_and_escapes_have_their_own_buckets() -> None:
    pricing = Pricing.of(run())
    review = op(
        1,
        "agents",
        "j1",
        "enter",
        part="review",
        resource_id="sales",
        resource_kind="staff",
        labor_h={"sales": 0.1},
    )
    rework = op(
        1,
        "today",
        "j2",
        "pick",
        part="rework",
        resource_id="ops",
        resource_kind="staff",
        labor_h={"ops": 0.75},
    )
    escape = op(
        2,
        "today",
        "j1",
        "bill",
        part="escape_fix",
        resource_id="sales",
        resource_kind="staff",
        labor_h={"sales": 0.5},
        errors_escaped=1,
    )
    assert pricing.op_dollars(review) == {"review": pytest.approx(6.0)}
    assert pricing.op_dollars(rework) == {"rework": pytest.approx(30.0)}
    # $20 escape cost (twin.yaml) plus half an hour of sales to fix it
    assert pricing.op_dollars(escape) == {"escapes": pytest.approx(20 + 30)}


def test_agent_runs_are_agent_fees_and_latency_is_free() -> None:
    pricing = Pricing.of(run("agents"))
    main = op(
        1,
        "agents",
        "j1",
        "enter",
        part="main",
        resource_id="order_agent",
        resource_kind="agent",
        runs=2,
    )
    wait = op(1, "agents", "j1", "ask", part="outside", resource_kind="outside", wait_h=8)
    assert pricing.op_dollars(main) == {"agent": pytest.approx(1.0)}
    assert pricing.op_dollars(wait) == {}


def test_vendor_hours_and_jobs_are_vendor_dollars() -> None:
    base = run()
    from twinflow.process.overlay import parse_overlay

    ov = parse_overlay(
        {
            "resources": {
                "firm": {"kind": "outsourced", "price_per_hour": 100, "price_per_job": 15},
                "manila": {"kind": "overseas", "rate": 12},
            }
        },
        base.canvas,
    )
    pricing = Pricing.of(run(overlay=ov))
    firm = op(
        1,
        "today",
        "j1",
        "pick",
        part="main",
        resource_id="firm",
        resource_kind="outsourced",
        vendor_h=0.5,
        vendor_jobs=1,
    )
    manila = op(
        1,
        "today",
        "j1",
        "pick",
        part="main",
        resource_id="manila",
        resource_kind="overseas",
        vendor_h=2,
    )
    redo = op(
        1,
        "today",
        "j1",
        "pick",
        part="rework",
        resource_id="manila",
        resource_kind="overseas",
        vendor_h=1,
    )
    assert pricing.op_dollars(firm) == {"vendor": pytest.approx(65.0)}
    assert pricing.op_dollars(manila) == {"vendor": pytest.approx(24.0)}
    assert pricing.op_dollars(redo) == {"rework": pytest.approx(12.0)}


def test_fixed_month_is_platform_fees_of_helpers_used_plus_lever_run_cost() -> None:
    assert Pricing.of(run()).fixed_month() == {}
    assert Pricing.of(run("agents")).fixed_month() == {"order_agent": 30.0}


def test_step_escape_cost_override_from_canvas_step() -> None:
    from process_canvas_helpers import tiny_canvas
    from process_records_fixture import canvas

    from twinflow.process.canvas import parse_canvas

    raw = tiny_canvas()
    raw["steps"][3]["escape_cost"] = 900
    pricing = Pricing.of(run(canvas=parse_canvas(raw), base_canvas=canvas()))
    assert pricing.escape_cost("bill") == 900
    assert pricing.escape_cost("pick") == 20


def test_counted_jobs_drop_warm_up_and_unfinished() -> None:
    jobs = (
        JobRecord(1, "today", "early", arrived_h=0, finished_h=20, won=True),
        JobRecord(1, "today", "ok", arrived_h=16, finished_h=40, won=True),
        JobRecord(1, "today", "open", arrived_h=24, finished_h=None, won=True),
    )
    facts = RunFacts(seed=1, replications=1, horizon_days=10, warmup_days=1, hours_per_day=8)
    assert [j.job_id for j in counted_jobs(jobs, facts)] == ["ok"]
