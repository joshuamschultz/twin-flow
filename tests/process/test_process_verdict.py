"""Paired deltas against today, the D-169 verdict, and payback (TF-007 T-283, REQ-249, 252)."""

from __future__ import annotations

import math

import pytest
from process_records_fixture import records, run

from twinflow.process.analysis import (
    Option,
    analyze,
    choose,
    paired_delta,
    payback,
    qualifies,
    sure_level,
)

T1 = 12.706204736


@pytest.fixture(scope="module")
def today():  # type: ignore[no-untyped-def]
    return analyze(run())


@pytest.fixture(scope="module")
def agents():  # type: ignore[no-untyped-def]
    return analyze(run("agents"))


def _slower(days: float):  # type: ignore[no-untyped-def]
    ops, jobs = records("agents", agent=True, faster=-days)
    return analyze(run("agents", ops=tuple(ops), jobs=tuple(jobs)))


def test_paired_cost_delta_per_replication_by_hand(today, agents) -> None:  # type: ignore[no-untyped-def]
    d = paired_delta(agents, today)
    assert d.gaps == pytest.approx((-13.5, -20.25))
    half = T1 * (6.75 / math.sqrt(2)) / math.sqrt(2)
    assert d.cost_per_job.mean == pytest.approx(-16.875)
    assert d.cost_per_job.low == pytest.approx(-16.875 - half)
    assert d.cost_per_job.high == pytest.approx(-16.875 + half)
    assert (d.wins, d.runs) == (2, 2)
    # every won job is half a day faster in both runs: no spread
    assert (d.lead_p50.mean, d.lead_p50.low, d.lead_p50.high) == pytest.approx((-0.5,) * 3)
    assert d.lead_p90.mean == pytest.approx(-0.5)
    assert d.escaped_per_100.mean == pytest.approx(0.0)
    assert d.margin_per_month == pytest.approx((400 - 90.625) * 2.5 - (400 - 107.5) * 2.5)


def test_sure_level_reads_the_range() -> None:
    from twinflow.process.analysis import Stat

    assert sure_level(Stat(-5, -8, -1)) == "very_likely_better"
    assert sure_level(Stat(-5, -8, 2)) == "maybe_better"
    assert sure_level(Stat(5, -1, 8)) == "maybe_worse"
    assert sure_level(Stat(5, 1, 8)) == "very_likely_worse"


def test_qualifies_checks_slower_mistakes_and_money(today, agents) -> None:  # type: ignore[no-untyped-def]
    ok = qualifies(paired_delta(agents, today), today, unit="order")
    assert ok.ok and ok.reasons == ()
    slow = qualifies(paired_delta(_slower(1.0), today), today, unit="order")
    assert not slow.ok
    assert slow.reasons[0] == "It is more than 10% slower than today on a slow order."


def test_qualifies_allows_up_to_ten_percent_slower(today) -> None:  # type: ignore[no-untyped-def]
    # today P90 is 3.8 days; 0.3 days slower is under the 0.38 limit
    assert qualifies(paired_delta(_slower(0.3), today), today, unit="order").ok


def test_choose_picks_the_most_money_among_options_that_qualify(today, agents) -> None:  # type: ignore[no-untyped-def]
    slow = _slower(1.0)
    opts = [
        Option("agents", "Agent enters orders", agents, paired_delta(agents, today)),
        Option("slow", "Slow agent", slow, paired_delta(slow, today)),
    ]
    pick = choose(today, opts, unit="order")
    assert (pick.kind, pick.scenario) == ("switch_maybe", "agents")
    assert [n.scenario for n in pick.not_picked] == ["slow"]
    assert pick.not_picked[0].reason.startswith("It is more than 10% slower")


def test_choose_keeps_today_when_nothing_qualifies(today) -> None:  # type: ignore[no-untyped-def]
    slow = _slower(1.0)
    pick = choose(today, [Option("slow", "Slow", slow, paired_delta(slow, today))], unit="order")
    assert (pick.kind, pick.scenario) == ("keep_today", None)


def test_choose_only_today_and_incomplete(today) -> None:  # type: ignore[no-untyped-def]
    assert choose(today, [], unit="order").kind == "only_today"
    assert choose(None, [], unit="order").kind == "incomplete"


def test_custom_options_are_never_the_pick(today, agents) -> None:  # type: ignore[no-untyped-def]
    opt = Option("custom-1", "Mine", agents, paired_delta(agents, today), eligible=False)
    assert choose(today, [opt], unit="order").kind == "keep_today"


def test_payback_months() -> None:
    assert payback(1500, 300).months == pytest.approx(5.0)
    assert payback(1500, -10).months is None
    assert payback(0, -5).months == 0.0
    assert payback(1500, 300).gain_per_month == 300
