"""Compile a canvas onto the plant engine and run it (TF-007 T-280, T-281, COMP-170)."""

from __future__ import annotations

import copy
from collections import defaultdict
from datetime import date
from typing import Any

import pytest
from tests.process.conftest import fixture_canvas

from twinflow.process.canvas import parse_canvas
from twinflow.process.compile import CHECK_OPTIONS, CompileOptions, compile_process
from twinflow.process.overlay import parse_overlay
from twinflow.process.records import counted_jobs
from twinflow.process.simulate import RunStart, WorkClock, simulate


def _overlay(canvas: Any, raw: dict[str, Any] | None = None) -> Any:
    return parse_overlay(raw or {}, canvas)


def test_check_mode_lead_time_equals_canvas_critical_path() -> None:
    """Unlimited capacity, likely values, every branch, no rework: 41.175 days exactly."""
    raw = fixture_canvas()
    raw["economics"]["win_rate"] = 1.0
    canvas = parse_canvas(raw)
    run = simulate(
        canvas,
        _overlay(canvas),
        options=CHECK_OPTIONS,
        replications=1,
        horizon_days=40,
        warmup_days=0,
    )
    leads = [j.lead_days for j in run.jobs]
    assert leads
    assert all(lead == pytest.approx(41.175, abs=1e-6) for lead in leads)


def test_compiled_model_has_one_entry_per_step_and_keyed_draws() -> None:
    canvas = parse_canvas(fixture_canvas())
    compiled = compile_process(canvas, _overlay(canvas))
    names = {loc["name"] for loc in compiled.model["locations"]}
    assert set(canvas.step_ids) <= names
    assert compiled.model["defaults"]["draws"] == "keyed"
    # the received step joins the two exclusive ship branches: no join (one arrives)
    received = next(loc for loc in compiled.model["locations"] if loc["name"] == "received")
    assert "join" not in received
    assert compiled.win_gate == "@win"


def test_and_fork_joins_every_branch() -> None:
    canvas = parse_canvas(fixture_canvas())
    compiled = compile_process(canvas, _overlay(canvas), options=CHECK_OPTIONS)
    received = next(loc for loc in compiled.model["locations"] if loc["name"] == "received")
    assert received["join"] == {"inputs": 2}


def _flat(
    jobs_per_month: float, steps: list[dict[str, Any]], lanes: list[dict[str, Any]], **econ: Any
) -> Any:
    raw = {
        "process": {"id": "p", "name": "P", "unit": "job"},
        "economics": {"jobs_per_month": jobs_per_month, "job_value": 100, **econ},
        "lanes": lanes,
        "steps": steps,
    }
    return parse_canvas(raw)


_CLERK = {"id": "clerk", "name": "Clerk", "people": 50, "hours_per_week": 40, "rate": 40}
_COORD = {"id": "coord", "name": "Coordinator", "people": 50, "hours_per_week": 40, "rate": 30}


def _step(sid: str, after: list[str], **kw: Any) -> dict[str, Any]:
    return {"id": sid, "name": sid, "lane": "clerk", "after": after, "work": "computer", **kw}


def test_agent_error_catch_and_exception_rates_within_two_points() -> None:
    canvas = _flat(
        20000 / 6,
        [_step("enter", [], touch=0.5)],
        [_CLERK, _COORD],
        workdays_per_month=21.7,
    )
    overlay = _overlay(
        canvas,
        {
            "resources": {
                "bot": {
                    "kind": "agent",
                    "cost_per_run": 0.3,
                    "platform_month": 100,
                    "run_minutes": [1, 2, 3],
                    "concurrency": 500,
                    "error_rate": 0.1,
                    "exception_rate": 0.2,
                    "exception_lane": "coord",
                    "review": "human_approves",
                    "review_hours": 0.05,
                    "review_lane": "coord",
                    "catch_rate": 0.7,
                }
            },
            "scenarios": [{"id": "bot", "assign": {"enter": "bot"}}],
        },
    )
    run = simulate(canvas, overlay, "bot", replications=1, horizon_days=130, warmup_days=0)
    runs = [o for o in run.ops if o.part == "main" and o.resource_id == "bot"]
    exceptions = [o for o in run.ops if o.part == "exception"]
    reviews = [o for o in run.ops if o.part == "review"]
    made = sum(o.errors_made for o in runs)
    caught = sum(o.errors_caught for o in runs)
    escaped = sum(o.errors_escaped for o in run.ops)
    assert len(runs) > 18000
    assert len(exceptions) / len(runs) == pytest.approx(0.2, abs=0.02)
    assert made / len(reviews) == pytest.approx(0.1, abs=0.02)
    assert caught / made == pytest.approx(0.7, abs=0.02)
    assert caught + escaped == made
    assert {o.part for o in run.ops if o.step_id == "enter"} >= {"rework", "escape_fix"}


