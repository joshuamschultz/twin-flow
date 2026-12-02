"""Project folders in the workspace (TF-007 T-305, D-181).

A project is one folder with the same layout the CLI reads::

    <project>/
      twin.yaml              config
      process.json           canvas
      process-defaults.yaml  config
      state.yaml             state
      data/*.csv|json|xlsx   tables
      whatifs/*.yaml         what-ifs
      *.twin.yaml            scenario capsules

It is uploaded as files with relative paths or as one zip and kept under
``<workspace>/projects/<id>/``. Every path is checked before a byte is written: no ``..``,
no absolute path, no links, bounded sizes and counts, and a zip bomb guard. The service
reads the folder back without following links.
"""

from __future__ import annotations

import builtins
import io
import os
import re
import shutil
import stat
import threading
import uuid
import zipfile
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

from twinflow.application.repository import WorkspaceRepository

KIND = "projects"
CAPSULE_SUFFIX = ".twin.yaml"
# Folders of the layout itself; an upload whose files all sit in one of them keeps it.
LAYOUT_FOLDERS = frozenset({"data", "whatifs", "runs"})
TABLE_SUFFIXES = (".csv", ".json", ".xlsx")
YAML_SUFFIXES = (".yaml", ".yml")
_DRIVE = re.compile(r"^[A-Za-z]:")
_MAX_PATH_CHARS = 1024
_MAX_PART_CHARS = 255


class ProjectError(ValueError):
    """An upload or edit the project folder refuses, in plain words."""


@dataclass(frozen=True)
class ProjectLimits:
    """Bounds on one project folder; the service settings can tighten or widen them."""

    max_files: int = 500
    max_file_bytes: int = 20_971_520
    max_total_bytes: int = 52_428_800
    max_compression_ratio: int = 500
    max_depth: int = 10


def _now() -> str:
    return datetime.now(UTC).isoformat()


def file_kind(path: str) -> str:
    """What a file is in the project layout: config, state, table, whatif, canvas, capsule."""
    pure = PurePosixPath(path)
    name = pure.name.lower()
    top = pure.parts[0].lower() if len(pure.parts) > 1 else ""
    if name.endswith(CAPSULE_SUFFIX):
        return "capsule"
    if top == "whatifs" and name.endswith(YAML_SUFFIXES):
        return "whatif"
    if top == "data" and name.endswith(TABLE_SUFFIXES):
        return "table"
    if name in ("state.yaml", "state.yml"):
        return "state"
    if name.endswith(".csv") or name.endswith(".xlsx"):
        return "table"
    if name.endswith(".json"):
        return "canvas"
    if name.endswith(YAML_SUFFIXES):
        return "config"
    return "other"


def safe_path(name: str, max_depth: int) -> str:
    """The relative POSIX path `name` names inside a project, or a refusal."""
    refusal = ProjectError(
        f"{name!r} must be a relative path inside the project, like data/open-jobs.csv."
    )
    if (
        not name
        or len(name) > _MAX_PATH_CHARS
        or "\0" in name
        or "\\" in name
        or name.startswith("/")
        or _DRIVE.match(name)
    ):
        raise refusal
    parts = name.split("/")
    if any(part in ("", ".", "..") or len(part) > _MAX_PART_CHARS for part in parts):
        raise refusal
    if len(parts) > max_depth:
        raise ProjectError(f"{name} is nested more than {max_depth} folders deep.")
    return "/".join(parts)


def _strip_shared_root(paths: Sequence[str]) -> tuple[list[str], str | None]:
    """Drop the one top folder every path shares, as when a whole folder is dropped."""
    tops = {path.split("/", 1)[0] for path in paths}
    if (
        len(tops) == 1
        and all("/" in path for path in paths)
        and next(iter(tops)) not in LAYOUT_FOLDERS
    ):
        root = next(iter(tops))
        return [path.split("/", 1)[1] for path in paths], root
    return list(paths), None


