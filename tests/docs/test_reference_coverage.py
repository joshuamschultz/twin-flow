"""The reference pages keep up with the code.

- Every CLI subcommand is named in `docs/cli.md`.
- Every route on the service is named in `docs/api.md`.
"""

from __future__ import annotations

import argparse
import re
from collections.abc import Iterator
from pathlib import Path

import pytest

from twinflow.cli import admin as admin_cli
from twinflow.cli.main import _build_parser

ROOT = Path(__file__).resolve().parents[2]
CLI_DOC = ROOT / "docs" / "cli.md"
API_DOC = ROOT / "docs" / "api.md"

# Routes the service answers that are not in its OpenAPI list.
HIDDEN_ROUTES = ("/health", "/ready")


def _walk(parser: argparse.ArgumentParser, prefix: tuple[str, ...]) -> Iterator[tuple[str, ...]]:
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for name, child in action.choices.items():
                yield (*prefix, name)
                yield from _walk(child, (*prefix, name))


def _command_paths() -> list[tuple[str, ...]]:
    """Every subcommand path of `twinflow`, with the delegated `admin` tree added."""
    paths = set(_walk(_build_parser(), ()))
    paths |= set(_walk(admin_cli.build_parser(), ("admin",)))
    return sorted(paths)


def _mentioned(path: tuple[str, ...], text: str) -> bool:
    """`twinflow a b` in the text, or `twinflow a x|b|y` for a group written with bars."""
    head = re.escape(" ".join(("twinflow", *path[:-1])))
    leaf = re.escape(path[-1])
    return bool(re.search(rf"{head} (?:[\w-]+\|)*{leaf}(?:\|[\w-]+)*\b", text))


@pytest.mark.parametrize("path", _command_paths(), ids=" ".join)
def test_every_cli_subcommand_is_in_cli_md(path: tuple[str, ...]) -> None:
    text = CLI_DOC.read_text(encoding="utf-8")
    assert _mentioned(path, text), (
        f"`twinflow {' '.join(path)}` is not in docs/cli.md. Add a section for it "
        "(its flags from `--help`, one example, and a link to its how-to guide)."
    )


def _routes(tmp_path: Path) -> list[str]:
    pytest.importorskip("fastapi")
    from twinflow.service.app import create_app

    app = create_app(ROOT / "examples", workspace_root=tmp_path / "workspace")
    return sorted(app.openapi()["paths"])


def test_every_route_is_in_api_md(tmp_path: Path) -> None:
    text = API_DOC.read_text(encoding="utf-8")
    missing = [path for path in (*_routes(tmp_path), *HIDDEN_ROUTES) if path not in text]
    assert not missing, (
        f"routes missing from docs/api.md: {missing}. "
        "Add each one to the table for its area, with its body and who may call it."
    )
