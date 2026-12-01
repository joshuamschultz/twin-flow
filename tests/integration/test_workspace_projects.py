"""Projects over HTTP: upload a folder or zip, see files, replace a table, import (T-305)."""

from __future__ import annotations

import io
import time
import zipfile
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from twinflow.application.repository import WorkspaceRepository
from twinflow.service.app import create_app
from twinflow.service.settings import ServiceSettings

ROOT = Path(__file__).resolve().parents[2]
API = "/api/workspace"

CAPSULE = b"""schema_version: '0.1'
required_capabilities: [make_to_stock.step]
snapshot: {id: s, as_of: '2026-11-17T08:00:00-06:00', model_revision: '1'}
experiment: {id: e, replications: 1, seed: 1}
assumptions: []
provenance: {}
model:
  domain: make_to_stock
  horizon: 10
  line: {id: press, changeover: {within_family: {cost: 1, output_lost: 0.1},
                                 across_family: {cost: 2, output_lost: 0.5}}}
  products: data/products.csv
"""
PRODUCTS = b"""id,family,abc,demand,run_rate,price,unit_cost,max_storage
GRY-S,grey,A,60,450,12.0,7.2,1500
0042,black,,45,450,12.6,7.56,1125
"""
MORE_PRODUCTS = PRODUCTS + b"BLU-L,blue,B,30,450,13.0,7.8,900\n"


def _upload(client: TestClient, files: dict[str, bytes], name: str = "") -> Any:
    return client.post(
        f"{API}/projects",
        data={"name": name, "paths": list(files)},
        files=[("files", (path.rsplit("/", 1)[-1], data)) for path, data in files.items()],
    )


def _wait(client: TestClient, job_id: str) -> dict[str, Any]:
    for _ in range(200):
        job = client.get(f"{API}/jobs/{job_id}").json()
        if job["status"] not in ("queued", "running"):
            return job
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def test_upload_a_folder_list_it_and_import_it(tmp_path: Path) -> None:
    with TestClient(create_app(ROOT / "examples", workspace_root=tmp_path)) as client:
        created = _upload(
            client,
            {
                "plant/plant.twin.yaml": CAPSULE,
                "plant/data/products.csv": PRODUCTS,
                "plant/whatifs/rush.yaml": b"rush: 2\n",
            },
        )
        assert created.status_code == 201, created.text
        project = created.json()
        assert project["name"] == "plant"
        kinds = {f["path"]: f["kind"] for f in project["files"]}
        assert kinds == {
            "plant.twin.yaml": "capsule",
            "data/products.csv": "table",
            "whatifs/rush.yaml": "whatif",
        }
        assert client.get(f"{API}/projects").json()[0]["id"] == project["id"]
        assert client.get(f"{API}/projects/{project['id']}").json() == project

        imported = client.post(f"{API}/projects/{project['id']}/import", json={})
        assert imported.status_code == 201, imported.text
        scenario = imported.json()
        assert scenario["project_id"] == project["id"]
        assert len(scenario["capsule"]["model"]["products"]) == 2

        # Replace a table, import again: a new scenario version with the new rows.
        replaced = client.put(
            f"{API}/projects/{project['id']}/files/data/products.csv", content=MORE_PRODUCTS
        )
        assert replaced.status_code == 200, replaced.text
        again = client.post(
            f"{API}/projects/{project['id']}/import",
            json={"file": "plant.twin.yaml", "name": "Plant v2"},
        ).json()
        assert again["name"] == "Plant v2"
        assert len(again["capsule"]["model"]["products"]) == 3
        assert again["digest"] != scenario["digest"]

        job = client.post(
            f"{API}/scenarios/{again['id']}/evaluate", json={"reps": 1, "request_key": "p1"}
        ).json()
        assert job["project_id"] == project["id"]
        assert job["domain"] == "make_to_stock"
        assert _wait(client, job["id"])["project_id"] == project["id"]

        operations = {
            (event["operation"], event["object_kind"])
            for event in WorkspaceRepository(tmp_path).audit_events()
        }
        assert {("project_create", "project"), ("project_file_put", "project")} <= operations
        assert ("project_import", "project") in operations


