"""Run a project folder end to end (TF-007 D-181, D-193)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from tests.process.test_process_schema import _errors, _schemas

import twinflow.process as process
from twinflow.process.results import results_problems, schema_errors
from twinflow.process.state import ProjectError

FIXTURE = Path(__file__).parent / "fixtures" / "project"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    target = tmp_path / "blanket-orders"
    shutil.copytree(FIXTURE, target)
    return target


LABELS = {
    "project": {"id": "bo", "label": "Blanket orders"},
    "config": {"version": "v1", "label": "Setup 1", "digest": "abc", "imported_at": "2026-12-01"},
}


@pytest.mark.parametrize("request_type", ["forecast", "analysis", "improve"])
def test_every_request_runs_and_validates(project: Path, request_type: str) -> None:
    ticks: list[tuple[int, int]] = []
    doc = process.run_project(
        project,
        request=request_type,
        state=Path("state.yaml") if request_type == "forecast" else None,
        whatifs=[],
        runs=3,
        seed=7,
        horizon_days=120 if request_type == "forecast" else 40,
        labels=LABELS,
        progress=lambda done, total: ticks.append((done, total)),
    )
    assert doc["request"] == request_type
    assert results_problems(doc) == []
    assert schema_errors(doc, "results") == []
    assert doc["inputs"]["project"]["id"] == "bo"
    assert doc["inputs"]["settings"]["runs"] == 3
    assert doc["headline"] and doc["level"]
    assert ticks and ticks[-1][0] == ticks[-1][1]
    if request_type == "forecast":
        assert doc["inputs"]["state"]["open_jobs"] == 4
        assert doc["metrics"]["on_time_of"] == 4
        assert "clears_days" in doc["metrics"]
    else:
        assert doc["metrics"]["cost_per_job"] > 0
        assert doc["metrics"]["lead_days_p90"] >= doc["metrics"]["lead_days_p50"]
    if request_type == "improve":
        assert {s["id"] for s in doc["scenarios"]} >= {"today", "L1", "agent-quotes"}
        assert "margin_month_vs_today" in doc["metrics"]
        assert any(b["scenario"] == "agent-quotes" for b in doc["break_even"])


def test_whatif_is_named_and_changes_the_run(project: Path) -> None:
    doc = process.run_project(
        project,
        request="forecast",
        state=Path("state.yaml"),
        whatifs=[Path("whatifs/cfo-out.yaml")],
        runs=2,
        seed=7,
    )
    whatif = doc["inputs"]["whatif"]
    assert whatif["id"] == "cfo-out" and whatif["changes"]
    assert any(
        a["who"] == "cfo" and a["from"] == "2026-12-14" for a in doc["inputs"]["state"]["out"]
    )


def test_problems_raise_with_issues_and_cancel_interrupts(project: Path) -> None:
    (project / "data" / "open-jobs.csv").write_text("job_id,step,left_hours\nBO-1,invoise,1\n")
    with pytest.raises(ProjectError) as err:
        process.run_project(
            project, request="forecast", state=Path("state.yaml"), whatifs=[], runs=1, seed=1
        )
    assert err.value.issues[0]["file"] == "data/open-jobs.csv"
    with pytest.raises(ValueError):
        process.run_project(project, request="forecast", state=None, whatifs=[], runs=1, seed=1)
    with pytest.raises(InterruptedError):
        process.run_project(
            project,
            request="analysis",
            state=None,
            whatifs=[],
            runs=2,
            seed=1,
            cancelled=lambda: True,
        )


def test_check_and_describe(project: Path) -> None:
    checked = process.check_project(project)
    assert checked["unit"] == "order" and checked["units"] == "orders"
    assert not [i for i in checked["issues"] if i["level"] == "problem"]
    assert checked["file_facts"]["data/open-jobs.csv"] == "4 rows"
    assert {w["id"] for w in checked["whatifs"]} == {"cfo-out", "second-engineer"}
    keys = [r for g in checked["key_numbers"] for r in g["rows"] if r["key"]]
    assert 5 <= len(keys) <= 20
    setup = process.describe_setup(project)
    assert {g["id"] for g in setup["groups"]} == {"roles", "machines", "helpers"}
    assert any(s["id"] == "quote" for s in setup["steps"])
    assert setup["tables"][0]["table"] == "open_jobs"


def test_setup_changes_keep_comments_and_refuse_bad_values(project: Path) -> None:
    issues = process.apply_setup_changes(
        project,
        [
            {"path": "lanes[cfo].people", "value": 2},
            {"path": "resources[order_agent].error_rate", "value": 0.08},
            {"path": "settings.runs", "value": 5},
            {"path": "steps[quote].touch", "value": [1, 2, 3]},
            {"path": "lanes[cfo].available", "value": 1.5},
        ],
    )
    assert len(issues) == 1 and issues[0]["path"] == "lanes[cfo].available"
    text = (project / "twin.yaml").read_text()
    assert "# Who does the work." in text and "replications: 5  # runs per scenario" in text
    loaded = process.run.load_project(project)  # type: ignore[attr-defined]
    assert loaded.overlay.resources["cfo"].people == 2
    assert loaded.overlay.resources["order_agent"].error_rate == 0.08
    assert loaded.canvas.step("quote").touch.high == 3
    assert loaded.overlay.resources["cfo"].available == 0.1


def test_live_meta_and_run(project: Path) -> None:
    meta = process.live_meta(project)
    assert meta["live"] and meta["max_runs"] == 20
    makerwait = next(s for s in meta["steps"] if s["id"] == "makerwait")
    assert makerwait["locked"]
    reply = process.live_run(
        project,
        {
            "label": "Agent on quotes",
            "based_on": "today",
            "assign": {"quote": "order_agent"},
            "volume_x": 1,
            "include": ["break_even"],
        },
        runs=2,
        seed=7,
    )
    assert reply["scenario"]["kind"] == "custom" and reply["scenario"]["based_on"] == "today"
    assert reply["twin_yaml"].startswith("- {id: custom-1")
    assert isinstance(reply["beats_pick"], bool) and reply["break_even"] is not None
    live_id = _schemas()["live"]["$id"]
    assert _errors(_schemas()["live"], meta) == []
    assert _errors({"$ref": f"{live_id}#/$defs/LiveRunResponse"}, reply) == []
    with pytest.raises(ProjectError):
        process.live_run(
            project, {"based_on": "today", "assign": {"sew": "order_agent"}}, runs=1, seed=1
        )


def test_run_fn_feeds_the_sweeps(project: Path) -> None:
    from twinflow.process.sweeps import volume_sweep

    run_fn = process.project_run_fn(project, runs=2)
    sweep = volume_sweep(run_fn, "today", xs=[1, 2], replications=2)
    assert [p.x for p in sweep.points] == [1, 2]
    assert sweep.points[1].jobs_per_month == pytest.approx(2 * sweep.points[0].jobs_per_month)


# --- real client canvases (opt-in, read only) ----------------------------------------------

CLIENTS = Path.home() / "Library/CloudStorage/Dropbox/2. Areas/BlackArc/Clients"


@pytest.mark.client_data
def test_every_real_canvas_compiles_and_runs_analysis() -> None:
    """Every real canvas compiles and runs `analysis` with 3 runs (folders read in place)."""
    if not CLIENTS.is_dir():
        pytest.skip("client canvases are not on this machine")
    import time

    folders = sorted({p.parent for p in CLIENTS.glob("*/process-canvas/**/process.json")})
    assert folders, "no canvases found"
    failures: dict[str, str] = {}
    timings: dict[str, float] = {}
    for folder in folders:
        began = time.monotonic()
        try:
            doc = process.run_project(
                folder, request="analysis", state=None, whatifs=[], runs=3, seed=7
            )
            problems = results_problems(doc)
            if problems:
                failures[str(folder.relative_to(CLIENTS))] = "; ".join(problems[:3])
        except Exception as exc:  # noqa: BLE001 - report every canvas, not the first
            failures[str(folder.relative_to(CLIENTS))] = f"{type(exc).__name__}: {exc}"[:300]
        timings[str(folder.relative_to(CLIENTS))] = time.monotonic() - began
    print(f"\n{len(folders) - len(failures)}/{len(folders)} canvases ran")
    for name, seconds in sorted(timings.items(), key=lambda kv: -kv[1])[:5]:
        print(f"  {seconds:6.1f}s  {name}")
    print(f"  total {sum(timings.values()):.1f}s")
    assert not failures, failures


def test_a_yearly_process_runs_without_crashing(project: Path) -> None:
    import json

    raw = json.loads((project / "process.json").read_text())
    raw["economics"]["jobs_per_month"] = 1 / 12
    raw["economics"]["win_rate"] = None
    for step in raw["steps"]:
        step.pop("per_quote", None)
    (project / "process.json").write_text(json.dumps(raw))
    doc = process.run_project(project, request="analysis", state=None, whatifs=[], runs=2, seed=7)
    assert doc["request"] == "analysis"
    assert results_problems(doc) == []


def test_window_fits_the_volume() -> None:
    from tests.process.conftest import fixture_canvas

    from twinflow.process.canvas import parse_canvas
    from twinflow.process.compile import CompileSettings
    from twinflow.process.simulate import fitted_window

    s = CompileSettings.load()
    raw = fixture_canvas()
    raw["economics"]["jobs_per_month"] = 800
    busy = parse_canvas(raw)
    warmup, horizon, note = fitted_window(busy, 20, 130, 1.0, s)
    jobs_per_day = 800 / 0.5 / 21.7
    assert horizon * jobs_per_day == pytest.approx(s.max_jobs, rel=0.01)
    assert note and warmup < 20
    raw["economics"]["jobs_per_month"] = 1 / 12
    raw["economics"]["win_rate"] = None
    _, horizon, note = fitted_window(parse_canvas(raw), 20, 130, 1.0, s)
    assert horizon == s.max_days and "few jobs" in (note or "")


def test_an_overloaded_role_is_named_in_plain_words(project: Path) -> None:
    import json

    raw = json.loads((project / "process.json").read_text())
    for lane in raw["lanes"]:
        if lane["id"] == "cfo":
            lane["available"] = 0.005
    (project / "process.json").write_text(json.dumps(raw))
    twin = (
        (project / "twin.yaml")
        .read_text()
        .replace(
            "cfo: {kind: staff, rate: 95, people: 1, hours_per_week: 45, available: 0.1,",
            "cfo: {kind: staff, rate: 95, people: 1, hours_per_week: 45, available: 0.005,",
        )
    )
    (project / "twin.yaml").write_text(twin)
    doc = process.run_project(project, request="analysis", state=None, whatifs=[], runs=2, seed=7)
    rows = {r["lane"]: r for r in doc["capacity_check"]}
    assert rows["cfo"]["status"] == "over" and rows["cfo"]["load"] > 1
    assert rows["engineer"]["status"] == "ok"
    assert rows["cfo"]["needed_hours_week"] > rows["cfo"]["available_hours_week"]
    assert doc["headline"].startswith("CFO needs ")
    assert "work piles up" in doc["headline"]
    assert any("work piles up" in w for w in doc["warnings"])
    assert schema_errors(doc, "results") == []


def test_a_note_says_when_the_canvas_lead_counts_rare_steps(project: Path) -> None:
    from twinflow.process.canvas import load_canvas
    from twinflow.process.run import canvas_lead

    days, rare = canvas_lead(load_canvas(project / "process.json"))
    assert days == pytest.approx(58.3, abs=0.1)  # triangular means, every branch
    assert "shipdirect" in rare or "qc" in rare
    doc = process.run_project(project, request="analysis", state=None, whatifs=[], runs=2, seed=7)
    assert any("slowest path" in w for w in doc["warnings"])


def test_check_warns_on_unknown_resource_keys_with_a_suggestion(project: Path) -> None:
    text = (
        (project / "twin.yaml")
        .read_text()
        .replace(
            "resources:\n",
            "resources:\n"
            "  saw: {kind: machine, rate: 50, count: 1, hours_per_week: 40, mtbf_hours: 30, "
            "repair_hours: 2, setup_minutes: 5}\n"
            "  press: {kind: machine, rate: 50, count: 1, hours_per_week: 40, mtbf_hour: 30}\n"
            "  helper: {kind: staff, rate: 20, people: 1, hours_per_week: 40, "
            "attention: daily_window, availble: 0.5}\n",
            1,
        )
    )
    (project / "twin.yaml").write_text(text)
    warnings = [i for i in process.check_project(project)["issues"] if i["level"] == "warning"]
    by_path = {i.get("path"): i for i in warnings}
    assert "$.resources.press.mtbf_hour" in by_path
    assert '"mtbf_hours"' in by_path["$.resources.press.mtbf_hour"]["fix"]
    assert '"available"' in by_path["$.resources.helper.availble"]["fix"]
    for known in ("mtbf_hours", "repair_hours", "setup_minutes"):
        assert f"$.resources.saw.{known}" not in by_path
    assert "$.resources.helper.attention" not in by_path
