"""The one seam between the workspace service and the process compiler (TF-007 T-310).

The workspace asks the process package a few questions about a project folder: check it,
describe its setup, change setup numbers, run it. `ProcessPort` names that shape. The default
adapter, `ModuleProcessPort`, looks each function up on `twinflow.process` when it is called,
so the workspace starts even while the compiler is not written; a missing optional function
falls back to a plain reading of the folder, and a missing `run_project` makes the run route
say so in plain words. The service setting `TWINFLOW_PROCESS_PORT` (`"module:attr"`) swaps in
another port, such as the test fake.
"""

from __future__ import annotations

import importlib
import inspect
import json
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, Protocol, cast

from twinflow.model.loader import parse_document

PROCESS_MODULE = "twinflow.process"
CONFIG_FILES = ("twin.yaml", "process.json", "process-defaults.yaml")
SUGGESTED = {"runs": 30, "seed": 7, "horizon_days": 60, "seconds_per_run": 1}

Progress = Callable[[int, int], None]
Cancelled = Callable[[], bool]


class ProcessUnavailable(RuntimeError):  # noqa: N818 - names the condition, like the message
    """The process compiler does not offer what was asked for in this build."""


class ProcessPort(Protocol):
    """What the workspace needs from the process compiler; every method reads a folder."""

    def run_project(
        self,
        folder: Path,
        *,
        request: str,
        state: Path | None,
        whatifs: Sequence[Path],
        runs: int,
        seed: int,
        horizon_days: int | None = None,
        labels: Mapping[str, Any] | None = None,
        progress: Progress | None = None,
        cancelled: Cancelled | None = None,
    ) -> dict[str, Any]: ...

    def check_project(self, folder: Path) -> dict[str, Any]: ...

    def describe_setup(self, folder: Path) -> dict[str, Any]: ...

    def apply_setup_changes(
        self, folder: Path, changes: list[dict[str, Any]]
    ) -> list[dict[str, Any]]: ...

    def live_meta(self, folder: Path) -> dict[str, Any]: ...

    def live_run(
        self,
        folder: Path,
        request: dict[str, Any],
        *,
        runs: int,
        seed: int,
        cancelled: Cancelled | None = None,
    ) -> dict[str, Any]: ...

    def build_portfolio(
        self, client: str, results: Sequence[Mapping[str, Any]]
    ) -> dict[str, Any]: ...


def read_yaml(path: Path) -> Any:
    """A YAML file through the one safe loader; None when it cannot be read."""
    try:
        return parse_document(path.read_bytes())
    except (OSError, ValueError):
        return None


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _plain(name: str) -> str:
    return name.replace("-", " ").replace("_", " ").strip().capitalize()


def _whatif_entry(path: Path, folder: Path) -> dict[str, Any]:
    raw = read_yaml(path)
    data = raw if isinstance(raw, dict) else {}
    return {
        "id": path.stem,
        "label": str(data.get("label") or _plain(path.stem)),
        "does": str(data.get("does") or ""),
        "kind": str(data.get("kind") or "mixed"),
        "file": path.relative_to(folder).as_posix(),
    }


def _csv_rows(path: Path) -> int:
    try:
        lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    except (OSError, UnicodeDecodeError):
        return 0
    return max(len(lines) - 1, 0)


def _facts(path: Path) -> str:
    name = path.name.lower()
    if name.endswith(".csv"):
        return f"{_csv_rows(path)} rows"
    if name in ("state.yaml", "state.yml"):
        raw = read_yaml(path)
        as_of = raw.get("as_of") if isinstance(raw, dict) else None
        return f"As of {as_of}" if as_of else "No as_of date"
    if name == "process.json":
        raw = read_json(path)
        if isinstance(raw, dict):
            return f"{len(raw.get('steps', []))} steps · {len(raw.get('lanes', []))} lanes"
    return ""


def _client(folder: Path) -> dict[str, str] | None:
    canvas = read_json(folder / "process.json")
    label = canvas.get("client") if isinstance(canvas, dict) else None
    if not isinstance(label, str) or not label.strip():
        return None
    return {"id": "-".join(label.lower().split()), "label": label.strip()}


def fallback_check(folder: Path) -> dict[str, Any]:
    """A plain reading of the folder when the compiler offers no `check_project`."""
    canvas = read_json(folder / "process.json")
    process = canvas.get("process", {}) if isinstance(canvas, dict) else {}
    unit = str(process.get("unit") or "job") if isinstance(process, dict) else "job"
    files = sorted(p for p in folder.rglob("*") if p.is_file() and not p.is_symlink())
    whatif_dir = folder / "whatifs"
    return {
        "process_type": "Process",
        "unit": unit,
        "units": unit + "s",
        "client": _client(folder),
        "issues": [],
        "file_facts": {p.relative_to(folder).as_posix(): _facts(p) for p in files},
        "key_numbers": [],
        "whatifs": [
            _whatif_entry(p, folder)
            for p in sorted(whatif_dir.glob("*.y*ml"))
            if p.is_file() and not p.is_symlink()
        ],
        "suggested": dict(SUGGESTED),
    }


