"""Process workspace routes: what-ifs, runs, setup, clients, live (TF-007 T-310, T-291).

Transport only: every decision lives in `application.process_*`. Errors map to plain-word
statuses: missing things 404, bad bodies 422, not ready 409, not in this build 501.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any, Literal, TypeVar

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from twinflow.application.process_port import ProcessUnavailable
from twinflow.application.process_projects import WhatifInvalid
from twinflow.application.process_runs import RunBlocked, RunRefused
from twinflow.application.process_setup import SetupConflict
from twinflow.application.process_workspace import ProcessWorkspace
from twinflow.application.projects import ProjectError

T = TypeVar("T")


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Change(StrictModel):
    path: str = Field(min_length=1, max_length=300)
    value: Any = None


class WhatifRequest(StrictModel):
    label: str = Field(min_length=1, max_length=160)
    changes: list[Change] = Field(min_length=1, max_length=50)
    save: bool = False


class ConflictsRequest(StrictModel):
    whatifs: list[str] = Field(min_length=1, max_length=20)


def _no_change() -> list[str | None]:
    return [None]


class RunSettings(StrictModel):
    runs: int = 30
    seed: int = 7
    horizon_days: int | None = None


class RunRequest(StrictModel):
    request: Literal["forecast", "analysis", "improve"]
    state: str | None = Field(default=None, max_length=40)
    whatifs: list[str | None] = Field(default_factory=_no_change, min_length=1, max_length=12)
    stack: bool = False
    config_version: str | None = Field(default=None, max_length=20)
    settings: RunSettings = Field(default_factory=RunSettings)
    request_key: str = Field(min_length=1, max_length=160)


class AddItem(StrictModel):
    kind: str = Field(min_length=1, max_length=40)
    id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")
    label: str = Field(min_length=1, max_length=160)


class DraftRequest(StrictModel):
    changes: list[Change] | None = Field(default=None, max_length=200)
    files: dict[str, str] | None = None
    add: list[AddItem] | None = Field(default=None, max_length=50)
    remove: list[str] | None = Field(default=None, max_length=50)
    undo: list[str] | None = Field(default=None, max_length=200)


class SaveRequest(StrictModel):
    based_on: str = Field(min_length=1, max_length=20)
    note: str = Field(default="", max_length=500)


class RefreshRequest(StrictModel):
    only: Literal["stale", "missing", "all"] = "stale"
    request_key: str | None = Field(default=None, max_length=160)


class LiveRequest(BaseModel):
    """The LiveRunRequest of the live builder; the port reads the rest."""

    model_config = ConfigDict(extra="allow")

    runs: int = Field(default=20, ge=1, le=1000)
    seed: int = Field(default=7, ge=0, le=4_294_967_295)
    request_key: str | None = Field(default=None, max_length=160)


@contextmanager
def plain_errors(missing: str = "Not found") -> Iterator[None]:
    """Map the application's errors to HTTP statuses with their plain words."""
    try:
        yield
    except (WhatifInvalid, SetupConflict):
        raise  # the route answers these with their issues
    except KeyError as exc:
        raise HTTPException(404, missing) from exc
    except ProcessUnavailable as exc:
        raise HTTPException(501, str(exc)) from exc
    except (RunRefused, ProjectError) as exc:
        raise HTTPException(422, str(exc)) from exc
    except RunBlocked as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


def _call(missing: str, work: Callable[[], T]) -> T:
    with plain_errors(missing):
        return work()


def process_router(process: ProcessWorkspace) -> APIRouter:
    router = APIRouter(prefix="/api/workspace", tags=["Process workspace"])
    _whatif_routes(router, process)
    _run_routes(router, process)
    _setup_routes(router, process)
    _client_routes(router, process)
    _live_routes(router, process)
    return router


def _whatif_routes(router: APIRouter, process: ProcessWorkspace) -> None:
    projects = process.projects

    @router.post("/projects/{project_id}/whatifs", status_code=201, response_model=None)
    def create_whatif(project_id: str, request: WhatifRequest) -> Any:
        changes = [c.model_dump() for c in request.changes]
        try:
            return _call(
                "Project not found",
                lambda: projects.create_whatif(project_id, request.label, changes, request.save),
            )
        except WhatifInvalid as exc:
            return JSONResponse({"detail": str(exc), "issues": exc.issues}, status_code=422)

    @router.post("/projects/{project_id}/whatifs/conflicts")
    def conflicts(project_id: str, request: ConflictsRequest) -> dict[str, Any]:
        found = _call(
            "Project or what-if not found",
            lambda: projects.conflicts(project_id, request.whatifs),
        )
        return {"conflicts": found}


