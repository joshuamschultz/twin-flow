"""Request types (TF-007 D-181): forecast, analysis, improve emit only the sections they need."""

from __future__ import annotations

from dataclasses import replace

import pytest
from process_records_fixture import run
from test_process_forecast import state_run
from test_process_sweeps import volume_runner

from twinflow.process.results import build_results, results_problems
from twinflow.process.settings import AnalysisSettings
from twinflow.process.sweeps import volume_sweep

BASE = {
    "view",
    "schema_version",
    "request",
    "about",
    "economics",
    "agent_summary",
    "warnings",
    "problems",
}


def test_improve_is_the_default_and_holds_everything() -> None:
    doc = build_results([run(), run("agents")], made_at="2026-12-01")
    assert doc["request"] == "improve"
    assert {"verdict", "scenarios", "break_even", "volume_sweep", "forecast"} <= set(doc)
    assert results_problems(doc) == []


def test_forecast_request_has_forecast_and_summary_only() -> None:
    # every won job in run 2 is open at the start, so count open jobs to keep a summary
    counted = replace(AnalysisSettings.default(), count_open_jobs=True)
    doc = build_results(
        [replace(state_run(), settings=counted)], request="forecast", made_at="2026-12-04"
    )
    assert results_problems(doc) == []
    assert set(doc) == BASE | {"steps", "resources", "scenarios", "forecast"}
    (sc,) = doc["scenarios"]
    assert set(sc) == {"id", "label", "kind", "status", "summary"}
    assert doc["agent_summary"][0] == doc["forecast"]["scenarios"][0]["sentence"]


def test_analysis_request_has_summary_steps_resources_and_volume() -> None:
    doc = build_results(
        [run()],
        request="analysis",
        sweeps=[volume_sweep(volume_runner, "today")],
        made_at="2026-12-01",
    )
    assert results_problems(doc) == []
    assert set(doc) == BASE | {
        "phases",
        "steps",
        "resources",
        "buckets",
        "scenarios",
        "volume_sweep",
        "assumptions",
    }
    (sc,) = doc["scenarios"]
    assert set(sc) == {
        "id",
        "label",
        "kind",
        "status",
        "summary",
        "cost_by_bucket",
        "steps",
        "resources",
        "takeaways",
    }
    assert set(sc["takeaways"]) == {"money", "steps", "who", "volume"}
    assert "verdict" not in doc and "break_even" not in doc


def test_failed_scenario_in_a_slim_request_keeps_its_problem() -> None:
    doc = build_results(
        [run(), run("agents", problem="It broke.")], request="forecast", made_at="2026-12-01"
    )
    assert results_problems(doc) == []
    assert doc["scenarios"][1] == {
        "id": "agents",
        "label": "Agent enters orders",
        "kind": "agents",
        "status": "failed",
        "problem": "It broke.",
    }


def test_unknown_request_is_refused() -> None:
    with pytest.raises(ValueError, match="request"):
        build_results([run()], request="guess")
