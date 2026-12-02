"""T-277: keyed draws (G1/E4, D-168), common random numbers per job.

With `defaults: {draws: keyed}` a time or gate draw depends only on (seed, replication,
job, location, visit, purpose), never on firing order. So when a scenario changes the
order jobs reach a location, each job still gets the same time and the same gate branch:
scenario deltas are paired per job. Without the key the shared streams stay as before.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from flowkit import check, location, orders, paths, plant, run_plant, triangular

_N = 40


def _model(draws: str | None) -> dict[str, Any]:
    work = location(
        "work",
        consumes="req",
        time_model=triangular(30.0, 60.0, 200.0),
        capacity=_N,
        quality_gate={"branches": [{"prob": 0.5, "to": "a"}, {"prob": 0.5, "to": "b"}]},
    )
    top: dict[str, Any] = {} if draws is None else {"defaults": {"draws": draws}}
    return plant(
        [work, location("a", seconds=1.0, capacity=_N), location("b", seconds=1.0, capacity=_N)],
        [{"part": "job", "steps": ["work"]}],
        **top,
    )


def _times_and_branches(
    tmp_path: Path, draws: str | None, starts: list[float], name: str, seed: int = 1
) -> tuple[dict[str, float], dict[str, str]]:
    run = run_plant(tmp_path, _model(draws), orders(starts), name=name, seed=seed)
    work = run.at("work")
    times = {
        str(lot): float(end - start)
        for lot, start, end in zip(
            work["lot_id"], work["actual_start"], work["actual_end"], strict=True
        )
    }
    branches = {str(lot): "a" for lot in run.at("a")["lot_id"]}
    branches |= {str(lot): "b" for lot in run.at("b")["lot_id"]}
    return times, branches


def _forward() -> list[float]:
    return [float(i * 10) for i in range(_N)]


def _reverse() -> list[float]:
    return [float((_N - 1 - i) * 10) for i in range(_N)]


def test_keyed_times_and_gates_pair_by_job_when_firing_order_changes(tmp_path: Path) -> None:
    times_a, branches_a = _times_and_branches(tmp_path, "keyed", _forward(), "fwd")
    times_b, branches_b = _times_and_branches(tmp_path, "keyed", _reverse(), "rev")
    assert times_a.keys() == times_b.keys() and len(times_a) == _N
    for lot, seconds in times_a.items():
        assert times_b[lot] == pytest.approx(seconds, abs=1e-9)
    assert branches_a == branches_b
    assert 0 < sum(1 for b in branches_a.values() if b == "a") < _N  # the gate really splits


def test_stream_draws_follow_firing_order_as_before(tmp_path: Path) -> None:
    times_a, _ = _times_and_branches(tmp_path, None, _forward(), "fwd")
    times_b, _ = _times_and_branches(tmp_path, None, _reverse(), "rev")
    # The shared stream hands the first draw to whichever job fires first.
    assert any(abs(times_a[lot] - times_b[lot]) > 1e-6 for lot in times_a)


def test_explicit_stream_mode_equals_no_key(tmp_path: Path) -> None:
    default, _ = _times_and_branches(tmp_path, None, _forward(), "none")
    stream, _ = _times_and_branches(tmp_path, "stream", _forward(), "stream")
    assert default == stream


def test_keyed_draws_change_with_the_seed(tmp_path: Path) -> None:
    one, _ = _times_and_branches(tmp_path, "keyed", _forward(), "s1", seed=1)
    two, _ = _times_and_branches(tmp_path, "keyed", _forward(), "s2", seed=2)
    assert one != two


def test_keyed_draw_differs_on_each_visit_of_a_rework_loop(tmp_path: Path) -> None:
    work = location(
        "work",
        time_model=triangular(30.0, 60.0, 200.0),
        capacity=5,
        quality_gate={"branches": [{"prob": 0.6, "to": None}, {"prob": 0.4, "to": "work"}]},
    )
    start = location(
        "start",
        consumes="req",
        seconds=1.0,
        capacity=30,
        quality_gate={"branches": [{"prob": 1.0, "to": "work"}]},
    )
    model = plant([start, work], [{"part": "job", "steps": ["start"]}], defaults={"draws": "keyed"})
    run = run_plant(tmp_path, model, orders([0.0] * 30))
    work_rows = run.at("work")
    durations = (work_rows["actual_end"] - work_rows["actual_start"]).to_list()
    lots = work_rows["lot_id"].to_list()
    repeated = [lot for lot in set(lots) if lots.count(lot) > 1]
    assert repeated  # some job looped back at least once
    for lot in repeated:
        mine = [d for d, other in zip(durations, lots, strict=True) if other == lot]
        assert len(set(mine)) == len(mine)  # a new draw per visit, never the same one


def test_unknown_draws_value_is_refused_in_plain_words(tmp_path: Path) -> None:
    model = _model("banana")
    errors = check(tmp_path, model)
    assert "defaults.draws" in paths(errors)
    message = next(e.message for e in errors if e.path == "defaults.draws")
    assert "keyed" in message and "stream" in message
