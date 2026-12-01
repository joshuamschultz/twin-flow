"""Shared helpers for the process workspace API tests (TF-007 T-310)."""

from __future__ import annotations

import json
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.fakes.process_port import FakeProcessPort  # noqa: E402

from twinflow.service.app import create_app  # noqa: E402

API = "/api/workspace"
CANVAS = (ROOT / "tests" / "process" / "fixtures" / "blanket-orders.json").read_bytes()
TWIN = b"""canvas: process.json
seed: 7
replications: 30

resources:
  engineer: {kind: staff, rate: 75, people: 3}
"""
STATE = b"""as_of: 2026-12-01
open_jobs: [BO-1041, BO-1043, BO-1044]
out:
  - {who: cfo, label: The CFO, from: 2026-12-08, to: 2026-12-12}
"""
OLDER_STATE = b"as_of: 2026-11-24\nopen_jobs: [BO-1041, BO-1043]\n"
OPEN_JOBS = b"id,step,due\nBO-1041,shipout,2026-12-04\nBO-1044,post,2026-12-22\n"
WHATIF = b"""label: The bookkeeper covers the CFO
does: A part-time bookkeeper does the CFO's steps on Dec 8 to 12.
kind: labor
changes:
  - {path: "lanes[cfo].people", value: 2}
"""
FILES = {
    "acme/process.json": CANVAS,
    "acme/twin.yaml": TWIN,
    "acme/state.yaml": STATE,
    "acme/data/open-jobs.csv": OPEN_JOBS,
    "acme/whatifs/cfo-covered.yaml": WHATIF,
}


@pytest.fixture
def port() -> FakeProcessPort:
    return FakeProcessPort(seconds_per_run=0.0)


@pytest.fixture
def client(tmp_path: Path, port: FakeProcessPort) -> Iterator[TestClient]:
    app = create_app(ROOT / "examples", workspace_root=tmp_path / "ws", process_port=port)
    with TestClient(app) as test_client:
        yield test_client


def upload(client: TestClient, files: dict[str, bytes] | None = None, name: str = "") -> Any:
    files = FILES if files is None else files
    response = client.post(
        f"{API}/projects",
        data={"name": name, "paths": list(files)},
        files=[("files", (path.rsplit("/", 1)[-1], data)) for path, data in files.items()],
    )
    assert response.status_code == 201, response.text
    return response.json()


def imported(client: TestClient, files: dict[str, bytes] | None = None) -> Any:
    project = upload(client, files)
    response = client.post(f"{API}/projects/{project['id']}/import", json={})
    assert response.status_code == 201, response.text
    return response.json()


def wait(client: TestClient, job_id: str) -> dict[str, Any]:
    for _ in range(400):
        job = client.get(f"{API}/jobs/{job_id}").json()
        if job["status"] not in ("queued", "running", "cancel_requested"):
            return dict(job)
        time.sleep(0.02)
    raise AssertionError(f"job {job_id} did not finish")


def run(client: TestClient, project_id: str, key: str, **body: Any) -> Any:
    payload = {
        "request": "improve",
        "state": None,
        "whatifs": [None],
        "settings": {"runs": 3, "seed": 7},
        "request_key": key,
        **body,
    }
    response = client.post(f"{API}/projects/{project_id}/runs", json=payload)
    assert response.status_code == 202, response.text
    return response.json()


def canvas_without_client() -> bytes:
    data = json.loads(CANVAS)
    data.pop("client", None)
    return json.dumps(data).encode()
