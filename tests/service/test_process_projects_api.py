"""Process projects over HTTP: rows, detail, files, states by as_of, import (TF-007 T-310)."""

from __future__ import annotations

import io
import zipfile

from fastapi.testclient import TestClient
from process_api_helpers import API, FILES, OLDER_STATE, STATE, imported, upload


def test_list_rows_and_detail_have_the_b1_shape(client: TestClient) -> None:
    project = upload(client)
    assert project["label"] == project["name"] == "acme"
    assert project["process_type"] == "Front office"
    assert project["client"] == {"id": "acme", "label": "Acme"}
    assert (project["unit"], project["units"]) == ("order", "orders")
    assert project["status"] == "ready" and project["problems"] == 0
    assert project["warnings"] == 0 and project["imported"] is None
    files = {f["path"]: f for f in project["files"]}
    assert files["data/open-jobs.csv"]["facts"] == "2 rows"
    assert files["data/open-jobs.csv"]["table"] == "open_jobs"
    assert files["state.yaml"]["kind"] == "state"
    assert {f["status"] for f in files.values()} == {"ok"}
    assert not any(f["changed"] for f in files.values())
    assert project["whatifs"] == [
        {
            "id": "cfo-covered",
            "label": "The bookkeeper covers the CFO",
            "does": "A part-time bookkeeper does the CFO's steps on Dec 8 to 12.",
            "kind": "labor",
            "file": "whatifs/cfo-covered.yaml",
        }
    ]
    assert project["key_numbers"][0]["rows"][0]["key"] is True
    assert project["suggested"]["runs"] == 30

    rows = client.get(f"{API}/projects").json()
    assert rows[0]["files"] == len(FILES)
    assert {"state_as_of", "runs", "last_run", "created_at"} <= set(rows[0])
    assert client.get(f"{API}/projects/{project['id']}").json() == project


def test_a_problem_in_a_table_blocks_the_import_with_issues(client: TestClient) -> None:
    bad = {**FILES, "acme/data/open-jobs.csv": b"id,step\nBO-1044,Post payment\n"}
    project = upload(client, bad)
    assert project["status"] == "needs_fixes" and project["problems"] == 1
    issue = project["issues"][0]
    assert issue["row"] == 2 and issue["column"] == "step"
    assert issue["peek"]["bad_column"] == "step"
    assert {f["path"]: f["status"] for f in project["files"]}["data/open-jobs.csv"] == "problem"

    refused = client.post(f"{API}/projects/{project['id']}/import", json={})
    assert refused.status_code == 409
    assert refused.json()["issues"][0]["file"] == "data/open-jobs.csv"
    assert "problem" in refused.json()["detail"]


def test_import_records_setup_1_and_marks_files_changed_after_it(client: TestClient) -> None:
    project = imported(client)
    assert project["status"] == "imported"
    assert project["imported"]["config_version"] == "c1"
    assert project["imported"]["label"] == "Setup 1"
    assert project["changed_since_import"] == 0

    changed = client.put(
        f"{API}/projects/{project['id']}/files/twin.yaml", content=FILES["acme/twin.yaml"] + b"#\n"
    ).json()
    assert changed["changed_since_import"] == 1
    assert {f["path"]: f["changed"] for f in changed["files"]}["twin.yaml"] is True
    again = client.post(f"{API}/projects/{project['id']}/import", json={}).json()
    assert again["imported"]["config_version"] == "c2"
    assert again["changed_since_import"] == 0


def test_every_state_upload_is_kept_by_its_as_of(client: TestClient) -> None:
    project = upload(client)
    assert [s["id"] for s in project["states"]] == ["s-2026-12-01"]
    assert project["states"][0]["newest"] is True
    assert project["states"][0]["open_jobs"] == 3
    assert project["states"][0]["words"] == "3 open orders. The CFO is out Dec 8 to 12."

    older = client.put(f"{API}/projects/{project['id']}/files/state.yaml", content=OLDER_STATE)
    states = older.json()["states"]
    assert [s["as_of"] for s in states] == ["2026-12-01", "2026-11-24"]
    assert states[1]["words"] == "2 open orders. Nobody out."
    assert "newest" not in states[1]
    assert older.json()["state_as_of"] == "2026-12-01"
    # The kept copies live in the workspace store, not in the project folder.
    files = {f["path"] for f in older.json()["files"]}
    assert files == {p.split("/", 1)[1] for p in FILES}
    assert client.get(f"{API}/projects/{project['id']}/files/state.yaml?preview=20").json() == {
        "kind": "state",
        "text": OLDER_STATE.decode(),
    }
    assert STATE  # the first load is still listed above


def test_file_preview_and_download(client: TestClient) -> None:
    project = upload(client)
    base = f"{API}/projects/{project['id']}"
    table = client.get(f"{base}/files/data/open-jobs.csv?preview=1").json()
    assert table == {
        "kind": "table",
        "columns": ["id", "step", "due"],
        "rows": [["BO-1041", "shipout", "2026-12-04"]],
        "total_rows": 2,
    }
    raw = client.get(f"{base}/files/data/open-jobs.csv")
    assert raw.content == FILES["acme/data/open-jobs.csv"]
    assert client.get(f"{base}/files/missing.csv?preview=5").status_code == 404

    download = client.get(f"{base}/download")
    assert download.status_code == 200
    assert download.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(download.content)) as bundle:
        assert set(bundle.namelist()) == {p.split("/", 1)[1] for p in FILES}


def test_import_takes_no_body(client: TestClient) -> None:
    """The Projects page posts the import with no body (W15 end to end)."""
    project = upload(client)
    done = client.post(f"{API}/projects/{project['id']}/import")
    assert done.status_code == 201, done.text
    assert done.json()["imported"]["label"] == "Setup 1"


def test_project_names_the_setup_the_next_import_makes(client: TestClient) -> None:
    project = upload(client)
    assert project["next_setup"] == "Setup 1"
    done = client.post(f"{API}/projects/{project['id']}/import").json()
    assert done["next_setup"] == "Setup 2"