def form_unavailable(changes: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """One problem per form change when the compiler cannot write setup numbers."""
    return [
        {
            "level": "problem",
            "group": "Setup",
            "file": "twin.yaml",
            "line": 1,
            "path": str(change.get("path", "")),
            "words": "This build cannot change numbers from the form yet.",
            "fix": "Edit the file in the file view instead.",
        }
        for change in changes
    ]


EMPTY_SETUP: dict[str, Any] = {
    "groups": [],
    "steps": [],
    "settings": [],
    "tables": [],
    "issues": [],
}


class ModuleProcessPort:
    """The default port: functions found on `twinflow.process` at call time."""

    def __init__(self, module: str = PROCESS_MODULE) -> None:
        self.module = module

    def _find(self, name: str) -> Callable[..., Any] | None:
        try:
            found = getattr(importlib.import_module(self.module), name, None)
        except ImportError:
            return None
        return cast(Callable[..., Any], found) if callable(found) else None

    def has(self, name: str) -> bool:
        return self._find(name) is not None

    def run_project(self, folder: Path, **options: Any) -> dict[str, Any]:
        run = self._find("run_project")
        if run is None:
            raise ProcessUnavailable(
                "This build of twinflow cannot run process projects yet. "
                "The process compiler is not installed."
            )
        return cast(dict[str, Any], run(folder, **options))

    def check_project(self, folder: Path) -> dict[str, Any]:
        check = self._find("check_project")
        return fallback_check(folder) if check is None else cast(dict[str, Any], check(folder))

    def describe_setup(self, folder: Path) -> dict[str, Any]:
        describe = self._find("describe_setup")
        if describe is None:
            return dict(EMPTY_SETUP)
        return cast(dict[str, Any], describe(folder))

    def apply_setup_changes(
        self, folder: Path, changes: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        apply = self._find("apply_setup_changes")
        if apply is None:
            return form_unavailable(changes)
        return cast(list[dict[str, Any]], apply(folder, changes))

    def live_meta(self, folder: Path) -> dict[str, Any]:
        meta = self._find("live_meta")
        if meta is None:
            raise ProcessUnavailable("This build of twinflow has no live builder yet.")
        return cast(dict[str, Any], meta(folder))

    def live_run(self, folder: Path, request: dict[str, Any], **options: Any) -> dict[str, Any]:
        run = self._find("live_run")
        if run is None:
            raise ProcessUnavailable("This build of twinflow has no live builder yet.")
        return cast(dict[str, Any], run(folder, request, **options))

    def build_portfolio(self, client: str, results: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        build = self._find("build_portfolio")
        if build is None:
            try:
                module = importlib.import_module("twinflow.process.portfolio_results")
            except ImportError as exc:
                raise ProcessUnavailable("This build cannot add processes up yet.") from exc
            build = cast(Callable[..., Any], module.build_portfolio)
        return cast(dict[str, Any], build(client, results))


def port_offers(port: object, name: str) -> bool:
    """Whether `port` really offers `name` (the default adapter checks the module)."""
    if isinstance(port, ModuleProcessPort):
        return port.has(name) or name == "build_portfolio"
    return callable(getattr(port, name, None))


def load_process_port(spec: str | None) -> Any:
    """The port named by `"module:attr"`; a class or factory is called with no arguments."""
    if not spec:
        return ModuleProcessPort()
    module_name, _, attr = spec.partition(":")
    if not module_name or not attr:
        raise ValueError("TWINFLOW_PROCESS_PORT must look like package.module:Name")
    found = getattr(importlib.import_module(module_name), attr)
    if inspect.isclass(found) or (callable(found) and not hasattr(found, "run_project")):
        return found()
    return found


class ProcessCaller:
    """Calls any port; an optional method the port lacks gets the plain fallback."""

    def __init__(self, port: object) -> None:
        self.port = port

    def offers(self, name: str) -> bool:
        return port_offers(self.port, name)

    def _method(self, name: str) -> Callable[..., Any] | None:
        if not self.offers(name):
            return None
        return cast(Callable[..., Any], getattr(self.port, name))

    def run_project(self, folder: Path, **options: Any) -> dict[str, Any]:
        run = self._method("run_project")
        if run is None:
            raise ProcessUnavailable(
                "This build of twinflow cannot run process projects yet. "
                "The process compiler is not installed."
            )
        return cast(dict[str, Any], run(folder, **options))

    def check_project(self, folder: Path) -> dict[str, Any]:
        check = self._method("check_project")
        found = fallback_check(folder) if check is None else check(folder)
        return {**fallback_defaults(), **cast(dict[str, Any], found)}

    def describe_setup(self, folder: Path) -> dict[str, Any]:
        describe = self._method("describe_setup")
        found = EMPTY_SETUP if describe is None else describe(folder)
        return {**EMPTY_SETUP, **cast(dict[str, Any], found)}

    def apply_setup_changes(
        self, folder: Path, changes: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        if not changes:
            return []
        apply = self._method("apply_setup_changes")
        if apply is None:
            return form_unavailable(changes)
        return list(apply(folder, changes))

    def live_meta(self, folder: Path) -> dict[str, Any]:
        meta = self._method("live_meta")
        if meta is None:
            raise ProcessUnavailable("This build of twinflow has no live builder yet.")
        return cast(dict[str, Any], meta(folder))

    def live_run(self, folder: Path, request: dict[str, Any], **options: Any) -> dict[str, Any]:
        run = self._method("live_run")
        if run is None:
            raise ProcessUnavailable("This build of twinflow has no live builder yet.")
        return cast(dict[str, Any], run(folder, request, **options))

    def build_portfolio(self, client: str, results: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        build = self._method("build_portfolio")
        if build is None:
            return ModuleProcessPort().build_portfolio(client, results)
        return cast(dict[str, Any], build(client, results))


def fallback_defaults() -> dict[str, Any]:
    return {
        "process_type": "Process",
        "unit": "job",
        "units": "jobs",
        "client": None,
        "issues": [],
        "file_facts": {},
        "key_numbers": [],
        "whatifs": [],
        "suggested": dict(SUGGESTED),
    }
