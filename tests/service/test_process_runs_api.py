"""What-ifs, run groups, history and compare for process runs over HTTP (TF-007 T-310)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from process_api_helpers import API, OLDER_STATE, ROOT, imported, run, upload, wait
from tests.fakes.process_port import FakeProcessPort

from twinflow.service.app import create_app


def test_a_whatif_is_checked_kept_and_saved(client: TestClient) -> None:
    project = upload(client)
    base = f"{API}/projects/{project['id']}/whatifs"
    bad = client.post(
        base,
        json={
            "label": "Too much",
            "changes": [{"path": "lanes[engineer].available", "value": 1.5}],
        },
    )
    assert bad.status_code == 422
    assert bad.json()["issues"] == [
        {
            "path": "lanes[engineer].available",
            "words": "A share must be between 0 and 1, like 0.9 for 90%.",
        }
    ]

    made = client.post(
        base,
        json={
            "label": "Two engineers, not three",
            "changes": [{"path": "lanes[engineer].people", "value": 2}],
            "save": False,
        },
    )
    assert made.status_code == 201, made.text
    assert made.json() == {
        "id": "two-engineers-not-three",
        "label": "Two engineers, not three",
        "does": "Sets Engineers (people) to 2.",
        "kind": "labor",
        "file": None,
    }
    saved = client.post(
        base,
        json={
            "label": "Two engineers, not three",
            "changes": [{"path": "lanes[engineer].people", "value": 2}],
            "save": True,
        },
    ).json()
    assert saved["id"] == "two-engineers-not-three-2"
    assert saved["file"] == "whatifs/two-engineers-not-three-2.yaml"
    listed = client.get(f"{API}/projects/{project['id']}").json()["whatifs"]
    assert [w["id"] for w in listed] == [
        "cfo-covered",
        "two-engineers-not-three-2",
        "two-engineers-not-three",
    ]


def test_conflicts_name_the_path_and_the_later_winner(client: TestClient) -> None:
    project = upload(client)
    base = f"{API}/projects/{project['id']}/whatifs"
    client.post(
        base,
        json={"label": "More CFOs", "changes": [{"path": "lanes[cfo].people", "value": 3}]},
    )
    found = client.post(f"{base}/conflicts", json={"whatifs": ["cfo-covered", "more-cfos"]})
    assert found.status_code == 200
    assert found.json() == {
        "conflicts": [
            {
                "path": "lanes[cfo].people",
                "label": "CFO people",
                "words": 'Two changes set CFO people. "More CFOs" wins because it comes later '
                "in the list.",
                "winner": "more-cfos",
            }
        ]
    }
    missing = client.post(f"{base}/conflicts", json={"whatifs": ["nope", "cfo-covered"]})
    assert missing.status_code == 404


def test_runs_fan_out_one_job_per_whatif_with_progress(
    client: TestClient, port: FakeProcessPort
) -> None:
    project = imported(client)
    group = run(client, project["id"], "k1", whatifs=[None, "cfo-covered"])
    assert group["group"].startswith("g-")
    assert len(group["jobs"]) == 2
    first, second = group["jobs"]
    assert first["domain"] == "process" and first["request"] == "improve"
    assert first["whatif"] is None and second["whatif"] == {
        "id": "cfo-covered",
        "label": "The bookkeeper covers the CFO",
    }
    assert first["config_version"] == "c1" and first["seed"] == second["seed"] == 7
    assert first["progress"] == {"done": 0, "of": 3, "eta_seconds": None}

    done = wait(client, second["id"])
    assert done["status"] == "completed"
    assert done["progress"]["done"] == 3
    assert done["result"]["config_version"] == "c1"
    assert done["result"]["inputs"]["whatif"]["changes"][0]["path"] == "lanes[cfo].people"
    assert done["sentence"] == done["result"]["headline"]
    assert done["level"] == "very_likely_better"
    # Jobs may finish in any order, so find the call that carried the what-if.
    assert [c["whatifs"][0].name for c in port.calls if c["whatifs"]] == ["cfo-covered.yaml"]
    # The same key replays the same jobs.
    again = run(client, project["id"], "k1", whatifs=[None, "cfo-covered"])
    assert [j["id"] for j in again["jobs"]] == [first["id"], second["id"]]


def test_stack_runs_no_change_and_one_run_with_every_whatif(client: TestClient) -> None:
    project = imported(client)
    client.post(
        f"{API}/projects/{project['id']}/whatifs",
        json={
            "label": "Two engineers",
            "changes": [{"path": "lanes[engineer].people", "value": 2}],
        },
    )
    group = run(client, project["id"], "k2", whatifs=["cfo-covered", "two-engineers"], stack=True)
    plain, stacked = group["jobs"]
    assert plain["whatif"] is None
    assert stacked["whatif"] == {
        "id": "cfo-covered+two-engineers",
        "label": "The bookkeeper covers the CFO + Two engineers",
        "parts": [
            {"id": "cfo-covered", "label": "The bookkeeper covers the CFO"},
            {"id": "two-engineers", "label": "Two engineers"},
        ],
    }
    assert wait(client, stacked["id"])["status"] == "completed"


def test_run_refusals_are_plain(client: TestClient) -> None:
    project = upload(client)
    url = f"{API}/projects/{project['id']}/runs"
    body = {
        "request": "forecast",
        "state": None,
        "whatifs": [None],
        "settings": {"runs": 3, "seed": 7},
        "request_key": "x",
    }
    forecast = client.post(url, json=body)
    assert forecast.status_code == 422
    assert "state" in forecast.json()["detail"]
    not_imported = client.post(url, json={**body, "request": "improve"})
    assert not_imported.status_code == 409
    assert not_imported.json()["detail"] == "Import the project first, then run it."
    client.post(f"{API}/projects/{project['id']}/import", json={})
    no_state = client.post(url, json={**body, "state": "s-2020-01-01", "request_key": "y"})
    assert no_state.status_code == 422
    assert client.post(f"{API}/projects/missing/runs", json=body).status_code == 404


def test_no_run_project_in_the_port_answers_501(tmp_path: Path) -> None:
    class CheckOnly:
        def check_project(self, folder: Path) -> dict[str, object]:
            return FakeProcessPort().check_project(folder)

    app = create_app(ROOT / "examples", workspace_root=tmp_path, process_port=CheckOnly())
    with TestClient(app) as client:
        project = imported(client)
        response = client.post(
            f"{API}/projects/{project['id']}/runs",
            json={
                "request": "improve",
                "state": None,
                "whatifs": [None],
                "settings": {"runs": 2, "seed": 1},
                "request_key": "z",
            },
        )
        assert response.status_code == 501
        assert response.json()["detail"].endswith("The process compiler is not installed.")


def test_history_filters_by_as_of_and_whatif_and_gives_run_rows(client: TestClient) -> None:
    project = imported(client)
    client.put(f"{API}/projects/{project['id']}/files/state.yaml", content=OLDER_STATE)
    normal = run(client, project["id"], "h1", whatifs=[None, "cfo-covered"])["jobs"]
    dated = run(client, project["id"], "h2", request="forecast", state="s-2026-11-24")["jobs"]
    for job in [*normal, *dated]:
        wait(client, job["id"])

    rows = client.get(f"{API}/jobs", params={"project": project["id"]}).json()
    assert [r["id"] for r in rows] == [dated[0]["id"], normal[1]["id"], normal[0]["id"]]
    row = rows[0]
    assert row["project"] == project["id"] and row["project_label"] == "acme"
    assert row["state_as_of"] == "2026-11-24" and row["request"] == "forecast"
    assert row["progress"] is None and row["runs"] == 3 and row["level"] == "most_on_time"
    assert row["sentence"].endswith(".")
    assert row["problem"] is None and row["finished_at"]

    def ids(**params: str) -> list[str]:
        found = client.get(f"{API}/jobs", params={"project": project["id"], **params}).json()
        return [r["id"] for r in found]

    assert ids(as_of="none") == [normal[1]["id"], normal[0]["id"]]
    assert ids(as_of="2026-11-24") == [dated[0]["id"]]
    assert ids(whatif="none") == [dated[0]["id"], normal[0]["id"]]
    assert ids(whatif="cfo-covered") == [normal[1]["id"]]
    assert ids(limit="1") == [dated[0]["id"]]
    page = client.get(f"{API}/jobs", params={"project": project["id"], "limit": 1})
    assert ids(before=page.headers["X-Next-Cursor"]) == [normal[1]["id"], normal[0]["id"]]

    facets = client.get(f"{API}/jobs/facets", params={"project": project["id"]}).json()
    assert facets == {
        "projects": [{"id": project["id"], "label": "acme"}],
        "as_of": ["2026-11-24", None],
        "whatifs": [{"id": "cfo-covered", "label": "The bookkeeper covers the CFO"}],
    }


def test_cancel_stops_a_process_run(tmp_path: Path) -> None:
    slow = FakeProcessPort(seconds_per_run=0.05)
    app = create_app(ROOT / "examples", workspace_root=tmp_path, process_port=slow)
    with TestClient(app) as client:
        project = imported(client)
        job = run(client, project["id"], "c1", settings={"runs": 200, "seed": 7})["jobs"][0]
        client.post(f"{API}/jobs/{job['id']}/cancel")
        stopped = wait(client, job["id"])
        assert stopped["status"] == "canceled"
        assert stopped["sentence"] == "Stopped before it finished."


def test_compare_process_runs_gives_metrics_and_mismatches(client: TestClient) -> None:
    project = imported(client)
    client.put(f"{API}/projects/{project['id']}/files/state.yaml", content=OLDER_STATE)
    now_jobs = run(
        client,
        project["id"],
        "f1",
        request="forecast",
        state="s-2026-12-01",
        whatifs=[None, "cfo-covered"],
    )["jobs"]
    older = run(
        client,
        project["id"],
        "f2",
        request="forecast",
        state="s-2026-11-24",
        settings={"runs": 2, "seed": 7},
    )["jobs"]
    ids = [j["id"] for j in [*now_jobs, *older]]
    for job_id in ids:
        wait(client, job_id)

    compared = client.post(f"{API}/compare", json={"ids": ids})
    assert compared.status_code == 200, compared.text
    body = compared.json()
    assert body["baseline"] == ids[0]
    assert (body["unit"], body["units"]) == ("order", "orders")
    assert [r["label"] for r in body["runs"]] == [
        "No change",
        "The bookkeeper covers the CFO",
        "No change",
    ]
    assert {m["id"]: m["tone"] for m in body["mismatches"]} == {"state": "warn", "runs": "info"}
    runs_mismatch = next(m for m in body["mismatches"] if m["id"] == "runs")
    assert runs_mismatch["runs"] == [ids[2]]
    assert runs_mismatch["rerun"]["body"]["settings"] == {"runs": 3, "seed": 7}
    assert runs_mismatch["rerun"]["body"]["state"] == "s-2026-12-01"
    metrics = {m["id"]: m for m in body["metrics"]}
    assert metrics["on_time_count"]["label"] == "Open orders done on time"
    assert metrics["on_time_count"]["better"] == "higher"
    assert set(metrics["on_time_count"]["values"]) == set(ids)
    assert metrics["clears_days"]["dates"][ids[0]] is not None
    assert metrics["cost_per_job"]["missing"].startswith("A forecast does not work out cost")
    assert "low" not in metrics["on_time_count"]
    assert body["headline"].endswith(".") and body["sentence"].endswith(".")
    assert body["jobs_same"] >= 0

    assert client.post(f"{API}/compare", json={"ids": ids[:1]}).status_code == 409
    assert client.post(f"{API}/compare", json={"ids": [ids[0], "missing"]}).status_code == 404


def test_compare_three_questions_names_each_run_and_keeps_the_table(client: TestClient) -> None:
    """W15: a forecast, an analysis and an improve run compare; only the question differs."""
    project = imported(client)
    ids = []
    for key, request, state in (
        ("q1", "forecast", "s-2026-12-01"),
        ("q2", "analysis", None),
        ("q3", "improve", None),
    ):
        settings = {"runs": 3, "seed": 7, **({"horizon_days": 60} if state else {})}
        job = run(client, project["id"], key, request=request, state=state, settings=settings)
        ids.append(wait(client, job["jobs"][0]["id"])["id"])

    body = client.post(f"{API}/compare", json={"ids": ids}).json()
    assert [r["label"] for r in body["runs"]] == [
        "Forecast · No change",
        "Analysis · No change",
        "Improve · No change",
    ]
    tones = {m["id"]: m["tone"] for m in body["mismatches"]}
    assert tones == {"request": "warn"}
    words = " ".join(f"{m['title']} {m['words']}" for m in body["mismatches"])
    assert "None" not in words and "2026-12-01" not in words
    metrics = {m["id"]: m for m in body["metrics"]}
    assert metrics["on_time_count"]["missing"].endswith("Run a forecast to see it.")
    assert metrics["lead_days_p50"]["missing"].endswith("Run an analysis to see it.")
    charted = [m for m in body["metrics"] if m["chart"]]
    assert 1 <= len(charted) <= 3
    assert all(sum(v is not None for v in m["values"].values()) >= 2 for m in charted)


def test_compare_words_use_plain_dates(client: TestClient) -> None:
    project = imported(client)
    client.put(f"{API}/projects/{project['id']}/files/state.yaml", content=OLDER_STATE)
    ids = []
    for key, state in (("d1", "s-2026-12-01"), ("d2", "s-2026-11-24")):
        job = run(client, project["id"], key, request="forecast", state=state)
        ids.append(wait(client, job["jobs"][0]["id"])["id"])
    body = client.post(f"{API}/compare", json={"ids": ids}).json()
    state = next(m for m in body["mismatches"] if m["id"] == "state")
    assert "Nov 24" in state["words"] and "Dec 1" in state["words"]
    assert state["fix"] == "Run it again from Dec 1"


TABLE_STATE = b"as_of: 2026-12-01\nopen_jobs: data/open-jobs.csv\n"
NEWER_STATE = b"as_of: 2026-12-02\nopen_jobs: data/open-jobs.csv\n"
NEWER_TABLE = b"id,step,due\nBO-2001,post,2026-12-30\n"


def test_a_kept_state_keeps_the_tables_it_names(client: TestClient, port: FakeProcessPort) -> None:
    from process_api_helpers import FILES, OPEN_JOBS

    project = imported(client, {**FILES, "acme/state.yaml": TABLE_STATE})
    pid = project["id"]
    client.put(f"{API}/projects/{pid}/files/state.yaml", content=NEWER_STATE)
    client.put(f"{API}/projects/{pid}/files/data/open-jobs.csv", content=NEWER_TABLE)
    for key, state, table in (
        ("t1", "s-2026-12-01", OPEN_JOBS),
        ("t2", "s-2026-12-02", NEWER_TABLE),
    ):
        job = run(client, pid, key, request="forecast", state=state)["jobs"][0]
        wait(client, job["id"])
        kept: Path = port.calls[-1]["state"]
        assert (kept.parent / "data" / "open-jobs.csv").read_bytes() == table, state
