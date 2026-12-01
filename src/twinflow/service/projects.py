"""Project folder routes under the workspace prefix (TF-007 T-305, T-310, D-181).

Transport only: the checks live in `application.projects`, `application.process_projects`
and `Workspace.import_project`. Rows and the detail carry the API-NEEDS B.1 shape; the old
`name` and `created_at` stay for older clients.
"""

from __future__ import annotations

import mimetypes
from typing import Annotated, Any

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from twinflow.application.process_projects import ImportBlocked
from twinflow.application.process_workspace import ProcessWorkspace
from twinflow.application.workspace import Workspace
from twinflow.service.workspace import ScenarioResponse


class OpenModel(BaseModel):
    """Typed where the screens depend on it; every other contract field passes through."""

    model_config = ConfigDict(extra="allow")


class ProjectFile(OpenModel):
    path: str
    size: int
    kind: str


class ProjectRowResponse(OpenModel):
    id: str
    label: str
    name: str
    created_at: str
    updated_at: str
    status: str
    problems: int
    warnings: int
    files: int


class ProjectResponse(OpenModel):
    id: str
    label: str
    name: str
    created_at: str
    updated_at: str
    status: str
    files: list[ProjectFile]


class ProjectImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file: str | None = Field(default=None, min_length=1, max_length=1024)
    name: str | None = Field(default=None, min_length=1, max_length=160)


def project_router(workspace: Workspace, process: ProcessWorkspace) -> APIRouter:
    router = APIRouter(prefix="/api/workspace", tags=["Agent workspace"])
    views = process.projects

    @router.get("/projects", response_model=list[ProjectRowResponse])
    def list_projects() -> list[dict[str, Any]]:
        return views.rows()

    @router.post("/projects", response_model=ProjectResponse, status_code=201)
    async def create_project(
        name: Annotated[str, Form(max_length=160)] = "",
        files: Annotated[list[UploadFile] | None, File()] = None,
        paths: Annotated[list[str] | None, Form()] = None,
        archive: Annotated[UploadFile | None, File()] = None,
    ) -> dict[str, Any]:
        """Files with relative paths (`paths`, one per file, or each file name), or one zip."""
        files = files or []
        paths = paths or []
        if archive is not None and files:
            raise HTTPException(422, "Send files or one zip archive, not both.")
        if paths and len(paths) != len(files):
            raise HTTPException(422, "Send one path for each file.")
        try:
            if archive is not None:
                return views.create_from_zip(name, await archive.read())
            if not files:
                raise HTTPException(422, "Send at least one file or a zip archive.")
            names = paths or [upload.filename or "" for upload in files]
            contents = [await upload.read() for upload in files]
            return views.create(name, list(zip(names, contents, strict=True)))
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.get("/projects/{project_id}", response_model=ProjectResponse)
    def project(project_id: str) -> dict[str, Any]:
        try:
            return views.view(project_id)
        except KeyError as exc:
            raise HTTPException(404, "Project not found") from exc

    @router.get("/projects/{project_id}/download", response_class=Response)
    def download(project_id: str) -> Response:
        try:
            data = views.download(project_id)
        except KeyError as exc:
            raise HTTPException(404, "Project not found") from exc
        return Response(
            data,
            media_type="application/zip",
            headers={"Content-Disposition": 'attachment; filename="project.zip"'},
        )

    @router.get("/projects/{project_id}/files/{path:path}", response_model=None)
    def read_file(
        project_id: str, path: str, preview: int | None = Query(default=None, ge=1, le=1000)
    ) -> Any:
        """`?preview=N`: the first N rows of a table, or a file's text; else the file."""
        try:
            if preview is not None:
                return views.preview(project_id, path, preview)
            target = workspace.projects.resolve(project_id, path)
        except KeyError as exc:
            raise HTTPException(404, "Project or file not found") from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        media = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        return Response(
            target.read_bytes(),
            media_type=media,
            headers={"Content-Disposition": f'attachment; filename="{target.name}"'},
        )

    @router.put("/projects/{project_id}/files/{path:path}", response_model=ProjectResponse)
    async def put_file(project_id: str, path: str, request: Request) -> dict[str, Any]:
        """Replace or add one file; the request body is the file content."""
        try:
            return views.put_file(project_id, path, await request.body())
        except KeyError as exc:
            raise HTTPException(404, "Project not found") from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.delete("/projects/{project_id}/files/{path:path}", response_model=ProjectResponse)
    def delete_file(project_id: str, path: str) -> dict[str, Any]:
        try:
            return views.delete_file(project_id, path)
        except KeyError as exc:
            raise HTTPException(404, "Project or file not found") from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.post(
        "/projects/{project_id}/import",
        response_model=ScenarioResponse | ProjectResponse,
        status_code=201,
    )
    def import_project(project_id: str, request: ProjectImportRequest | None = None) -> Any:
        """A process project records its setup version and answers the `Project`; a project
        with a `*.twin.yaml` capsule imports it as a scenario, as before. The body is optional."""
        request = request or ProjectImportRequest()
        try:
            if request.file is None and views.is_process(project_id):
                return views.import_process(project_id)
            return workspace.import_project(project_id, request.file, request.name)
        except ImportBlocked as exc:
            return JSONResponse({"detail": str(exc), "issues": exc.issues}, status_code=409)
        except KeyError as exc:
            raise HTTPException(404, "Project or scenario file not found") from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    return router
