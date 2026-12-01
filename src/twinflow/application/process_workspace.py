"""The process side of the workspace in one place (TF-007 T-310).

`ProcessWorkspace` wires the project views, setup editor, runs, compare and portfolio around
one `Workspace` and one process port. The service builds it once at startup.
"""

from __future__ import annotations

from twinflow.application.process_compare import ProcessCompare
from twinflow.application.process_port import ProcessCaller
from twinflow.application.process_portfolio import ProcessPortfolio
from twinflow.application.process_projects import ProcessProjects
from twinflow.application.process_runs import ProcessRuns
from twinflow.application.process_setup import SetupEditor
from twinflow.application.process_store import ProcessStore
from twinflow.application.workspace import Workspace


class ProcessWorkspace:
    """Project views, setup, runs, compare and portfolio for process projects."""

    def __init__(self, workspace: Workspace, port: object) -> None:
        self.workspace = workspace
        self.caller = ProcessCaller(port)
        self.store = ProcessStore(workspace.repository.root)
        self.projects = ProcessProjects(
            workspace.projects, self.caller, self.store, workspace.repository
        )
        self.setup = SetupEditor(self.projects, self.store, self.caller, workspace.repository)
        self.runs = ProcessRuns(workspace, self.projects, self.store, self.caller)
        self.compare = ProcessCompare(workspace.repository, self._units)
        self.portfolio = ProcessPortfolio(
            self.projects, self.store, self.caller, self.runs, workspace.repository
        )

    def _units(self, project_id: str) -> tuple[str, str]:
        try:
            check = self.projects.check(project_id)
        except KeyError:
            return "job", "jobs"
        return str(check.get("unit", "job")), str(check.get("units", "jobs"))
