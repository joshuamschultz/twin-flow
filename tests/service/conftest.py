"""Fixtures for the process workspace API tests; helpers live in process_api_helpers.py."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from process_api_helpers import ROOT
from tests.fakes.process_port import FakeProcessPort

from twinflow.service.app import create_app


@pytest.fixture
def port() -> FakeProcessPort:
    return FakeProcessPort(seconds_per_run=0.0)


@pytest.fixture
def client(tmp_path: Path, port: FakeProcessPort) -> Iterator[TestClient]:
    app = create_app(ROOT / "examples", workspace_root=tmp_path / "ws", process_port=port)
    with TestClient(app) as test_client:
        yield test_client
