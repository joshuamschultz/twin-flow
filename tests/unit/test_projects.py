"""Projects: one folder per project, the same layout as the CLI (TF-007 T-305, D-181).

A project is uploaded as files with relative paths or as one zip, stored under
`<root>/projects/<id>/`, listed with sizes and kinds, edited one file at a time, and
imported through the capsule path with its files read from the project folder.
"""

from __future__ import annotations

import io
import stat
import zipfile
from pathlib import Path

import pytest

from twinflow.application.projects import ProjectError, ProjectLimits, ProjectStore, file_kind
from twinflow.application.repository import WorkspaceRepository

TWIN = b"canvas: process.json\n"


def _store(tmp_path: Path, **limits: int) -> ProjectStore:
    repository = WorkspaceRepository(tmp_path / "ws")
    return ProjectStore(repository, ProjectLimits(**limits))


def _zip(entries: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return buffer.getvalue()


@pytest.mark.parametrize(
    ("path", "kind"),
    [
        ("twin.yaml", "config"),
        ("process-defaults.yaml", "config"),
        ("model.yaml", "config"),
        ("state.yaml", "state"),
        ("data/open-jobs.csv", "table"),
        ("data/labor.json", "table"),
        ("data/resources.xlsx", "table"),
        ("whatifs/rush.yaml", "whatif"),
        ("process.json", "canvas"),
        ("plant.twin.yaml", "capsule"),
        ("README.md", "other"),
    ],
)
def test_file_kind_follows_the_cli_folder_layout(path: str, kind: str) -> None:
    assert file_kind(path) == kind


def test_files_with_relative_paths_become_one_project_folder(tmp_path: Path) -> None:
    store = _store(tmp_path)
    project = store.create(
        "Office",
        [
            ("acme/twin.yaml", TWIN),
            ("acme/process.json", b"{}"),
            ("acme/data/open-jobs.csv", b"id,qty\nA,1\n"),
        ],
    )
    # The one shared top folder is the project root, as when a folder is dropped.
    folder = store.folder(project["id"])
    assert folder == tmp_path / "ws" / "projects" / project["id"]
    assert (folder / "twin.yaml").read_bytes() == TWIN
    files = {item["path"]: item for item in project["files"]}
    assert set(files) == {"twin.yaml", "process.json", "data/open-jobs.csv"}
    assert files["data/open-jobs.csv"] == {
        "path": "data/open-jobs.csv",
        "size": 11,
        "kind": "table",
    }
    assert store.get(project["id"]) == project
    assert [item["id"] for item in store.list()] == [project["id"]]


def test_a_zip_becomes_the_same_project_folder(tmp_path: Path) -> None:
    store = _store(tmp_path)
    project = store.create_from_zip(
        "Zipped", _zip({"acme/twin.yaml": TWIN, "acme/whatifs/rush.yaml": b"rush: 2\n"})
    )
    assert {item["path"] for item in project["files"]} == {"twin.yaml", "whatifs/rush.yaml"}


@pytest.mark.parametrize(
    "bad",
    ["../evil.csv", "/etc/passwd", "a/../../b.csv", "C:/x.csv", "a\\b.csv", "", "a/./b", "x\0y"],
)
def test_paths_outside_the_project_are_refused(tmp_path: Path, bad: str) -> None:
    store = _store(tmp_path)
    with pytest.raises(ProjectError):
        store.create("Bad", [(bad, b"x"), ("twin.yaml", TWIN)])
    assert store.list() == []
    # No partial folder is left behind.
    assert list((tmp_path / "ws" / "projects").iterdir()) == []


def test_zip_entries_outside_the_project_are_refused(tmp_path: Path) -> None:
    store = _store(tmp_path)
    with pytest.raises(ProjectError, match="inside the project"):
        store.create_from_zip("Bad", _zip({"../evil.csv": b"x"}))
    assert store.list() == []


def test_zip_symlinks_are_refused(tmp_path: Path) -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        link = zipfile.ZipInfo("data/link.csv")
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        archive.writestr(link, "/etc/passwd")
    with pytest.raises(ProjectError, match="link"):
        _store(tmp_path).create_from_zip("Bad", buffer.getvalue())


def test_size_and_count_limits_are_enforced(tmp_path: Path) -> None:
    store = _store(tmp_path, max_file_bytes=10, max_total_bytes=15, max_files=2)
    with pytest.raises(ProjectError, match="larger than"):
        store.create("Big", [("data/a.csv", b"x" * 11)])
    with pytest.raises(ProjectError, match="together"):
        store.create("Big", [("a.csv", b"x" * 8), ("b.csv", b"x" * 8)])
    with pytest.raises(ProjectError, match="files"):
        store.create("Many", [("a.csv", b"1"), ("b.csv", b"1"), ("c.csv", b"1")])
    assert store.list() == []


def test_a_zip_bomb_is_refused_before_it_is_written(tmp_path: Path) -> None:
    store = _store(tmp_path, max_total_bytes=1_000_000, max_file_bytes=1_000_000)
    with pytest.raises(ProjectError):
        store.create_from_zip("Bomb", _zip({"data/bomb.csv": b"0" * 5_000_000}))
    # A high ratio alone is refused too, even inside the byte limits.
    ratio = _store(tmp_path / "r", max_compression_ratio=10)
    with pytest.raises(ProjectError, match="compress"):
        ratio.create_from_zip("Bomb", _zip({"data/bomb.csv": b"0" * 100_000}))


def test_a_file_can_be_replaced_added_and_deleted(tmp_path: Path) -> None:
    store = _store(tmp_path)
    project = store.create("Office", [("twin.yaml", TWIN), ("data/labor.csv", b"id\nA\n")])
    replaced = store.put_file(project["id"], "data/labor.csv", b"id\nA\nB\n")
    assert {f["path"]: f["size"] for f in replaced["files"]}["data/labor.csv"] == 7
    added = store.put_file(project["id"], "state.yaml", b"as_of: 2026-12-01\n")
    assert "state.yaml" in {f["path"] for f in added["files"]}
    removed = store.delete_file(project["id"], "data/labor.csv")
    assert {f["path"] for f in removed["files"]} == {"twin.yaml", "state.yaml"}
    assert removed["updated_at"] >= project["updated_at"]
    with pytest.raises(ProjectError):
        store.put_file(project["id"], "../outside.csv", b"x")
    with pytest.raises(KeyError):
        store.delete_file(project["id"], "missing.csv")
    with pytest.raises(KeyError):
        store.get("missing")


def test_a_symlink_planted_in_the_folder_is_never_followed(tmp_path: Path) -> None:
    store = _store(tmp_path)
    project = store.create("Office", [("twin.yaml", TWIN)])
    outside = tmp_path / "outside"
    outside.mkdir()
    (store.folder(project["id"]) / "data").symlink_to(outside, target_is_directory=True)
    with pytest.raises(ProjectError, match="link"):
        store.put_file(project["id"], "data/x.csv", b"x")
    assert not (outside / "x.csv").exists()
    # The listing skips links instead of reading through them.
    assert {f["path"] for f in store.get(project["id"])["files"]} == {"twin.yaml"}
