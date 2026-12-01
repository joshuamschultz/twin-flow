"""What the workspace keeps beside a process project folder (TF-007 T-310, D-184, D-189).

Under `<workspace>/process/<project id>/`, never inside the project folder:

    states/<as_of>/state.yaml    every state load, kept by its as_of date, with the
    states/<as_of>/data/...      tables it names (open jobs, calendar), as they were then
    whatifs/<id>.json            what-ifs made in the UI and not saved to the project
    setups/index.json            the setup versions: label, time, note
    setups/<n>/<config files>    the config files of each saved setup, so old runs open
    draft/draft.json             the open setup draft: based_on and its edits
"""

from __future__ import annotations

import builtins
import hashlib
import json
import re
import shutil
import threading
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, cast

from twinflow.application.process_port import CONFIG_FILES, read_yaml

_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,79}$")
STATE_NAME = "state.yaml"
_TABLE_SUFFIXES = (".csv", ".json", ".xlsx")


def now() -> str:
    return datetime.now(UTC).isoformat()


def slug(text: str) -> str:
    """A machine id from plain words: `Two engineers, not three` -> `two-engineers-not-three`."""
    words = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return words[:60].strip("-") or "change"


def config_digest(files: dict[str, str]) -> str:
    body = json.dumps(files, sort_keys=True).encode()
    return hashlib.sha256(body).hexdigest()[:8]


def version_id(number: int) -> str:
    return f"c{number}"


def version_number(version: str) -> int:
    if not re.fullmatch(r"c[1-9]\d{0,5}", version):
        raise KeyError(version)
    return int(version[1:])


class ProcessStore:
    """Files the workspace keeps for each process project."""

    def __init__(self, root: Path) -> None:
        self.root = root / "process"
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def lock(self) -> threading.RLock:
        return self._lock

    def base(self, project_id: str) -> Path:
        if not _ID.fullmatch(project_id) and not re.fullmatch(r"[0-9a-f]{32}", project_id):
            raise KeyError(project_id)
        return self.root / project_id

    # States by as_of (D-184) -------------------------------------------------------

    def keep_state(
        self, project_id: str, data: bytes, tables: dict[str, bytes] | None = None
    ) -> str | None:
        """Keep one state load and the tables it names by its as_of; the as_of, or None."""
        parsed = read_yaml_bytes(data)
        as_of = str(parsed.get("as_of", ""))[:10] if isinstance(parsed, dict) else ""
        if not _DATE.fullmatch(as_of):
            return None
        states = self.base(project_id) / "states"
        target = states / as_of
        shutil.rmtree(target, ignore_errors=True)
        target.mkdir(parents=True, exist_ok=True)
        (target / STATE_NAME).write_bytes(data)
        for name, body in (tables or {}).items():
            path = target / name
            if not path.resolve().is_relative_to(target.resolve()):
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
        (states / f"{as_of}.yaml").unlink(missing_ok=True)  # an older flat copy
        return as_of

    def states(self, project_id: str) -> builtins.list[tuple[str, Path]]:
        """Every kept state, newest as_of first."""
        folder = self.base(project_id) / "states"
        found = {p.stem: p for p in folder.glob("*.yaml") if _DATE.fullmatch(p.stem)}
        for p in folder.glob(f"*/{STATE_NAME}"):
            if _DATE.fullmatch(p.parent.name):
                found[p.parent.name] = p
        return sorted(found.items(), reverse=True)

    def state_path(self, project_id: str, state_id: str) -> Path:
        as_of = state_id.removeprefix("s-")
        if not _DATE.fullmatch(as_of):
            raise KeyError(state_id)
        states = self.base(project_id) / "states"
        for path in (states / as_of / STATE_NAME, states / f"{as_of}.yaml"):
            if path.is_file():
                return path
        raise KeyError(state_id)

    # What-ifs made in the UI ---------------------------------------------------------

    def keep_whatif(self, project_id: str, entry: dict[str, Any]) -> None:
        target = self.base(project_id) / "whatifs" / f"{entry['id']}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(entry, indent=2), encoding="utf-8")

    def unsaved_whatifs(self, project_id: str) -> builtins.list[dict[str, Any]]:
        folder = self.base(project_id) / "whatifs"
        return [
            cast(dict[str, Any], json.loads(p.read_text(encoding="utf-8")))
            for p in sorted(folder.glob("*.json"))
        ]

    def unsaved_whatif(self, project_id: str, whatif_id: str) -> dict[str, Any]:
        if not _ID.fullmatch(whatif_id):
            raise KeyError(whatif_id)
        path = self.base(project_id) / "whatifs" / f"{whatif_id}.json"
        if not path.is_file():
            raise KeyError(whatif_id)
        return cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))

    # Setup versions (D-189, D-191) ---------------------------------------------------

    def versions(self, project_id: str) -> builtins.list[dict[str, Any]]:
        index = self.base(project_id) / "setups" / "index.json"
        if not index.is_file():
            return []
        return cast(builtins.list[dict[str, Any]], json.loads(index.read_text(encoding="utf-8")))

    def newest(self, project_id: str) -> dict[str, Any] | None:
        versions = self.versions(project_id)
        return versions[-1] if versions else None

    def version(self, project_id: str, version: str) -> dict[str, Any]:
        found = next((v for v in self.versions(project_id) if v["version"] == version), None)
        if found is None:
            raise KeyError(version)
        return found

    def version_folder(self, project_id: str, version: str) -> Path:
        return self.base(project_id) / "setups" / str(version_number(version))

    def version_files(self, project_id: str, version: str) -> dict[str, str]:
        self.version(project_id, version)
        return read_config(self.version_folder(project_id, version))

    def version_tables(self, project_id: str, version: str) -> dict[str, bytes] | None:
        """The `data/` tables kept with `version`; None for a version kept without them."""
        folder = self.version_folder(project_id, version) / "tables"
        if not folder.is_dir():
            return None
        return {
            path.relative_to(folder).as_posix(): path.read_bytes()
            for path in sorted(folder.rglob("*"))
            if path.is_file()
        }

    def add_version(
        self,
        project_id: str,
        files: dict[str, str],
        note: str,
        tables: dict[str, bytes] | None = None,
    ) -> dict[str, Any]:
        """Keep `files` (and the `data/` tables, D-191) as the next setup version; its record."""
        with self._lock:
            versions = self.versions(project_id)
            number = len(versions) + 1
            folder = self.base(project_id) / "setups" / str(number)
            if folder.exists():
                shutil.rmtree(folder)
            write_config(folder, files)
            for path, data in (tables or {}).items():
                target = folder / "tables" / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
            (folder / "tables").mkdir(exist_ok=True)
            record = {
                "version": version_id(number),
                "label": f"Setup {number}",
                "saved_at": now(),
                "note": note,
                "digest": config_digest(files),
            }
            index = self.base(project_id) / "setups" / "index.json"
            index.write_text(json.dumps([*versions, record], indent=2), encoding="utf-8")
            return record

    # The setup draft -----------------------------------------------------------------

    def draft(self, project_id: str) -> dict[str, Any] | None:
        path = self.base(project_id) / "draft" / "draft.json"
        if not path.is_file():
            return None
        return cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))

    def keep_draft(self, project_id: str, draft: dict[str, Any]) -> None:
        path = self.base(project_id) / "draft" / "draft.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(draft, indent=2), encoding="utf-8")

    def drop_draft(self, project_id: str) -> None:
        shutil.rmtree(self.base(project_id) / "draft", ignore_errors=True)


