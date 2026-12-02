"""Canvas parse and validate (TF-007 T-272, COMP-166, REQ-232, REQ-233)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from twinflow.domain.registry import DomainIssue
from twinflow.process.canvas import (
    SCHEMA_VERSION,
    Canvas,
    CanvasError,
    Range,
    check_canvas,
    load_canvas,
    parse_canvas,
)

# --- Range -----------------------------------------------------------------------------------


def test_range_from_scalar_repeats_value() -> None:
    assert Range.of(2) == Range(2.0, 2.0, 2.0)


def test_range_from_list_keeps_order() -> None:
    r = Range.of([1, 2, 4])
    assert (r.low, r.likely, r.high) == (1.0, 2.0, 4.0)


def test_range_to_json_round_trips() -> None:
    assert Range.of(0.5).to_json() == 0.5
    assert Range.of([1, 2, 4]).to_json() == [1.0, 2.0, 4.0]


def test_range_mean_is_triangular_mean() -> None:
    assert Range.of([1, 2, 6]).mean == pytest.approx(3.0)


# --- parse -----------------------------------------------------------------------------------


def test_parse_fixture_reads_every_step_and_lane(blanket: dict[str, Any]) -> None:
    canvas = parse_canvas(blanket)
    assert isinstance(canvas, Canvas)
    assert len(canvas.steps) == 19
    assert len(canvas.lanes) == 7
    assert len(canvas.levers) == 11
    assert canvas.schema_version == SCHEMA_VERSION


def test_parse_step_fields(tiny: dict[str, Any]) -> None:
    canvas = parse_canvas(tiny)
    enter = canvas.step("enter")
    assert enter.lane == "sales"
    assert enter.after == ("ask",)
    assert enter.touch == Range(0.25, 0.5, 1.0)
    assert enter.wait == Range(0.0, 1.0, 2.0)
    assert enter.work == "computer"
    assert enter.future_actor == "agent"
    pick = canvas.step("pick")
    assert pick.fpy == 0.9
    assert pick.rework == Range(0.5, 1.0, 2.0)
    assert pick.rework_to == "enter"
    assert canvas.step("bill").with_hours == {"ops": Range(0.1, 0.2, 0.3)}


def test_missing_optional_step_fields_get_canvas_defaults(tiny: dict[str, Any]) -> None:
    ask = parse_canvas(tiny).step("ask")
    assert ask.people == 1
    assert ask.share is None
    assert ask.elapsed == Range(0.0, 0.0, 0.0)
    assert ask.per_quote is False


def test_unknown_fields_are_kept_at_every_level(tiny: dict[str, Any]) -> None:
    canvas = parse_canvas(tiny)
    assert canvas.extra["custom_top"] == {"kept": True}
    assert canvas.step("enter").extra["pains"] == ["p1"]
    assert canvas.extra["client"] == "Acme"


def test_to_dict_round_trips_the_raw_canvas(blanket: dict[str, Any]) -> None:
    again = parse_canvas(parse_canvas(blanket).to_dict())
    assert again == parse_canvas(blanket)
    assert set(parse_canvas(blanket).to_dict()) == set(blanket)


def test_parse_does_not_change_the_input(tiny: dict[str, Any]) -> None:
    before = json.dumps(tiny, sort_keys=True)
    parse_canvas(tiny)
    assert json.dumps(tiny, sort_keys=True) == before


def test_unit_aliases_fill_job_fields() -> None:
    raw = {
        "process": {"id": "x", "name": "X"},
        "economics": {"units_per_month": 7, "unit_value": 50, "target_units_per_month": 9},
        "lanes": [{"id": "a", "name": "A", "rate": 10}],
        "steps": [{"id": "s", "name": "S", "lane": "a", "after": [], "touch": 1}],
    }
    econ = parse_canvas(raw).economics
    assert (econ.jobs_per_month, econ.job_value, econ.target_jobs_per_month) == (7, 50, 9)


def test_economics_defaults_match_canvas_js() -> None:
    raw = {
        "process": {"id": "x", "name": "X"},
        "lanes": [{"id": "a", "name": "A"}],
        "steps": [{"id": "s", "name": "S", "lane": "a", "after": [], "touch": 1}],
    }
    econ = parse_canvas(raw).economics
    assert econ.jobs_per_month == 1
    assert econ.contribution_pct == 1
    assert econ.hours_per_day == 8
    assert econ.workdays_per_month == 21.7


def test_internal_lanes_skip_external(tiny: dict[str, Any]) -> None:
    assert [lane.id for lane in parse_canvas(tiny).internal_lanes] == ["sales", "ops"]


def test_load_canvas_reads_a_file(tmp_path: Path, tiny: dict[str, Any]) -> None:
    path = tmp_path / "process.json"
    path.write_text(json.dumps(tiny))
    assert load_canvas(path).step("pick").lane == "ops"


def test_load_canvas_accepts_a_folder(tmp_path: Path, tiny: dict[str, Any]) -> None:
    (tmp_path / "process.json").write_text(json.dumps(tiny))
    assert load_canvas(tmp_path).process.id == "orders"


def test_parse_raises_with_issues_on_errors(tiny: dict[str, Any], edit: Any) -> None:
    bad = edit(tiny, ["steps", 1, "lane"], "nobody")
    with pytest.raises(CanvasError) as info:
        parse_canvas(bad)
    assert info.value.issues[0].path == "$.steps[1].lane"
    assert "nobody" in str(info.value)


# --- validate: one fixture per issue kind --------------------------------------------------


def _errors(issues: list[DomainIssue]) -> list[DomainIssue]:
    return [i for i in issues if i.severity == "error"]


def _one(issues: list[DomainIssue], path: str) -> DomainIssue:
    found = [i for i in issues if i.path == path]
    assert found, f"no issue at {path}: {issues}"
    return found[0]


def test_clean_canvases_have_no_errors(tiny: dict[str, Any], blanket: dict[str, Any]) -> None:
    assert _errors(check_canvas(tiny)) == []
    assert _errors(check_canvas(blanket)) == []


def test_missing_steps_is_an_error() -> None:
    issue = _one(check_canvas({"process": {"id": "x"}, "lanes": []}), "$.steps")
    assert issue.severity == "error"
    assert "steps" in issue.message


def test_duplicate_step_id(tiny: dict[str, Any], edit: Any) -> None:
    issue = _one(check_canvas(edit(tiny, ["steps", 2, "id"], "enter")), "$.steps[2].id")
    assert issue.severity == "error"
    assert "enter" in issue.message and "more than once" in issue.message


def test_duplicate_lane_id(tiny: dict[str, Any], edit: Any) -> None:
    issue = _one(check_canvas(edit(tiny, ["lanes", 2, "id"], "sales")), "$.lanes[2].id")
    assert issue.severity == "error"


def test_unknown_lane(tiny: dict[str, Any], edit: Any) -> None:
    issue = _one(check_canvas(edit(tiny, ["steps", 1, "lane"], "nobody")), "$.steps[1].lane")
    assert issue.severity == "error"
    assert issue.message == 'step "enter" is on lane "nobody", which is not in lanes'


def test_unknown_after(tiny: dict[str, Any], edit: Any) -> None:
    issue = _one(check_canvas(edit(tiny, ["steps", 1, "after"], ["ghost"])), "$.steps[1].after[0]")
    assert issue.severity == "error"
    assert "ghost" in issue.message


def test_unknown_rework_to(tiny: dict[str, Any], edit: Any) -> None:
    issue = _one(
        check_canvas(edit(tiny, ["steps", 2, "rework_to"], "ghost")), "$.steps[2].rework_to"
    )
    assert issue.severity == "error"


def test_unknown_with_lane(tiny: dict[str, Any], edit: Any) -> None:
    issue = _one(
        check_canvas(edit(tiny, ["steps", 3, "with"], {"ghost": 1})), "$.steps[3].with.ghost"
    )
    assert issue.severity == "error"


def test_after_cycle(tiny: dict[str, Any], edit: Any) -> None:
    issues = check_canvas(edit(tiny, ["steps", 1, "after"], ["bill"]))
    loops = [i for i in issues if "loop" in i.message]
    assert loops and loops[0].severity == "error"
    assert loops[0].path.startswith("$.steps[")
    assert "rework_to" in loops[0].message


def test_bad_range_order(tiny: dict[str, Any], edit: Any) -> None:
    issue = _one(check_canvas(edit(tiny, ["steps", 1, "touch"], [2, 1, 3])), "$.steps[1].touch")
    assert issue.severity == "error"
    assert "low, likely, high" in issue.message


def test_range_of_wrong_length(tiny: dict[str, Any], edit: Any) -> None:
    issue = _one(check_canvas(edit(tiny, ["steps", 1, "wait"], [1, 2])), "$.steps[1].wait")
    assert issue.severity == "error"


def test_range_not_a_number(tiny: dict[str, Any], edit: Any) -> None:
    issue = _one(check_canvas(edit(tiny, ["steps", 1, "touch"], "lots")), "$.steps[1].touch")
    assert issue.severity == "error"


def test_negative_range(tiny: dict[str, Any], edit: Any) -> None:
    issue = _one(check_canvas(edit(tiny, ["steps", 1, "wait"], -1)), "$.steps[1].wait")
    assert issue.severity == "error"
    assert "below zero" in issue.message


def test_negative_lane_number(tiny: dict[str, Any], edit: Any) -> None:
    issue = _one(check_canvas(edit(tiny, ["lanes", 1, "rate"], -5)), "$.lanes[1].rate")
    assert issue.severity == "error"


def test_negative_economics_number(tiny: dict[str, Any], edit: Any) -> None:
    issue = _one(
        check_canvas(edit(tiny, ["economics", "jobs_per_month"], -1)), "$.economics.jobs_per_month"
    )
    assert issue.severity == "error"


@pytest.mark.parametrize("field", ["fpy", "pca", "share"])
def test_step_share_outside_zero_one(tiny: dict[str, Any], edit: Any, field: str) -> None:
    issue = _one(check_canvas(edit(tiny, ["steps", 2, field], 1.5)), f"$.steps[2].{field}")
    assert issue.severity == "error"
    assert "between 0 and 1" in issue.message


def test_lane_available_outside_zero_one(tiny: dict[str, Any], edit: Any) -> None:
    issue = _one(check_canvas(edit(tiny, ["lanes", 1, "available"], 2)), "$.lanes[1].available")
    assert issue.severity == "error"


def test_win_rate_zero_is_an_error(tiny: dict[str, Any], edit: Any) -> None:
    issue = _one(check_canvas(edit(tiny, ["economics", "win_rate"], 0)), "$.economics.win_rate")
    assert issue.severity == "error"


def test_people_below_one(tiny: dict[str, Any], edit: Any) -> None:
    issue = _one(check_canvas(edit(tiny, ["steps", 1, "people"], 0)), "$.steps[1].people")
    assert issue.severity == "error"


def test_no_end_reachable_is_a_warning(tiny: dict[str, Any], edit: Any) -> None:
    # "pick" now feeds nothing that reaches the end step.
    raw = edit(tiny, ["steps", 3, "after"], ["enter"])
    issue = _one(check_canvas(raw), "$.steps[2]")
    assert issue.severity == "warning"
    assert "never reaches an end step" in issue.message


def test_no_end_step_at_all_is_a_warning(tiny: dict[str, Any], edit: Any) -> None:
    issue = _one(check_canvas(edit(tiny, ["steps", 3, "kind"], "process")), "$.steps")
    assert issue.severity == "warning"


def test_unknown_phase_is_a_warning(tiny: dict[str, Any], edit: Any) -> None:
    issue = _one(check_canvas(edit(tiny, ["steps", 1, "phase"], "ghost")), "$.steps[1].phase")
    assert issue.severity == "warning"


def test_unknown_work_kind(tiny: dict[str, Any], edit: Any) -> None:
    issue = _one(check_canvas(edit(tiny, ["steps", 1, "work"], "magic")), "$.steps[1].work")
    assert issue.severity == "error"


def test_lever_unknown_step(tiny: dict[str, Any], edit: Any) -> None:
    raw = edit(tiny, ["levers", 0, "changes"], [{"step": "ghost", "set": {"touch": 1}}])
    issue = _one(check_canvas(raw), "$.levers[0].changes[0].step")
    assert issue.severity == "error"


def test_lever_unknown_lane(tiny: dict[str, Any], edit: Any) -> None:
    raw = edit(tiny, ["levers", 0, "changes"], [{"step": "enter", "lane": "ghost"}])
    assert _one(check_canvas(raw), "$.levers[0].changes[0].lane").severity == "error"


def test_lever_unknown_remove(tiny: dict[str, Any], edit: Any) -> None:
    raw = edit(tiny, ["levers", 0, "changes"], [{"remove": "ghost"}])
    assert _one(check_canvas(raw), "$.levers[0].changes[0].remove").severity == "error"


def test_lever_bad_set_range(tiny: dict[str, Any], edit: Any) -> None:
    raw = edit(tiny, ["levers", 0, "changes"], [{"step": "enter", "set": {"touch": [3, 2, 1]}}])
    assert _one(check_canvas(raw), "$.levers[0].changes[0].set.touch").severity == "error"


def test_lever_empty_change(tiny: dict[str, Any], edit: Any) -> None:
    raw = edit(tiny, ["levers", 0, "changes"], [{"note": "nothing"}])
    assert _one(check_canvas(raw), "$.levers[0].changes[0]").severity == "error"


def test_duplicate_lever_id(tiny: dict[str, Any]) -> None:
    raw = dict(tiny, levers=[tiny["levers"][0], tiny["levers"][0]])
    assert _one(check_canvas(raw), "$.levers[1].id").severity == "error"


def test_newer_schema_version_is_an_error(tiny: dict[str, Any]) -> None:
    issue = _one(check_canvas(dict(tiny, schema_version=SCHEMA_VERSION + 1)), "$.schema_version")
    assert issue.severity == "error"


def test_every_issue_has_a_plain_message(tiny: dict[str, Any], edit: Any) -> None:
    raw = edit(tiny, ["steps", 1, "touch"], [2, 1, 3])
    for issue in check_canvas(raw):
        assert issue.path.startswith("$")
        assert issue.message and "Traceback" not in issue.message


# --- real client canvases (opt-in, read only) ----------------------------------------------

CLIENTS = Path.home() / "Library/CloudStorage/Dropbox/2. Areas/BlackArc/Clients"


@pytest.mark.client_data
def test_every_real_canvas_parses() -> None:
    if not CLIENTS.is_dir():
        pytest.skip("client canvases are not on this machine")
    paths = sorted(CLIENTS.glob("*/process-canvas/**/process.json"))
    assert paths, "no canvases found"
    failures = {}
    for path in paths:
        raw = json.loads(path.read_text())
        errors = _errors(check_canvas(raw))
        if errors:
            failures[str(path.relative_to(CLIENTS))] = [f"{e.path}: {e.message}" for e in errors]
            continue
        parse_canvas(raw)
    assert not failures, failures
