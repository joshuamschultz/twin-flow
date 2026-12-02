"""What-ifs in process words (TF-007 T-302, REQ-265, D-178)."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from tests.process.conftest import fixture_canvas

from twinflow.process.canvas import parse_canvas
from twinflow.process.overlay import parse_overlay
from twinflow.process.simulate import simulate
from twinflow.process.state import ProjectError
from twinflow.process.whatif import apply_whatifs, load_whatif, load_whatifs, stacked

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def config() -> tuple:
    canvas = parse_canvas(fixture_canvas())
    overlay = parse_overlay(
        {"resources": {"bot": {"kind": "agent", "review": "none", "error_rate": 0.05}}}, canvas
    )
    return canvas, overlay


def _file(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(text)
    return path


def test_process_words_change_copies_only(tmp_path: Path, config: tuple) -> None:
    canvas, overlay = config
    w = load_whatif(
        _file(
            tmp_path,
            "busy-month.yaml",
            "label: Busy month\nchanges:\n"
            "  steps[invoice].fpy: 0.8\n  steps[quote].touch: [1, 2, 3]\n"
            "  resources[bot].error_rate: 0.2\n  lanes[engineer].people: 5\n"
            "  volume_x: 1.5\n  rush: [BO-2]\n"
            "  out: [{lane: cfo, from: 2026-12-08, to: 2026-12-09}]\n",
        )
    )
    assert w.label == "Busy month" and w.kind == "mixed"
    before = (copy.deepcopy(canvas.to_dict()), overlay)
    done = apply_whatifs(canvas, overlay, [w])
    assert canvas.to_dict() == before[0] and overlay == before[1]
    assert done.canvas.step("invoice").fpy == 0.8
    assert done.canvas.step("quote").touch.high == 3
    assert done.overlay.resources["bot"].error_rate == 0.2
    assert done.overlay.resources["engineer"].people == 5
    assert done.volume_x == 1.5 and done.rush == {"BO-2": 1}
    assert done.absences[0].who == "cfo"
    assert {c["path"] for c in done.changes} >= {"steps[invoice].fpy", "volume_x"}
    fpy = next(c for c in done.changes if c["path"] == "steps[invoice].fpy")
    assert fpy["to"] == "0.8"


def test_stacking_applies_in_order(tmp_path: Path, config: tuple) -> None:
    canvas, overlay = config
    a = load_whatif(_file(tmp_path, "a.yaml", "lanes[cfo].people: 2\n"))
    b = load_whatif(_file(tmp_path, "b.yaml", "lanes[cfo].people: 3\n"))
    assert a.kind == "labor"
    assert apply_whatifs(canvas, overlay, [a, b]).overlay.resources["cfo"].people == 3
    both = stacked([b, a])
    assert both is not None and both.id == "b+a"
    assert apply_whatifs(canvas, overlay, [both]).overlay.resources["cfo"].people == 2


@pytest.mark.parametrize(
    ("text", "fix"),
    [
        ("steps[invoise].fpy: 0.8\n", '"invoice"'),
        ("lanes[cf0].people: 2\n", '"cfo"'),
        ("resources[bott].error_rate: 0.1\n", '"bot"'),
        ("stepz[invoice].fpy: 0.8\n", "steps"),
        ("steps[invoice].fpy: 1.5\n", ""),
    ],
)
def test_unknown_paths_and_bad_values_say_so(
    tmp_path: Path, config: tuple, text: str, fix: str
) -> None:
    canvas, overlay = config
    w = load_whatif(_file(tmp_path, "bad.yaml", text))
    with pytest.raises(ProjectError) as err:
        apply_whatifs(canvas, overlay, [w])
    issue = err.value.issues[0]
    assert issue["file"] == "bad.yaml" and issue["path"]
    assert fix in issue["fix"] + issue["words"]


def test_plant_sweep_json_still_loads() -> None:
    found = load_whatifs(ROOT / "examples/foundry/sweep.json")
    assert len(found) == 4
    assert found[0].changes[0].path == "locations[melt_a].capacity"
    assert json.loads((ROOT / "examples/foundry/sweep.json").read_text())


def test_engine_path_changes_the_compiled_model(tmp_path: Path, config: tuple) -> None:
    canvas, overlay = config
    w = load_whatif(_file(tmp_path, "slow.yaml", "locations[invoice.work].capacity: 1\n"))
    done = apply_whatifs(canvas, overlay, [w])
    run = simulate(
        done.canvas, done.overlay, replications=1, horizon_days=20, engine_changes=done.engine
    )
    assert run.jobs
