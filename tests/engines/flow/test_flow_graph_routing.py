"""T-278: graph routing (G2) and a join matched by job (G3).

`next:` sends a location's main output along any number of edges: one edge is a go-to,
several edges fork a copy down each, and an edge with `prob` is taken by chance with an
optional `else` target (a probabilistic skip). `join: {inputs: N}` holds bundles in the
queue until N with the same job key are there, then fires once. Waiting in the queue
holds no machine and no operator.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from flowkit import check, location, orders, paths, plant, run_plant


def _start(**extra: Any) -> dict[str, Any]:
    return location("start", consumes="req", seconds=1.0, capacity=100, **extra)


def _routing() -> list[dict[str, Any]]:
    return [{"part": "job", "steps": ["start"]}]


def test_one_next_edge_is_a_go_to(tmp_path: Path) -> None:
    model = plant(
        [_start(next=[{"to": "b"}]), location("a"), location("b", seconds=5.0)], _routing()
    )
    run = run_plant(tmp_path, model, orders([0.0, 10.0, 20.0]))
    assert run.at("a").height == 0
    assert sorted(run.at("b")["lot_id"].to_list()) == ["J000", "J001", "J002"]


def test_several_next_edges_fork_a_copy_down_each(tmp_path: Path) -> None:
    model = plant(
        [_start(next=[{"to": "a"}, {"to": "b"}]), location("a"), location("b")], _routing()
    )
    run = run_plant(tmp_path, model, orders([0.0, 100.0]))
    assert sorted(run.at("a")["lot_id"].to_list()) == ["J000", "J001"]
    assert sorted(run.at("b")["lot_id"].to_list()) == ["J000", "J001"]


def test_probabilistic_skip_takes_the_step_by_chance_else_jumps_ahead(tmp_path: Path) -> None:
    n = 2000
    model = plant(
        [
            _start(next=[{"to": "review", "prob": 0.3, "else": "ship"}]),
            location("review", seconds=1.0, capacity=n, next=[{"to": "ship"}]),
            location("ship", seconds=1.0, capacity=n),
        ],
        _routing(),
    )
    run = run_plant(tmp_path, model, orders([float(i) for i in range(n)]))
    assert run.at("review").height / n == pytest.approx(0.3, abs=0.04)
    assert run.at("ship").height == n  # every job reaches ship, reviewed or not


def test_next_edge_to_null_ends_the_job(tmp_path: Path) -> None:
    model = plant([_start(next=[{"to": None}]), location("a")], _routing())
    run = run_plant(tmp_path, model, orders([0.0]))
    assert run.at("start").height == 1 and run.at("a").height == 0


def _fork_join(join_skill: str = "op", headcount: int = 50) -> dict[str, Any]:
    return plant(
        [
            _start(next=[{"to": "fast"}, {"to": "slow"}]),
            location("fast", seconds=10.0, capacity=10, next=[{"to": "merge"}]),
            location("slow", skill="ext", seconds=1000.0, capacity=10, next=[{"to": "merge"}]),
            location("merge", seconds=5.0, capacity=10, skill=join_skill, join={"inputs": 2}),
        ],
        _routing(),
        headcount=headcount,
        extra_pools=[{"name": "vendor", "headcount": 10, "skills": ["ext"]}],
    )


def test_join_fires_once_per_job_after_both_branches(tmp_path: Path) -> None:
    run = run_plant(tmp_path, _fork_join(), orders([0.0, 3.0, 500.0]))
    merge = run.at("merge")
    assert sorted(merge["lot_id"].to_list()) == ["J000", "J001", "J002"]
    assert merge["qty"].to_list() == [1.0, 1.0, 1.0]
    slow_done = dict(zip(run.at("slow")["lot_id"], run.at("slow")["release_time"], strict=True))
    fast_done = dict(zip(run.at("fast")["lot_id"], run.at("fast")["release_time"], strict=True))
    for lot, start in zip(merge["lot_id"], merge["actual_start"], strict=True):
        assert start >= max(slow_done[lot], fast_done[lot])  # matched by job, never mixed


def test_join_waiting_holds_no_operator(tmp_path: Path) -> None:
    # One operator. Job 0's fast half waits at merge for its slow half (1000 s).
    # Job 1's fast step still gets the operator right away.
    run = run_plant(tmp_path, _fork_join(headcount=1), orders([0.0, 20.0]))
    fast = run.at("fast").filter(run.at("fast")["lot_id"] == "J001")
    assert float(fast["actual_start"][0]) < 100.0


def test_join_with_three_inputs(tmp_path: Path) -> None:
    model = plant(
        [
            _start(next=[{"to": "a"}, {"to": "b"}, {"to": "c"}]),
            location("a", seconds=1.0, next=[{"to": "merge"}]),
            location("b", seconds=2.0, next=[{"to": "merge"}]),
            location("c", seconds=3.0, next=[{"to": "merge"}]),
            location("merge", seconds=1.0, join={"inputs": 3}),
        ],
        _routing(),
    )
    run = run_plant(tmp_path, model, orders([0.0, 50.0]))
    assert sorted(run.at("merge")["lot_id"].to_list()) == ["J000", "J001"]


def test_graph_routing_mistakes_are_refused_in_plain_words(tmp_path: Path) -> None:
    model = plant(
        [
            _start(
                next=[{"to": "nowhere"}, {"to": "a", "prob": 1.5}],
                quality_gate={"branches": [{"prob": 1.0, "to": "a"}]},
            ),
            location("a", join={"inputs": 1}),
            location("b", consumes="other", join={"inputs": 2, "key": ""}),
        ],
        _routing(),
        things=("req", "job", "other"),
    )
    errors = check(tmp_path, model)
    found = paths(errors)
    assert "locations[0].next[0].to" in found
    assert "locations[0].next[1].prob" in found
    assert "locations[0].next" in found  # next and quality_gate on the same output
    assert "locations[1].join.inputs" in found
    assert "locations[2].join.key" in found


def test_next_target_must_take_the_routed_thing(tmp_path: Path) -> None:
    model = plant(
        [_start(next=[{"to": "b"}]), location("b", consumes="other")],
        _routing(),
        things=("req", "job", "other"),
    )
    errors = check(tmp_path, model)
    assert "locations[0].next[0].to" in paths(errors)
