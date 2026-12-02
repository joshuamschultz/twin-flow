"""The setup editor behind API-NEEDS B.6 (TF-007 T-310, D-189, D-190, D-191).

A draft is the config files of one setup version plus an ordered list of edits: form changes
(sent to the port's `apply_setup_changes`) and whole-file texts from the file view. Every
read rebuilds the draft from that list, so `undo` is dropping edits. Saving keeps the files
as the next setup version ("Setup N+1") and writes them into the project folder; every older
version stays in the store, so old runs still open.
"""

from __future__ import annotations

import builtins
import difflib
import json
import logging
import shutil
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

from twinflow.application.process_port import CONFIG_FILES, ProcessCaller
from twinflow.application.process_projects import ProcessProjects, digest
from twinflow.application.process_store import ProcessStore, data_tables, now, write_config
from twinflow.application.projects import KIND
from twinflow.application.repository import WorkspaceRepository
from twinflow.model.loader import parse_document

log = logging.getLogger(__name__)

STEP_FIELDS = (
    ("touch", "Hands-on minutes"),
    ("wait_days", "Days waiting"),
    ("fpy", "Right the first time"),
    ("who", "Who does it"),
)
UNIT_WORDS = {"hours": " hours", "minutes": " minutes", "days": " days", "seconds": " seconds"}


class SetupConflict(ValueError):
    """The draft cannot be saved; `issues` names the problems, when there are any."""

    def __init__(self, words: str, issues: list[dict[str, Any]] | None = None) -> None:
        super().__init__(words)
        self.issues = issues or []


def _words(value: Any) -> str:
    if isinstance(value, list):
        return "-".join(str(v) for v in value)
    return "none" if value is None else str(value)


