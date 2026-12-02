"""Optimize any process: resource per step, levers, people (TF-007 T-299, REQ-260)."""

from __future__ import annotations

import json
import shutil
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import jsonschema
import pytest
import yaml

from twinflow.modules.space import Choice, IntRange, LeverSpace
from twinflow.process.optimize import (
    Measured,
    Numbers,
    OptimizeSettings,
    PeopleFacts,
    optimize_project,
    people_changes,
    search,
)

FIXTURE = Path(__file__).parent / "fixtures" / "project"
SCHEMA = Path(__file__).parents[2] / "src/twinflow/process/schema/results.schema.json"

TODAY = {"lever:A": False, "step:quote": "", "people:eng": 2}
SPACE = LeverSpace(
    {
        "lever:A": Choice((False, True)),
        "step:quote": Choice(("", "bot")),
        "people:eng": IntRange(1, 3),
    }
)


def _settings(**changes: Any) -> OptimizeSettings:
    base = OptimizeSettings.load(None)
    base = replace(
        base,
        budget=20,
        screen_replications=3,
        race_top=3,
        race_replications=8,
        lead_weight=1.0,
        escape_weight=0.0,
    )
    return replace(base, **changes)


class Fake:
    """Known answer: lever A on and the bot on quote, two engineers. The bot without A lets
    too many errors through; one engineer is cheap but too slow (both fail the limits)."""

    def __init__(self) -> None:
        self.calls: list[tuple[dict[str, Any], int]] = []

    def __call__(self, point: Mapping[str, Any], replications: int) -> Measured:
        self.calls.append((dict(point), replications))
        a, bot, eng = point["lever:A"], point["step:quote"] == "bot", point["people:eng"]
        out = {}
        for rep in range(replications):
            noise = (rep % 3 - 1) * 2.0  # the same draw for every point on a run (CRN)
            cost = 100 - 20 * a - 30 * bot + 25 * (eng - 2) + noise
            lead = 50 - 10 * (eng - 2) + 3 * bot + noise / 2
            escaped = (5.0 if bot and not a else 0.5 if bot else 0.0) + 0.1 * (rep % 2)
            out[rep] = Numbers(cost, lead, escaped)
        return Measured(out)


@pytest.mark.parametrize("method", ["greedy", "grid"])
def test_search_finds_the_known_best(method: str) -> None:
    result = search(SPACE, TODAY, Fake(), _settings(method=method))
    assert result.method == method
    best = result.recommended
    assert best is not None
    assert best.point == {"lever:A": True, "step:quote": "bot", "people:eng": 2}
    assert best.vs_today["score"].high < 0  # very likely better, paired run for run
    assert best.ok and best.raced


def test_scenario_block_and_plain_reasons() -> None:
    doc = search(SPACE, TODAY, Fake(), _settings()).to_json()
    scenario = doc["scenario"]
    assert scenario == {
        "id": "optimized",
        "name": scenario["name"],
        "levers": ["A"],
        "assign": {"quote": "bot"},
    }
    assert doc["twin_yaml"].startswith("- {id: optimized")
    assert yaml.safe_load(doc["twin_yaml"]) == [scenario]  # pastes into twin.yaml as is
    assert doc["whatif"] is None  # people did not change
    assert doc["headline"].startswith("Use ")
    assert any("less per" in r for r in doc["reasons"])
    first = doc["options"][0]
    assert first["rank"] == 1 and first["id"] == doc["recommended"]
    assert {"mean", "low", "high"} <= set(first["vs_today"]["cost_per_job"])


def test_people_change_is_a_whatif_and_names_need_no_care() -> None:
    def cheap_people(point: Mapping[str, Any], replications: int) -> Measured:
        cost = 100 - 10 * (point["people:eng"] - 2)
        return Measured({r: Numbers(cost + r, 50, 0) for r in range(replications)})

    names = {"eng": "Engineers, senior", "A": 'Price sheet: "common" sizes'}
    doc = search(SPACE, TODAY, cheap_people, _settings(), names=names).to_json()
    assert doc["whatif"] == {
        "label": "People the search picked",
        "kind": "labor",
        "changes": {"lanes[eng].people": 3},
    }
    assert yaml.safe_load(doc["whatif_yaml"]) == doc["whatif"]
    assert yaml.safe_load(doc["twin_yaml"])[0]["name"] == doc["scenario"]["name"]
    assert "Engineers, senior" in doc["scenario"]["name"]
    assert any("what-if" in r for r in doc["reasons"])


ENG = {"eng": PeopleFacts("Engineers", rate=50, hours_per_week=40, available=0.25)}


def test_people_changes_split_cash_from_freed_hours() -> None:
    s = _settings(weeks_per_month=4.33)
    (cut,) = people_changes({"eng": 1}, {"eng": 2}, ENG, s)
    assert cut.change == -1 and cut.freed_hours_per_week == 10
    assert cut.cash_per_month == pytest.approx(2165)  # only the process share of the week
    assert "Saves $2,165 a month only if Engineers's freed 10 hours a week" in cut.caution
    (full,) = people_changes({"eng": 1}, {"eng": 2}, ENG, replace(s, people_savings="full"))
    assert full.cash_per_month == pytest.approx(8660)  # the whole salary, only when asked
    (add,) = people_changes({"eng": 3}, {"eng": 2}, ENG, s)
    assert add.cash_per_month == pytest.approx(-2165) and add.freed_hours_per_week == -10
    assert add.caution.startswith("Costs $2,165 a month")


