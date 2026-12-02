"""The how-to guides keep up with the features.

`test_how_to_commands.py` proves each command in a guide still runs. This file proves the
other half: a new feature cannot ship without a guide.

- Every top-level CLI command is used in a how-to guide, or is listed in `NO_GUIDE` with
  the reason.
- Every floor feature in `FEATURE_GUIDES` has its guide, and the guide names the setting.
  When you add a user-facing setting or scenario, add a row here and write the guide.
- Every setting used in an example shop file is explained somewhere under `docs/`.
- Every guide opens with its header image, and every header has its prompt row in
  `docs/design/tools/header_subjects.tsv` (see docs/design/VISUALS.md).
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import pytest
import yaml

from twinflow.cli.main import _build_parser

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
HOW_TO = DOCS / "how-to"
EXAMPLES = ROOT / "examples"

# Top-level commands with no how-to guide yet, and why.
NO_GUIDE: dict[str, str] = {
    "serve": "starts the web workspace; see docs/running.md and docs/frontend.md",
}

# Floor setting or scenario -> (guide that teaches it, text the guide must contain).
FEATURE_GUIDES: dict[str, tuple[str, str]] = {
    "machines and steps": ("model-your-floor.md", "locations"),
    "people": ("add-people-and-shifts.md", "headcount"),
    "shifts": ("add-people-and-shifts.md", "calendar"),
    "holidays": ("add-people-and-shifts.md", "exceptions"),
    "orders": ("add-jobs.md", "due_date"),
    "bottleneck": ("find-your-bottleneck.md", "starved"),
    "optimize": ("optimize-your-floor.md", "twinflow optimize"),
    "compare to today": ("compare-to-today.md", "--seed"),
    "machine breakdown": ("test-a-down-machine.md", "breakdown"),
    "missing person": ("test-a-missing-person.md", "absence_rate"),
    "rush order": ("test-a-rush-order.md", "priority"),
    "order surge": ("test-an-order-surge.md", "order-influx.csv"),
    "add a worker or machine": ("test-adding-a-worker-or-machine.md", "twinflow balance"),
    "saturday shift": ("test-a-saturday-shift.md", "calendar.weekly"),
    "wip cap": ("test-a-wip-cap.md", "wip_cap"),
    "dispatch rule": ("change-dispatch-rule.md", "dispatch"),
    "process in the workspace": ("run-a-process-in-the-workspace.md", "Run history"),
    "optimize a process": ("optimize-a-process.md", "twinflow process optimize"),
    "model any process": ("model-any-process.md", "twinflow process new"),
    "process from a canvas": ("model-any-process.md", "twinflow process init"),
    "process floor machines": ("model-any-process.md", "mtbf_hours"),
    "process state and forecast": ("load-todays-state-and-forecast.md", "--question forecast"),
    "process what-if": ("write-a-what-if.md", "--whatif"),
    "process ai agent": ("test-an-agent.md", "kind: agent"),
    "process agent break-even": ("test-an-agent.md", "twinflow process sweep"),
    "process outsourced": ("test-outsourced-or-overseas.md", "kind: outsourced"),
    "process overseas": ("test-outsourced-or-overseas.md", "kind: overseas"),
    "process report": ("read-the-process-report.md", "report.html"),
    "compare process runs": ("compare-runs.md", "twinflow process compare"),
    "quality check and escapes": ("model-a-quality-check-and-escapes.md", "finds_escapes"),
    "route and join jobs": ("route-and-join-jobs.md", "join: {inputs: 2"),
    "supply chain twin": ("build-a-supply-chain-twin.md", "reorder_point"),
    "office process capsule": ("build-an-office-process-capsule.md", "twinflow scenario run"),
    "erp data import": ("import-your-erp-data.md", "twinflow data import"),
    "erp snapshot and freshness": ("import-your-erp-data.md", "twinflow data snapshot"),
    "forecast backtest": ("import-your-erp-data.md", "twinflow data validate-forecasts"),
    "solver schedule": ("schedule-with-the-solver.md", "twinflow schedule"),
    "process sweep": ("sweep-a-process.md", "twinflow process sweep"),
    "client portfolio": ("run-a-client-portfolio.md", "twinflow process portfolio"),
    "mcp agent": ("connect-an-agent.md", "twinflow.mcp.server"),
    "caller token": ("connect-an-agent.md", "twinflow admin token new"),
    "python sdk": ("use-the-python-sdk.md", "TwinflowClient"),
    "backup": ("back-up-and-restore.md", "twinflow admin backup"),
    "restore": ("back-up-and-restore.md", "twinflow admin restore"),
    "signing key": ("back-up-and-restore.md", "twinflow admin signing-key new"),
}

# `twinflow process` subcommands with no how-to guide yet, and why.
PROCESS_NO_GUIDE: dict[str, str] = {}

# Web workspace screens for process projects -> (guide, text the guide must contain).
WORKSPACE_SCREENS: dict[str, tuple[str, str]] = {
    "projects page": ("run-a-process-in-the-workspace.md", "Projects"),
    "settings editor": ("run-a-process-in-the-workspace.md", "Edit the setup"),
    "new run": ("run-a-process-in-the-workspace.md", "New run"),
    "run history": ("run-a-process-in-the-workspace.md", "Run history"),
    "compare runs": ("run-a-process-in-the-workspace.md", "Compare"),
    "process report": ("read-the-process-report.md", "report.html"),
}

# Map keys in example shop files that are data names, not settings (part numbers, SKUs).
DATA_KEY = re.compile(r"^[A-Z0-9][A-Z0-9_-]*\d")


def _guides_text() -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in sorted(HOW_TO.glob("*.md")))


def _commands_in_guides() -> set[str]:
    return set(re.findall(r"^\s*twinflow ([a-z-]+)", _guides_text(), flags=re.M))


def _top_level_commands() -> set[str]:
    for action in _build_parser()._actions:
        if isinstance(action, argparse._SubParsersAction):
            return set(action.choices)
    raise AssertionError("twinflow parser has no subcommands")


def test_every_command_has_a_guide() -> None:
    missing = _top_level_commands() - _commands_in_guides() - set(NO_GUIDE)
    assert not missing, (
        f"commands with no how-to guide: {sorted(missing)}. "
        "Write a guide, or add the command to NO_GUIDE with the reason."
    )


def test_no_guide_list_is_current() -> None:
    stale = set(NO_GUIDE) & _commands_in_guides()
    gone = set(NO_GUIDE) - _top_level_commands()
    assert not stale, f"these commands now have a guide; remove them from NO_GUIDE: {stale}"
    assert not gone, f"these commands no longer exist; remove them from NO_GUIDE: {gone}"


def _process_subcommands() -> set[str]:
    for action in _build_parser()._actions:
        if isinstance(action, argparse._SubParsersAction):
            process = action.choices["process"]
            for sub in process._actions:
                if isinstance(sub, argparse._SubParsersAction):
                    return set(sub.choices)
    raise AssertionError("twinflow process has no subcommands")


def test_every_process_subcommand_has_a_guide() -> None:
    used = set(re.findall(r"^\s*twinflow process ([a-z-]+)", _guides_text(), flags=re.M))
    missing = _process_subcommands() - used - set(PROCESS_NO_GUIDE)
    assert not missing, (
        f"`twinflow process` subcommands with no how-to guide: {sorted(missing)}. "
        "Write a guide, or add it to PROCESS_NO_GUIDE with the reason."
    )
    stale = set(PROCESS_NO_GUIDE) & used
    assert not stale, f"these now have a guide; remove them from PROCESS_NO_GUIDE: {stale}"


@pytest.mark.parametrize("screen", sorted(WORKSPACE_SCREENS))
def test_workspace_screen_has_a_guide(screen: str) -> None:
    guide, must_contain = WORKSPACE_SCREENS[screen]
    page = HOW_TO / guide
    assert page.is_file(), f"{screen}: guide {guide} is missing"
    assert must_contain in page.read_text(encoding="utf-8"), (
        f"{screen}: {guide} does not mention `{must_contain}`"
    )


@pytest.mark.parametrize("feature", sorted(FEATURE_GUIDES))
def test_feature_has_a_guide(feature: str) -> None:
    guide, must_contain = FEATURE_GUIDES[feature]
    page = HOW_TO / guide
    assert page.is_file(), f"{feature}: guide {guide} is missing"
    assert must_contain in page.read_text(encoding="utf-8"), (
        f"{feature}: {guide} does not mention `{must_contain}`"
    )


def test_feature_guides_are_in_the_index() -> None:
    index = (HOW_TO / "README.md").read_text(encoding="utf-8")
    unlisted = sorted({g for g, _ in FEATURE_GUIDES.values() if f"({g})" not in index})
    assert not unlisted, f"guides missing from docs/how-to/README.md: {unlisted}"


# In a process project (twin.yaml next to process.json) these blocks are keyed by step and
# resource ids or by what-if paths: data names, not settings. Their values are still checked.
PROCESS_ID_BLOCKS = frozenset({"resources", "assign", "changes"})


def _keys(node: object, found: set[str], *, process: bool = False) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            found.add(str(key))
            if process and key in PROCESS_ID_BLOCKS and isinstance(value, dict):
                for inner in value.values():
                    _keys(inner, found, process=process)
                continue
            _keys(value, found, process=process)
    elif isinstance(node, list):
        for value in node:
            _keys(value, found, process=process)


def _example_shop_keys() -> set[str]:
    found: set[str] = set()
    for path in EXAMPLES.rglob("*.yaml"):
        if "runs" in path.parts or path.name.endswith(".twin.yaml"):
            continue
        project = next((p for p in path.parents if (p / "twin.yaml").is_file()), None)
        process = project is not None and (project / "process.json").is_file()
        _keys(yaml.safe_load(path.read_text(encoding="utf-8")), found, process=process)
    return {key for key in found if not DATA_KEY.match(key)}


def test_every_shop_setting_is_documented() -> None:
    docs = "\n".join(p.read_text(encoding="utf-8") for p in DOCS.rglob("*.md"))
    missing = sorted(
        key for key in _example_shop_keys() if not re.search(rf"\b{re.escape(key)}\b", docs)
    )
    assert not missing, f"shop settings used in examples but explained nowhere in docs/: {missing}"


HEADER_SUBJECTS = ROOT / "docs" / "design" / "tools" / "header_subjects.tsv"
# Pages in docs/how-to/ that are not guides: the index, and a table made from code.
NOT_GUIDES = {"README.md", "tune.md"}
GUIDES = sorted(p for p in HOW_TO.glob("*.md") if p.name not in NOT_GUIDES)


@pytest.mark.parametrize("guide", GUIDES, ids=lambda p: p.name)
def test_guide_has_a_header_image(guide: Path) -> None:
    slug = f"how-to-{guide.stem}"
    head = "\n".join(guide.read_text(encoding="utf-8").splitlines()[:4])
    assert f"../images/headers/{slug}.webp" in head, (
        f"{guide.name} has no header image under its title. Make one with "
        f"docs/design/tools/make_header.py {slug} and link it (docs/design/VISUALS.md)."
    )
    subjects = {line.split("\t", 1)[0] for line in HEADER_SUBJECTS.read_text().splitlines()}
    assert slug in subjects, f"add the prompt for {slug} to {HEADER_SUBJECTS.name}"