def read_yaml_bytes(data: bytes) -> Any:
    from twinflow.model.loader import parse_document

    try:
        return parse_document(data)
    except ValueError:
        return None


def read_config(folder: Path) -> dict[str, str]:
    """The config files present in `folder`, name to text."""
    return {
        name: (folder / name).read_text(encoding="utf-8")
        for name in CONFIG_FILES
        if (folder / name).is_file() and not (folder / name).is_symlink()
    }


def data_tables(folder: Path) -> dict[str, bytes]:
    """Every file under `folder/data`, by its path in the project."""
    data = folder / "data"
    if not data.is_dir():
        return {}
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in sorted(data.rglob("*"))
        if path.is_file() and not path.is_symlink()
    }


def write_config(folder: Path, files: dict[str, str]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        if name not in CONFIG_FILES:
            raise ValueError(f"{name} is not a setup file.")
        (folder / name).write_text(text, encoding="utf-8")


def state_tables(path: Path, folder: Path) -> list[str]:
    """The table files a state file names (`open_jobs: data/open-jobs.csv`), relative to the
    state file, that exist inside the project folder. Lists, numbers and other text are left."""
    raw = read_yaml(path)
    if not isinstance(raw, dict):
        return []
    root, base = folder.resolve(), path.parent.resolve()
    found = []
    for value in raw.values():
        if not isinstance(value, str) or not value.lower().endswith(_TABLE_SUFFIXES):
            continue
        target = (base / value).resolve()
        if target.is_file() and target.is_relative_to(root) and target.is_relative_to(base):
            found.append(target.relative_to(base).as_posix())
    return sorted(set(found))


def state_facts(path: Path, unit: str = "job", units: str = "jobs") -> dict[str, Any]:
    """`open_jobs`, `out`, `down` and the plain words of one state file."""
    raw = read_yaml(path)
    data = raw if isinstance(raw, dict) else {}
    jobs = data.get("open_jobs")
    count = len(jobs) if isinstance(jobs, list) else int(jobs) if isinstance(jobs, int) else 0
    out = [_text_values(o) for o in data.get("out", []) or [] if isinstance(o, dict)]
    down = [_text_values(d) for d in data.get("down", []) or [] if isinstance(d, dict)]
    words = f"{count} open {unit if count == 1 else units}."
    if isinstance(data.get("words"), str):
        words = data["words"]
    elif out:
        who = out[0]
        span = _span(who.get("from"), who.get("to"))
        words += f" {who.get('label') or who.get('who')} is out {span}."
    else:
        words += " Nobody out."
    return {"open_jobs": count, "out": out, "down": down, "words": words}


def _span(start: Any, end: Any) -> str:
    """ "2026-12-08", "2026-12-12" → "Dec 8 to 12"; across months "Dec 30 to Jan 2"."""
    try:
        first, last = date.fromisoformat(str(start)[:10]), date.fromisoformat(str(end)[:10])
    except ValueError:
        return f"{start} to {end}"
    tail = (
        str(last.day)
        if (first.year, first.month) == (last.year, last.month)
        else (f"{last:%b} {last.day}")
    )
    return f"{first:%b} {first.day} to {tail}"


def _text_values(entry: dict[Any, Any]) -> dict[str, str]:
    """YAML reads dates as dates; the job records and the screens want text."""
    return {str(key): str(value) for key, value in entry.items()}
