"""Resource kinds and the defaults table (TF-007 T-274, COMP-168, REQ-235..240, D-161)."""

from __future__ import annotations

from typing import Any

import pytest

from twinflow.process.canvas import Lane, Range
from twinflow.process.resources import (
    KINDS,
    Agent,
    Machine,
    Outsourced,
    Overseas,
    PartTime,
    Staff,
    System,
    check_resource,
    default_resource,
    load_resource_defaults,
    parse_resource,
    resource_to_dict,
)

LANES = {"coordinator", "cfo"}

EXAMPLES: dict[str, dict[str, Any]] = {
    "staff": {"kind": "staff", "rate": 75, "people": 3, "hours_per_week": 45, "available": 0.1},
    "part_time": {
        "kind": "part_time",
        "rate": 28,
        "people": 1,
        "hours_per_week": 20,
        "days_per_week": 3,
        "available": 1.0,
    },
    "outsourced": {
        "kind": "outsourced",
        "price_per_hour": 65,
        "turnaround": [1, 2, 4],
        "error_rate": 0.02,
        "handoff_hours": 0.25,
        "handoff_lane": "cfo",
    },
    "overseas": {
        "kind": "overseas",
        "rate": 14,
        "tz_offset_hours": 12,
        "question_rate": 0.15,
        "error_factor": 1.5,
        "handoff_hours": 0.2,
        "handoff_lane": "coordinator",
    },
    "agent": {
        "kind": "agent",
        "cost_per_run": 0.40,
        "platform_month": 300,
        "run_minutes": [1, 3, 10],
        "error_rate": 0.05,
        "exception_rate": 0.10,
        "exception_lane": "coordinator",
        "review": "human_approves",
        "review_hours": [0.05, 0.1, 0.25],
        "review_lane": "coordinator",
        "catch_rate": 0.85,
    },
    "system": {
        "kind": "system",
        "cost_per_run": 0.02,
        "platform_month": 50,
        "run_seconds": 5,
        "error_rate": 0.002,
    },
    "machine": {"kind": "machine", "rate": 45, "count": 2, "hours_per_week": 80},
}

CLASSES = {
    "staff": Staff,
    "part_time": PartTime,
    "outsourced": Outsourced,
    "overseas": Overseas,
    "agent": Agent,
    "system": System,
    "machine": Machine,
}


def test_seven_kinds() -> None:
    assert KINDS == ("staff", "part_time", "outsourced", "overseas", "agent", "system", "machine")


@pytest.mark.parametrize("kind", list(EXAMPLES))
def test_each_kind_parses_clean(kind: str) -> None:
    raw = EXAMPLES[kind]
    assert check_resource("r", raw, lane_ids=LANES) == []
    res = parse_resource("r", raw)
    assert isinstance(res, CLASSES[kind])
    assert res.id == "r"
    assert res.kind == kind


def test_staff_fields() -> None:
    res = parse_resource("engineer", EXAMPLES["staff"])
    assert isinstance(res, Staff)
    assert (res.rate, res.people, res.hours_per_week, res.available) == (75, 3, 45, 0.1)
    assert (res.speed_factor, res.error_factor) == (1.0, 1.0)


def test_part_time_days() -> None:
    res = parse_resource("pt", EXAMPLES["part_time"])
    assert isinstance(res, PartTime)
    assert res.days_per_week == 3


def test_outsourced_turnaround_is_a_range() -> None:
    res = parse_resource("bk", EXAMPLES["outsourced"])
    assert isinstance(res, Outsourced)
    assert res.turnaround == Range(1, 2, 4)
    assert res.price_per_job is None
    assert res.capacity is None


def test_agent_fields() -> None:
    res = parse_resource("a", EXAMPLES["agent"])
    assert isinstance(res, Agent)
    assert res.run_minutes == Range(1, 3, 10)
    assert res.review == "human_approves"
    assert res.review_hours == Range(0.05, 0.1, 0.25)
    assert res.review_lane == "coordinator"


def test_agent_review_hours_default_to_share_of_touch() -> None:
    raw = {k: v for k, v in EXAMPLES["agent"].items() if k != "review_hours"}
    res = parse_resource("a", raw)
    assert isinstance(res, Agent)
    assert res.review_hours is None
    assert res.review_touch_share == 0.15


def test_assumed_flag_is_kept() -> None:
    res = parse_resource("s", {**EXAMPLES["staff"], "assumed": True})
    assert res.assumed is True


def test_to_dict_round_trips() -> None:
    for kind, raw in EXAMPLES.items():
        res = parse_resource("r", raw)
        assert parse_resource("r", resource_to_dict(res)) == res, kind


# --- bad numbers give named issues ------------------------------------------------------


def _paths(issues: list[Any]) -> dict[str, str]:
    return {i.path: i.message for i in issues if i.severity == "error"}


def test_unknown_kind() -> None:
    issues = _paths(check_resource("x", {"kind": "wizard"}, path="$.resources.x"))
    assert "$.resources.x.kind" in issues
    assert "staff" in issues["$.resources.x.kind"]


def test_missing_kind() -> None:
    assert "$.resources.x.kind" in _paths(check_resource("x", {}, path="$.resources.x"))


