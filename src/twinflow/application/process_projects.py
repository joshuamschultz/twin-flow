"""Process projects as the workspace screens see them (TF-007 T-310, API-NEEDS B.1, B.2).

`ProjectStore` keeps the folder. This module reads it through the process port and adds what
the screens need: status and counts, file facts, issues, states by as_of (D-184), what-ifs,
key numbers, and the import that records a setup version instead of a capsule.
"""

from __future__ import annotations

import builtins
import csv
import hashlib
import io
import json
import logging
import math
import zipfile
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Any

from twinflow.application.process_port import (
    ProcessCaller,
    fallback_check,
    fallback_defaults,
    read_yaml,
)
from twinflow.application.process_store import (
    ProcessStore,
    config_digest,
    data_tables,
    now,
    read_config,
    slug,
    state_facts,
    state_tables,
)
from twinflow.application.projects import KIND, ProjectError, ProjectStore, file_kind
from twinflow.application.repository import WorkspaceRepository
from twinflow.model.loader import dump_document

log = logging.getLogger(__name__)

PROCESS_MARKERS = ("twin.yaml", "process.json")
SHARE_SUFFIXES = (".fpy", ".available", ".error_rate", ".share")
KIND_WORDS = (
    ("quality", ("fpy", "error_rate", "mistake")),
    ("downtime", ("mtbf", "repair", "down", "stop")),
    ("labor", ("people", "hours_per_week", "available", "rate", "out")),
    ("timing", ("touch", "elapsed", "wait", "setup_minutes")),
    ("volume", ("volume", "arrival", "jobs_per")),
    ("rush", ("rush", "priority")),
)
NUMBER_WORDS = {2: "Two", 3: "Three", 4: "Four", 5: "Five"}


class ImportBlocked(ValueError):
    """The project still has problems; `issues` names them."""

    def __init__(self, words: str, issues: list[dict[str, Any]]) -> None:
        super().__init__(words)
        self.issues = issues


class WhatifInvalid(ValueError):
    """A what-if value the setup cannot take; `issues` says which and why."""

    def __init__(self, issues: list[dict[str, str]]) -> None:
        super().__init__("Some changes have values the setup cannot take.")
        self.issues = issues


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _facts(value: Any) -> tuple[str, str | None]:
    if isinstance(value, dict):
        return str(value.get("facts", "")), value.get("table")
    return ("" if value is None else str(value)), None


def _kind_of(paths: Iterable[str]) -> str:
    kinds = {
        kind
        for path in paths
        for kind, words in KIND_WORDS
        if any(word in path.lower() for word in words)
    }
    return kinds.pop() if len(kinds) == 1 else "mixed"


def _value_words(value: Any) -> str:
    if isinstance(value, list):
        return " to ".join(str(v) for v in value[::2]) + f", likely {value[1]}"
    return str(value)


def value_problem(path: str, value: Any, row: dict[str, Any] | None) -> str | None:
    """Why `value` cannot go at `path`, in plain words; None when it can."""
    if value is None or isinstance(value, bool):
        return "Give a number for this change."
    if isinstance(value, str):
        return None if value.strip() and len(value) <= 200 else "Give a short value."
    if isinstance(value, list):
        if len(value) != 3 or not all(_is_number(v) for v in value):
            return "Give three numbers: low, likely, high."
        if not value[0] <= value[1] <= value[2] or value[0] < 0:
            return "The three numbers must go up: low, then likely, then high."
        return None
    if not _is_number(value):
        return "Use a number or three numbers: low, likely, high."
    if value < 0:
        return "The number cannot be below zero."
    if path.endswith(SHARE_SUFFIXES) and value > 1:
        return "A share must be between 0 and 1, like 0.9 for 90%."
    low, high = (row or {}).get("min"), (row or {}).get("max")
    if _is_number(low) and value < low:
        return f"The number must be at least {low}."
    if _is_number(high) and value > high:
        return f"The number must be at most {high}."
    return None


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)


