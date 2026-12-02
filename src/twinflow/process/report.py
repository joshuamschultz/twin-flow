"""Write the offline process pages: one run's report and a client's portfolio (TF-007 T-290, T-292).

Both pages are the one React build in `assets/process.template.html` (`npm run
build:process`); the page picks its view from the model's `view` (`process` or `portfolio`).
Python only fills the four placeholders, the same way `report/decision.py` does, so the CLI,
the portfolio runner and the workspace export make the same file.
"""

from __future__ import annotations

from collections.abc import Mapping
from functools import cache
from importlib import resources
from pathlib import Path
from typing import Any

from twinflow.report.decision import fill

REPORT_FILE = "report.html"
RESULTS_FILE = "process-results.json"
PORTFOLIO_PAGE = "portfolio.html"
PORTFOLIO_FILE = "portfolio.json"


@cache
def template() -> str:
    """The committed offline template (no Node needed at run time)."""
    return (
        resources.files("twinflow.process")
        .joinpath("assets/process.template.html")
        .read_text(encoding="utf-8")
    )


def _title(doc: Mapping[str, Any]) -> str | None:
    about = doc.get("about")
    if not isinstance(about, Mapping):
        return None
    if doc.get("view") == "portfolio" and about.get("client"):
        return f"{about['client']}: every process"
    return str(about["title"]) if about.get("title") else None


def render(doc: Mapping[str, Any]) -> str:
    """The offline page for a results model or a portfolio model."""
    return fill(template(), doc, _title(doc))


def write_page(path: str | Path, doc: Mapping[str, Any]) -> Path:
    """Write the offline page and return its path."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(doc), encoding="utf-8")
    return out


__all__ = [
    "PORTFOLIO_FILE",
    "PORTFOLIO_PAGE",
    "REPORT_FILE",
    "RESULTS_FILE",
    "render",
    "template",
    "write_page",
]
