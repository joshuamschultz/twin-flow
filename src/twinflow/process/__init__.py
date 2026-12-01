"""Process twin (TF-007): model any business process from a process canvas.

The canvas (`process.json`) is the front door; `twin.yaml` next to it adds resources,
assignments, and scenarios. Both compile onto the one plant DES engine (D-156).
"""

from typing import Any

_RUN_ENTRY_POINTS = frozenset(
    {
        "run_project",
        "check_project",
        "describe_setup",
        "apply_setup_changes",
        "live_meta",
        "live_run",
        "project_run_fn",
    }
)


def __getattr__(name: str) -> Any:
    """The service entry points (D-193), loaded on first use."""
    if name in _RUN_ENTRY_POINTS:
        from twinflow.process import run

        return getattr(run, name)
    raise AttributeError(name)
