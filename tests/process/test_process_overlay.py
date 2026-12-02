"""twin.yaml overlay: resources, assignments, scenarios, init (TF-007 T-275, COMP-169, REQ-234)."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from twinflow.domain.registry import DomainIssue
from twinflow.model.loader import parse_document
from twinflow.process.canvas import Canvas, parse_canvas
from twinflow.process.overlay import (
    Overlay,
    OverlayError,
    check_overlay,
    init_overlay,
    load_overlay,
    parse_overlay,
    resolve_assignments,
    scenario_canvas,
    write_overlay,
)
from twinflow.process.resources import Agent, Staff, System


@pytest.fixture
def canvas(tiny: dict[str, Any]) -> Canvas:
    return parse_canvas(tiny)


def _overlay(**extra: Any) -> dict[str, Any]:
    raw: dict[str, Any] = {
        "canvas": "process.json",
        "resources": {
            "bot": {"kind": "agent", "review": "none"},
            "qb": {"kind": "system"},
        },
        "scenarios": [{"id": "today"}],
    }
    raw.update(extra)
    return raw


def _with_scenario(assign: dict[str, str], **more: Any) -> dict[str, Any]:
    return _overlay(scenarios=[{"id": "today"}, {"id": "s", "assign": assign, **more}])


def _at(issues: list[DomainIssue], path: str) -> DomainIssue:
    found = [i for i in issues if i.path == path]
    assert found, f"no issue at {path}: {issues}"
    return found[0]


def _errors(issues: list[DomainIssue]) -> list[DomainIssue]:
    return [i for i in issues if i.severity == "error"]


# --- init ---------------------------------------------------------------------------------


def test_init_makes_a_resource_per_internal_lane(canvas: Canvas) -> None:
    data = init_overlay(canvas)
    assert data["canvas"] == "process.json"
    assert data["resources"]["sales"] == {
        "kind": "staff",
        "rate": 60,
        "people": 2,
        "hours_per_week": 40,
        "available": 0.5,
    }
    assert "customer" not in data["resources"]
    assert list(data["resources"])[:2] == ["sales", "ops"]


def test_init_makes_one_scenario_per_lever_and_today(canvas: Canvas) -> None:
    ids = [s["id"] for s in init_overlay(canvas)["scenarios"]]
    assert ids == ["today", "L1", "agents-per-canvas"]


def test_init_maps_lever_actor_to_an_assignment(canvas: Canvas) -> None:
    lever = init_overlay(canvas)["scenarios"][1]
    assert lever["lever"] == "L1"
    assert lever["name"] == "Form for orders"
    assert lever["assign"] == {"enter": "agent"}


def test_init_agents_per_canvas_from_future_actor(canvas: Canvas) -> None:
    data = init_overlay(canvas)
    agents = data["scenarios"][2]
    assert agents["assign"] == {"enter": "agent", "bill": "agent-approved-sales"}
    plain = data["resources"]["agent"]
    assert (plain["kind"], plain["review"], plain["assumed"]) == ("agent", "none", True)
    approved = data["resources"]["agent-approved-sales"]
    assert approved["review"] == "human_approves"
    assert approved["review_lane"] == "sales"
    assert approved["assumed"] is True


def test_init_skips_hands_and_external_steps(tiny: dict[str, Any], edit: Any) -> None:
    raw = edit(tiny, ["steps", 2, "future_actor"], "agent")  # pick is hands work
    raw = edit(raw, ["steps", 0, "future_actor"], "agent")  # ask is the customer
    agents = init_overlay(parse_canvas(raw))["scenarios"][2]
    assert "pick" not in agents["assign"]
    assert "ask" not in agents["assign"]
    assert "pick" in agents["note"] and "ask" in agents["note"]


def test_init_overlay_checks_clean(canvas: Canvas) -> None:
    issues = check_overlay(init_overlay(canvas), canvas)
    assert _errors(issues) == []
    # bill is mixed work, so giving it to an agent is a warning (D-162)
    assert _at(issues, "$.scenarios[2].assign.bill").severity == "warning"


def test_init_on_the_fixture(blanket: dict[str, Any]) -> None:
    canvas = parse_canvas(blanket)
    data = init_overlay(canvas)
    assert list(data["resources"]) == ["engineer", "cfo", "coordinator", "sewing"]
    assert len(data["scenarios"]) == 1 + 11
    assert _errors(check_overlay(data, canvas)) == []


def test_init_with_no_levers_or_actors(tiny: dict[str, Any]) -> None:
    raw = copy.deepcopy(tiny)
    raw["levers"] = []
    for step in raw["steps"]:
        step.pop("future_actor", None)
    data = init_overlay(parse_canvas(raw))
    assert [s["id"] for s in data["scenarios"]] == ["today"]
    assert list(data["resources"]) == ["sales", "ops"]


def test_init_defaults_are_marked_assumed(canvas: Canvas) -> None:
    for rid, res in init_overlay(canvas)["resources"].items():
        if res["kind"] != "staff":
            assert res["assumed"] is True, rid


# --- write --------------------------------------------------------------------------------


def test_write_overlay_round_trips_with_comments(tmp_path: Path, canvas: Canvas) -> None:
    data = init_overlay(canvas)
    path = write_overlay(tmp_path / "twin.yaml", data)
    text = path.read_text()
    assert text.startswith("#")
    assert "# Who does the work" in text
    assert "assumed" in text
    assert yaml.safe_load(text) == data


def test_write_overlay_quotes_tricky_text(tmp_path: Path, canvas: Canvas) -> None:
    data = init_overlay(canvas)
    data["assign"] = {"lane:ops": "qb", "1": "yes"}
    data["scenarios"].append(
        {
            "id": "x",
            "name": 'Quote: "fast", #1 - yes, no',
            "note": "on",
            "economics": {"win_rate": 0.5},
        }
    )
    data["extra_key"] = {"kept": [1, "two"]}
    path = write_overlay(tmp_path / "twin.yaml", data)
    assert parse_document(path.read_bytes()) == data


def test_write_overlay_will_not_overwrite(tmp_path: Path, canvas: Canvas) -> None:
    path = tmp_path / "twin.yaml"
    path.write_text("keep: me\n")
    with pytest.raises(FileExistsError):
        write_overlay(path, init_overlay(canvas))
    assert path.read_text() == "keep: me\n"
    write_overlay(path, init_overlay(canvas), overwrite=True)
    assert "resources" in yaml.safe_load(path.read_text())


def test_write_overlay_refuses_the_canvas_file(tmp_path: Path, canvas: Canvas) -> None:
    with pytest.raises(ValueError, match="canvas"):
        write_overlay(tmp_path / "process.json", init_overlay(canvas), overwrite=True)


# --- parse and load -----------------------------------------------------------------------


def test_parse_overlay_builds_resources_and_scenarios(canvas: Canvas) -> None:
    overlay = parse_overlay(init_overlay(canvas), canvas)
    assert isinstance(overlay, Overlay)
    assert (overlay.seed, overlay.replications, overlay.horizon_days) == (7, 30, 130)
    assert (overlay.warmup_days, overlay.escape_cost) == (20, 250)
    assert isinstance(overlay.resources["agent"], Agent)
    assert overlay.scenario("L1").levers == ("L1",)


def test_lane_resource_override_keeps_lane_numbers(canvas: Canvas) -> None:
    overlay = parse_overlay(_overlay(resources={"ops": {"kind": "staff", "people": 3}}), canvas)
    ops = overlay.resources["ops"]
    assert isinstance(ops, Staff)
    assert (ops.people, ops.rate, ops.hours_per_week) == (3, 40, 40)


def test_lanes_without_an_overlay_entry_get_staff(canvas: Canvas) -> None:
    overlay = parse_overlay(_overlay(), canvas)
    sales = overlay.resources["sales"]
    assert isinstance(sales, Staff)
    assert (sales.rate, sales.available) == (60, 0.5)


def test_today_is_always_there(canvas: Canvas) -> None:
    overlay = parse_overlay(_overlay(scenarios=[{"id": "s", "assign": {"enter": "qb"}}]), canvas)
    assert overlay.scenario("today").assign == {}
    assert [s.id for s in overlay.scenarios] == ["today", "s"]


def test_lever_and_levers_combine(canvas: Canvas) -> None:
    raw = _overlay(scenarios=[{"id": "s", "lever": "L1", "levers": ["L1"]}])
    assert parse_overlay(raw, canvas).scenario("s").levers == ("L1",)


def test_parse_raises_on_errors(canvas: Canvas) -> None:
    with pytest.raises(OverlayError) as info:
        parse_overlay(_with_scenario({"pick": "bot"}), canvas)
    assert info.value.issues[0].path == "$.scenarios[1].assign.pick"


def test_load_overlay_reads_the_canvas_next_to_it(tmp_path: Path, tiny: dict[str, Any]) -> None:
    (tmp_path / "process.json").write_text(json.dumps(tiny))
    write_overlay(tmp_path / "twin.yaml", init_overlay(parse_canvas(tiny)))
    canvas, overlay = load_overlay(tmp_path / "twin.yaml")
    assert canvas.process.id == "orders"
    assert overlay.scenario("agents-per-canvas").assign["enter"] == "agent"


# --- assignment rules ---------------------------------------------------------------------


def test_today_puts_every_step_on_its_lane(canvas: Canvas) -> None:
    overlay = parse_overlay(_overlay(), canvas)
    assigned, issues = resolve_assignments(canvas, overlay, "today")
    assert assigned == {"ask": None, "enter": "sales", "pick": "ops", "bill": "sales"}
    assert issues == []


def test_step_key_beats_lane_key(canvas: Canvas) -> None:
    overlay = parse_overlay(_with_scenario({"enter": "sales", "lane:sales": "qb"}), canvas)
    assigned, _ = resolve_assignments(canvas, overlay, "s")
    assert assigned["enter"] == "sales"
    assert assigned["bill"] == "qb"


def test_scenario_assign_layers_on_the_global_assign(canvas: Canvas) -> None:
    raw = _with_scenario({"enter": "qb"})
    raw["assign"] = {"enter": "bot", "bill": "qb"}
    overlay = parse_overlay(raw, canvas)
    assert resolve_assignments(canvas, overlay, "today")[0]["enter"] == "bot"
    assigned, _ = resolve_assignments(canvas, overlay, "s")
    assert (assigned["enter"], assigned["bill"]) == ("qb", "qb")


def test_hands_step_to_agent_is_an_error(canvas: Canvas) -> None:
    issue = _at(
        check_overlay(_with_scenario({"pick": "bot"}), canvas), "$.scenarios[1].assign.pick"
    )
    assert issue.severity == "error"
    assert "hands" in issue.message


def test_hands_step_via_lane_key_is_an_error(canvas: Canvas) -> None:
    issues = check_overlay(_with_scenario({"lane:ops": "bot"}), canvas)
    issue = _at(issues, "$.scenarios[1].assign.lane:ops")
    assert issue.severity == "error"
    assert "pick" in issue.message


def test_mixed_step_to_agent_is_a_warning(canvas: Canvas) -> None:
    issue = _at(
        check_overlay(_with_scenario({"bill": "bot"}), canvas), "$.scenarios[1].assign.bill"
    )
    assert issue.severity == "warning"


def test_hands_step_to_system_is_allowed(canvas: Canvas) -> None:
    assert _errors(check_overlay(_with_scenario({"pick": "qb"}), canvas)) == []


def test_external_step_cannot_be_reassigned(canvas: Canvas) -> None:
    issue = _at(check_overlay(_with_scenario({"ask": "qb"}), canvas), "$.scenarios[1].assign.ask")
    assert issue.severity == "error"
    assert "customer" in issue.message


def test_external_lane_key_is_an_error(canvas: Canvas) -> None:
    issues = check_overlay(_with_scenario({"lane:customer": "qb"}), canvas)
    assert _at(issues, "$.scenarios[1].assign.lane:customer").severity == "error"


def test_unknown_resource_step_and_lane(canvas: Canvas) -> None:
    issues = check_overlay(
        _with_scenario({"enter": "ghost", "nostep": "qb", "lane:nolane": "qb"}), canvas
    )
    assert "ghost" in _at(issues, "$.scenarios[1].assign.enter").message
    assert _at(issues, "$.scenarios[1].assign.nostep").severity == "error"
    assert _at(issues, "$.scenarios[1].assign.lane:nolane").severity == "error"


def test_global_assign_issues_use_the_assign_path(canvas: Canvas) -> None:
    issues = check_overlay(_overlay(assign={"pick": "bot"}), canvas)
    assert _at(issues, "$.assign.pick").severity == "error"


def test_lever_lane_move_moves_the_base_assignment(tiny: dict[str, Any], edit: Any) -> None:
    raw = edit(tiny, ["levers", 0, "changes"], [{"step": "bill", "lane": "ops"}])
    canvas = parse_canvas(raw)
    overlay = parse_overlay(_overlay(scenarios=[{"id": "s", "lever": "L1"}]), canvas)
    assert resolve_assignments(canvas, overlay, "s")[0]["bill"] == "ops"


def test_assigning_a_removed_step_is_a_warning(tiny: dict[str, Any], edit: Any) -> None:
    raw = edit(tiny, ["levers", 0, "changes"], [{"remove": "pick"}])
    canvas = parse_canvas(raw)
    data = _overlay(scenarios=[{"id": "s", "lever": "L1", "assign": {"pick": "qb"}}])
    issue = _at(check_overlay(data, canvas), "$.scenarios[0].assign.pick")
    assert issue.severity == "warning"
    assert "pick" not in resolve_assignments(canvas, parse_overlay(data, canvas), "s")[0]


# --- other overlay checks -----------------------------------------------------------------


def test_bad_resource_is_reported_under_resources(canvas: Canvas) -> None:
    raw = _overlay(resources={"bot": {"kind": "agent", "error_rate": 3}})
    assert _at(check_overlay(raw, canvas), "$.resources.bot.error_rate").severity == "error"


def test_resource_lane_must_be_internal(canvas: Canvas) -> None:
    raw = _overlay(resources={"bot": {"kind": "agent", "exception_lane": "customer"}})
    assert _at(check_overlay(raw, canvas), "$.resources.bot.exception_lane").severity == "error"


def test_unknown_lever_in_a_scenario(canvas: Canvas) -> None:
    raw = _overlay(scenarios=[{"id": "s", "lever": "L9"}])
    assert _at(check_overlay(raw, canvas), "$.scenarios[0].lever").severity == "error"


def test_duplicate_scenario_id(canvas: Canvas) -> None:
    raw = _overlay(scenarios=[{"id": "s"}, {"id": "s"}])
    assert _at(check_overlay(raw, canvas), "$.scenarios[1].id").severity == "error"


def test_scenario_without_id(canvas: Canvas) -> None:
    raw = _overlay(scenarios=[{"assign": {}}])
    assert _at(check_overlay(raw, canvas), "$.scenarios[0].id").severity == "error"


@pytest.mark.parametrize(
    ("name", "value"),
    [("replications", 0), ("seed", -1), ("horizon_days", 0), ("warmup_days", -1)],
)
def test_bad_run_numbers(canvas: Canvas, name: str, value: Any) -> None:
    raw = _overlay(**{name: value})
    assert _at(check_overlay(raw, canvas), f"$.{name}").severity == "error"


def test_bad_scenario_economics(canvas: Canvas) -> None:
    raw = _overlay(scenarios=[{"id": "s", "economics": {"win_rate": 2, "jobs": 5}}])
    issues = check_overlay(raw, canvas)
    assert _at(issues, "$.scenarios[0].economics.win_rate").severity == "error"
    assert _at(issues, "$.scenarios[0].economics.jobs").severity == "error"


def test_unknown_top_key_is_a_warning(canvas: Canvas) -> None:
    assert _at(check_overlay(_overlay(replicates=5), canvas), "$.replicates").severity == "warning"


def test_scenario_canvas_applies_levers_and_economics(canvas: Canvas) -> None:
    raw = _overlay(scenarios=[{"id": "s", "lever": "L1", "economics": {"jobs_per_month": 60}}])
    overlay = parse_overlay(raw, canvas)
    out = scenario_canvas(canvas, overlay.scenario("s"))
    assert out.economics.jobs_per_month == 60
    assert out.step("enter").touch.likely == 0.1
    assert canvas.economics.jobs_per_month == 20


def test_overlay_resource_types(canvas: Canvas) -> None:
    overlay = parse_overlay(_overlay(), canvas)
    assert isinstance(overlay.resources["qb"], System)


CLIENTS = Path.home() / "Library/CloudStorage/Dropbox/2. Areas/BlackArc/Clients"


@pytest.mark.client_data
def test_init_on_every_real_canvas_checks_clean(tmp_path: Path) -> None:
    if not CLIENTS.is_dir():
        pytest.skip("client canvases are not on this machine")
    paths = sorted(CLIENTS.glob("*/process-canvas/**/process.json"))
    assert paths
    for n, path in enumerate(paths):
        canvas = parse_canvas(json.loads(path.read_text()))
        data = init_overlay(canvas)
        assert _errors(check_overlay(data, canvas)) == [], path.parent.name
        written = write_overlay(tmp_path / f"twin-{n}.yaml", data)  # tmp only, never Dropbox
        assert yaml.safe_load(written.read_text()) == data
