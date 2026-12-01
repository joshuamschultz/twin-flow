"""Canvas lever change ops (TF-007 T-273, COMP-167, D-158).

Expected values for the blanket-order levers come from running the canvas viewer's own
`scenario()` (client-os process-canvas templates/process.js) on the fixture.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from twinflow.process.canvas import Canvas, Range, check_canvas, parse_canvas
from twinflow.process.levers import (
    actor_assignments,
    apply_change,
    apply_levers,
    normalize_actor,
)


def _canvas(raw: dict[str, Any]) -> Canvas:
    return parse_canvas(raw)


def _shape(canvas: Canvas) -> list[tuple[str, str, str]]:
    return [(s.id, s.lane, ",".join(s.after)) for s in canvas.steps]


# --- single ops on the tiny canvas --------------------------------------------------------


def test_set_changes_a_step_field(tiny: dict[str, Any]) -> None:
    out = apply_change(_canvas(tiny), {"step": "enter", "set": {"touch": [0.1, 0.2, 0.3]}})
    assert out.canvas.step("enter").touch == Range(0.1, 0.2, 0.3)


def test_set_keeps_other_fields(tiny: dict[str, Any]) -> None:
    out = apply_change(_canvas(tiny), {"step": "enter", "set": {"touch": 0.1}})
    assert out.canvas.step("enter").wait == Range(0, 1, 2)
    assert out.canvas.step("enter").extra["pains"] == ["p1"]


def test_set_unknown_field_lands_in_extra(tiny: dict[str, Any]) -> None:
    out = apply_change(_canvas(tiny), {"step": "enter", "set": {"signal": "a form"}})
    assert out.canvas.step("enter").extra["signal"] == "a form"


def test_lane_moves_a_step(tiny: dict[str, Any]) -> None:
    out = apply_change(_canvas(tiny), {"step": "bill", "lane": "ops"})
    assert out.canvas.step("bill").lane == "ops"


def test_after_rewires_and_drops_missing_steps(tiny: dict[str, Any]) -> None:
    canvas = _canvas(tiny)
    canvas = apply_change(canvas, {"remove": "pick"}).canvas
    out = apply_change(canvas, {"step": "bill", "after": ["ask", "pick"]})
    assert out.canvas.step("bill").after == ("ask",)


def test_remove_relinks_successors(tiny: dict[str, Any]) -> None:
    out = apply_change(_canvas(tiny), {"remove": "pick"})
    assert "pick" not in out.canvas.step_ids
    assert out.canvas.step("bill").after == ("enter",)
    assert out.removed == "pick"


def test_remove_clears_rework_to_that_names_it(tiny: dict[str, Any]) -> None:
    out = apply_change(_canvas(tiny), {"remove": "enter"})
    assert out.canvas.step("pick").rework_to is None
    assert out.canvas.step("pick").after == ("ask",)


def test_remove_dedupes_inherited_after() -> None:
    raw = {
        "process": {"id": "x", "name": "X"},
        "lanes": [{"id": "a", "name": "A", "rate": 1}],
        "steps": [
            {"id": "s1", "name": "1", "lane": "a", "after": [], "touch": 1},
            {"id": "s2", "name": "2", "lane": "a", "after": ["s1"], "touch": 1},
            {"id": "s3", "name": "3", "lane": "a", "after": ["s1", "s2"], "touch": 1},
        ],
    }
    out = apply_change(parse_canvas(raw), {"remove": "s2"})
    assert out.canvas.step("s3").after == ("s1",)


def test_op_on_a_removed_step_is_skipped(tiny: dict[str, Any]) -> None:
    canvas = apply_change(_canvas(tiny), {"remove": "pick"}).canvas
    out = apply_change(canvas, {"step": "pick", "set": {"touch": 9}})
    assert out.canvas == canvas
    assert out.removed is None


def test_economics_op(tiny: dict[str, Any]) -> None:
    out = apply_change(_canvas(tiny), {"economics": {"jobs_per_month": 35, "win_rate": 0.4}})
    assert out.canvas.economics.jobs_per_month == 35
    assert out.canvas.economics.win_rate == 0.4
    assert out.canvas.economics.job_value == 1000


def test_ops_are_pure(tiny: dict[str, Any]) -> None:
    canvas = _canvas(tiny)
    before = json.dumps(canvas.to_dict(), sort_keys=True)
    apply_change(canvas, {"remove": "pick"})
    apply_change(canvas, {"step": "enter", "set": {"touch": 3}})
    assert json.dumps(canvas.to_dict(), sort_keys=True) == before


# --- set.actor (D-158) --------------------------------------------------------------------


def test_set_actor_is_kept_on_the_step(tiny: dict[str, Any]) -> None:
    out = apply_levers(_canvas(tiny), ["L1"])
    assert out.canvas.step("enter").actor == "agent"
    assert out.canvas.step("enter").touch == Range(0.1, 0.1, 0.1)


def test_actor_assignments_lists_steps_with_an_actor(tiny: dict[str, Any]) -> None:
    out = apply_levers(_canvas(tiny), ["L1"])
    assert actor_assignments(out.canvas) == {"enter": "agent"}
    assert actor_assignments(_canvas(tiny)) == {}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("agent", "agent"),
        ("human", "human"),
        ("human approves agent", "human_approves_agent"),
        ("human-approves-agent", "human_approves_agent"),
        ("Human Approves Agent", "human_approves_agent"),
        (None, None),
        ("robot", None),
    ],
)
def test_normalize_actor(text: str | None, expected: str | None) -> None:
    assert normalize_actor(text) == expected


# --- levers match the canvas viewer -------------------------------------------------------

BASE_TAIL = [
    ("sew", "maker", "po"),
    ("shipdirect", "carrier", "sew"),
    ("toshield", "carrier", "sew"),
    ("qc", "coordinator", "toshield"),
    ("shipout", "coordinator", "qc"),
    ("received", "customer", "shipdirect,shipout"),
]


def test_lever_l7_removes_tell_like_the_viewer(blanket: dict[str, Any]) -> None:
    out = apply_levers(_canvas(blanket), ["L7"])
    assert out.removed == {"tell": "L7"}
    assert out.canvas.step("invoice").after == ("decide",)
    assert out.canvas.step("post").touch == Range(0.05, 0.05, 0.05)
    assert out.canvas.step("label").touch == Range(0.05, 0.1, 0.25)
    assert _shape(out.canvas)[-6:] == BASE_TAIL


def test_lever_l10_matches_the_viewer(blanket: dict[str, Any]) -> None:
    out = apply_levers(_canvas(blanket), ["L10"])
    assert out.removed == {"toshield": "L10", "shipout": "L10"}
    assert _shape(out.canvas)[-4:] == [
        ("sew", "maker", "po"),
        ("shipdirect", "carrier", "qc"),
        ("qc", "coordinator", "sew"),
        ("received", "customer", "shipdirect,qc"),
    ]
    assert out.canvas.step("qc").touch == Range(0.1, 0.2, 0.4)
    assert out.canvas.step("qc").share == 1
    assert out.canvas.step("shipdirect").share == 1


def test_lever_l11_matches_the_viewer(blanket: dict[str, Any]) -> None:
    out = apply_levers(_canvas(blanket), ["L11"])
    assert out.removed == {"toshield": "L11"}
    sew = out.canvas.step("sew")
    assert (sew.lane, sew.touch, sew.people) == ("sewing", Range(1.5, 3, 6), 1)
    assert sew.name.startswith("Sew the blanket")
    assert out.canvas.step("makerq").touch == Range(0.05, 0.1, 0.25)
    assert out.canvas.step("po").touch == Range(0.1, 0.2, 0.5)
    assert out.canvas.step("qc").after == ("sew",)
    assert out.canvas.step("qc").share == 0.9
    assert out.canvas.step("shipdirect").share == 0.1
    assert out.canvas.economics.contribution_pct == 0.45


def test_three_levers_together_match_the_viewer(blanket: dict[str, Any]) -> None:
    out = apply_levers(_canvas(blanket), ["L11", "L7", "L10"])  # canvas order applies
    assert out.removed == {"tell": "L7", "toshield": "L10", "shipout": "L10"}
    assert _shape(out.canvas)[6:] == [
        ("decide", "customer", "followup"),
        ("invoice", "cfo", "decide"),
        ("pay", "customer", "invoice"),
        ("post", "cfo", "pay"),
        ("label", "cfo", "post"),
        ("po", "cfo", "label"),
        ("sew", "sewing", "po"),
        ("shipdirect", "carrier", "qc"),
        ("qc", "coordinator", "sew"),
        ("received", "customer", "shipdirect,qc"),
    ]
    qc = out.canvas.step("qc")
    assert (qc.touch, qc.share) == (Range(0.1, 0.2, 0.4), 0.9)
    assert out.canvas.step("shipdirect").share == 0.1
    assert out.canvas.step("post").touch == Range(0.05, 0.05, 0.05)
    assert out.canvas.economics.contribution_pct == 0.45


def test_no_levers_is_the_canvas(blanket: dict[str, Any]) -> None:
    canvas = _canvas(blanket)
    out = apply_levers(canvas, [])
    assert out.canvas == canvas
    assert out.removed == {}


def test_unknown_lever_id_is_a_plain_error(blanket: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match='no lever "L99"'):
        apply_levers(_canvas(blanket), ["L99"])


CLIENTS = Path.home() / "Library/CloudStorage/Dropbox/2. Areas/BlackArc/Clients"


@pytest.mark.client_data
def test_every_real_canvas_takes_all_its_levers() -> None:
    if not CLIENTS.is_dir():
        pytest.skip("client canvases are not on this machine")
    paths = sorted(CLIENTS.glob("*/process-canvas/**/process.json"))
    assert paths
    for path in paths:
        canvas = parse_canvas(json.loads(path.read_text()))
        out = apply_levers(canvas, [lever.id for lever in canvas.levers])
        errors = [
            i for i in check_canvas({**out.canvas.to_dict(), "levers": []}) if i.severity == "error"
        ]
        assert not errors, (path.parent.name, errors)