def _run_routes(router: APIRouter, process: ProcessWorkspace) -> None:
    @router.post("/projects/{project_id}/runs", status_code=202)
    def submit_runs(project_id: str, request: RunRequest) -> dict[str, Any]:
        body = request.model_dump()
        return _call("Project not found", lambda: process.runs.submit(project_id, body))

    @router.get("/jobs/facets")
    def facets(project: str | None = Query(default=None, max_length=200)) -> dict[str, Any]:
        return process.runs.facets(project)


def _setup_routes(router: APIRouter, process: ProcessWorkspace) -> None:
    setup = process.setup

    @router.get("/projects/{project_id}/setup")
    def get_setup(project_id: str) -> dict[str, Any]:
        return _call("Project not found", lambda: setup.model(project_id))

    @router.put("/projects/{project_id}/setup/draft")
    def edit_draft(project_id: str, request: DraftRequest) -> dict[str, Any]:
        body = request.model_dump(exclude_none=True)
        return _call("Project not found", lambda: setup.edit(project_id, body))

    @router.delete("/projects/{project_id}/setup/draft")
    def discard_draft(project_id: str) -> dict[str, Any]:
        return _call("Project not found", lambda: setup.discard(project_id))

    @router.post("/projects/{project_id}/setup/save", response_model=None)
    def save_setup(project_id: str, request: SaveRequest) -> Any:
        try:
            return _call(
                "Project not found",
                lambda: setup.save(project_id, request.based_on, request.note),
            )
        except SetupConflict as exc:
            return JSONResponse({"detail": str(exc), "issues": exc.issues}, status_code=409)

    @router.get("/projects/{project_id}/setup/versions")
    def versions(project_id: str) -> list[dict[str, Any]]:
        return _call("Project not found", lambda: setup.versions(project_id))

    @router.get("/projects/{project_id}/setup/versions/{version}/diff")
    def version_diff(
        project_id: str, version: str, against: str | None = Query(default=None, max_length=20)
    ) -> list[Any]:
        return _call(
            "Project or setup version not found",
            lambda: setup.diff(project_id, version, against),
        )

    @router.post("/projects/{project_id}/setup/draft/from/{version}")
    def draft_from(project_id: str, version: str) -> dict[str, Any]:
        return _call(
            "Project or setup version not found", lambda: setup.start_from(project_id, version)
        )


def _client_routes(router: APIRouter, process: ProcessWorkspace) -> None:
    portfolio = process.portfolio

    @router.get("/clients")
    def clients() -> list[dict[str, Any]]:
        return portfolio.clients()

    @router.get("/clients/{client_id}/portfolio")
    def client_portfolio(client_id: str) -> dict[str, Any]:
        return _call("Client not found", lambda: portfolio.portfolio(client_id))

    @router.post("/clients/{client_id}/refresh", status_code=202)
    def refresh(client_id: str, request: RefreshRequest) -> dict[str, Any]:
        key = request.request_key or f"refresh-{client_id}-{process.workspace.now()}"
        return _call("Client not found", lambda: portfolio.refresh(client_id, request.only, key))

    @router.get("/clients/{client_id}/portfolio/export", response_class=Response)
    def export_portfolio(client_id: str) -> Response:
        name, page = _call("Client not found", lambda: portfolio.export(client_id))
        return Response(
            page,
            media_type="text/html; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{name}"'},
        )


def _live_routes(router: APIRouter, process: ProcessWorkspace) -> None:
    @router.get("/projects/{project_id}/live/meta")
    def live_meta(project_id: str) -> dict[str, Any]:
        return _call("Project not found", lambda: process.runs.live_meta(project_id))

    @router.post("/projects/{project_id}/live", status_code=202)
    def live(project_id: str, request: LiveRequest) -> dict[str, Any]:
        body = request.model_dump()
        return _call("Project not found", lambda: process.runs.live(project_id, body))
