"""Run every process canvas of one client and roll them up (TF-007 T-288, REQ-255).

A client folder holds its canvases under `process-canvas/` (the client-os layout):

```
<client>/process-canvas/<process>/process.json   (+ twin.yaml when someone wrote one)
```

Each canvas folder runs as a project: its own `twin.yaml`, or a starting one made in memory
by `init_overlay`. Nothing is written into a canvas folder unless `write=True`; then each
run's results and report go to `<canvas-dir>/twin/` (D-171, D-172). The roll-up is
`portfolio.json` from `portfolio_results.build_portfolio` and its offline page.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from twinflow.process.canvas import load_canvas
from twinflow.process.portfolio_results import FailedProcess, build_portfolio
from twinflow.process.report import (
    PORTFOLIO_FILE,
    PORTFOLIO_PAGE,
    REPORT_FILE,
    RESULTS_FILE,
    write_page,
)
from twinflow.process.run import load_project, run_project
from twinflow.process.state import ProjectError

CANVAS_ROOT = "process-canvas"
CANVAS_NAME = "process.json"
OUT_DIR = "twin"

Progress = Callable[[str, int, int], None]


@dataclass(frozen=True)
class PortfolioRun:
    doc: dict[str, Any]
    json_path: Path
    html_path: Path
    folders: tuple[Path, ...]
    reports: dict[str, Path] = field(default_factory=dict)


def find_canvases(client_dir: str | Path) -> list[Path]:
    """Every folder under `<client>/process-canvas/` that holds a `process.json`."""
    root = Path(client_dir) / CANVAS_ROOT
    if not root.is_dir():
        return []
    return sorted(p.parent for p in root.rglob(CANVAS_NAME) if p.is_file())


def _words(exc: ProjectError) -> str:
    first = exc.issues[0] if exc.issues else {}
    words = str(first.get("words") or exc)
    where = first.get("file")
    return f"{words} ({where})" if where else words


def _failed(folder: Path, exc: ProjectError) -> FailedProcess:
    label, unit, pid = folder.name.replace("-", " ").capitalize(), "job", folder.name
    try:
        canvas = load_canvas(folder / CANVAS_NAME)
        label, unit, pid = canvas.process.name, canvas.process.unit, canvas.process.id
    except ValueError:
        pass
    return FailedProcess(id=pid, label=label, unit=unit, words=_words(exc))


def _kind(folder: Path) -> str:
    project = load_project(folder)
    machines = any(r.kind == "machine" for r in project.overlay.resources.values())
    return "floor" if machines else "office"


def _client_name(client_dir: Path, docs: list[dict[str, Any]]) -> str:
    for doc in docs:
        client = (doc.get("about") or {}).get("client")
        if isinstance(client, str) and client.strip():
            return client.strip()
    return client_dir.resolve().name.replace("-", " ").title()


def _write_run(folder: Path, doc: Mapping[str, Any]) -> Path:
    out = folder / OUT_DIR
    out.mkdir(parents=True, exist_ok=True)
    (out / RESULTS_FILE).write_text(
        json.dumps(doc, indent=1, allow_nan=False) + "\n", encoding="utf-8"
    )
    return write_page(out / REPORT_FILE, doc)


def run_portfolio(
    client_dir: str | Path,
    *,
    runs: int | None = None,
    seed: int | None = None,
    horizon_days: int | None = None,
    write: bool = False,
    out_dir: str | Path | None = None,
    made_at: str | None = None,
    progress: Progress | None = None,
) -> PortfolioRun:
    """Run today and every scenario of each canvas, then write portfolio.json and its page.

    `out_dir` defaults to `<client>/twin/`. A canvas that cannot run is listed as failed and
    left out of the totals. Raises ProjectError when the client has no canvas at all."""
    root = Path(client_dir)
    folders = find_canvases(root)
    if not folders:
        raise ProjectError(
            [
                {
                    "file": None,
                    "row": None,
                    "column": None,
                    "path": CANVAS_ROOT,
                    "words": f"No process canvas found under {root / CANVAS_ROOT}.",
                    "fix": "Put each process in process-canvas/<name>/process.json.",
                }
            ]
        )
    target = Path(out_dir) if out_dir is not None else root / OUT_DIR
    docs: list[dict[str, Any]] = []
    failed: list[FailedProcess] = []
    kinds: dict[str, str] = {}
    reports: dict[str, Path] = {}
    for index, folder in enumerate(folders):
        if progress is not None:
            progress(folder.name, index, len(folders))
        try:
            project = load_project(folder)
            doc = run_project(
                folder,
                request="improve",
                state=None,
                whatifs=(),
                runs=runs or project.overlay.replications,
                seed=project.overlay.seed if seed is None else seed,
                horizon_days=horizon_days,
            )
        except ProjectError as exc:
            failed.append(_failed(folder, exc))
            continue
        pid = doc["about"]["process"]["id"]
        kinds[pid] = _kind(folder)
        docs.append(doc)
        if write:
            reports[pid] = _write_run(folder, doc)
    hrefs = {pid: Path(_relative(path, target)).as_posix() for pid, path in reports.items()}
    portfolio = build_portfolio(
        _client_name(root, docs),
        docs,
        failed=failed,
        kinds=kinds,
        hrefs=hrefs,
        made_at=made_at or date.today().isoformat(),
    )
    target.mkdir(parents=True, exist_ok=True)
    json_path = target / PORTFOLIO_FILE
    json_path.write_text(json.dumps(portfolio, indent=1, allow_nan=False) + "\n", encoding="utf-8")
    html_path = write_page(target / PORTFOLIO_PAGE, portfolio)
    return PortfolioRun(portfolio, json_path, html_path, tuple(folders), reports)


def _relative(path: Path, start: Path) -> str:
    return os.path.relpath(path.resolve(), start.resolve())


__all__ = ["CANVAS_ROOT", "OUT_DIR", "PortfolioRun", "find_canvases", "run_portfolio"]
