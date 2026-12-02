"""`process-results.json` and `portfolio.json` writers (TF-007 T-285, D-170, D-175).

Small fixture: hand-checked fields. Blanket-orders synthetic run: the full shape of
`example.process-results.json`, valid against the schema and the contract checks.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from process_canvas_helpers import fixture_canvas
from process_records_fixture import run
from process_synthetic import blanket_overlay_raw, synthetic_run
from test_process_sweeps import rework_runner, volume_runner

from twinflow.process.analysis import analyze
from twinflow.process.canvas import parse_canvas
from twinflow.process.overlay import parse_overlay
from twinflow.process.portfolio_results import (
    FailedProcess,
    build_portfolio,
    portfolio_problems,
)
from twinflow.process.records import BUCKETS
from twinflow.process.results import (
    build_results,
    contract_errors,
    money,
    results_problems,
    schema_errors,
    write_results,
)
from twinflow.process.sweeps import break_evens, volume_sweep


@pytest.fixture(scope="module")
def tiny_doc() -> dict[str, Any]:
    today, agents = run(), run("agents")
    be = break_evens(rework_runner(), analyze(agents), analyze(today), replications=2)
    sweeps = [volume_sweep(volume_runner, "today"), volume_sweep(volume_runner, "agents")]
    return build_results([today, agents], break_even=be, sweeps=sweeps, made_at="2026-12-01")


def test_tiny_results_validate_and_pass_the_contract(tiny_doc: dict[str, Any]) -> None:
    assert results_problems(tiny_doc) == []


def test_tiny_results_numbers_match_the_analysis(tiny_doc: dict[str, Any]) -> None:
    today, agents = tiny_doc["scenarios"]
    assert today["summary"]["cost_per_job"]["mean"] == 108  # 107.5 to whole dollars
    assert today["cost_by_bucket"] == {
        "people": 97.5,
        "vendor": 0,
        "agent": 0,
        "review": 0,
        "rework": 5,
        "escapes": 5,
        "fixed": 0,
    }
    assert agents["vs_today"]["cost_per_job"]["mean"] == pytest.approx(-16.88, abs=0.01)
    assert agents["vs_today"]["sure"]["gaps"] == [-13.5, -20.25]
    assert agents["run_cost_month"] == 30
    assert agents["payback"] == {
        "months": 0.0,
        "gain_per_month": 42,
        "words": "Nothing to pay back. There is nothing to set up.",
    }


def test_tiny_verdict_tags_and_words(tiny_doc: dict[str, Any]) -> None:
    v = tiny_doc["verdict"]
    assert (v["kind"], v["scenario"]) == ("switch_maybe", "agents")
    assert v["headline"] == "Try agent enters orders."
    assert v["sentence"] == (
        "Try agent enters orders: $16.88 less per order, 0.5 days faster, nothing to pay back."
    )
    assert v["not_picked"] == []
    tags = {s["id"]: s["tags"] for s in tiny_doc["scenarios"]}
    assert tags == {"today": ["today"], "agents": ["pick", "cheapest", "fastest"]}
    agents = tiny_doc["scenarios"][1]
    assert agents["kind"] == "agents"
    assert agents["one_line"] == "AI agent does enter the order."
    assert (
        agents["takeaways"]["money"]["lead"] == "Most of the saving is one step: Enter the order."
    )
    assert "errors_room" in agents["takeaways"] and "volume" in agents["takeaways"]


def test_tiny_break_even_and_sweep_json(tiny_doc: dict[str, Any]) -> None:
    (row,) = tiny_doc["break_even"]
    assert row["status"] == "pays_under"
    assert row["break_even"] == pytest.approx(0.1125, abs=0.01)
    assert row["words"].startswith("Pays while mistakes stay under 1")
    sweep = tiny_doc["volume_sweep"]
    assert sweep["xs"] == [0.5, 0.75, 1, 1.5, 2, 3] and sweep["busy_limit"] == 0.9
    breaks = {b["resource"]: b["at_x"] for b in sweep["scenarios"][0]["breaks"]}
    assert breaks == {"sales": 2, "ops": 1.5}


def test_failed_scenario_is_kept_with_its_problem() -> None:
    broken = run("agents", problem="The agent cannot take a hands step.")
    doc = build_results([run(), broken], made_at="2026-12-01")
    assert results_problems(doc) == []
    failed = doc["scenarios"][1]
    assert failed["status"] == "failed" and failed["problem"].startswith("The agent")
    assert doc["about"]["status"] == "incomplete"
    assert doc["verdict"]["kind"] == "only_today"
    assert doc["cautions"][0]["id"] == "failed"


def test_contract_catches_bad_sums_ids_and_em_dashes(tiny_doc: dict[str, Any]) -> None:
    bad = json.loads(json.dumps(tiny_doc))
    bad["scenarios"][0]["cost_by_bucket"]["people"] += 5
    bad["verdict"]["why"] = "Because — it is cheap."
    bad["scenarios"][1]["tags"].append("today")
    errors = contract_errors(bad)
    assert any("cost kinds" in e for e in errors)
    assert any("em dash" in e for e in errors)
    assert any("today tag" in e for e in errors)


def test_write_results_refuses_a_bad_file(tmp_path, tiny_doc: dict[str, Any]) -> None:  # type: ignore[no-untyped-def]
    path = write_results(tiny_doc, tmp_path / "process-results.json")
    assert json.loads(path.read_text())["view"] == "process"
    bad = dict(tiny_doc, view="plant")
    with pytest.raises(ValueError, match="not valid"):
        write_results(bad, tmp_path / "bad.json")


def test_money_words() -> None:
    assert (money(1500), money(0.25), money(28.5), money(-16.875), money(250)) == (
        "$1,500",
        "$0.25",
        "$28.50",
        "$16.88",
        "$250",
    )


# --- the full shape on the blanket-orders canvas -----------------------------------------------


@pytest.fixture(scope="module")
def blanket_doc() -> dict[str, Any]:
    canvas = parse_canvas(fixture_canvas())
    overlay = parse_overlay(blanket_overlay_raw(), canvas)
    ids = [s.id for s in overlay.scenarios]
    runs = [synthetic_run(canvas, overlay, sid) for sid in ids]

    def run_fn(o: Any) -> Any:
        return synthetic_run(
            canvas,
            overlay,
            o.get("scenario", "today"),
            replications=o.get("replications", 4),
            volume_x=o.get("volume_x", 1.0),
            error_rates=o.get("error_rates"),
        )

    today = analyze(runs[0])
    be = [row for r in runs[1:] for row in break_evens(run_fn, analyze(r), today, replications=2)]
    sweeps = [volume_sweep(run_fn, sid, replications=2) for sid in ids]
    return build_results(runs, break_even=be, sweeps=sweeps, made_at="2026-12-01")


def test_blanket_results_validate_and_pass_the_contract(blanket_doc: dict[str, Any]) -> None:
    assert schema_errors(blanket_doc, "results") == []
    assert contract_errors(blanket_doc) == []


def test_blanket_results_have_the_example_shape(blanket_doc: dict[str, Any]) -> None:
    from pathlib import Path

    example = json.loads(
        (
            Path(__file__).parents[2] / "docs/design/process-report/example.process-results.json"
        ).read_text()
    )
    assert [k for k in blanket_doc if k in example] == list(example)
    assert blanket_doc["forecast"] is None  # no state: the optional block is null
    assert [s["id"] for s in blanket_doc["steps"]] == [s["id"] for s in example["steps"]]
    assert blanket_doc["phases"] == example["phases"]
    assert [b["id"] for b in blanket_doc["buckets"]] == list(BUCKETS)
    kinds = {b["kind"] for b in blanket_doc["break_even"]}
    assert kinds == {"agent", "overseas", "outsourced"}
    assert {s["kind"] for s in blanket_doc["scenarios"]} == {"today", "lever", "agents", "mix"}
    l1 = next(s for s in blanket_doc["scenarios"] if s["id"] == "L1")
    assert l1["owner"] == "Lead engineer" and l1["start_week"] == 2 and len(l1["does"]) == 3
    assert l1["build_cost"] == 1500
    assert 5 <= len(blanket_doc["agent_summary"]) <= 10
    assert blanket_doc["about"]["process"]["units"] == "orders"
    assert blanket_doc["economics"]["win_rate"] == 0.5
    assert blanket_doc["economics"]["contribution_per_job"] == pytest.approx(1750)


def test_portfolio_rolls_up_and_validates(
    blanket_doc: dict[str, Any], tiny_doc: dict[str, Any]
) -> None:
    doc = build_portfolio(
        "Acme",
        [blanket_doc, tiny_doc],
        failed=[
            FailedProcess("changeover", "Coiler changeover", "changeover", "A step link is broken.")
        ],
        hrefs={"orders": "orders/twin/process-report.html"},
        made_at="2026-12-01",
    )
    assert portfolio_problems(doc) == []
    assert doc["about"]["processes_found"] == 3 and doc["about"]["processes_run"] == 2
    assert doc["about"]["status"] == "incomplete"
    ok = [p for p in doc["processes"] if p["status"] == "ok"]
    assert doc["totals"]["cost_per_month"] == sum(p["cost_per_month"] for p in ok)
    assert [c["rank"] for c in doc["changes"]] == list(range(1, len(doc["changes"]) + 1))
    gains = [c["gain_per_month"] for c in doc["changes"]]
    assert gains == sorted(gains, reverse=True)
    assert doc["problems"] == [{"process": "changeover", "words": "A step link is broken."}]