def flatten(model: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Every editable value of a setup model by path: label, group, unit, value."""
    found: dict[str, dict[str, Any]] = {}
    for group in model.get("groups", []):
        for item in group.get("items", []):
            for field in item.get("fields", []):
                found[field["path"]] = {
                    "label": field.get("label", field["path"]),
                    "group": item.get("label", group.get("label", "")),
                    "unit": field.get("unit", ""),
                    "value": field.get("value"),
                    "key": item.get("id", ""),
                }
    for field in model.get("settings", []):
        found[field["path"]] = {
            "label": field.get("label", field["path"]),
            "group": "Settings",
            "unit": field.get("unit", ""),
            "value": field.get("value"),
            "key": field["path"].split(".")[-1],
        }
    for step in model.get("steps", []):
        for name, label in STEP_FIELDS:
            if name in step:
                found[f"steps[{step['id']}].{name}"] = {
                    "label": label,
                    "group": step.get("label", step["id"]),
                    "unit": "minutes" if name == "touch" else "",
                    "value": step[name],
                    "key": step["id"],
                }
    return found


def file_marks(old: str, new: str, bad_lines: Iterable[int] = ()) -> builtins.list[dict[str, Any]]:
    """Line marks of `new` against `old`. A change is its old text as `-` (shown after line
    `line`, 0 for the top) and its new text as `+`. `!` marks a line that needs a fix."""
    marks: list[dict[str, Any]] = []
    a, b = old.splitlines(), new.splitlines()
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
        if tag in ("replace", "delete"):
            marks += [{"line": j1, "sign": "-", "text": a[i]} for i in range(i1, i2)]
        if tag in ("replace", "insert"):
            marks += [{"line": j + 1, "sign": "+"} for j in range(j1, j2)]
    bad = set(bad_lines)
    marks = [m for m in marks if m["sign"] == "-" or m["line"] not in bad]
    return marks + [{"line": line, "sign": "!"} for line in sorted(bad)]


def parse_problems(files: dict[str, str]) -> builtins.list[dict[str, Any]]:
    """A problem for each config file that does not parse."""
    issues = []
    for name, text in files.items():
        try:
            if name.endswith(".json"):
                json.loads(text)
            else:
                parse_document(text.encode("utf-8"))
        except ValueError as exc:
            issues.append(
                {
                    "level": "problem",
                    "group": "Files",
                    "file": name,
                    "line": getattr(exc, "lineno", 1) or 1,
                    "path": name,
                    "words": f"{name} cannot be read: {str(exc).splitlines()[0]}",
                    "fix": "Fix the line it names, or undo the change.",
                }
            )
    return issues


class SetupEditor:
    """Drafts, saves and versions of one project's setup."""

    def __init__(
        self,
        projects: ProcessProjects,
        store: ProcessStore,
        caller: ProcessCaller,
        repository: WorkspaceRepository,
    ) -> None:
        self.projects = projects
        self.store = store
        self.caller = caller
        self.repository = repository
        projects.after_put.append(self.table_replaced)

    # Reading ---------------------------------------------------------------------------

    def model(self, project_id: str) -> dict[str, Any]:
        """The draft when one is open, else the setup in use."""
        with self.store.lock():
            newest = self.projects.ensure_setup(project_id, note="First setup")
            draft = self.store.draft(project_id)
            based_on = draft["based_on"] if draft else newest["version"]
            base_files = self.store.version_files(project_id, based_on)
            base_tables = self.store.version_tables(project_id, based_on)
            if draft is None:
                return self._model(
                    project_id, based_on, base_files, base_files, [], False, base_tables
                )
            files, issues = self._build(project_id, draft)
            return self._model(project_id, based_on, files, base_files, issues, True, base_tables)

    def table_replaced(self, project_id: str, path: str) -> None:
        """A new table that feeds the setup (the people list, D-191) opens a draft, so the
        editor shows what it changes and saving it makes the next setup."""
        if not path.startswith("data/"):
            return
        with self.store.lock():
            newest = self.store.newest(project_id)
            if newest is None or self.store.draft(project_id) is not None:
                return
            if path not in self._setup_tables(project_id, newest["version"]):
                return
            self.store.keep_draft(
                project_id,
                {"based_on": newest["version"], "start": newest["version"], "ops": []},
            )

    def _setup_tables(self, project_id: str, version: str) -> set[str]:
        files = self.store.version_files(project_id, version)
        described = self._describe(project_id, "tables", files)
        return {
            str(t.get("path")) for t in described.get("tables", []) if t.get("feeds") == "setup"
        }

    def versions(self, project_id: str) -> builtins.list[dict[str, Any]]:
        self.projects.ensure_setup(project_id, note="First setup")
        found = self.store.versions(project_id)
        return [self._version(project_id, v, v is found[-1]) for v in found]

    def diff(self, project_id: str, version: str, against: str | None) -> builtins.list[Any]:
        """The changes from `against` (default: the version before) to `version`."""
        new = self.store.version_files(project_id, version)
        number = int(version[1:])
        older = against or (f"c{number - 1}" if number > 1 else version)
        old = self.store.version_files(project_id, older)
        return self._changes(
            project_id,
            old,
            new,
            old_tables=self.store.version_tables(project_id, older),
            new_tables=self.store.version_tables(project_id, version),
        )

    def _version(self, project_id: str, record: dict[str, Any], current: bool) -> dict[str, Any]:
        rows, _ = self.repository.page(
            "jobs",
            filters=[
                (("$.project_id",), None, project_id),
                (("$.config_version",), None, record["version"]),
            ],
            limit=1000,
        )
        found = {k: record[k] for k in ("version", "label", "saved_at", "note")}
        found["runs"] = len(rows)
        if current:
            found["current"] = True
        return found

    # Editing ---------------------------------------------------------------------------

    def edit(self, project_id: str, body: dict[str, Any]) -> dict[str, Any]:
        """Add form changes, file texts, items to add or remove; `undo` drops edits by path."""
        with self.store.lock():
            newest = self.projects.ensure_setup(project_id, note="First setup")
            draft = self.store.draft(project_id) or {
                "based_on": newest["version"],
                "start": newest["version"],
                "ops": [],
            }
            undo = set(body.get("undo") or [])
            ops = [op for op in draft["ops"] if op["path"] not in undo]
            ops += [
                {"type": "change", "path": str(c["path"]), "value": c.get("value")}
                for c in body.get("changes") or []
            ]
            ops += [
                {"type": "file", "path": name, "text": text}
                for name, text in (body.get("files") or {}).items()
            ]
            ops += [
                {
                    "type": "change",
                    "path": f"resources[{item['id']}]",
                    "value": {"kind": item["kind"], "label": item["label"]},
                }
                for item in body.get("add") or []
            ]
            ops += [
                {"type": "change", "path": path, "value": None} for path in body.get("remove") or []
            ]
            self.store.keep_draft(project_id, {**draft, "ops": ops})
        return self.model(project_id)

    def discard(self, project_id: str) -> dict[str, Any]:
        self.store.drop_draft(project_id)
        return self.model(project_id)

    def start_from(self, project_id: str, version: str) -> dict[str, Any]:
        """A new draft holding the files of `version`, to save on top of the newest setup."""
        with self.store.lock():
            self.store.version(project_id, version)
            newest = self.projects.ensure_setup(project_id, note="First setup")
            self.store.drop_draft(project_id)
            self.store.keep_draft(
                project_id, {"based_on": newest["version"], "start": version, "ops": []}
            )
        return self.model(project_id)

    def save(self, project_id: str, based_on: str, note: str) -> dict[str, Any]:
        """Keep the draft as the next setup version; SetupConflict when it cannot be saved."""
        with self.store.lock():
            draft = self.store.draft(project_id)
            if draft is None:
                raise SetupConflict("There is no draft to save. Change something first.")
            newest = self.store.newest(project_id)
            if newest is None or based_on != newest["version"] or draft["based_on"] != based_on:
                label = newest["label"] if newest else "a newer setup"
                raise SetupConflict(
                    f"{label} was saved while you worked. Start again from {label}."
                )
            files, issues = self._build(project_id, draft)
            model = self._model(project_id, based_on, files, {}, issues, True)
            problems = [i for i in model["issues"] if i["level"] == "problem"]
            if problems:
                raise SetupConflict("Fix the problems in the draft first, then save.", problems)
            record = self.store.add_version(
                project_id, files, note, data_tables(self.projects.folder(project_id))
            )
            self._write_project(project_id, files, record)
            self.store.drop_draft(project_id)
        self.repository.append_audit(now(), "setup_save", "project", project_id, record["version"])
        return self.projects.view(project_id)

    def _write_project(
        self, project_id: str, files: dict[str, str], record: dict[str, Any]
    ) -> None:
        folder = self.projects.folder(project_id)
        for name, text in files.items():
            target = folder / name
            if not target.is_file() or target.read_text(encoding="utf-8") != text:
                self.projects.projects.put_file(project_id, name, text.encode("utf-8"))
        project = self.repository.get(KIND, project_id)
        project["imported"] = {
            "config_version": record["version"],
            "label": record["label"],
            "at": record["saved_at"],
            "scenario_id": None,
        }
        digests = dict(project.get("import_digests") or {})
        digests.update({name: digest(text.encode("utf-8")) for name, text in files.items()})
        project["import_digests"] = digests
        self.repository.update(KIND, project_id, project)

    # Building -------------------------------------------------------------------------

    def _work(
        self,
        project_id: str,
        name: str,
        files: dict[str, str],
        tables: dict[str, bytes] | None = None,
    ) -> Path:
        """A copy of the project folder with `files` as its config files and, when given,
        `tables` as its `data/` folder (the tables a setup version was kept with)."""
        folder = self.store.base(project_id) / "work" / name
        shutil.rmtree(folder, ignore_errors=True)
        shutil.copytree(self.projects.folder(project_id), folder, symlinks=True)
        for config in CONFIG_FILES:
            (folder / config).unlink(missing_ok=True)
        write_config(folder, files)
        if tables is not None:
            shutil.rmtree(folder / "data", ignore_errors=True)
            for path, data in tables.items():
                (folder / path).parent.mkdir(parents=True, exist_ok=True)
                (folder / path).write_bytes(data)
        return folder

    def _build(
        self, project_id: str, draft: dict[str, Any]
    ) -> tuple[dict[str, str], builtins.list[dict[str, Any]]]:
        """The draft's files after its edits, with the problems the edits raised."""
        files = self.store.version_files(project_id, draft.get("start", draft["based_on"]))
        issues: dict[str, dict[str, Any]] = {}
        folder = self._work(project_id, "draft", files)
        for op in draft["ops"]:
            if op["type"] == "file":
                if op["path"] not in CONFIG_FILES:
                    issues[op["path"]] = _issue(op["path"], f"{op['path']} is not a setup file.")
                    continue
                (folder / op["path"]).write_text(op["text"], encoding="utf-8")
                continue
            try:
                found = self.caller.apply_setup_changes(folder, [op])
            except Exception as exc:  # noqa: BLE001 - a failed change becomes one issue
                log.exception("setup change failed: %s", op["path"])
                found = [_issue("twin.yaml", f"The change could not be made: {exc}", op["path"])]
            issues.pop(op["path"], None)
            issues.update({str(i.get("path", op["path"])): i for i in found})
        built = {
            name: (folder / name).read_text(encoding="utf-8")
            for name in CONFIG_FILES
            if (folder / name).is_file()
        }
        return built, list(issues.values())

    def _describe(
        self,
        project_id: str,
        name: str,
        files: dict[str, str],
        tables: dict[str, bytes] | None = None,
    ) -> dict[str, Any]:
        if parse_problems(files):
            return {"groups": [], "steps": [], "settings": [], "tables": [], "issues": []}
        try:
            return self.caller.describe_setup(self._work(project_id, name, files, tables))
        except Exception as exc:  # noqa: BLE001 - the editor still opens on the file view
            log.exception("describe setup failed: %s", project_id)
            return {
                "groups": [],
                "steps": [],
                "settings": [],
                "tables": [],
                "issues": [_issue("process.json", f"The setup could not be read: {exc}")],
            }

    def _model(
        self,
        project_id: str,
        based_on: str,
        files: dict[str, str],
        base_files: dict[str, str],
        edit_issues: Sequence[dict[str, Any]],
        has_draft: bool,
        base_tables: dict[str, bytes] | None = None,
    ) -> dict[str, Any]:
        view = self.projects.view(project_id)
        parsing = parse_problems(files)
        described = self._describe(project_id, "model", files)
        old = (
            flatten(self._describe(project_id, "base", base_files, base_tables))
            if has_draft
            else {}
        )
        issues = [*parsing, *edit_issues, *described.get("issues", [])]
        problems = {i.get("path"): i["words"] for i in issues if i.get("level") == "problem"}
        self._mark_fields(described, old, problems)
        versions = self.store.versions(project_id)
        version = self.store.version(project_id, based_on)
        return {
            "project": {"id": project_id, "label": view["label"], "unit": view["unit"]},
            "based_on": self._version(
                project_id,
                version,
                version is versions[-1] or version["version"] == versions[-1]["version"],
            ),
            "next_label": f"Setup {len(versions) + 1}",
            "has_draft": has_draft,
            "parse_ok": not parsing,
            "groups": described.get("groups", []),
            "steps": described.get("steps", []),
            "settings": described.get("settings", []),
            "tables": described.get("tables", []),
            "diff": self._changes(project_id, base_files, files, issues, base_tables)
            if has_draft
            else [],
            "issues": [_full_issue(i) for i in issues],
            "files": [
                {
                    "path": name,
                    "text": text,
                    "marks": file_marks(
                        base_files.get(name, "") if has_draft else text,
                        text,
                        _bad_lines(name, issues),
                    ),
                }
                for name, text in files.items()
            ],
        }

    @staticmethod
    def _mark_fields(
        model: dict[str, Any], old: dict[str, dict[str, Any]], problems: dict[Any, str]
    ) -> None:
        """Set `was` on changed fields and `problem` on fields with a problem."""
        fields = [
            field
            for group in model.get("groups", [])
            for item in group.get("items", [])
            for field in item.get("fields", [])
        ] + list(model.get("settings", []))
        for field in fields:
            before = old.get(field["path"])
            if before is not None and before["value"] != field.get("value"):
                field["was"] = before["value"]
            if field["path"] in problems:
                field["problem"] = problems[field["path"]]
        for step in model.get("steps", []):
            before = old.get(f"steps[{step['id']}].who")
            if before is not None and before["value"] != step.get("who"):
                step["who_was"] = before["value"]

    def _changes(
        self,
        project_id: str,
        old_files: dict[str, str],
        new_files: dict[str, str],
        issues: Sequence[dict[str, Any]] = (),
        old_tables: dict[str, bytes] | None = None,
        new_tables: dict[str, bytes] | None = None,
    ) -> builtins.list[dict[str, Any]]:
        """`Change[]`: each changed value in words, then each file changed by hand.
        `old_tables` are the `data/` tables the old side was kept with."""
        old = flatten(self._describe(project_id, "old", old_files, old_tables))
        new = flatten(self._describe(project_id, "new", new_files, new_tables))
        bad = {i.get("path") for i in issues if i.get("level") == "problem"}
        changes = []
        for path, field in new.items():
            before = old.get(path)
            if before is None or before["value"] == field["value"]:
                continue
            unit = UNIT_WORDS.get(str(field["unit"]), "")
            file, line = _locate(old_files, new_files, str(field["key"]))
            change = {
                "path": path,
                "group": field["group"],
                "words": f"{field['label']}: {_words(before['value'])} → "
                f"{_words(field['value'])}{unit}",
                "file": file,
                "line": line,
            }
            if path in bad:
                change["problem"] = True
            changes.append(change)
        covered = {c["file"] for c in changes}
        for name in sorted(set(old_files) | set(new_files)):
            if name in covered or old_files.get(name) == new_files.get(name):
                continue
            marks = file_marks(old_files.get(name, ""), new_files.get(name, ""))
            changes.append(
                {
                    "path": name,
                    "group": "Files",
                    "words": f"{name}: {len(marks)} lines changed by hand",
                    "file": name,
                    "line": marks[0]["line"] if marks else 1,
                }
            )
        return changes


def _locate(old: dict[str, str], new: dict[str, str], key: str) -> tuple[str, int]:
    """The file and line of the first changed line that names `key`, else the first one."""
    first: tuple[str, int] | None = None
    for name, text in new.items():
        lines = text.splitlines()
        for mark in file_marks(old.get(name, ""), text):
            if mark["sign"] == "-":
                continue
            line = lines[mark["line"] - 1] if mark["line"] <= len(lines) else ""
            if key and key in line:
                return name, mark["line"]
            first = first or (name, mark["line"])
    return first or (next(iter(new), "twin.yaml"), 1)


def _issue(file: str, words: str, path: str | None = None) -> dict[str, Any]:
    return {
        "level": "problem",
        "group": "Setup",
        "file": file,
        "line": 1,
        "path": path or file,
        "words": words,
        "fix": "Undo the change or fix the file.",
    }


def _bad_lines(name: str, issues: Sequence[dict[str, Any]]) -> builtins.list[int]:
    """The lines of one file that hold a problem."""
    return sorted(
        {
            int(i["line"])
            for i in map(_full_issue, issues)
            if i["level"] == "problem" and i["file"] == name and isinstance(i.get("line"), int)
        }
    )


def _full_issue(issue: dict[str, Any]) -> dict[str, Any]:
    level = "problem" if issue.get("level") in ("problem", "error") else "warning"
    return {
        "group": "Setup",
        "file": "twin.yaml",
        "line": 1,
        "path": "",
        "fix": "",
        **issue,
        "level": level,
    }
