"""The `process` domain: a process project run through capsules, SDK, API and MCP (TF-007 T-287).

The capsule model is either a reference to a project folder or the folder inline:

```yaml
model: {domain: process, project: clients/acme/blanket-orders}     # a folder (D-181)
model:                                                              # or inline
  domain: process
  canvas: {...}            # process.json
  twin: {...}              # twin.yaml (optional: a starting one is made from the canvas)
  defaults: {...}          # process-defaults.yaml (optional)
  whatifs: {cfo-out: {...}}
snapshot: {id, as_of, model_revision, state: {...}, tables: {data/open-jobs.csv: "<csv>"}}
experiment: {request: forecast | analysis | improve, whatifs: [cfo-out], runs: 10, seed: 7}
```

A folder reference resolves under `TWINFLOW_PROCESS_ROOT` (default: the working folder) and
may not leave it. Every evaluate works on a temporary copy, so the project is never written.
The engine is the one in `twinflow.process` (loaded on first use, so importing this module
stays cheap and the process package can import the registry).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from twinflow.domain.registry import DomainIssue

PROCESS_DOMAIN = "process"
ROOT_SETTING = "TWINFLOW_PROCESS_ROOT"
REQUESTS = ("forecast", "analysis", "improve")
DEFAULT_REQUEST = "analysis"
_TABLE = re.compile(r"^data/[A-Za-z0-9][A-Za-z0-9_.-]{0,120}$")
_WHATIF_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$")
_INLINE_KEYS = frozenset({"domain", "canvas", "twin", "defaults", "whatifs", "revision"})


class _ModelError(ValueError):
    def __init__(self, path: str, message: str, suggestion: str | None = None) -> None:
        super().__init__(message)
        self.issue = DomainIssue(path, message, suggestion=suggestion)


def process_root() -> Path:
    return Path(os.environ.get(ROOT_SETTING) or Path.cwd()).resolve()


def _project_folder(reference: Any) -> Path:
    if not isinstance(reference, str) or not reference.strip():
        raise _ModelError("$.project", "project must name a project folder")
    root = process_root()
    folder = (root / reference).resolve()
    if not folder.is_relative_to(root):
        raise _ModelError(
            "$.project",
            "the project folder is outside the process root",
            f"Put it under {ROOT_SETTING} or give a path inside it.",
        )
    if not folder.is_dir():
        raise _ModelError("$.project", f"no project folder at {reference}")
    return folder


def _dump(path: Path, data: Any) -> None:
    from twinflow.model.loader import dump_document

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump_document(data), encoding="utf-8")


def _write_inline(model: Mapping[str, Any], folder: Path) -> None:
    extra = sorted(set(model) - _INLINE_KEYS - {"project"})
    if extra:
        raise _ModelError(f"$.{extra[0]}", f'"{extra[0]}" is not a process model field')
    canvas = model.get("canvas")
    if not isinstance(canvas, Mapping):
        raise _ModelError(
            "$.canvas",
            "a process model needs a canvas or a project folder",
            "Add canvas: {...} (process.json) or project: <folder>.",
        )
    (folder / "process.json").write_text(json.dumps(canvas, indent=1), encoding="utf-8")
    for key, name in (("twin", "twin.yaml"), ("defaults", "process-defaults.yaml")):
        value = model.get(key)
        if value is None:
            continue
        if not isinstance(value, Mapping):
            raise _ModelError(f"$.{key}", f"{key} must be a mapping")
        _dump(folder / name, {**value, "canvas": "process.json"} if key == "twin" else value)
    whatifs = model.get("whatifs") or {}
    if not isinstance(whatifs, Mapping):
        raise _ModelError("$.whatifs", "whatifs must map an id to a what-if")
    for wid, body in whatifs.items():
        if not _WHATIF_ID.fullmatch(str(wid)) or not isinstance(body, Mapping):
            raise _ModelError(f"$.whatifs.{wid}", "a what-if needs a plain id and a mapping")
        _dump(folder / "whatifs" / f"{wid}.yaml", dict(body))


def _write_snapshot(snapshot: Mapping[str, Any], folder: Path) -> None:
    state = snapshot.get("state")
    if state is not None:
        if not isinstance(state, Mapping):
            raise _ModelError("$.snapshot.state", "state must be a mapping (state.yaml)")
        _dump(folder / "state.yaml", {"as_of": str(snapshot.get("as_of", ""))[:10], **state})
    tables = snapshot.get("tables") or {}
    if not isinstance(tables, Mapping):
        raise _ModelError("$.snapshot.tables", "tables must map data/<file> to its text")
    for name, text in tables.items():
        if not _TABLE.fullmatch(str(name)) or ".." in str(name) or not isinstance(text, str):
            raise _ModelError(
                f"$.snapshot.tables.{name}",
                "a table needs a name like data/open-jobs.csv and its text",
            )
        target = folder / str(name)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")


@contextmanager
def project_copy(model: Mapping[str, Any], snapshot: Mapping[str, Any]) -> Iterator[Path]:
    """A temporary project folder built from the capsule; removed afterwards."""
    with tempfile.TemporaryDirectory(prefix="twinflow-process-") as tmp:
        folder = Path(tmp) / "project"
        if "project" in model:
            if set(model) - {"domain", "project", "revision"}:
                raise _ModelError("$.project", "give a project folder or an inline model, not both")
            shutil.copytree(
                _project_folder(model["project"]),
                folder,
                ignore=shutil.ignore_patterns("runs", "twin"),
            )
        else:
            folder.mkdir()
            _write_inline(model, folder)
        _write_snapshot(snapshot, folder)
        yield folder


def _issues(found: Sequence[Mapping[str, Any]]) -> list[DomainIssue]:
    out = []
    for issue in found:
        path = ".".join(str(issue[k]) for k in ("file", "path") if issue.get(k)) or "$"
        severity = "warning" if issue.get("level") == "warning" else "error"
        out.append(DomainIssue(path, str(issue.get("words")), severity, issue.get("fix") or None))
    return out


def _numbers(metrics: Mapping[str, Any]) -> dict[str, float]:
    return {
        k: float(v)
        for k, v in metrics.items()
        if isinstance(v, int | float) and not isinstance(v, bool)
    }


class ProcessAdapter:
    """Runs a process project folder on the one engine; output by `experiment.request`."""

    domain = PROCESS_DOMAIN
    capabilities = frozenset({"process.basic"})
    experiment_keys = frozenset({"request", "whatifs", "runs", "horizon_days", "optimize"})

    def validate(self, model: Mapping[str, Any], snapshot: Mapping[str, Any]) -> list[DomainIssue]:
        from twinflow.process.run import check_project

        try:
            with project_copy(model, snapshot) as folder:
                return _issues(check_project(folder)["issues"])
        except _ModelError as exc:
            return [exc.issue]

    def validate_experiment(self, experiment: Mapping[str, Any]) -> list[DomainIssue]:
        issues = []
        request = experiment.get("request", DEFAULT_REQUEST)
        if request not in REQUESTS:
            issues.append(
                DomainIssue(
                    "$.experiment.request",
                    f'"{request}" is not a process request',
                    suggestion=f"Use one of {', '.join(REQUESTS)}.",
                )
            )
        whatifs = experiment.get("whatifs", [])
        if not isinstance(whatifs, list) or not all(
            isinstance(w, str) and _WHATIF_ID.fullmatch(w) for w in whatifs
        ):
            issues.append(
                DomainIssue("$.experiment.whatifs", "whatifs must be a list of what-if ids")
            )
        runs = experiment.get("runs")
        if runs is not None and (isinstance(runs, bool) or not isinstance(runs, int) or runs < 1):
            issues.append(DomainIssue("$.experiment.runs", "runs must be a whole number from 1"))
        optimize = experiment.get("optimize", False)
        if not isinstance(optimize, bool):
            issues.append(DomainIssue("$.experiment.optimize", "optimize must be true or false"))
        elif optimize and request != "improve":
            issues.append(
                DomainIssue(
                    "$.experiment.optimize",
                    "optimize goes with the improve request",
                    suggestion="Set request to improve, or leave optimize out.",
                )
            )
        return issues

    def describe(self, model: Mapping[str, Any], snapshot: Mapping[str, Any]) -> dict[str, object]:
        from twinflow.process.run import load_project

        with project_copy(model, snapshot) as folder:
            project = load_project(folder)
            canvas = project.canvas
            return {
                "domain": self.domain,
                "process": {"id": canvas.process.id, "name": canvas.process.name},
                "unit": canvas.process.unit,
                "nodes": [
                    {"id": s.id, "label": s.name, "role": s.lane, "kind": s.kind or "step"}
                    for s in canvas.steps
                ],
                "edges": [{"from": a, "to": s.id} for s in canvas.steps for a in s.after],
                "resources": sorted(project.overlay.resources),
                "scenarios": [s.id for s in project.overlay.scenarios],
                "requests": list(REQUESTS),
                "case_count": len(snapshot.get("cases", []) or []),
            }

    def describe_graph(
        self,
        model: Mapping[str, Any],
        snapshot: Mapping[str, Any],
        description: Mapping[str, Any],
    ) -> dict[str, Any]:
        nodes = [
            {**n, "kind": "process" if n["kind"] == "step" else n["kind"], "skill": n["role"]}
            for n in description.get("nodes", [])
        ]
        edges = [
            {"source": e["from"], "target": e["to"], "label": "then"}
            for e in description.get("edges", [])
        ]
        return {"nodes": nodes, "edges": edges, "orders": 0}

    def evaluate(
        self,
        model: Mapping[str, Any],
        snapshot: Mapping[str, Any],
        *,
        seed: int = 0,
        artifact_dir: str | None = None,
        limits: Mapping[str, Any] | None = None,
    ) -> dict[str, object]:
        from twinflow.process.run import load_project, run_project
        from twinflow.process.state import ProjectError

        settings = dict(limits or {})
        problems = self.validate_experiment(settings)
        if problems:
            return {"status": "invalid", "issues": [i.__dict__ for i in problems]}
        request = str(settings.get("request", DEFAULT_REQUEST))
        try:
            with project_copy(model, snapshot) as folder:
                project = load_project(folder)
                state = Path("state.yaml") if (folder / "state.yaml").is_file() else None
                doc = run_project(
                    folder,
                    request=request,
                    state=state if request == "forecast" else None,
                    whatifs=[folder / "whatifs" / f"{w}.yaml" for w in settings.get("whatifs", [])],
                    runs=int(settings.get("runs") or project.overlay.replications),
                    seed=seed,
                    horizon_days=settings.get("horizon_days"),
                )
                if settings.get("optimize"):
                    from twinflow.process.optimize import optimize_project

                    doc = {**doc, "optimize": optimize_project(folder, seed=seed)}
        except _ModelError as exc:
            return {"status": "invalid", "issues": [exc.issue.__dict__]}
        except ProjectError as exc:
            return {"status": "invalid", "issues": [i.__dict__ for i in _issues(exc.issues)]}
        if artifact_dir is not None:
            from twinflow.process.report import RESULTS_FILE

            out = Path(artifact_dir)
            out.mkdir(parents=True, exist_ok=True)
            (out / RESULTS_FILE).write_text(json.dumps(doc, allow_nan=False), encoding="utf-8")
        return {
            "status": "completed",
            "request": request,
            "metrics": _numbers(doc.get("metrics") or {}),
            "headline": doc.get("headline"),
            "level": doc.get("level"),
            "results": doc,
        }


process_adapter = ProcessAdapter()

__all__ = ["PROCESS_DOMAIN", "ProcessAdapter", "process_adapter", "project_copy"]
