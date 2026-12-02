"""Per-domain describer and evaluator hooks replace `if domain ==` branches (TF-007 T-308).

A new domain registers one adapter. Its optional `describe_graph` and
`finish_replication` methods shape the workspace summary and each replication; without
them the registry's defaults apply, so the application layer has no per-domain branch.
"""

from __future__ import annotations

import itertools
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from twinflow.application import scenarios
from twinflow.domain import registry as domain_registry
from twinflow.domain.registry import DomainIssue, DomainRegistry, default_graph
from twinflow.scenario import ScenarioCapsule

SRC = Path(__file__).resolve().parents[2] / "src" / "twinflow"


class _Toy:
    domain = "toy"
    capabilities = frozenset({"toy.basic"})

    def validate(self, model: Mapping[str, Any], snapshot: Mapping[str, Any]) -> list[DomainIssue]:
        return []

    def describe(self, model: Mapping[str, Any], snapshot: Mapping[str, Any]) -> dict[str, object]:
        return {"steps": list(model["steps"])}

    def evaluate(
        self, model: Mapping[str, Any], snapshot: Mapping[str, Any], **_: Any
    ) -> dict[str, object]:
        return {"status": "completed", "metrics": {"done": 1.0}}

    def describe_graph(
        self,
        model: Mapping[str, Any],
        snapshot: Mapping[str, Any],
        description: Mapping[str, Any],
    ) -> dict[str, Any]:
        steps = description["steps"]
        return {
            "nodes": [{"id": s, "label": s, "kind": "step"} for s in steps],
            "edges": [
                {"source": a, "target": b, "label": "then"} for a, b in itertools.pairwise(steps)
            ],
            "orders": len(snapshot.get("jobs", [])),
        }

    def finish_replication(self, sample: dict[str, Any]) -> None:
        sample["metrics"]["finished_by_hook"] = 1.0


class _Bare:
    domain = "bare"
    capabilities: frozenset[str] = frozenset()
    validate = _Toy.validate
    describe = _Toy.describe
    evaluate = _Toy.evaluate


def test_the_application_layer_names_no_domain() -> None:
    source = (SRC / "application" / "scenarios.py").read_text(encoding="utf-8")
    assert not re.findall(r"domain\s*==\s*[\"']", source)


def test_a_new_domain_shapes_its_summary_and_replications_through_hooks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(domain_registry._adapters, "toy", _Toy())
    capsule = ScenarioCapsule(
        "0.1",
        {"domain": "toy", "steps": ["cut", "pack"]},
        {"id": "s", "jobs": [{"id": "1"}, {"id": "2"}]},
        {"id": "e"},
        [],
        {},
        ("toy.basic",),
    )
    summary = scenarios.describe_domain(capsule, "toy")
    assert [node["id"] for node in summary["nodes"]] == ["cut", "pack"]
    assert summary["edges"] == [{"source": "cut", "target": "pack", "label": "then"}]
    assert summary["orders"] == 2
    assert summary["processes"] == 2
    result = scenarios.evaluate_domain(capsule, "toy", tmp_path, 2, 1, lambda: False)
    assert result["metrics"] == {"done": 1.0, "finished_by_hook": 1.0}


def test_without_hooks_the_registry_defaults_apply() -> None:
    registry = DomainRegistry()
    registry.register(_Bare())
    description = {"nodes": [{"id": "a", "role": "clerk"}], "edges": [{"from": "a", "to": "b"}]}
    graph = registry.describe_graph("bare", {}, {"cases": [1, 2, 3]}, description)
    assert graph == default_graph({}, {"cases": [1, 2, 3]}, description)
    assert graph["nodes"] == [
        {"id": "a", "role": "clerk", "label": "a", "kind": "task", "skill": "clerk"}
    ]
    assert graph["edges"] == [{"source": "a", "target": "b", "label": "requires"}]
    assert graph["orders"] == 3
    sample: dict[str, Any] = {"metrics": {"x": 1.0}}
    registry.finish_replication("bare", sample)
    assert sample == {"metrics": {"x": 1.0}}
