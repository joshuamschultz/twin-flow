"""Scenario summary, step table, and resource table (TF-007 T-282, REQ-246..248).

Every expected number is worked by hand from `process_records_fixture` (see its docstring).
"""

from __future__ import annotations

import math

import pytest
from process_records_fixture import run

from twinflow.process.analysis import analyze, t_stat
from twinflow.process.records import BUCKETS

T1 = 12.706204736  # t(0.975, 1 degree of freedom)


def test_t_stat_is_mean_and_95_range_on_the_mean() -> None:
    s = t_stat([100.0, 115.0])
    half = T1 * (math.sqrt(112.5) / math.sqrt(2))
    assert s.mean == pytest.approx(107.5)
    assert s.low == pytest.approx(107.5 - half)
    assert s.high == pytest.approx(107.5 + half)
    one = t_stat([4.0])
    assert (one.mean, one.low, one.high) == (4.0, 4.0, 4.0)


def test_today_cost_per_won_job_spreads_lost_jobs_and_sums_buckets() -> None:
    stats = analyze(run())
    # rep 1: (3 x $90 + $30 rework) / 3 = 100
    # rep 2: (2 x $90 + $30 lost + $20 escape) / 2 = 115
    assert stats.per_rep[1].cost_per_job == pytest.approx(100.0)
    assert stats.per_rep[2].cost_per_job == pytest.approx(115.0)
    assert stats.summary.cost_per_job.mean == pytest.approx(107.5)
    assert stats.cost_by_bucket == pytest.approx(
        {
            "people": 97.5,
            "vendor": 0,
            "agent": 0,
            "review": 0,
            "rework": 5,
            "escapes": 5,
            "fixed": 0,
        }
    )
    assert sum(stats.cost_by_bucket.values()) == pytest.approx(stats.summary.cost_per_job.mean)
    assert sum(s.cost_total for s in stats.steps) == pytest.approx(107.5)


def test_today_lead_volume_margin_and_escapes() -> None:
    s = analyze(run()).summary
    # won leads pooled: 2, 3, 4, 2.5, 3.5
    assert (s.lead_p50, s.lead_p90, s.lead_mean) == pytest.approx((3.0, 3.8, 3.0))
    assert s.jobs_per_month == pytest.approx(2.5)  # 3 then 2 won in a one-month horizon
    assert s.jobs_in_flight == pytest.approx(2.5 * 3.0 / 20)
    assert s.touch_hours_per_job == pytest.approx(0.625 + 1.125 + 0.4)
    assert s.margin_per_job == pytest.approx(400 - 107.5)
    assert s.margin_per_month == pytest.approx((400 - 107.5) * 2.5)
    assert s.escaped_per_100.mean == pytest.approx(25.0)  # 0 then 1 in 2


def test_step_table_by_hand() -> None:
    rows = {r.step: r for r in analyze(run()).steps}
    assert list(rows) == ["ask", "enter", "pick", "bill"]
    enter, pick, bill, ask = rows["enter"], rows["pick"], rows["bill"], rows["ask"]
    assert enter.cost["people"] == pytest.approx(37.5)
    assert enter.touch_hours == pytest.approx(0.625)
    assert enter.queue_days == pytest.approx(0.5)
    assert enter.wait_days == pytest.approx(1.0)
    assert enter.share_of_lead == pytest.approx(5 * 12.5 / 8 / 15)
    assert enter.on_longest_chain == pytest.approx(1.0)
    assert (enter.resource, enter.kind) == ("sales", "staff")
    assert pick.cost["people"] == pytest.approx(40) and pick.cost["rework"] == pytest.approx(5)
    assert pick.mistakes_per_100 == pytest.approx(20) and pick.escaped_per_100 == 0
    assert bill.cost["escapes"] == pytest.approx(5)
    assert bill.escaped_per_100 == pytest.approx(20)
    assert (ask.resource, ask.kind, ask.cost_total) == ("customer", "outside", 0)
    assert ask.share_of_lead == pytest.approx(5 / 15)
    for row in rows.values():
        assert set(row.cost) == set(BUCKETS)


def test_resource_table_by_hand() -> None:
    res = {r.id: r for r in analyze(run()).resources}
    assert list(res) == ["sales", "ops"]
    sales, ops = res["sales"], res["ops"]
    assert sales.label == "Sales" and sales.people == 2
    assert sales.hours_per_month == pytest.approx(2.0)  # 2.1 then 1.9
    assert sales.hours_free_per_month == pytest.approx(2 * 40 * 0.5 * 4)
    assert sales.busy == pytest.approx(2.0 / 160)
    assert sales.cost_per_month == pytest.approx(120.0)
    assert sales.queue_days == pytest.approx(24 / 8 / 12)
    assert ops.hours_per_month == pytest.approx((4.35 + 2.4) / 2)
    assert ops.cost_per_month == pytest.approx(135.0)


def test_agent_scenario_fixed_fee_goes_to_the_agent_step() -> None:
    stats = analyze(run("agents"))
    # rep 1: 0.5 runs + 6 review + 10 fee + 40 + 10 rework + 20 = 86.5; rep 2: 94.75
    assert stats.per_rep[1].cost_per_job == pytest.approx(86.5)
    assert stats.per_rep[2].cost_per_job == pytest.approx(94.75)
    enter = next(r for r in stats.steps if r.step == "enter")
    assert enter.cost["agent"] == pytest.approx((0.5 + 0.75) / 2)
    assert enter.cost["review"] == pytest.approx((6 + 9) / 2)
    assert enter.cost["fixed"] == pytest.approx((10 + 15) / 2)
    assert (enter.resource, enter.kind) == ("order_agent", "agent")
    assert enter.touch_hours == pytest.approx((0.3 / 3 + 0.3 / 2) / 2)
    agent = next(r for r in stats.resources if r.id == "order_agent")
    assert agent.people is None and agent.busy is None and agent.hours_free_per_month is None
    assert agent.hours_per_month == pytest.approx(0.15)
    assert agent.cost_per_month == pytest.approx(1.5 + 30)
    assert sum(stats.cost_by_bucket.values()) == pytest.approx(stats.summary.cost_per_job.mean)


def test_a_step_removed_by_a_lever_is_not_present() -> None:
    base = run()
    from dataclasses import replace

    smaller = replace(base.canvas, steps=tuple(s for s in base.canvas.steps if s.id != "ask"))
    stats = analyze(run(canvas=smaller, base_canvas=base.canvas))
    ask = next(r for r in stats.steps if r.step == "ask")
    assert ask.present is False and ask.cost_total == 0 and ask.share_of_lead == 0


def test_no_won_jobs_is_a_problem_not_a_crash() -> None:
    base = run()
    with pytest.raises(ValueError, match="No .* finished"):
        analyze(run(jobs=tuple(j for j in base.jobs if not j.won)))
