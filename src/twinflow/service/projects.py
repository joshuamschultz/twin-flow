"""Project folder routes under the workspace prefix (TF-007 T-305, D-181).

Transport only: the checks live in `application.projects` and `Workspace.import_project`.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, ConfigDict, Field

from twinflow.application.workspace import Workspace
from twinflow.service.workspace import ScenarioResponse


class ProjectFile(BaseModel):
    path: str
    size: int
    kind: str


class ProjectResponse(BaseModel):
    id: str
    name: str
    created_at: str
    updated_at: str
    files: list[ProjectFile]


class ProjectImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file: str | None = Field(default=None, min_length=1, max_length=1024)
    name: str | None = Field(default=None, min_length=1, max_length=160)


def project_router(workspace: Workspace) -> APIRouter:
    router = APIRouter(prefix="/api/workspace", tags=["Agent workspace"])
    projects = workspace.projects

    @router.get("/projects", response_model=list[ProjectResponse])
    def list_projects() -> list[dict[str, Any]]:
        return projects.list()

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
                return projects.create_from_zip(name, await archive.read())
            if not files:
                raise HTTPException(422, "Send at least one file or a zip archive.")
            names = paths or [upload.filename or "" for upload in files]
            contents = [await upload.read() for upload in files]
            return projects.create(name, list(zip(names, contents, strict=True)))
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.get("/projects/{project_id}", response_model=ProjectResponse)
    def project(project_id: str) -> dict[str, Any]:
        try:
            return projects.get(project_id)
        except KeyError as exc:
            raise HTTPException(404, "Project not found") from exc

    @router.put("/projects/{project_id}/files/{path:path}", response_model=ProjectResponse)
    async def put_file(project_id: str, path: str, request: Request) -> dict[str, Any]:
        """Replace or add one file; the request body is the file content."""
        try:
            return projects.put_file(project_id, path, await request.body())
        except KeyError as exc:
            raise HTTPException(404, "Project not found") from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.delete("/projects/{project_id}/files/{path:path}", response_model=ProjectResponse)
    def delete_file(project_id: str, path: str) -> dict[str, Any]:
        try:
            return projects.delete_file(project_id, path)
        except KeyError as exc:
            raise HTTPException(404, "Project or file not found") from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.post("/projects/{project_id}/import", response_model=ScenarioResponse, status_code=201)
    def import_project(project_id: str, request: ProjectImportRequest) -> dict[str, Any]:
        """Import the project's `*.twin.yaml` (or the named one) as a scenario."""
        try:
            return workspace.import_project(project_id, request.file, request.name)
        except KeyError as exc:
            raise HTTPException(404, "Project or scenario file not found") from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    return router