def test_overseas_work_sent_today_returns_next_in_house_morning() -> None:
    canvas = _flat(1, [_step("books", [], touch=1)], [_CLERK])
    overlay = _overlay(
        canvas,
        {
            "resources": {
                "manila": {
                    "kind": "overseas",
                    "rate": 12,
                    "people": 1,
                    "hours_per_week": 40,
                    "tz_offset_hours": 12,
                    "question_rate": 0.0,
                    "error_factor": 1.0,
                    "handoff_hours": 0.25,
                    "handoff_lane": "clerk",
                }
            },
            "scenarios": [{"id": "off", "assign": {"books": "manila"}}],
        },
    )
    compiled = compile_process(canvas, overlay, "off")
    pool = next(p for p in compiled.model["labor"]["pools"] if p["skills"] == ["manila"])
    # their 08:00 to 16:00 is our 20:00 to 04:00 (12 hours ahead)
    assert {"days": ["sun"], "start": "20:00", "end": "00:00"} in pool["calendar"]["weekly"]
    assert {"days": ["mon"], "start": "00:00", "end": "04:00"} in pool["calendar"]["weekly"]
    run = simulate(canvas, overlay, "off", replications=3, horizon_days=60, warmup_days=0)
    clock = WorkClock(date(2026, 1, 5))
    for job in run.jobs:
        work = next(
            o
            for o in run.ops
            if o.job_id == job.job_id and o.replication == job.replication and o.part == "main"
        )
        hand = next(
            o
            for o in run.ops
            if o.job_id == job.job_id and o.replication == job.replication and o.part == "handoff"
        )
        assert work.vendor_h == pytest.approx(1.0)
        # handed off in our day, done before our next 08:00 working-day open
        hand_day = int(hand.end_h // 24)
        assert job.finished_h is not None
        assert job.finished_h <= (hand_day + 1) * 24 + 8 + 1e-6
        assert job.finished_h > hand.end_h
    assert clock.hours(0, 7 * 86400) == 5 * 24


def test_keyed_draws_give_each_job_the_same_touch_in_every_scenario() -> None:
    canvas = parse_canvas(fixture_canvas())
    overlay = _overlay(
        canvas,
        {
            "resources": {
                "parttime": {
                    "kind": "part_time",
                    "rate": 30,
                    "hours_per_week": 20,
                    "days_per_week": 3,
                }
            },
            "scenarios": [{"id": "pt", "assign": {"lane:coordinator": "parttime"}}],
        },
    )
    today = simulate(canvas, overlay, "today", replications=2, horizon_days=60, warmup_days=0)
    other = simulate(canvas, overlay, "pt", replications=2, horizon_days=60, warmup_days=0)

    def touch(run: Any) -> dict[tuple[int, str], float]:
        out: dict[tuple[int, str], float] = {}
        for o in run.ops:
            if o.step_id == "details" and o.part == "main":
                out[(o.replication, o.job_id)] = sum(o.labor_h.values())
        return out

    a, b = touch(today), touch(other)
    assert a and set(a) == set(b)
    assert all(a[k] == pytest.approx(b[k]) for k in a)


def test_per_quote_cost_matches_canvas_math_within_three_percent() -> None:
    """Hours per won job: per_quote steps run for every quote (1 / win rate)."""
    lanes = [
        {"id": "customer", "name": "Customer", "external": True},
        {"id": "sales", "name": "Sales", "people": 40, "hours_per_week": 40, "rate": 50},
        {"id": "ops", "name": "Ops", "people": 40, "hours_per_week": 40, "rate": 30},
    ]
    steps = [
        {"id": "ask", "name": "a", "lane": "customer", "after": [], "per_quote": True},
        {
            "id": "quote",
            "name": "q",
            "lane": "sales",
            "after": ["ask"],
            "touch": [0.5, 1, 2],
            "per_quote": True,
            "work": "computer",
        },
        {"id": "decide", "name": "d", "lane": "customer", "after": ["quote"], "wait": [1, 2, 3]},
        {
            "id": "make",
            "name": "m",
            "lane": "ops",
            "after": ["decide"],
            "touch": [1, 2, 4],
            "fpy": 0.9,
            "rework": [0.5, 1, 2],
            "work": "hands",
        },
    ]
    canvas = _flat(2000 / 6, steps, lanes, win_rate=0.4, workdays_per_month=21.7)
    run = simulate(canvas, _overlay(canvas), replications=1, horizon_days=130, warmup_days=0)
    won = [j for j in counted_jobs(run.jobs, run.facts) if j.won]
    assert len(won) > 1500
    keys = {(j.replication, j.job_id) for j in won}
    quotes = len(run.jobs)
    dollars = 0.0
    for o in run.ops:
        rate = 50 if "sales" in o.labor_h else 30
        if o.step_id == "quote" or (o.replication, o.job_id) in keys:
            dollars += sum(o.labor_h.values()) * rate
    per_won = dollars / len(won)
    quote_h = (0.5 + 1 + 2) / 3
    make_h = (1 + 2 + 4) / 3 + 0.1 * (0.5 + 1 + 2) / 3
    expected = quote_h * 50 * quotes / len(won) + make_h * 30
    canvas_math = quote_h * 50 / 0.4 + make_h * 30
    assert per_won == pytest.approx(expected, rel=0.03)
    assert per_won == pytest.approx(canvas_math, rel=0.03)


def test_state_start_puts_open_jobs_at_their_step() -> None:
    canvas = parse_canvas(fixture_canvas())
    overlay = _overlay(canvas)
    from twinflow.process.simulate import OpenJob

    start = RunStart(
        as_of=date(2026, 12, 1),
        jobs=(OpenJob("BO-1", "invoice", left_h=0.3, due=date(2026, 12, 31), priority=1),),
    )
    run = simulate(canvas, overlay, replications=2, horizon_days=20, start=start)
    open_jobs = [j for j in run.jobs if j.open_at_start]
    assert len(open_jobs) == 2
    assert all(j.due_h is not None and j.priority == 1 for j in open_jobs)
    first_steps = {o.step_id for o in run.ops if o.job_id == "BO-1"}
    assert "invoice" in first_steps and "details" not in first_steps
    assert run.facts.as_of == "2026-12-01"


def test_compile_never_changes_the_overlay_or_canvas() -> None:
    canvas = parse_canvas(fixture_canvas())
    overlay = _overlay(canvas)
    before = (copy.deepcopy(canvas.to_dict()), overlay)
    compile_process(canvas, overlay, options=CompileOptions(values="likely"))
    assert canvas.to_dict() == before[0] and overlay == before[1]


def test_scenarios_share_arrivals() -> None:
    canvas = parse_canvas(fixture_canvas())
    overlay = _overlay(canvas, {"scenarios": [{"id": "L1", "lever": "L1"}]})
    a = simulate(canvas, overlay, "today", replications=1, horizon_days=40, warmup_days=0)
    b = simulate(canvas, overlay, "L1", replications=1, horizon_days=40, warmup_days=0)
    arrivals: dict[str, set[float]] = defaultdict(set)
    for run in (a, b):
        arrivals[run.scenario.id] = {j.arrived_h for j in run.jobs}
    assert arrivals["today"] == arrivals["L1"]


def test_part_time_and_machine_pools_follow_their_resources() -> None:
    canvas = _flat(20, [_step("cut", [], touch=1), _step("pack", ["cut"], touch=0.5)], [_CLERK])
    overlay = _overlay(
        canvas,
        {
            "resources": {
                "pt": {"kind": "part_time", "rate": 20, "hours_per_week": 12, "days_per_week": 3},
                "saw": {
                    "kind": "machine",
                    "rate": 50,
                    "count": 2,
                    "hours_per_week": 40,
                    "mtbf_hours": 30,
                    "repair_hours": 2,
                    "setup_minutes": 15,
                },
            },
            "scenarios": [{"id": "mix", "assign": {"cut": "saw", "pack": "pt"}}],
        },
    )
    compiled = compile_process(canvas, overlay, "mix")
    pools = {p["skills"][0]: p for p in compiled.model["labor"]["pools"]}
    days = [w["days"][0] for w in pools["pt"]["calendar"]["weekly"]]
    assert days == ["mon", "tue", "wed"]
    assert pools["pt"]["calendar"]["weekly"][0] == {
        "days": ["mon"],
        "start": "08:00",
        "end": "12:00",
    }
    saw = next(loc for loc in compiled.model["locations"] if loc["name"] == "cut.work")
    assert saw["capacity"] == 2 and saw["machine"] == "machine:saw"
    assert saw["breakdown"]["mtbf"] == 30 * 3600
    assert saw["time_model"]["seconds"] == 3600 + 15 * 60
    run = simulate(canvas, overlay, "mix", replications=1, horizon_days=40, warmup_days=0)
    assert all(j.finished_h is not None for j in run.jobs)
    assert {o.resource_id for o in run.ops if o.part == "main"} == {"saw", "pt"}


def test_steps_named_like_engine_parts_do_not_clash() -> None:
    steps = [
        {"id": "arrive", "name": "Invoice arrives", "lane": "clerk", "after": [], "touch": 0.2},
        {"id": "win", "name": "w", "lane": "clerk", "after": ["arrive"], "touch": 0.1},
        {"id": "lost", "name": "l", "lane": "clerk", "after": ["win"], "touch": 0.1},
    ]
    canvas = _flat(20, steps, [_CLERK], win_rate=0.5)
    raw = canvas.to_dict()
    raw["steps"][0]["per_quote"] = True
    canvas = parse_canvas(raw)
    run = simulate(canvas, _overlay(canvas), replications=1, horizon_days=20, warmup_days=0)
    assert {o.step_id for o in run.ops} >= {"arrive"}


def test_side_by_side_runs_give_the_same_numbers(tmp_path: Any) -> None:
    """Replications in worker processes equal the same replications run here (keyed draws)."""
    canvas = parse_canvas(fixture_canvas())
    overlay = _overlay(canvas)
    serial = tmp_path / "serial"
    parallel = tmp_path / "parallel"
    serial.mkdir()
    parallel.mkdir()
    (serial / "process-defaults.yaml").write_text("compile:\n  workers: 1\n")
    (parallel / "process-defaults.yaml").write_text(
        "compile:\n  workers: 2\n  parallel_min_jobs: 1\n"
    )
    a = simulate(canvas, overlay, replications=3, horizon_days=40, project_dir=serial)
    b = simulate(canvas, overlay, replications=3, horizon_days=40, project_dir=parallel)
    from twinflow.process import simulate as sim

    assert sim._POOL is not None  # the workers really ran
    assert a.jobs and a.jobs == b.jobs
    assert a.ops == b.ops


def test_a_skipped_step_also_skips_the_steps_that_follow_it() -> None:
    """Steps with the same share as the skipped step before them run only with it (D-163)."""
    steps = [
        _step("a", [], touch=0.1),
        _step("b", ["a"], touch=2, share=0.2),
        _step("c", ["b"], touch=3, share=0.2),
        _step("d", ["c", "a"], touch=0.1),
    ]
    canvas = _flat(200, steps, [_CLERK])
    run = simulate(canvas, _overlay(canvas), replications=1, horizon_days=60, warmup_days=0)
    done = [j for j in run.jobs if j.finished_h is not None]
    assert len(done) > 300
    for sid, hours in (("b", 2), ("c", 3)):
        per_job = sum(sum(o.labor_h.values()) for o in run.ops if o.step_id == sid) / len(done)
        assert per_job == pytest.approx(0.2 * hours, rel=0.25)
    ran_c = {o.job_id for o in run.ops if o.step_id == "c"}
    ran_b = {o.job_id for o in run.ops if o.step_id == "b"}
    assert ran_c == ran_b


def test_a_first_step_with_a_share_is_skipped_by_chance() -> None:
    steps = [
        _step("a", [], touch=1, share=0.1),
        _step("b", ["a"], touch=2, share=0.1),
        _step("c", ["b"], touch=0.1),
    ]
    canvas = _flat(200, steps, [_CLERK])
    run = simulate(canvas, _overlay(canvas), replications=1, horizon_days=60, warmup_days=0)
    done = [j for j in run.jobs if j.finished_h is not None]
    assert len(done) == len(run.jobs) > 300
    per_job = sum(sum(o.labor_h.values()) for o in run.ops if o.step_id == "b") / len(done)
    assert per_job == pytest.approx(0.1 * 2, rel=0.3)


def _one_long_step(attention: str | None) -> tuple[Any, Any]:
    lanes = [
        {
            "id": "eng",
            "name": "Engineer",
            "people": 1,
            "hours_per_week": 40,
            "available": 0.1,
            "rate": 80,
        }
    ]
    canvas = _flat(
        0.25,
        [{"id": "spec", "name": "Spec", "lane": "eng", "after": [], "touch": 16, "work": "brain"}],
        lanes,
    )
    raw: dict[str, Any] = {}
    if attention:
        raw = {"resources": {"eng": {"kind": "staff", "attention": attention}}}
    return canvas, _overlay(canvas, raw)


@pytest.mark.parametrize(("attention", "low", "high"), [(None, 1.5, 3.5), ("daily_window", 18, 23)])
def test_a_long_step_on_an_idle_part_time_role(
    attention: str | None, low: float, high: float
) -> None:
    """16 h at available 0.1: about 2 working days on a rolling budget, 20 in a daily window."""
    canvas, overlay = _one_long_step(attention)
    run = simulate(canvas, overlay, replications=1, horizon_days=400, warmup_days=0)
    leads = [j.lead_days for j in run.jobs if j.lead_days is not None]
    first = leads[0]
    assert low <= first <= high


def test_rolling_budget_keeps_long_run_use_at_the_share() -> None:
    lanes = [
        {
            "id": "eng",
            "name": "Engineer",
            "people": 1,
            "hours_per_week": 40,
            "available": 0.2,
            "rate": 80,
        }
    ]
    canvas = _flat(
        60,
        [{"id": "spec", "name": "Spec", "lane": "eng", "after": [], "touch": 1, "work": "brain"}],
        lanes,
    )
    run = simulate(canvas, _overlay(canvas), replications=1, horizon_days=200, warmup_days=0)
    hours = sum(sum(o.labor_h.values()) for o in run.ops)
    last = max(o.end_h for o in run.ops)  # run-clock hours, 24 per working day
    days = last / 24
    used = hours / (days * 8)
    # the budget starts full: at most one period (20 days) of share on top of the long run
    assert used <= 0.2 * (1 + 20 / days) + 0.005
    assert used >= 0.2 * 0.9  # the role is kept busy up to its share


def test_keyed_draws_match_across_attention_modes() -> None:
    canvas = parse_canvas(fixture_canvas())
    rolling = simulate(canvas, _overlay(canvas), replications=1, horizon_days=80, warmup_days=0)
    raw = {
        "resources": {
            lane.id: {"kind": "staff", "attention": "daily_window"}
            for lane in canvas.internal_lanes
        }
    }
    window = simulate(canvas, _overlay(canvas, raw), replications=1, horizon_days=80, warmup_days=0)

    def touch(run: Any) -> dict[tuple[str, str, str | None], float]:
        return {
            (o.job_id, o.step_id, o.resource_id): sum(o.labor_h.values())
            for o in run.ops
            if o.part == "main"
        }

    a, b = touch(rolling), touch(window)
    shared = set(a) & set(b)
    assert len(shared) > 50
    assert all(a[k] == pytest.approx(b[k]) for k in shared)


def test_an_open_job_on_a_branch_step_finishes() -> None:
    """A job already at a share step has taken that branch: it does the step and goes on."""
    from twinflow.process.simulate import OpenJob

    steps = [
        _step("a", [], touch=0.1),
        _step("b", ["a"], touch=1, share=0.2),
        _step("c", ["b"], touch=1, share=0.2),
        _step("d", ["c", "a"], touch=0.1),
    ]
    canvas = _flat(5, steps, [_CLERK])
    start = RunStart(
        as_of=date(2026, 12, 1), jobs=(OpenJob("J-1", "b", left_h=0.5), OpenJob("J-2", "c"))
    )
    run = simulate(canvas, _overlay(canvas), replications=2, horizon_days=20, start=start)
    open_jobs = [j for j in run.jobs if j.open_at_start]
    assert len(open_jobs) == 4
    assert all(j.finished_h is not None for j in open_jobs)
    assert {o.step_id for o in run.ops if o.job_id == "J-1"} >= {"b", "c", "d"}