def test_upload_a_zip(tmp_path: Path) -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("plant/plant.twin.yaml", CAPSULE)
        archive.writestr("plant/data/products.csv", PRODUCTS)
    with TestClient(create_app(ROOT / "examples", workspace_root=tmp_path)) as client:
        created = client.post(
            f"{API}/projects",
            data={"name": "Zipped"},
            files={"archive": ("plant.zip", buffer.getvalue(), "application/zip")},
        )
        assert created.status_code == 201, created.text
        assert created.json()["name"] == "Zipped"
        assert {f["path"] for f in created.json()["files"]} == {
            "plant.twin.yaml",
            "data/products.csv",
        }


def test_unsafe_uploads_and_edits_are_refused(tmp_path: Path) -> None:
    with TestClient(create_app(ROOT / "examples", workspace_root=tmp_path)) as client:
        assert _upload(client, {"../evil.csv": b"x"}).status_code == 422
        assert client.post(f"{API}/projects", data={"name": "Empty"}).status_code == 422
        assert client.get(f"{API}/projects").json() == []
        project = _upload(client, {"plant.twin.yaml": CAPSULE}).json()
        base = f"{API}/projects/{project['id']}/files"
        assert client.put(f"{base}/..%2Fescape.csv", content=b"x").status_code in (404, 422)
        assert client.delete(f"{base}/missing.csv").status_code == 404
        assert client.get(f"{API}/projects/missing").status_code == 404
        assert not (tmp_path / "projects" / "escape.csv").exists()


def test_import_names_the_capsule_when_there_is_no_single_choice(tmp_path: Path) -> None:
    with TestClient(create_app(ROOT / "examples", workspace_root=tmp_path)) as client:
        none = _upload(client, {"data/products.csv": PRODUCTS}).json()
        refused = client.post(f"{API}/projects/{none['id']}/import", json={})
        assert refused.status_code == 422
        assert ".twin.yaml" in refused.json()["detail"]

        two = _upload(
            client,
            {"a.twin.yaml": CAPSULE, "b.twin.yaml": CAPSULE, "data/products.csv": PRODUCTS},
        ).json()
        refused = client.post(f"{API}/projects/{two['id']}/import", json={})
        assert refused.status_code == 422
        assert "a.twin.yaml" in refused.json()["detail"]
        chosen = client.post(f"{API}/projects/{two['id']}/import", json={"file": "b.twin.yaml"})
        assert chosen.status_code == 201
        missing = client.post(f"{API}/projects/{two['id']}/import", json={"file": "c.twin.yaml"})
        assert missing.status_code == 404
        # A capsule pointing at a missing table names the file in the refusal.
        client.delete(f"{API}/projects/{two['id']}/files/data/products.csv")
        broken = client.post(f"{API}/projects/{two['id']}/import", json={"file": "a.twin.yaml"})
        assert broken.status_code == 422
        assert "data/products.csv" in broken.json()["detail"]


def test_project_size_limits_come_from_the_service_settings(tmp_path: Path) -> None:
    settings = ServiceSettings(max_project_bytes=2_000, max_project_file_bytes=1_000)
    app = create_app(ROOT / "examples", workspace_root=tmp_path, settings=settings)
    with TestClient(app) as client:
        # A file over the per-file bound is refused by the project rules.
        assert _upload(client, {"data/big.csv": b"x" * 1_500}).status_code == 422
        project = _upload(client, {"plant.twin.yaml": CAPSULE[:500]}).json()
        put = client.put(f"{API}/projects/{project['id']}/files/data/big.csv", content=b"x" * 1_500)
        assert put.status_code == 422
        # A body far past the upload bound never reaches the route.
        huge = _upload(client, {"data/huge.csv": b"x" * 1_200_000})
        assert huge.status_code == 413
