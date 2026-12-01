"""T-279: labor-free and zero-time steps (G4), op records (G5/E1), defects (G6/E2, D-166).

- `labor_skill: null` runs a step with no operator; `seconds: 0` is a pass-through.
- Each resource row names its job (`lot_id`) and visit, so analysis prices each step per
  job from `labor_seconds` and `labor_skill`. Money stays out of the engine.
- `carry_attrs` lets named bundle attributes travel through every step.
- `defect: {rate, tag}` tags a job by chance; a quality gate `detect: {tags, catch_rate,
  route}` finds tagged jobs, clears the tag and routes them to rework; a tagged job that
  reaches a `finds_escapes: true` step or a terminal sink is recorded as an escape.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from flowkit import check, location, orders, paths, plant, run_plant


def _start(**extra: Any) -> dict[str, Any]:
    return location("start", consumes="req", seconds=1.0, capacity=5000, **extra)


def _routing() -> list[dict[str, Any]]:
    return [{"part": "job", "steps": ["start"]}]


# -- G4 -----------------------------------------------------------------------------------


def test_labor_free_step_runs_without_an_operator(tmp_path: Path) -> None:
    model = plant(
        [_start(next=[{"to": "wait"}]), location("wait", skill=None, seconds=300.0, capacity=5)],
        _routing(),
        headcount=1,
    )
    run = run_plant(tmp_path, model, orders([0.0] * 5))
    wait = run.at("wait")
    assert wait.height == 5
    # Five jobs wait side by side; a one-person crew would have run them one at a time.
    assert float((wait["actual_end"] - wait["actual_start"]).max()) == pytest.approx(300.0)
    assert float(wait["actual_end"].max()) < 400.0
    used = run.used_at("wait")
    assert used["labor_pool"].to_list() == [""] * 5
    assert used["labor_seconds"].to_list() == [0.0] * 5


def test_zero_time_step_is_a_pass_through(tmp_path: Path) -> None:
    model = plant([_start(time_model={"kind": "batch_hold", "seconds": 0})], _routing())
    assert check(tmp_path, model) == []
    run = run_plant(tmp_path, model, orders([7.0]))
    start = run.at("start")
    assert float(start["actual_start"][0]) == float(start["actual_end"][0]) == 7.0


def test_labor_skill_null_needs_no_pool_but_a_typo_still_fails(tmp_path: Path) -> None:
    ok = plant([_start(skill=None)], _routing())
    assert check(tmp_path, ok) == []
    typo = plant([_start(skill="nobody")], _routing())
    assert "locations[0].labor_skill" in paths(check(tmp_path, typo))


# -- G5 -----------------------------------------------------------------------------------


def test_resource_rows_name_the_job_and_the_visit(tmp_path: Path) -> None:
    model = plant(
        [_start(next=[{"to": "work"}]), location("work", seconds=30.0, capacity=3)],
        _routing(),
    )
    run = run_plant(tmp_path, model, orders([0.0, 1.0, 2.0]))
    used = run.used_at("work")
    assert sorted(used["lot_id"].to_list()) == ["J000", "J001", "J002"]
    assert used["visit"].to_list() == [1, 1, 1]
    assert used["labor_skill"].to_list() == ["op"] * 3
    assert used["labor_seconds"].to_list() == [30.0] * 3


def test_visit_counts_up_on_a_rework_loop(tmp_path: Path) -> None:
    work = location(
        "work",
        seconds=10.0,
        capacity=50,
        quality_gate={"branches": [{"prob": 0.5, "to": None}, {"prob": 0.5, "to": "work"}]},
    )
    model = plant([_start(next=[{"to": "work"}]), work], _routing())
    run = run_plant(tmp_path, model, orders([0.0] * 40))
    used = run.used_at("work")
    for lot in set(used["lot_id"].to_list()):
        visits = used.filter(used["lot_id"] == lot)["visit"].to_list()
        assert visits == list(range(1, len(visits) + 1))
    assert int(used["visit"].max()) > 1


# -- G6 -----------------------------------------------------------------------------------


def _defect_line(rate: float, catch_rate: float | None, **top: Any) -> dict[str, Any]:
    gate: dict[str, Any] = {"branches": [{"prob": 1.0, "to": "ship"}]}
    if catch_rate is not None:
        gate["detect"] = {"tags": ["scratch"], "catch_rate": catch_rate, "route": "fix"}
    return plant(
        [
            _start(next=[{"to": "make"}]),
            location(
                "make",
                capacity=5000,
                defect={"rate": rate, "tag": "scratch"},
                next=[{"to": "inspect"}],
            ),
            location("inspect", capacity=5000, quality_gate=gate),
            location("fix", capacity=5000, next=[{"to": "ship"}]),
            location("ship", capacity=5000, finds_escapes=False),
        ],
        _routing(),
        **top,
    )


def test_defect_tag_travels_to_later_steps(tmp_path: Path) -> None:
    run = run_plant(tmp_path, _defect_line(1.0, None), orders([0.0, 5.0]))
    assert run.used_at("inspect")["defects"].to_list() == ["scratch", "scratch"]
    assert run.used_at("ship")["defects"].to_list() == ["scratch", "scratch"]


def test_defect_rate_tags_that_share_of_jobs(tmp_path: Path) -> None:
    n = 2000
    run = run_plant(tmp_path, _defect_line(0.2, None), orders([float(i) for i in range(n)]))
    tagged = run.used_at("ship").filter(run.used_at("ship")["defects"] == "scratch").height
    assert tagged / n == pytest.approx(0.2, abs=0.03)


def test_detect_catches_tagged_jobs_clears_the_tag_and_routes_to_rework(tmp_path: Path) -> None:
    run = run_plant(tmp_path, _defect_line(1.0, 1.0), orders([0.0, 5.0, 9.0]))
    assert run.at("fix").height == 3
    assert run.used_at("inspect")["caught"].to_list() == ["scratch"] * 3
    assert run.used_at("ship")["defects"].to_list() == [""] * 3
    assert run.used_at("ship")["escape"].to_list() == [""] * 3


def test_partial_catch_rate_lets_some_escape_to_the_sink(tmp_path: Path) -> None:
    n = 2000
    run = run_plant(tmp_path, _defect_line(1.0, 0.75), orders([float(i) for i in range(n)]))
    assert run.at("fix").height / n == pytest.approx(0.75, abs=0.03)
    escapes = run.used_at("ship").filter(run.used_at("ship")["escape"] == "shipped")
    assert escapes.height / n == pytest.approx(0.25, abs=0.03)
    assert set(escapes["defects"].to_list()) == {"scratch"}


def test_untagged_job_is_never_caught_or_an_escape(tmp_path: Path) -> None:
    run = run_plant(tmp_path, _defect_line(0.0, 1.0), orders([0.0, 1.0]))
    assert run.at("fix").height == 0
    assert run.used_at("ship")["escape"].to_list() == ["", ""]


def test_a_finds_escapes_step_records_the_escape_where_it_is_found(tmp_path: Path) -> None:
    model = _defect_line(1.0, 0.0)
    model["locations"][4]["finds_escapes"] = True
    model["locations"][4]["next"] = [{"to": "customer"}]
    model["locations"].append(location("customer", capacity=5000))
    model["machines"].append({"name": "customer_m"})
    run = run_plant(tmp_path, model, orders([0.0]))
    assert run.used_at("ship")["escape"].to_list() == ["found"]
    assert run.used_at("customer")["escape"].to_list() == ["shipped"]


def test_carry_attrs_lets_a_declared_attribute_travel(tmp_path: Path) -> None:
    # `due_date` always travels; a declared name joins it. The check is that the key is
    # accepted and the run is unchanged for a job that never sets it.
    model = _defect_line(1.0, None, carry_attrs=["won"])
    assert check(tmp_path, model) == []
    run = run_plant(tmp_path, model, orders([0.0]))
    assert run.at("ship").height == 1


def test_defect_and_detect_mistakes_are_refused_in_plain_words(tmp_path: Path) -> None:
    model = plant(
        [
            _start(
                defect={"rate": 1.5, "tag": ""},
                quality_gate={
                    "branches": [{"prob": 1.0, "to": None}],
                    "detect": {"tags": [], "catch_rate": -0.1, "route": "nowhere"},
                },
                finds_escapes="yes",
            )
        ],
        _routing(),
        carry_attrs="won",
    )
    found = paths(check(tmp_path, model))
    for path in (
        "locations[0].defect.rate",
        "locations[0].defect.tag",
        "locations[0].quality_gate.detect.tags",
        "locations[0].quality_gate.detect.catch_rate",
        "locations[0].quality_gate.detect.route",
        "locations[0].finds_escapes",
        "carry_attrs",
    ):
        assert path in found, path


def test_transform_carries_declared_attrs_and_unions_defect_tags() -> None:
    from typing import cast

    from twinflow.primitives.bundle import Bundle
    from twinflow.primitives.part import PartTypeRegistry
    from twinflow.primitives.transform import OutputSpec, Transform, TransformSpec

    registry = cast(PartTypeRegistry, None)
    output = OutputSpec(thing="job", uom="job", qty=lambda inputs: 1.0)
    inputs = [
        Bundle(1.0, "job", "job", {"won": True, "defects": "scratch"}),
        Bundle(1.0, "job", "job", {"defects": "dent"}),
    ]
    carried = Transform(TransformSpec(outputs=[output], carry=("won", "defects"))).apply(
        inputs, registry
    )
    assert carried[0].attrs["won"] is True
    assert carried[0].attrs["defects"] == "dent,scratch"
    plain = Transform(TransformSpec(outputs=[output])).apply(inputs, registry)
    assert "won" not in plain[0].attrs and "defects" not in plain[0].attrs
