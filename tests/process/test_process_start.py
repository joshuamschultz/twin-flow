"""Easy start: a steps table or plain answers to a canvas (TF-007 T-297, REQ-261)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from twinflow.process.canvas import check_canvas, parse_canvas
from twinflow.process.start import (
    QUESTIONS,
    StartError,
    canvas_from_answers,
    canvas_from_steps_table,
    list_guesses,
    write_new_process,
)

FIXTURES = Path(__file__).parent / "fixtures"


def _errors(canvas: dict) -> list:
    return [i for i in check_canvas(canvas) if i.severity == "error"]


def _rows(*rows: dict) -> list[dict]:
    return list(rows)


def _by_id(canvas: dict) -> dict:
    return {s["id"]: s for s in canvas["steps"]}


def test_straight_line_chains_each_step_to_the_one_before() -> None:
    rows = _rows(
        {"step": "Take order", "who": "Sales", "minutes": "10"},
        {"step": "Pack box", "who": "Warehouse", "minutes": "20"},
    )
    canvas = canvas_from_steps_table(rows, "Orders", jobs_per_month=50)
    steps = _by_id(canvas)
    assert _errors(canvas) == []
    assert steps["take-order"]["after"] == ["start"]
    assert steps["pack-box"]["after"] == ["take-order"]
    assert steps["start"]["kind"] == "start"
    assert steps["end"]["kind"] == "end"
    assert steps["end"]["after"] == ["pack-box"]
    assert steps["take-order"]["touch"] == pytest.approx(10 / 60)
    assert canvas["economics"]["jobs_per_month"] == 50
    assert canvas["process"]["id"] == "orders"


def test_fork_and_join_through_after() -> None:
    canvas = canvas_from_steps_table(FIXTURES / "steps-table.csv", "Orders", jobs_per_month=40)
    steps = _by_id(canvas)
    assert _errors(canvas) == []
    assert steps["check-credit"]["after"] == ["enter-the-order"]
    assert steps["pick-the-parts"]["after"] == ["enter-the-order"]
    assert steps["ship-it"]["after"] == ["check-credit", "pick-the-parts"]
    assert steps["send-the-bill"]["after"] == ["ship-it"]
    assert steps["end"]["after"] == ["send-the-bill"]
    parse_canvas(canvas)


def test_blank_after_on_a_fork_row_means_previous_row() -> None:
    rows = _rows(
        {"step": "A", "who": "Sales", "minutes": "1"},
        {"step": "B", "who": "Sales", "minutes": "1"},
        {"step": "C", "who": "Sales", "minutes": "1", "after": "A"},
    )
    canvas = canvas_from_steps_table(rows, "P", jobs_per_month=5)
    assert _by_id(canvas)["b"]["after"] == ["a"]
    assert sorted(_by_id(canvas)["end"]["after"]) == ["b", "c"]


def test_minutes_range_becomes_low_likely_high_hours() -> None:
    canvas = canvas_from_steps_table(FIXTURES / "steps-table.csv", "Orders", jobs_per_month=40)
    assert _by_id(canvas)["enter-the-order"]["touch"] == pytest.approx([5 / 60, 10 / 60, 30 / 60])


def test_optional_columns_land_on_the_step_and_lane() -> None:
    canvas = canvas_from_steps_table(FIXTURES / "steps-table.csv", "Orders", jobs_per_month=40)
    steps = _by_id(canvas)
    lanes = {lane["id"]: lane for lane in canvas["lanes"]}
    assert steps["enter-the-order"]["wait"] == 1
    assert steps["enter-the-order"]["fpy"] == pytest.approx(0.9)
    assert steps["check-credit"]["share"] == pytest.approx(0.3)
    assert steps["pick-the-parts"]["people"] == 2
    assert steps["ship-it"]["elapsed"] == 2
    assert lanes["sales"]["rate"] == 60


def test_customer_and_carrier_lanes_are_external() -> None:
    canvas = canvas_from_steps_table(FIXTURES / "steps-table.csv", "Orders", jobs_per_month=40)
    lanes = {lane["id"]: lane for lane in canvas["lanes"]}
    assert lanes["customer"]["external"] is True
    assert lanes["carrier"]["external"] is True
    assert not lanes["sales"].get("external")


def test_unknown_rate_is_listed_as_a_guess() -> None:
    rows = _rows({"step": "A", "who": "Sales", "minutes": "5"})
    canvas = canvas_from_steps_table(rows, "P")
    guesses = list_guesses(canvas)
    assert any("Sales" in g and "rate" in g for g in guesses)
    assert any("jobs a month" in g for g in guesses)
    assert "jobs_per_month" in canvas["economics"]["assumed"]
    lane = next(lane for lane in canvas["lanes"] if lane["id"] == "sales")
    assert "rate" not in lane
    assert lane["assumed"] is True


def test_known_rate_and_volume_are_not_guesses() -> None:
    rows = _rows({"step": "A", "who": "Sales", "minutes": "5", "rate": "50"})
    canvas = canvas_from_steps_table(rows, "P", jobs_per_month=9)
    assert not any("rate" in g for g in list_guesses(canvas))
    assert "jobs_per_month" not in canvas["economics"]["assumed"]


def test_bad_minutes_names_row_and_column() -> None:
    rows = _rows(
        {"step": "A", "who": "Sales", "minutes": "5"},
        {"step": "B", "who": "Sales", "minutes": "lots"},
    )
    with pytest.raises(StartError) as caught:
        canvas_from_steps_table(rows, "P", jobs_per_month=1)
    text = str(caught.value)
    assert "Row 3" in text and '"minutes"' in text and "lots" in text


def test_every_bad_row_is_reported_together() -> None:
    rows = _rows(
        {"step": "A", "who": "", "minutes": "5"},
        {"step": "B", "who": "Sales", "minutes": "9-5-1"},
        {"step": "C", "who": "Sales", "minutes": "1", "after": "Nope"},
        {"step": "D", "who": "Sales", "minutes": "1", "right_first_time": "150"},
    )
    with pytest.raises(StartError) as caught:
        canvas_from_steps_table(rows, "P", jobs_per_month=1)
    text = str(caught.value)
    assert 'Row 2, column "who"' in text
    assert 'Row 3, column "minutes"' in text
    assert 'Row 4, column "after"' in text and "Nope" in text
    assert 'Row 5, column "right_first_time"' in text


def test_missing_required_column_and_empty_table_are_plain_errors() -> None:
    with pytest.raises(StartError, match='column "minutes"'):
        canvas_from_steps_table(_rows({"step": "A", "who": "Sales"}), "P", jobs_per_month=1)
    with pytest.raises(StartError, match="no steps"):
        canvas_from_steps_table([], "P", jobs_per_month=1)


def test_after_must_name_an_earlier_step() -> None:
    rows = _rows(
        {"step": "A", "who": "Sales", "minutes": "1", "after": "B"},
        {"step": "B", "who": "Sales", "minutes": "1"},
    )
    with pytest.raises(StartError, match='column "after"'):
        canvas_from_steps_table(rows, "P", jobs_per_month=1)


def test_duplicate_step_names_get_distinct_ids() -> None:
    rows = _rows(
        {"step": "Check", "who": "Sales", "minutes": "1"},
        {"step": "Check", "who": "Sales", "minutes": "1"},
    )
    canvas = canvas_from_steps_table(rows, "P", jobs_per_month=1)
    assert _errors(canvas) == []
    assert {"check", "check-2"} <= set(_by_id(canvas))


def test_questions_are_plain_and_in_order() -> None:
    keys = [q["key"] for q in QUESTIONS]
    assert keys[:4] == ["name", "starts", "output", "per_month"]
    assert "steps" in keys
    assert all(q["ask"].endswith("?") or q["ask"].endswith(".") for q in QUESTIONS)
    assert all(q["example"] for q in QUESTIONS)


def _answers() -> dict:
    return {
        "name": "Fill a customer order",
        "starts": "A customer sends a purchase order",
        "output": "The order ships and the bill goes out",
        "per_month": 120,
        "steps": [
            {"step": "Enter the order", "who": "Sales", "minutes": "5-10-20", "wait_days": 1},
            {"step": "Pick the parts", "who": "Warehouse", "minutes": "30"},
        ],
    }


def test_answers_build_a_valid_canvas_with_trigger_and_output() -> None:
    canvas = canvas_from_answers(_answers())
    assert _errors(canvas) == []
    assert canvas["process"]["name"] == "Fill a customer order"
    assert canvas["process"]["trigger"] == "A customer sends a purchase order"
    assert canvas["process"]["output"] == "The order ships and the bill goes out"
    assert canvas["economics"]["jobs_per_month"] == 120
    assert _by_id(canvas)["enter-the-order"]["wait"] == 1
    parse_canvas(canvas)


def test_answers_with_bad_volume_are_a_plain_error() -> None:
    answers = _answers() | {"per_month": "many"}
    with pytest.raises(StartError, match="how many a month"):
        canvas_from_answers(answers)


def test_answers_missing_a_name_are_a_plain_error() -> None:
    answers = _answers()
    del answers["name"]
    with pytest.raises(StartError, match="name"):
        canvas_from_answers(answers)


def test_write_new_process_writes_both_files_and_refuses_overwrite(tmp_path: Path) -> None:
    canvas = canvas_from_answers(_answers())
    target = tmp_path / "orders"
    process_file, twin_file = write_new_process(target, canvas)
    assert json.loads(process_file.read_text())["process"]["id"] == "fill-a-customer-order"
    assert "canvas: process.json" in twin_file.read_text()
    before = process_file.read_text()
    with pytest.raises(FileExistsError):
        write_new_process(target, canvas)
    assert process_file.read_text() == before


def test_write_new_process_leaves_nothing_when_twin_exists(tmp_path: Path) -> None:
    (tmp_path / "twin.yaml").write_text("keep")
    with pytest.raises(FileExistsError):
        write_new_process(tmp_path, canvas_from_answers(_answers()))
    assert not (tmp_path / "process.json").exists()
    assert (tmp_path / "twin.yaml").read_text() == "keep"


def test_write_new_process_refuses_a_canvas_with_errors(tmp_path: Path) -> None:
    with pytest.raises(StartError):
        write_new_process(tmp_path, {"lanes": [], "steps": [{"id": "x"}]})
    assert not (tmp_path / "process.json").exists()
