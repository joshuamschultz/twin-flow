"""Typed workspace transport; all decisions live in application services."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator

from twinflow.application import scenarios
from twinflow.application.linear_draft import LinearDraft
from twinflow.application.process_compare import CompareRefused
from twinflow.application.process_workspace import ProcessWorkspace
from twinflow.application.workspace import Workspace


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ImportRequest(StrictModel):
    name: str = Field(min_length=1, max_length=160)
    content: str = Field(min_length=1, max_length=5_242_880)


class ExampleRequest(StrictModel):
    example_id: str = Field(min_length=1, max_length=100)


class EvaluateRequest(StrictModel):
    reps: int = Field(default=10, ge=1, le=50)
    seed: int = Field(default=42, ge=0, le=4_294_967_295)
    request_key: str = Field(min_length=1, max_length=200)


class CompareRequest(StrictModel):
    """Pairwise `{baseline_id, candidate_id}` (strict), N-way `{baseline, candidates}`, or
    process runs `{ids: [2 to 6], baseline?}` (T-310)."""

    baseline_id: str | None = None
    candidate_id: str | None = None
    baseline: str | None = None
    candidates: list[str] | None = Field(default=None, min_length=1, max_length=20)
    ids: list[str] | None = Field(default=None, min_length=1, max_length=20)

    @model_validator(mode="after")
    def one_form(self) -> CompareRequest:
        if self.ids is not None:
            if self.candidates is not None or self.baseline_id or self.candidate_id:
                raise ValueError("Send {ids: [...], baseline?} on its own")
            return self
        pair = self.baseline_id is not None and self.candidate_id is not None
        many = self.baseline is not None and self.candidates is not None
        partial = (self.baseline_id is None) != (self.candidate_id is None) or (
            self.baseline is None
        ) != (self.candidates is None)
        if pair == many or partial:
            raise ValueError("Send {baseline_id, candidate_id} or {baseline, candidates: [...]}")
        return self


class DraftRequest(StrictModel):
    name: str = Field(min_length=1, max_length=160)
    facts: dict[str, Any] = Field(default_factory=dict)
    answers: list[dict[str, str]] = Field(default_factory=list, max_length=100)


class ModelDraftRequest(StrictModel):
    name: str = Field(min_length=1, max_length=160)
    draft: LinearDraft


class ScenarioResponse(BaseModel):
    id: str
    name: str
    digest: str
    parent_id: str | None
    project_id: str | None = None
    created_at: str
    capsule: dict[str, Any]
    summary: dict[str, Any]
    validity: str
    draft_link: dict[str, Any] | None = None


class JobResponse(BaseModel):
    """A job; process runs add the RunRow fields of API-NEEDS B.3 (T-310)."""

    model_config = ConfigDict(extra="allow")

    id: str
    scenario_id: str | None
    project_id: str | None = None
    domain: str | None = None
    request: str | None = None
    status: Literal[
        "queued", "running", "completed", "failed", "canceled", "cancel_requested", "interrupted"
    ]
    created_at: str
    finished_at: str | None = None
    reps: int
    seed: int
    result: dict[str, Any] | None
    error: str | None


class CapabilitiesResponse(BaseModel):
    schema_version: str
    mode: str
    actions: list[str]
    limits: dict[str, int]
    supported_profiles: list[str]
    agent_workflow: list[str]
    production_writeback: bool


class ExampleResponse(BaseModel):
    id: str
    name: str
    domain: str = "manufacturing"


class CompareResponse(BaseModel):
    baseline_id: str
    candidate_id: str
    compared: dict[str, Any] | None = None
    delta: dict[str, float]
    interpretation: str


class CandidateComparison(BaseModel):
    candidate_id: str
    comparable: bool
    mismatches: list[str]
    compared: dict[str, Any] | None
    delta: dict[str, float]


class ProcessCompareResponse(BaseModel):
    """The `Compare` model of API-NEEDS B.4; the page reads every field."""

    model_config = ConfigDict(extra="allow")

    baseline: str
    runs: list[dict[str, Any]]
    metrics: list[dict[str, Any]]


class CompareManyResponse(BaseModel):
    baseline_id: str
    candidates: list[CandidateComparison]
    interpretation: str


class DraftResponse(BaseModel):
    id: str
    name: str
    facts: dict[str, Any]
    answers: list[dict[str, str]]
    questions: list[dict[str, str]]
    created_at: str
    status: str
    next_step: str


def workspace_router(workspace: Workspace, process: ProcessWorkspace) -> APIRouter:
    router = APIRouter(prefix="/api/workspace", tags=["Agent workspace"])

    @router.get("/capabilities", response_model=CapabilitiesResponse, status_code=200)
    def capabilities() -> dict[str, Any]:
        return workspace.capabilities()

    @router.post("/model-drafts", status_code=201)
    def save_model_draft(request: ModelDraftRequest) -> dict[str, Any]:
        return workspace.save_model_draft(request.name, request.draft)

    @router.get("/model-drafts/{draft_id}")
    def model_draft(draft_id: str) -> dict[str, Any]:
        try:
            return workspace.repository.get("model_drafts", draft_id)
        except KeyError as exc:
            raise HTTPException(404, "Model draft not found") from exc

    @router.post("/model-drafts/{draft_id}/compile")
    def compile_model_draft(draft_id: str) -> dict[str, Any]:
        try:
            return workspace.compile_model_draft(draft_id)
        except KeyError as exc:
            raise HTTPException(404, "Model draft not found") from exc

    @router.post(
        "/model-drafts/{draft_id}/import", response_model=ScenarioResponse, status_code=201
    )
    def import_model_draft(draft_id: str) -> dict[str, Any]:
        try:
            return workspace.import_model_draft(draft_id)
        except KeyError as exc:
            raise HTTPException(404, "Model draft not found") from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.get("/schema", response_class=Response, status_code=200)
    def schema() -> Response:
        return Response(
            json.dumps(scenarios.capsule_schema()), media_type="application/schema+json"
        )

    @router.get("/examples", response_model=list[ExampleResponse], status_code=200)
    def examples() -> list[dict[str, str]]:
        return workspace.examples()

    @router.post("/examples/load", response_model=ScenarioResponse, status_code=201)
    def load_example(request: ExampleRequest) -> dict[str, Any]:
        try:
            return workspace.load_example(request.example_id)
        except KeyError as exc:
            raise HTTPException(404, "Example not found") from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.get("/scenarios", response_model=list[ScenarioResponse], status_code=200)
    def list_scenarios() -> list[dict[str, Any]]:
        return workspace.repository.list("scenarios")

    @router.post("/scenarios", response_model=ScenarioResponse, status_code=201)
    def import_scenario(request: ImportRequest) -> dict[str, Any]:
        try:
            return workspace.import_scenario(request.content, request.name)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.get("/scenarios/{scenario_id}", response_model=ScenarioResponse, status_code=200)
    def scenario(scenario_id: str) -> dict[str, Any]:
        try:
            return workspace.repository.get("scenarios", scenario_id)
        except KeyError as exc:
            raise HTTPException(404, "Scenario not found") from exc

    @router.get("/scenarios/{scenario_id}/export", response_class=Response, status_code=200)
    def export_scenario(scenario_id: str) -> Response:
        record = scenario(scenario_id)
        workspace.repository.append_audit(
            workspace.now(), "export", "scenario", scenario_id, "succeeded"
        )
        return Response(
            json.dumps(record["capsule"], indent=2),
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="scenario.twin.json"'},
        )

    @router.post(
        "/scenarios/{scenario_id}/branch", response_model=ScenarioResponse, status_code=201
    )
    def branch(scenario_id: str, request: ImportRequest) -> dict[str, Any]:
        try:
            return workspace.branch(scenario_id, request.name, request.content)
        except KeyError as exc:
            raise HTTPException(404, "Parent scenario not found") from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.post("/scenarios/{scenario_id}/evaluate", response_model=JobResponse, status_code=202)
    def evaluate(scenario_id: str, request: EvaluateRequest) -> dict[str, Any]:
        try:
            return workspace.submit(scenario_id, request.reps, request.seed, request.request_key)
        except KeyError as exc:
            raise HTTPException(404, "Scenario not found") from exc
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

    @router.get("/jobs", response_model=list[JobResponse], status_code=200)
    def list_jobs(
        response: Response,
        project: str | None = Query(default=None, max_length=200),
        scenario: str | None = Query(default=None, max_length=200),
        domain: str | None = Query(default=None, max_length=100),
        request: str | None = Query(default=None, max_length=100),
        status: str | None = Query(default=None, max_length=40),
        since: datetime | None = None,
        cursor: str | None = Query(default=None, pattern=r"^\d{1,19}$"),
        before: str | None = Query(default=None, pattern=r"^\d{1,19}$"),
        as_of: str | None = Query(default=None, max_length=20),
        whatif: str | None = Query(default=None, max_length=200),
        limit: int = Query(default=100, ge=1, le=500),
    ) -> list[dict[str, Any]]:
        """Run history, newest first. `X-Next-Cursor` names the next page when there is one;
        `before` takes that value too. `as_of=none` is a normal month, `whatif=none` no change.
        """
        rows, next_cursor = workspace.history(
            project=project,
            scenario=scenario,
            domain=domain,
            request=request,
            status=status,
            since=since.isoformat() if since is not None else None,
            cursor=cursor or before,
            limit=limit,
            as_of=as_of,
            whatif=whatif,
        )
        if next_cursor is not None:
            response.headers["X-Next-Cursor"] = next_cursor
        return [process.runs.describe(row) for row in rows]

    @router.get("/jobs/{job_id}", response_model=JobResponse, status_code=200)
    def job(job_id: str) -> dict[str, Any]:
        try:
            return process.runs.describe(workspace.repository.get("jobs", job_id), detail=True)
        except KeyError as exc:
            raise HTTPException(404, "Experiment not found") from exc

    @router.post("/jobs/{job_id}/cancel", response_model=JobResponse, status_code=200)
    def cancel(job_id: str) -> dict[str, Any]:
        try:
            return workspace.cancel(job_id)
        except KeyError as exc:
            raise HTTPException(404, "Experiment not found") from exc

    @router.get("/jobs/{job_id}/export", response_class=Response, status_code=200)
    def export_result(job_id: str) -> Response:
        record = job(job_id)
        workspace.repository.append_audit(workspace.now(), "export", "job", job_id, "succeeded")
        return Response(
            json.dumps(record, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="experiment-evidence.json"'},
        )

    @router.get("/jobs/{job_id}/evidence", status_code=200)
    def evidence(
        job_id: str,
        offset: int = Query(default=0, ge=0),
        limit: int = Query(default=100, ge=1, le=1000),
    ) -> dict[str, Any]:
        try:
            return workspace.evidence(job_id, offset=offset, limit=limit)
        except KeyError as exc:
            raise HTTPException(404, "Experiment not found") from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.post(
        "/compare",
        response_model=CompareResponse | CompareManyResponse | ProcessCompareResponse,
        status_code=200,
    )
    def compare(request: CompareRequest) -> dict[str, Any]:
        try:
            if request.ids is not None:
                return process.compare.compare(request.ids, request.baseline)
            if request.baseline is not None and request.candidates is not None:
                return workspace.compare_many(request.baseline, request.candidates)
            return workspace.compare(str(request.baseline_id), str(request.candidate_id))
        except KeyError as exc:
            raise HTTPException(404, "Experiment not found") from exc
        except (CompareRefused, ValueError) as exc:
            raise HTTPException(409, str(exc)) from exc

    @router.post("/drafts", response_model=DraftResponse, status_code=201)
    def draft(request: DraftRequest) -> dict[str, Any]:
        try:
            return workspace.save_draft(request.name, request.facts, request.answers)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.get("/drafts", response_model=list[DraftResponse], status_code=200)
    def drafts() -> list[dict[str, Any]]:
        return workspace.repository.list("drafts")

    return router