def test_an_option_that_cuts_people_says_so() -> None:
    def fewer_is_cheaper(point: Mapping[str, Any], replications: int) -> Measured:
        cost = 100 + 10 * (point["people:eng"] - 2)
        return Measured({r: Numbers(cost + r, 50, 0) for r in range(replications)})

    doc = search(SPACE, TODAY, fewer_is_cheaper, _settings(), lanes=ENG).to_json()
    pick = doc["options"][0]
    assert pick["id"] == doc["recommended"]
    assert pick["people"] == [
        {
            "lane": "eng",
            "label": "Engineers",
            "change": -1,
            "freed_hours_per_week": 10.0,
            "cash_per_month": pytest.approx(2165.0),
            "caution": pick["people"][0]["caution"],
        }
    ]
    assert pick["cautions"] == [pick["people"][0]["caution"]]
    assert pick["people"][0]["caution"] in doc["reasons"]
    no_people = [o for o in doc["options"] if o["people"] == []]
    assert all(o["cautions"] == [] for o in no_people)


def test_limits_fail_in_plain_words() -> None:
    result = search(SPACE, TODAY, Fake(), _settings(method="grid", race_top=8))
    bad = {tuple(sorted(c.point.items())): c for c in result.screened}
    slow = bad[(("lever:A", False), ("people:eng", 1), ("step:quote", ""))]
    leaky = bad[(("lever:A", False), ("people:eng", 2), ("step:quote", "bot"))]
    assert not slow.ok and "slower than today" in slow.reasons[0]
    assert not leaky.ok and "more wrong" in leaky.reasons[0]
    assert all(c.ok for c in result.options)  # only passing mixes go on to the race


def test_budget_seed_and_race_runs() -> None:
    fake = Fake()
    settings = _settings(method="greedy", budget=4)
    result = search(SPACE, TODAY, fake, settings)
    screened = [c for c in fake.calls if c[1] == settings.screen_replications]
    raced = [c for c in fake.calls if c[1] == settings.race_replications]
    assert len(screened) <= 4 + 1  # the budget, plus today once
    assert len(raced) == len(result.options) + 1  # every finalist and today
    again = search(SPACE, TODAY, Fake(), settings)
    assert again.to_json() == result.to_json()  # deterministic


def test_pareto_holds_no_dominated_point() -> None:
    result = search(SPACE, TODAY, Fake(), _settings(method="grid"))
    front = [c for c in result.screened if c.pareto]
    assert front
    for c in front:
        for other in result.screened:
            assert not (
                other.numbers.cost_per_job < c.numbers.cost_per_job
                and other.numbers.lead_p90 < c.numbers.lead_p90
            )


def test_nothing_beats_today_keeps_today() -> None:
    def flat(point: Mapping[str, Any], replications: int) -> Measured:
        worse = sum(1 for k, v in point.items() if v != TODAY[k])
        return Measured({r: Numbers(100 + 10 * worse, 50, 0) for r in range(replications)})

    doc = search(SPACE, TODAY, flat, _settings()).to_json()
    assert doc["recommended"] is None and doc["scenario"] is None
    assert doc["headline"].startswith("Keep today")


def test_settings_come_from_the_defaults_file(tmp_path: Path) -> None:
    s = OptimizeSettings.load(None)
    assert s.budget == 60 and s.method == "auto" and s.race_top == 3
    assert s.slower_limit == 0.10 and s.escape_limit == 1.0  # the D-169 verdict limits
    assert s.people_savings == "process_share"  # never the full salary unless asked
    (tmp_path / "process-defaults.yaml").write_text("optimize:\n  people_savings: pay\n")
    with pytest.raises(ValueError, match="optimize.people_savings"):
        OptimizeSettings.load(tmp_path)
    (tmp_path / "process-defaults.yaml").write_text("optimize:\n  budget: 7\n")
    assert OptimizeSettings.load(tmp_path).budget == 7
    (tmp_path / "process-defaults.yaml").write_text("optimize:\n  budget: 0\n")
    with pytest.raises(ValueError, match="optimize.budget"):
        OptimizeSettings.load(tmp_path)


def test_real_fixture_with_a_tiny_budget(tmp_path: Path) -> None:
    folder = tmp_path / "project"
    shutil.copytree(FIXTURE, folder)
    (folder / "process-defaults.yaml").write_text(
        "optimize:\n  budget: 4\n  screen_replications: 2\n  race_top: 2\n  race_replications: 2\n"
    )
    doc = optimize_project(folder)
    assert doc["runs_used"] <= 4 and doc["method"] == "greedy"
    space = doc["space"]
    assert "order_agent" in space["steps"]["quote"]
    assert "order_agent" not in space["steps"].get("qc", [])  # no agent on hands work (D-162)
    assert "makerwait" not in space["steps"]  # outside lanes stay as they are
    assert doc["headline"]
    if doc["recommended"]:
        assert doc["twin_yaml"].startswith("- {id: optimized")
    again = optimize_project(folder)
    assert again == doc  # the same seed, the same answer
    _valid({"optimize": doc})


def _valid(part: dict[str, Any]) -> None:
    schema = json.loads(SCHEMA.read_text())
    sub = {"$defs": schema["$defs"], **schema["properties"]["optimize"]}
    jsonschema.Draft202012Validator(sub).validate(part["optimize"])
