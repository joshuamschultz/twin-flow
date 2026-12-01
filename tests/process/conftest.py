"""Shared canvases for the process tests (TF-007)."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def fixture_canvas() -> dict[str, Any]:
    """The anonymized blanket-order canvas as a raw dict."""
    data: dict[str, Any] = json.loads((FIXTURES / "blanket-orders.json").read_text())
    return data


def tiny_canvas() -> dict[str, Any]:
    """Four steps on two internal lanes and one external lane, one lever."""
    raw: dict[str, Any] = {
        "client": "Acme",
        "process": {"id": "orders", "name": "Orders", "unit": "order"},
        "economics": {"jobs_per_month": 20, "job_value": 1000, "contribution_pct": 0.4},
        "phases": [{"id": "p", "name": "All"}],
        "lanes": [
            {"id": "customer", "name": "Customer", "external": True},
            {
                "id": "sales",
                "name": "Sales",
                "people": 2,
                "hours_per_week": 40,
                "available": 0.5,
                "rate": 60,
            },
            {
                "id": "ops",
                "name": "Ops",
                "people": 1,
                "hours_per_week": 40,
                "available": 1,
                "rate": 40,
            },
        ],
        "steps": [
            {
                "id": "ask",
                "name": "Customer asks",
                "lane": "customer",
                "phase": "p",
                "after": [],
                "touch": 0,
                "wait": 0,
                "work": "brain",
                "value": "VA",
                "kind": "start",
            },
            {
                "id": "enter",
                "name": "Enter the order",
                "lane": "sales",
                "phase": "p",
                "after": ["ask"],
                "touch": [0.25, 0.5, 1],
                "wait": [0, 1, 2],
                "work": "computer",
                "value": "NNVA",
                "future_actor": "agent",
                "pains": ["p1"],
            },
            {
                "id": "pick",
                "name": "Pick the parts",
                "lane": "ops",
                "phase": "p",
                "after": ["enter"],
                "touch": 1,
                "wait": 0,
                "work": "hands",
                "value": "VA",
                "fpy": 0.9,
                "rework": [0.5, 1, 2],
                "rework_to": "enter",
            },
            {
                "id": "bill",
                "name": "Send the bill",
                "lane": "sales",
                "phase": "p",
                "after": ["pick"],
                "touch": 0.2,
                "wait": 0,
                "work": "mixed",
                "value": "NNVA",
                "kind": "end",
                "future_actor": "human approves agent",
                "with": {"ops": [0.1, 0.2, 0.3]},
            },
        ],
        "levers": [
            {
                "id": "L1",
                "name": "Form for orders",
                "tag": "AUTO",
                "group": "Faster",
                "changes": [{"step": "enter", "set": {"touch": 0.1, "actor": "agent"}}],
                "build_cost": 500,
                "run_cost_month": 20,
            }
        ],
        "custom_top": {"kept": True},
    }
    return raw


def with_change(raw: dict[str, Any], path: list[Any], value: Any) -> dict[str, Any]:
    """Copy of `raw` with the value at `path` replaced."""
    out = copy.deepcopy(raw)
    node: Any = out
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    return out


@pytest.fixture
def tiny() -> dict[str, Any]:
    return tiny_canvas()


@pytest.fixture
def blanket() -> dict[str, Any]:
    return fixture_canvas()


@pytest.fixture
def edit() -> Any:
    """`edit(raw, path, value)`: a copy of `raw` with one value replaced."""
    return with_change