class ProjectStore:
    """Project folders under `<workspace>/projects/` with their records in the repository."""

    def __init__(self, repository: WorkspaceRepository, limits: ProjectLimits | None = None):
        self.repository = repository
        self.limits = limits or ProjectLimits()
        self.root = repository.root / "projects"
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    # Reading -----------------------------------------------------------------------

    def folder(self, project_id: str) -> Path:
        """The folder of a known project; KeyError otherwise."""
        self.repository.get(KIND, project_id)
        return self.root / project_id

    def get(self, project_id: str) -> dict[str, Any]:
        record = self.repository.get(KIND, project_id)
        return {**record, "files": self._files(self.root / project_id)}

    def list(self, limit: int = 100) -> list[dict[str, Any]]:
        return [self.get(record["id"]) for record in self.repository.list(KIND, limit)]

    def capsules(self, project_id: str) -> builtins.list[str]:
        """The scenario capsule files (`*.twin.yaml`) in the project."""
        return [f["path"] for f in self.get(project_id)["files"] if f["kind"] == "capsule"]

    def resolve(self, project_id: str, path: str) -> Path:
        """The on-disk file `path` names in the project; KeyError when it is not a file."""
        relative = safe_path(path, self.limits.max_depth)
        target = self._target(self.folder(project_id), relative)
        if not target.is_file() or target.is_symlink():
            raise KeyError(path)
        return target

    def _files(self, folder: Path) -> builtins.list[dict[str, Any]]:
        files: builtins.list[dict[str, Any]] = []
        for current, directories, names in os.walk(folder, followlinks=False):
            base = Path(current)
            directories[:] = sorted(d for d in directories if not (base / d).is_symlink())
            for name in sorted(names):
                entry = base / name
                info = entry.lstat()
                if not stat.S_ISREG(info.st_mode):
                    continue
                relative = entry.relative_to(folder).as_posix()
                files.append({"path": relative, "size": info.st_size, "kind": file_kind(relative)})
        return sorted(files, key=lambda item: str(item["path"]))

    # Creating ----------------------------------------------------------------------

    def create(self, name: str, files: Iterable[tuple[str, bytes]]) -> dict[str, Any]:
        """A new project from files with relative paths."""
        entries = builtins.list(files)
        self._check_count(len(entries))
        paths = [safe_path(path, self.limits.max_depth) for path, _ in entries]
        for path, (_, data) in zip(paths, entries, strict=True):
            self._check_file_size(path, len(data))
        self._check_total(sum(len(data) for _, data in entries))
        stripped, root = _strip_shared_root(paths)
        if len(set(stripped)) != len(stripped):
            raise ProjectError("Two uploaded files have the same path.")
        return self._write_new(
            name or root or "Untitled project",
            [(path, data) for path, (_, data) in zip(stripped, entries, strict=True)],
        )

    def create_from_zip(self, name: str, archive: bytes) -> dict[str, Any]:
        """A new project from one zip; every entry is checked before it is read."""
        try:
            with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
                members = [info for info in bundle.infolist() if not info.is_dir()]
                self._check_count(len(members))
                for info in members:
                    self._check_zip_entry(info)
                self._check_total(sum(info.file_size for info in members))
                files = [(info.filename, self._read_member(bundle, info)) for info in members]
        except zipfile.BadZipFile as exc:
            raise ProjectError("The upload is not a readable zip file.") from exc
        self._check_total(sum(len(data) for _, data in files))
        return self.create(name, files)

    def _check_zip_entry(self, info: zipfile.ZipInfo) -> None:
        mode = info.external_attr >> 16
        if stat.S_ISLNK(mode):
            raise ProjectError(f"{info.filename} is a link; a project holds plain files only.")
        if info.flag_bits & 0x1:
            raise ProjectError(f"{info.filename} is encrypted; upload it without a password.")
        try:
            safe_path(info.filename, self.limits.max_depth)
        except ProjectError as exc:
            raise ProjectError(
                f"{info.filename} must be inside the project; the zip names a path outside it."
            ) from exc
        self._check_file_size(info.filename, info.file_size)
        if info.file_size > max(info.compress_size, 1) * self.limits.max_compression_ratio:
            raise ProjectError(
                f"{info.filename} compresses more than {self.limits.max_compression_ratio} "
                "to 1; that looks like a zip bomb."
            )

    def _read_member(self, bundle: zipfile.ZipFile, info: zipfile.ZipInfo) -> bytes:
        # The header sizes can lie: read at most one byte past the limit.
        with bundle.open(info) as member:
            data = member.read(self.limits.max_file_bytes + 1)
        self._check_file_size(info.filename, len(data))
        return data

    def _write_new(self, name: str, files: builtins.list[tuple[str, bytes]]) -> dict[str, Any]:
        project_id = uuid.uuid4().hex
        incoming = self.root / f".incoming-{project_id}"
        try:
            incoming.mkdir()
            for path, data in files:
                target = incoming / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
            now = _now()
            record = {"id": project_id, "name": name.strip()[:160], "created_at": now}
            record["updated_at"] = now
            os.rename(incoming, self.root / project_id)
        except BaseException:
            shutil.rmtree(incoming, ignore_errors=True)
            raise
        try:
            self.repository.create(KIND, project_id, record)
        except BaseException:
            shutil.rmtree(self.root / project_id, ignore_errors=True)
            raise
        self.repository.append_audit(now, "project_create", "project", project_id, "created")
        return self.get(project_id)

    # Editing -----------------------------------------------------------------------

    def put_file(self, project_id: str, path: str, data: bytes) -> dict[str, Any]:
        """Replace or add one file."""
        relative = safe_path(path, self.limits.max_depth)
        self._check_file_size(relative, len(data))
        with self._lock:
            folder = self.folder(project_id)
            target = self._target(folder, relative)
            files = {f["path"]: f["size"] for f in self._files(folder)}
            existing = files.pop(relative, None)
            self._check_count(len(files) + 1)
            self._check_total(sum(files.values()) + len(data))
            outcome = "replaced" if existing is not None else "added"
            target.parent.mkdir(parents=True, exist_ok=True)
            partial = target.with_name(f".{target.name}.{uuid.uuid4().hex}.part")
            try:
                partial.write_bytes(data)
                os.replace(partial, target)
            finally:
                partial.unlink(missing_ok=True)
            self._touch(project_id, "project_file_put", outcome)
        return self.get(project_id)

    def delete_file(self, project_id: str, path: str) -> dict[str, Any]:
        """Remove one file; KeyError when it is not there."""
        relative = safe_path(path, self.limits.max_depth)
        with self._lock:
            folder = self.folder(project_id)
            target = self._target(folder, relative)
            if target.is_symlink() or not target.is_file():
                raise KeyError(path)
            target.unlink()
            parent = target.parent
            while parent != folder and not any(parent.iterdir()):
                parent.rmdir()
                parent = parent.parent
            self._touch(project_id, "project_file_delete", "deleted")
        return self.get(project_id)

    def _target(self, folder: Path, relative: str) -> Path:
        """`folder/relative`, refusing any link on the way so nothing escapes the folder."""
        current = folder
        for part in relative.split("/"):
            current = current / part
            if current.is_symlink():
                raise ProjectError(f"{relative} goes through a link; a project holds plain files.")
        if not current.resolve().is_relative_to(folder.resolve()):
            raise ProjectError(f"{relative} must be inside the project.")
        return current

    def _touch(self, project_id: str, operation: str, outcome: str) -> None:
        now = _now()
        record = self.repository.get(KIND, project_id)
        record["updated_at"] = now
        self.repository.update(KIND, project_id, record)
        self.repository.append_audit(now, operation, "project", project_id, outcome)

    # Limits ------------------------------------------------------------------------

    def _check_count(self, count: int) -> None:
        if count > self.limits.max_files:
            raise ProjectError(f"A project holds at most {self.limits.max_files} files.")

    def _check_file_size(self, path: str, size: int) -> None:
        if size > self.limits.max_file_bytes:
            raise ProjectError(f"{path} is larger than {self.limits.max_file_bytes} bytes.")

    def _check_total(self, size: int) -> None:
        if size > self.limits.max_total_bytes:
            raise ProjectError(
                f"The project files together are larger than {self.limits.max_total_bytes} bytes."
            )
