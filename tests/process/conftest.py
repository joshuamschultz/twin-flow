"""Fixtures for process tests; the helpers live in process_canvas_helpers.py."""

from __future__ import annotations

from typing import Any

import pytest
from process_canvas_helpers import fixture_canvas, tiny_canvas, with_change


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
