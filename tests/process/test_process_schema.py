"""The process report schemas (TF-007 T-285, DATA-CONTRACT.md) accept the design examples.

The page types (web/src/process/types.ts) are generated from these schemas, so a passing
example here means Python output of the same shape will type-check in the page.
"""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest
from referencing import Registry, Resource

ROOT = Path(__file__).resolve().parents[2]
SCHEMAS = ROOT / "src/twinflow/process/schema"
EXAMPLES = ROOT / "docs/design/process-report"


def _schemas() -> dict[str, dict]:
    return {
        name: json.loads((SCHEMAS / f"{name}.schema.json").read_text())
        for name in ("results", "live", "portfolio")
    }


def _validator(schema: dict) -> jsonschema.Draft202012Validator:
    registry = Registry().with_resources(
        (s["$id"], Resource.from_contents(s)) for s in _schemas().values()
    )
    return jsonschema.Draft202012Validator(schema, registry=registry)


def _errors(schema: dict, doc: object) -> list[str]:
    return [f"{list(e.absolute_path)}: {e.message}" for e in _validator(schema).iter_errors(doc)]


def _example(name: str) -> dict:
    return json.loads((EXAMPLES / name).read_text())


@pytest.mark.parametrize("name", ["results", "live", "portfolio"])
def test_schema_is_valid_draft_2020_12(name: str) -> None:
    jsonschema.Draft202012Validator.check_schema(_schemas()[name])


def test_results_example_validates() -> None:
    assert _errors(_schemas()["results"], _example("example.process-results.json")) == []


def test_portfolio_example_validates() -> None:
    assert _errors(_schemas()["portfolio"], _example("example.portfolio.json")) == []


def test_live_examples_validate() -> None:
    live_id = _schemas()["live"]["$id"]
    run = _example("example.live-run.json")
    assert _errors(_schemas()["live"], _example("example.live-meta.json")) == []
    assert _errors({"$ref": f"{live_id}#/$defs/LiveRunRequest"}, run["request"]) == []
    assert _errors({"$ref": f"{live_id}#/$defs/LiveRunResponse"}, run["response"]) == []


def test_schema_rejects_a_bad_caution_section() -> None:
    doc = _example("example.process-results.json")
    doc["cautions"][0]["section"] = "assumptions"
    assert _errors(_schemas()["results"], doc)


def test_failed_scenario_has_a_problem_and_no_numbers() -> None:
    doc = _example("example.process-results.json")
    doc["scenarios"].append(
        {
            "id": "broken",
            "label": "Broken",
            "kind": "mix",
            "one_line": "x",
            "does": [],
            "owner": None,
            "start_week": None,
            "status": "failed",
            "tags": [],
            "problem": "A step points at a person who does not exist.",
        }
    )
    assert _errors(_schemas()["results"], doc) == []
    doc["scenarios"][-1]["summary"] = {}
    assert _errors(_schemas()["results"], doc)
