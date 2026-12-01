"""Run history filters and N-way compare (TF-007 T-307, D-181)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from twinflow.application.repository import WorkspaceRepository
from twinflow.application.workspace import Workspace
from twinflow.service.app import create_app

SNAPSHOT = {"id": "snap", "as_of": "2026-12-01"}


@pytest.fixture
def workspace(tmp_path: Path) -> Iterator[Workspace]:
    ws = Workspace(tmp_path / "ws")
    try:
        yield ws
    finally:
        ws.close()


def _scenario(
    ws: Workspace | WorkspaceRepository, scenario_id: str, project_id: str | None = None
) -> None:
    _repo(ws).create(
        "scenarios",
        scenario_id,
        {
            "id": scenario_id,
            "digest": f"d-{scenario_id}",
            "project_id": project_id,
            "capsule": {"snapshot": SNAPSHOT},
        },
    )


def _repo(ws: Workspace | WorkspaceRepository) -> WorkspaceRepository:
    return ws.repository if isinstance(ws, Workspace) else ws


def _job(ws: Workspace | WorkspaceRepository, job_id: str, **fields: Any) -> dict[str, Any]:
    metrics = fields.pop("metrics", {"on_time_pct": 90.0, "cost": 10.0})
    job: dict[str, Any] = {
        "id": job_id,
        "scenario_id": "s1",
        "project_id": None,
        "domain": "manufacturing",
        "request": None,
        "status": "completed",
        "created_at": "2026-12-01T00:00:00+00:00",
        "reps": 5,
        "seed": 42,
        "result": {"domain": "manufacturing", "snapshot": SNAPSHOT, "metrics": metrics},
        "error": None,
        **fields,
    }
    _repo(ws).create("jobs", job_id, job)
    return job


def test_history_filters_by_project_scenario_domain_request_status_and_since(
    workspace: Workspace,
) -> None:
    _job(workspace, "a", project_id="p1", request="forecast")
    _job(workspace, "b", project_id="p1", request="improve", status="failed")
    _job(workspace, "c", project_id="p2", scenario_id="s2", domain="process")
    _job(workspace, "d", created_at="2026-12-03T00:00:00+00:00")
    # A job written before T-307 has no domain label: its result names the domain.
    old = _job(workspace, "e")
    del old["domain"]
    old["result"]["domain"] = "office"
    workspace.repository.update("jobs", "e", old)

    def ids(**filters: str) -> list[str]:
        rows, _ = workspace.history(**filters)
        return sorted(row["id"] for row in rows)

    assert ids(project="p1") == ["a", "b"]
    assert ids(project="p1", status="completed") == ["a"]
    assert ids(request="improve") == ["b"]
    assert ids(scenario="s2") == ["c"]
    assert ids(domain="process") == ["c"]
    assert ids(domain="office") == ["e"]
    assert ids(since="2026-12-02T00:00:00+00:00") == ["d"]
    assert ids() == ["a", "b", "c", "d", "e"]


def test_history_pages_past_one_hundred_with_a_cursor(workspace: Workspace) -> None:
    for index in range(250):
        _job(workspace, f"j{index:03}")
    seen: list[str] = []
    cursor = None
    pages = 0
    while True:
        rows, cursor = workspace.history(limit=100, cursor=cursor)
        seen += [row["id"] for row in rows]
        pages += 1
        if cursor is None:
            break
    assert pages == 3
    assert len(seen) == len(set(seen)) == 250
    assert seen[0] == "j249"  # newest first
    with pytest.raises(ValueError):
        workspace.history(cursor="not-a-cursor")


def test_compare_many_reports_each_candidate_on_its_own(workspace: Workspace) -> None:
    for scenario_id in ("s1", "s2"):
        _scenario(workspace, scenario_id)
    _job(workspace, "base")
    _job(workspace, "better", scenario_id="s2", metrics={"on_time_pct": 95.0, "cost": 12.0})
    _job(workspace, "other-seed", seed=7)
    _job(workspace, "running", status="running", result=None)
    _job(workspace, "other-metrics", metrics={"throughput": 1.0})

    compared = workspace.compare_many(
        "base", ["better", "other-seed", "running", "other-metrics", "missing"]
    )

    assert compared["baseline_id"] == "base"
    by_id = {row["candidate_id"]: row for row in compared["candidates"]}
    assert list(by_id) == ["better", "other-seed", "running", "other-metrics", "missing"]
    assert by_id["better"]["comparable"] is True
    assert by_id["better"]["delta"] == {"on_time_pct": 5.0, "cost": 2.0}
    assert by_id["better"]["compared"]["candidate_scenario"]["id"] == "s2"
    assert by_id["better"]["mismatches"] == []
    for bad, reason in (
        ("other-seed", "matching replication count and seed"),
        ("running", "must be completed"),
        ("other-metrics", "compatible metric contracts"),
        ("missing", "not found"),
    ):
        assert by_id[bad]["comparable"] is False
        assert by_id[bad]["delta"] == {}
        assert any(reason in message for message in by_id[bad]["mismatches"]), by_id[bad]


def test_compare_many_needs_a_completed_baseline(workspace: Workspace) -> None:
    _scenario(workspace, "s1")
    _job(workspace, "base", status="failed", result=None)
    _job(workspace, "cand")
    with pytest.raises(ValueError, match="baseline"):
        workspace.compare_many("base", ["cand"])
    with pytest.raises(KeyError):
        workspace.compare_many("missing", ["cand"])


def test_history_and_compare_over_http(tmp_path: Path) -> None:
    with TestClient(create_app("examples", workspace_root=tmp_path)) as client:
        # A second handle on the same store writes the records the service then reads.
        workspace = WorkspaceRepository(tmp_path)
        _scenario(workspace, "s1", "p1")
        for index in range(3):
            _job(workspace, f"j{index}", project_id="p1")
        _job(workspace, "x", project_id="p2")

        first = client.get("/api/workspace/jobs", params={"project": "p1", "limit": 2})
        assert first.status_code == 200
        assert [row["id"] for row in first.json()] == ["j2", "j1"]
        cursor = first.headers["x-next-cursor"]
        second = client.get(
            "/api/workspace/jobs", params={"project": "p1", "limit": 2, "cursor": cursor}
        )
        assert [row["id"] for row in second.json()] == ["j0"]
        assert "x-next-cursor" not in second.headers
        assert client.get("/api/workspace/jobs", params={"cursor": "zz"}).status_code == 422
        assert client.get("/api/workspace/jobs", params={"since": "nope"}).status_code == 422
        assert len(client.get("/api/workspace/jobs").json()) == 4

        many = client.post(
            "/api/workspace/compare", json={"baseline": "j0", "candidates": ["j1", "nope"]}
        )
        assert many.status_code == 200, many.text
        assert [row["comparable"] for row in many.json()["candidates"]] == [True, False]
        # The pairwise body keeps its strict contract.
        pair = client.post(
            "/api/workspace/compare", json={"baseline_id": "j0", "candidate_id": "j1"}
        )
        assert pair.status_code == 200
        assert pair.json()["delta"] == {"on_time_pct": 0.0, "cost": 0.0}
        assert (
            client.post(
                "/api/workspace/compare", json={"baseline": "j0", "candidates": []}
            ).status_code
            == 422
        )