def key_index(check: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Every key number by its path."""
    return {
        str(row["path"]): row
        for group in check.get("key_numbers", [])
        for row in group.get("rows", [])
        if isinstance(row, dict) and "path" in row
    }


class ProcessProjects:
    """Project views, states, what-ifs and the process import."""

    def __init__(
        self,
        projects: ProjectStore,
        caller: ProcessCaller,
        store: ProcessStore,
        repository: WorkspaceRepository,
    ) -> None:
        self.projects = projects
        self.caller = caller
        self.store = store
        self.repository = repository
        self._checks: dict[str, tuple[tuple[Any, ...], dict[str, Any]]] = {}
        # called with (project_id, path) after a file is put; the setup editor listens
        self.after_put: list[Callable[[str, str], None]] = []

    # Reading ----------------------------------------------------------------------

    def folder(self, project_id: str) -> Path:
        return self.projects.folder(project_id)

    def is_process(self, project_id: str) -> bool:
        files = self.projects.get(project_id)["files"]
        names = {f["path"] for f in files}
        return any(m in names for m in PROCESS_MARKERS) and not any(
            f["kind"] == "capsule" for f in files
        )

    def check(self, project_id: str) -> dict[str, Any]:
        """The port's check of the folder, kept until a file changes."""
        folder = self.folder(project_id)
        stamp = tuple(
            (p.relative_to(folder).as_posix(), p.stat().st_size, p.stat().st_mtime_ns)
            for p in sorted(folder.rglob("*"))
            if p.is_file() and not p.is_symlink()
        )
        cached = self._checks.get(project_id)
        if cached is not None and cached[0] == stamp:
            return cached[1]
        found = self._run_check(project_id, folder)
        self._checks[project_id] = (stamp, found)
        return found

    def _run_check(self, project_id: str, folder: Path) -> dict[str, Any]:
        if not self.is_process(project_id):
            return {**fallback_defaults(), **fallback_check(folder)}
        try:
            return self.caller.check_project(folder)
        except Exception as exc:  # noqa: BLE001 - any compiler failure becomes one plain issue
            log.exception("process check failed: %s", project_id)
            found = {**fallback_defaults(), **fallback_check(folder)}
            found["issues"] = [
                {
                    "level": "problem",
                    "file": "process.json",
                    "words": f"The process check stopped: {exc}",
                    "fix": "Fix the file it names, or send the project to support.",
                }
            ]
            return found

    def label(self, project_id: str) -> str:
        try:
            return str(self.repository.get(KIND, project_id)["name"])
        except KeyError:
            return project_id

    def rows(self, limit: int = 100) -> builtins.list[dict[str, Any]]:
        return [self.row(r["id"]) for r in self.repository.list(KIND, limit)]

    def row(self, project_id: str) -> dict[str, Any]:
        view = self.view(project_id)
        return {**view, "files": len(view["files"])}

    def view(self, project_id: str) -> dict[str, Any]:
        """The `Project` of API-NEEDS B.1, with the old `name` and `created_at` kept."""
        record = self.projects.get(project_id)
        check = self.check(project_id)
        issues = self._issues(check)
        files = self._files(record, check, issues)
        problems = sum(1 for i in issues if i["level"] == "problem")
        warnings = len(issues) - problems
        states = self.states(project_id, check)
        runs = self._runs(project_id)
        imported = record.get("imported")
        removed = set(record.get("import_digests", {})) - {f["path"] for f in files}
        return {
            "id": project_id,
            "label": record["name"],
            "name": record["name"],
            "created_at": record["created_at"],
            "updated_at": record.get("updated_at", record["created_at"]),
            "process_type": check.get("process_type", "Process"),
            "status": self._status(files, problems, imported),
            "problems": problems,
            "warnings": warnings,
            "state_as_of": states[0]["as_of"] if states else None,
            "runs": len(runs),
            "last_run": runs[0]["created_at"] if runs else None,
            "client": check.get("client"),
            "unit": check.get("unit", "job"),
            "units": check.get("units", "jobs"),
            "imported": imported,
            "next_setup": f"Setup {len(self.store.versions(project_id)) + 1}",
            "changed_since_import": sum(1 for f in files if f["changed"]) + len(removed),
            "files": files,
            "issues": issues,
            "states": states,
            "whatifs": self.whatifs(project_id, check),
            "key_numbers": check.get("key_numbers", []),
            "suggested": check.get("suggested"),
        }

    @staticmethod
    def _status(files: list[dict[str, Any]], problems: int, imported: Any) -> str:
        if not files:
            return "empty"
        if problems:
            return "needs_fixes"
        return "imported" if imported else "ready"

    @staticmethod
    def _issues(check: dict[str, Any]) -> builtins.list[dict[str, Any]]:
        issues = []
        for issue in check.get("issues", []):
            if isinstance(issue, dict):
                level = "problem" if issue.get("level") in ("problem", "error") else "warning"
                issues.append({"fix": "", "file": "", **issue, "level": level})
        return issues

    def _files(
        self, record: dict[str, Any], check: dict[str, Any], issues: list[dict[str, Any]]
    ) -> builtins.list[dict[str, Any]]:
        folder = self.folder(record["id"])
        imported = record.get("import_digests")
        facts = check.get("file_facts", {})
        rows = []
        for entry in record["files"]:
            path = entry["path"]
            words, table = _facts(facts.get(path))
            levels = {i["level"] for i in issues if i.get("file") == path}
            row = {
                "path": path,
                "kind": entry["kind"],
                "status": "problem" if "problem" in levels else "warn" if levels else "ok",
                "facts": words,
                "changed": imported is not None
                and imported.get(path) != digest((folder / path).read_bytes()),
                "size": entry["size"],
            }
            if table:
                row["table"] = table
            rows.append(row)
        return rows

    def _runs(self, project_id: str) -> builtins.list[dict[str, Any]]:
        rows, _ = self.repository.page(
            "jobs", filters=[(("$.project_id",), None, project_id)], limit=1000
        )
        return rows

    # States (D-184) ------------------------------------------------------------------

    def states(
        self, project_id: str, check: dict[str, Any] | None = None
    ) -> builtins.list[dict[str, Any]]:
        check = check or self.check(project_id)
        unit, units = check.get("unit", "job"), check.get("units", "jobs")
        found = []
        for index, (as_of, path) in enumerate(self.store.states(project_id)):
            facts = state_facts(path, unit, units)
            row = {
                "id": f"s-{as_of}",
                "as_of": as_of,
                "open_jobs": facts["open_jobs"],
                "words": facts["words"],
            }
            if index == 0:
                row["newest"] = True
            found.append(row)
        return found

    def state_inputs(self, project_id: str, state_id: str) -> dict[str, Any]:
        """The `Inputs.state` block for one kept state; KeyError when it is not kept."""
        path = self.store.state_path(project_id, state_id)
        check = self.check(project_id)
        facts = state_facts(path, check.get("unit", "job"), check.get("units", "jobs"))
        return {"id": state_id, "as_of": state_id.removeprefix("s-"), **facts}

    def _keep_states(self, project_id: str, paths: Iterable[str]) -> None:
        """Keep each state load with the tables it names; a replaced table re-keeps them."""
        folder = self.folder(project_id)
        changed = set(paths)
        states = {p for p in changed if file_kind(p) == "state"}
        if any(file_kind(p) == "table" for p in changed):
            states |= {
                p.relative_to(folder).as_posix()
                for p in folder.rglob("state.y*ml")
                if p.is_file() and not changed.isdisjoint(state_tables(p, folder))
            }
        for path in sorted(states):
            source = folder / path
            if source.is_file() and not source.is_symlink():
                tables = {
                    name: (source.parent / name).read_bytes()
                    for name in state_tables(source, folder)
                }
                self.store.keep_state(project_id, source.read_bytes(), tables)

    # Editing ----------------------------------------------------------------------

    def create(self, name: str, files: list[tuple[str, bytes]]) -> dict[str, Any]:
        record = self.projects.create(name, files)
        self._keep_states(record["id"], [f["path"] for f in record["files"]])
        return self.view(record["id"])

    def create_from_zip(self, name: str, archive: bytes) -> dict[str, Any]:
        record = self.projects.create_from_zip(name, archive)
        self._keep_states(record["id"], [f["path"] for f in record["files"]])
        return self.view(record["id"])

    def put_file(self, project_id: str, path: str, data: bytes) -> dict[str, Any]:
        self.projects.put_file(project_id, path, data)
        self._keep_states(project_id, [path])
        for listener in self.after_put:
            listener(project_id, path)
        return self.view(project_id)

    def delete_file(self, project_id: str, path: str) -> dict[str, Any]:
        self.projects.delete_file(project_id, path)
        return self.view(project_id)

    # Files -------------------------------------------------------------------------

    def preview(self, project_id: str, path: str, rows: int) -> dict[str, Any]:
        """The first `rows` rows of a table, or the text of any other file."""
        target = self.projects.resolve(project_id, path)
        kind = file_kind(path)
        name = target.name.lower()
        if name.endswith(".csv"):
            return {"kind": kind, **_csv_preview(target, rows)}
        if name.endswith(".xlsx"):
            return {"kind": kind, **_xlsx_preview(target, rows)}
        if name.endswith(".json") and kind == "table":
            data = json.loads(target.read_text(encoding="utf-8"))
            if isinstance(data, list) and all(isinstance(r, dict) for r in data):
                columns = list(dict.fromkeys(k for r in data for k in r))
                body = [[r.get(c) for c in columns] for r in data[:rows]]
                return {"kind": kind, "columns": columns, "rows": body, "total_rows": len(data)}
        try:
            return {"kind": kind, "text": target.read_text(encoding="utf-8")}
        except UnicodeDecodeError:
            return {"kind": kind}

    def download(self, project_id: str) -> bytes:
        """The project folder as one zip."""
        folder = self.folder(project_id)
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as bundle:
            for entry in self.projects.get(project_id)["files"]:
                bundle.write(folder / entry["path"], entry["path"])
        return buffer.getvalue()

    # Import (records a setup version) ---------------------------------------------------

    def import_process(self, project_id: str) -> dict[str, Any]:
        """Check, then keep the config files as the next setup version when they changed."""
        view = self.view(project_id)
        problems = [i for i in view["issues"] if i["level"] == "problem"]
        if problems:
            count = len(problems)
            raise ImportBlocked(
                f"Fix the {count} {'problem' if count == 1 else 'problems'} first, then import.",
                problems,
            )
        folder = self.folder(project_id)
        version = self.ensure_setup(project_id, note="Imported")
        with self.store.lock():
            record = self.repository.get(KIND, project_id)
            record["imported"] = {
                "config_version": version["version"],
                "label": version["label"],
                "at": now(),
                "scenario_id": None,
            }
            record["import_digests"] = {
                f["path"]: digest((folder / f["path"]).read_bytes()) for f in view["files"]
            }
            self.repository.update(KIND, project_id, record)
        self._keep_states(project_id, [f["path"] for f in view["files"]])
        self.repository.append_audit(now(), "project_import", "project", project_id, "imported")
        return self.view(project_id)

    def ensure_setup(self, project_id: str, note: str = "Imported") -> dict[str, Any]:
        """The newest setup version, or a new one when the config files differ from it."""
        files = read_config(self.folder(project_id))
        if not files:
            raise ProjectError("This project has no twin.yaml or process.json to import.")
        with self.store.lock():
            newest = self.store.newest(project_id)
            if newest is not None and newest["digest"] == config_digest(files):
                return newest
            return self.store.add_version(
                project_id, files, note, data_tables(self.folder(project_id))
            )

    # What-ifs ---------------------------------------------------------------------------

    def whatifs(
        self, project_id: str, check: dict[str, Any] | None = None
    ) -> builtins.list[dict[str, Any]]:
        check = check or self.check(project_id)
        saved = [
            {k: w.get(k) for k in ("id", "label", "does", "kind", "file")}
            for w in check.get("whatifs", [])
        ]
        names = {w["id"] for w in saved}
        unsaved = [
            {**{k: w.get(k) for k in ("id", "label", "does", "kind")}, "file": None}
            for w in self.store.unsaved_whatifs(project_id)
            if w["id"] not in names
        ]
        return saved + unsaved

    def whatif(self, project_id: str, whatif_id: str) -> dict[str, Any]:
        """One what-if with its `changes`; KeyError when the project has none by that id."""
        listed = next((w for w in self.whatifs(project_id) if w["id"] == whatif_id), None)
        if listed is None:
            raise KeyError(whatif_id)
        if listed["file"] is None:
            return {**self.store.unsaved_whatif(project_id, whatif_id), "file": None}
        raw = read_yaml(self.projects.resolve(project_id, listed["file"]))
        changes = raw.get("changes", []) if isinstance(raw, dict) else []
        return {**listed, "changes": [c for c in changes if isinstance(c, dict)]}

    def create_whatif(
        self, project_id: str, label: str, changes: Sequence[dict[str, Any]], save: bool
    ) -> dict[str, Any]:
        """A what-if made in the UI; kept in the store, or written to `whatifs/` on save."""
        check = self.check(project_id)
        index = key_index(check)
        issues = [
            {"path": str(c.get("path", "")), "words": problem}
            for c in changes
            if (problem := self._change_problem(c, index)) is not None
        ]
        if issues:
            raise WhatifInvalid(issues)
        taken = {w["id"] for w in self.whatifs(project_id, check)}
        whatif_id, number = slug(label), 2
        while whatif_id in taken:
            whatif_id, number = f"{slug(label)[:56]}-{number}", number + 1
        clean = [{"path": str(c["path"]), "value": c["value"]} for c in changes]
        entry = {
            "id": whatif_id,
            "label": label.strip(),
            "does": self._does(clean, index),
            "kind": _kind_of(c["path"] for c in clean),
        }
        if save:
            text = dump_document(
                {**{k: entry[k] for k in ("label", "does", "kind")}, "changes": clean}
            )
            path = f"whatifs/{whatif_id}.yaml"
            self.projects.put_file(project_id, path, text.encode("utf-8"))
            return {**entry, "file": path}
        self.store.keep_whatif(project_id, {**entry, "changes": clean})
        return {**entry, "file": None}

    @staticmethod
    def _change_problem(change: dict[str, Any], index: dict[str, dict[str, Any]]) -> str | None:
        path = change.get("path")
        if not isinstance(path, str) or not path.strip():
            return "Name the number to change."
        return value_problem(path, change.get("value"), index.get(path))

    @staticmethod
    def _does(changes: list[dict[str, Any]], index: dict[str, dict[str, Any]]) -> str:
        parts = []
        for change in changes:
            row = index.get(change["path"])
            name = f"{row['label']} ({row['what']})" if row and row.get("what") else change["path"]
            if row and not row.get("what"):
                name = str(row["label"])
            parts.append(f"Sets {name} to {_value_words(change['value'])}.")
        return " ".join(parts)

    def conflicts(
        self, project_id: str, whatif_ids: Sequence[str]
    ) -> builtins.list[dict[str, Any]]:
        """Paths two or more of the what-ifs set; the later one in the list wins."""
        index = key_index(self.check(project_id))
        setters: dict[str, list[dict[str, Any]]] = {}
        for whatif_id in whatif_ids:
            whatif = self.whatif(project_id, whatif_id)
            for path in dict.fromkeys(str(c.get("path")) for c in whatif.get("changes", [])):
                setters.setdefault(path, []).append(whatif)
        found = []
        for path, who in setters.items():
            if len(who) < 2:
                continue
            row = index.get(path)
            label = f"{row['label']} {row.get('what', '')}".strip() if row else path
            winner = who[-1]
            count = NUMBER_WORDS.get(len(who), str(len(who)))
            found.append(
                {
                    "path": path,
                    "label": label,
                    "words": f'{count} changes set {label}. "{winner["label"]}" wins '
                    "because it comes later in the list.",
                    "winner": winner["id"],
                }
            )
        return found


def _csv_preview(path: Path, rows: int) -> dict[str, Any]:
    reader = list(csv.reader(io.StringIO(path.read_text(encoding="utf-8-sig"))))
    if not reader:
        return {"columns": [], "rows": [], "total_rows": 0}
    return {"columns": reader[0], "rows": reader[1 : rows + 1], "total_rows": len(reader) - 1}


def _xlsx_preview(path: Path, rows: int) -> dict[str, Any]:
    from openpyxl import load_workbook  # type: ignore[import-untyped]  # no stub package

    book = load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = book.worksheets[0]
        values = [
            ["" if v is None else v for v in row] for row in sheet.iter_rows(values_only=True)
        ]
    finally:
        book.close()
    if not values:
        return {"columns": [], "rows": [], "total_rows": 0}
    columns = [str(v) for v in values[0]]
    return {"columns": columns, "rows": values[1 : rows + 1], "total_rows": len(values) - 1}
