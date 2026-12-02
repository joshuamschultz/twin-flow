"""Clients, the portfolio and its refresh; the live builder (TF-007 T-310 B.7, T-291)."""

from __future__ import annotations

from fastapi.testclient import TestClient
from process_api_helpers import API, FILES, canvas_without_client, imported, run, upload, wait


def test_clients_group_projects_by_the_canvas_client(client: TestClient) -> None:
    upload(client)
    upload(client, {**FILES, "acme/process.json": canvas_without_client()}, name="Loose")
    assert client.get(f"{API}/clients").json() == [
        {"id": "acme", "label": "Acme", "projects": 1},
        {"id": "no-client", "label": "No client", "projects": 1},
    ]


def test_portfolio_marks_not_run_then_ran_then_stale(client: TestClient) -> None:
    project = imported(client)
    url = f"{API}/clients/acme/portfolio"
    empty = client.get(url).json()
    assert empty["client"]["missing"] == 1 and empty["client"]["ran"] == 0
    assert empty["processes"][0]["status"] == "not_run"
    assert empty["processes"][0]["project"] == project["id"]

    job = run(client, project["id"], "p1")["jobs"][0]
    wait(client, job["id"])
    ran = client.get(url).json()
    assert ran["client"]["ran"] == 1 and ran["client"]["stale"] == 0
    row = ran["processes"][0]
    assert (row["project"], row["run_id"], row["setup_label"]) == (
        project["id"],
        job["id"],
        "Setup 1",
    )
    assert row["stale"] is None and ran["refresh"] is None
    assert ran["changes"][0]["run_id"] == job["id"]

    setup = f"{API}/projects/{project['id']}/setup"
    client.put(f"{setup}/draft", json={"changes": [{"path": "lanes[setter].people", "value": 3}]})
    client.post(f"{setup}/save", json={"based_on": "c1"})
    stale = client.get(url).json()
    assert stale["client"]["stale"] == 1
    assert stale["processes"][0]["stale"].endswith("This run used Setup 1.")
    assert stale["cautions"][0]["id"] == "out_of_date"

    refreshed = client.post(
        f"{API}/clients/acme/refresh", json={"only": "stale", "request_key": "r1"}
    )
    assert refreshed.status_code == 202, refreshed.text
    jobs = refreshed.json()["jobs"]
    assert len(jobs) == 1 and jobs[0]["config_version"] == "c2"
    assert refreshed.json()["group"].startswith("g-refresh")
    wait(client, jobs[0]["id"])
    assert client.get(url).json()["client"]["stale"] == 0

    assert client.get(f"{API}/clients/nobody/portfolio").status_code == 404
    exported = client.get(f"{API}/clients/acme/portfolio/export")
    assert exported.status_code == 200, exported.text
    assert exported.headers["content-type"].startswith("text/html")
    assert 'filename="acme-portfolio.html"' in exported.headers["content-disposition"]
    page = exported.text
    assert "/*__TWINFLOW_DATA__*/" not in page and '"view":"portfolio"' in page
    assert "<title>Acme: every process</title>" in page
    assert client.get(f"{API}/clients/nobody/portfolio/export").status_code == 404


def test_live_meta_and_a_live_run_capped_at_20(client: TestClient) -> None:
    project = imported(client)
    base = f"{API}/projects/{project['id']}/live"
    meta = client.get(f"{base}/meta")
    assert meta.status_code == 200 and meta.json()["max_runs"] == 20
    started = client.post(
        base,
        json={
            "label": "My mix 1",
            "based_on": "L1",
            "assign": {"invoice": "overseas_team"},
            "runs": 50,
            "seed": 3,
        },
    )
    assert started.status_code == 202, started.text
    job = started.json()
    assert job["request"] == "live" and job["reps"] == 20
    done = wait(client, job["id"])
    assert done["status"] == "completed"
    assert done["result"]["runs"] == 20 and "scenario" in done["result"]
    assert client.get(f"{API}/projects/missing/live/meta").status_code == 404