@pytest.mark.parametrize(
    ("kind", "name", "value"),
    [
        ("staff", "rate", -1),
        ("staff", "people", -2),
        ("staff", "available", 1.5),
        ("staff", "speed_factor", 0),
        ("part_time", "days_per_week", 6),
        ("part_time", "days_per_week", 0),
        ("outsourced", "error_rate", 2),
        ("outsourced", "turnaround", [3, 2, 1]),
        ("outsourced", "capacity", 0),
        ("overseas", "question_rate", -0.1),
        ("overseas", "tz_offset_hours", 30),
        ("agent", "catch_rate", 1.2),
        ("agent", "exception_rate", 1.1),
        ("agent", "run_minutes", "fast"),
        ("agent", "concurrency", 0),
        ("agent", "review", "maybe"),
        ("system", "run_seconds", -5),
        ("machine", "count", 0),
    ],
)
def test_bad_numbers_are_named(kind: str, name: str, value: Any) -> None:
    raw = {**EXAMPLES[kind], name: value}
    issues = _paths(check_resource("r", raw, path="$.resources.r", lane_ids=LANES))
    assert f"$.resources.r.{name}" in issues
    assert name in issues[f"$.resources.r.{name}"]


def test_outsourced_needs_a_price() -> None:
    raw = {k: v for k, v in EXAMPLES["outsourced"].items() if k != "price_per_hour"}
    issues = _paths(check_resource("bk", raw, path="$.resources.bk"))
    assert "$.resources.bk.price_per_hour" in issues


def test_review_needs_a_review_lane() -> None:
    raw = {k: v for k, v in EXAMPLES["agent"].items() if k != "review_lane"}
    issues = _paths(check_resource("a", raw, path="$.resources.a", lane_ids=LANES))
    assert "$.resources.a.review_lane" in issues


def test_review_none_needs_no_lane() -> None:
    raw = {k: v for k, v in EXAMPLES["agent"].items() if k != "review_lane"}
    assert check_resource("a", {**raw, "review": "none"}, lane_ids=LANES) == []


def test_unknown_lane_in_a_resource() -> None:
    raw = {**EXAMPLES["overseas"], "handoff_lane": "ghost"}
    issues = _paths(check_resource("m", raw, path="$.resources.m", lane_ids=LANES))
    assert "$.resources.m.handoff_lane" in issues


def test_unknown_field_is_a_warning() -> None:
    issues = check_resource("s", {**EXAMPLES["staff"], "rat": 5}, path="$.resources.s")
    assert [(i.path, i.severity) for i in issues] == [("$.resources.s.rat", "warning")]


def test_parse_raises_on_errors() -> None:
    with pytest.raises(ValueError, match="rate"):
        parse_resource("s", {**EXAMPLES["staff"], "rate": -1})


# --- defaults table (D-161) -------------------------------------------------------------


def test_defaults_cover_every_kind() -> None:
    table = load_resource_defaults()
    assert set(table) == set(KINDS)
    for kind, entry in table.items():
        assert entry.source, kind


LANE = Lane(id="cfo", name="CFO", people=1, hours_per_week=45, available=0.1, rate=100)


@pytest.mark.parametrize("kind", KINDS)
def test_every_default_is_valid_and_assumed(kind: str) -> None:
    raw = default_resource(kind, LANE)
    assert raw["kind"] == kind
    assert raw["assumed"] is True
    assert [i for i in check_resource("d", raw, lane_ids={"cfo"}) if i.severity == "error"] == []


def test_staff_default_copies_the_lane() -> None:
    raw = default_resource("staff", LANE)
    assert (raw["rate"], raw["people"], raw["hours_per_week"], raw["available"]) == (
        100,
        1,
        45,
        0.1,
    )


def test_defaults_scale_from_lane_rate() -> None:
    assert default_resource("part_time", LANE)["rate"] == pytest.approx(90)
    assert default_resource("outsourced", LANE)["price_per_hour"] == pytest.approx(130)
    assert default_resource("overseas", LANE)["rate"] == pytest.approx(30)


def test_default_numbers_match_the_sdd_table() -> None:
    pt = default_resource("part_time", LANE)
    assert (pt["hours_per_week"], pt["days_per_week"]) == (20, 3)
    out = default_resource("outsourced", LANE)
    assert (out["turnaround"], out["error_rate"], out["handoff_hours"]) == ([1, 2, 5], 0.03, 0.25)
    ov = default_resource("overseas", LANE)
    assert (
        ov["tz_offset_hours"],
        ov["question_rate"],
        ov["error_factor"],
        ov["handoff_hours"],
    ) == (
        11,
        0.2,
        1.5,
        0.2,
    )
    ag = default_resource("agent", LANE)
    assert (ag["cost_per_run"], ag["platform_month"], ag["run_minutes"]) == (0.25, 200, [0.5, 2, 6])
    assert (ag["error_rate"], ag["exception_rate"], ag["catch_rate"]) == (0.06, 0.12, 0.85)
    assert (ag["review"], ag["review_touch_share"], ag["review_lane"]) == (
        "human_approves",
        0.15,
        "cfo",
    )
    sy = default_resource("system", LANE)
    assert (sy["cost_per_run"], sy["platform_month"], sy["run_seconds"], sy["error_rate"]) == (
        0.01,
        50,
        5,
        0.002,
    )


def test_handoff_and_exception_lanes_default_to_the_lane() -> None:
    assert default_resource("outsourced", LANE)["handoff_lane"] == "cfo"
    assert default_resource("overseas", LANE)["handoff_lane"] == "cfo"
    assert default_resource("agent", LANE)["exception_lane"] == "cfo"


def test_agent_default_without_a_lane_has_no_review() -> None:
    raw = default_resource("agent")
    assert raw["review"] == "none"
    assert "review_lane" not in raw
    assert check_resource("a", raw) == []
