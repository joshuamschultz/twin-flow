"""Process runs on the workspace job path (TF-007 T-310 B.2, B.3, B.5; T-291 live runs).

One run group fans out to one job per what-if entry (or, stacked, "no change" plus one run
with every what-if in list order), all with the same seed. Each job is a normal `jobs` record
claimed under its request key, run on the workspace pool, cancelled and recovered like any
other. The job carries the labels history filters on, and `progress {done, of, eta_seconds}`
updated from the port's callback. Every result keeps its `config_version`.
"""

from __future__ import annotations

import builtins
import hashlib
import json
import shutil
import time
import uuid
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from twinflow.application.process_port import CONFIG_FILES, ProcessCaller, ProcessUnavailable
from twinflow.application.process_projects import ProcessProjects, key_index
from twinflow.application.process_store import ProcessStore, now, write_config
from twinflow.application.workspace import Workspace
from twinflow.model.loader import dump_document

REQUESTS = ("forecast", "analysis", "improve")
MAX_RUNS = 200
MAX_LIVE_RUNS = 20
MAX_HORIZON_DAYS = 3650
PROGRESS_EVERY_SECONDS = 0.2


class RunRefused(ValueError):
    """A run body the workspace cannot start: plain words for a 422."""


class RunBlocked(ValueError):
    """The project is not ready to run: plain words for a 409."""


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def as_dict(value: Any) -> dict[str, Any]:
    """`value` when it is a dict, else an empty one."""
    return value if isinstance(value, dict) else {}


def _sentence(job: dict[str, Any]) -> str:
    status = job.get("status")
    result = as_dict(job.get("result"))
    progress = as_dict(job.get("progress"))
    if status == "completed":
        verdict = as_dict(result.get("verdict"))
        forecast = as_dict(result.get("forecast"))
        found = result.get("headline") or verdict.get("sentence") or forecast.get("headline")
        return str(found or "Done.")
    if status == "running":
        if progress.get("done"):
            return f"{progress['done']} of {progress['of']} test runs done."
        return "Running."
    if status == "queued":
        return "Waiting to start."
    if status in ("canceled", "cancel_requested"):
        return "Stopped before it finished."
    problem = job.get("problem")
    if isinstance(problem, dict) and problem.get("words"):
        return str(problem["words"])
    return str(job.get("error") or "The run stopped with a problem.")


def run_row(
    job: dict[str, Any], project_label: str | None, *, detail: bool = False
) -> dict[str, Any]:
    """The job with the `RunRow` fields of API-NEEDS B.3 added.

    `progress` is the share done (0 to 1) in a list row, and `{done, of, eta_seconds}` in
    the detail of one job (B.2).
    """
    progress = job.get("progress") if isinstance(job.get("progress"), dict) else None
    share = None
    if progress and job.get("status") == "running" and progress.get("of"):
        share = round(progress["done"] / progress["of"], 3)
    result = as_dict(job.get("result"))
    problem = job.get("problem")
    if problem is None and job.get("status") in ("failed", "interrupted") and job.get("error"):
        problem = {"words": job["error"], "fix": "Fix what it names, then run it again."}
    return {
        **job,
        "group": job.get("group"),
        "project": job.get("project_id"),
        "project_label": project_label,
        "state_as_of": job.get("state_as_of"),
        "whatif": job.get("whatif"),
        "config_version": job.get("config_version") or result.get("config_version"),
        "progress": progress if detail else share,
        "sentence": _sentence(job),
        "level": result.get("level"),
        "problem": problem,
        "runs": job.get("reps"),
        "finished_at": job.get("finished_at"),
    }


class ProcessRuns:
    """Submit, run and describe process runs."""

    def __init__(
        self,
        workspace: Workspace,
        projects: ProcessProjects,
        store: ProcessStore,
        caller: ProcessCaller,
    ) -> None:
        self.workspace = workspace
        self.repository = workspace.repository
        self.projects = projects
        self.store = store
        self.caller = caller

    # Submitting ------------------------------------------------------------------------

    def submit(
        self, project_id: str, body: dict[str, Any], *, group: str | None = None
    ) -> dict[str, Any]:
        """B.2: one job per what-if entry; `{group, jobs}`."""
        view = self.projects.view(project_id)
        request = body.get("request")
        if request not in REQUESTS:
            raise RunRefused("Ask for a forecast, an analysis or an improve run.")
        if request == "forecast" and body.get("state") is None:
            raise RunRefused(
                "A forecast starts from the open work on one day. Pick a state to start from."
            )
        settings = self._settings(body.get("settings") or {})
        if not view["imported"]:
            raise RunBlocked("Import the project first, then run it.")
        if not self.caller.offers("run_project"):
            raise ProcessUnavailable(
                "This build of twinflow cannot run process projects yet. "
                "The process compiler is not installed."
            )
        version = self._version(project_id, body.get("config_version"))
        state = self._state(project_id, body.get("state"))
        whatif_ids = list(body.get("whatifs") or [None])
        details = {w: self._whatif(project_id, w) for w in whatif_ids if w is not None}
        named = [w for w in whatif_ids if w is not None]
        entries: list[list[str]] = (
            [[], named]
            if body.get("stack") and named
            else [[] if w is None else [w] for w in whatif_ids]
        )
        key = str(body["request_key"])
        group = group or "g-" + _digest(key)[:12]
        common = {
            "project": {"id": project_id, "label": view["label"]},
            "config": self._config_inputs(version),
            "state": state,
            "settings": settings,
            "request": request,
        }
        jobs = [
            self._submit_one(
                project_id,
                common,
                [details[w] for w in ids],
                group,
                f"{key}:{index}",
            )
            for index, ids in enumerate(entries)
        ]
        return {"group": group, "jobs": [run_row(j, view["label"], detail=True) for j in jobs]}

    @staticmethod
    def _settings(raw: dict[str, Any]) -> dict[str, Any]:
        runs, seed, horizon = raw.get("runs", 30), raw.get("seed", 7), raw.get("horizon_days")
        if not isinstance(runs, int) or not 1 <= runs <= MAX_RUNS:
            raise RunRefused(f"Pick from 1 to {MAX_RUNS} test runs.")
        if not isinstance(seed, int) or not 0 <= seed <= 2**32 - 1:
            raise RunRefused("The seed must be a whole number from 0 up.")
        if horizon is not None and (
            not isinstance(horizon, int) or not 1 <= horizon <= MAX_HORIZON_DAYS
        ):
            raise RunRefused(f"Look ahead from 1 to {MAX_HORIZON_DAYS} working days.")
        return {"runs": runs, "seed": seed, "horizon_days": horizon}

    def _version(self, project_id: str, version: str | None) -> dict[str, Any]:
        if version is None:
            newest = self.store.newest(project_id)
            if newest is None:
                raise RunBlocked("Import the project first, then run it.")
            return newest
        try:
            return self.store.version(project_id, version)
        except KeyError as exc:
            raise RunRefused(f"This project has no setup {version}.") from exc

    def _state(self, project_id: str, state_id: str | None) -> dict[str, Any] | None:
        if state_id is None:
            return None
        try:
            return self.projects.state_inputs(project_id, state_id)
        except KeyError as exc:
            raise RunRefused(f"This project has no state {state_id}. Upload it first.") from exc

    def _whatif(self, project_id: str, whatif_id: str) -> dict[str, Any]:
        try:
            whatif = self.projects.whatif(project_id, whatif_id)
        except KeyError as exc:
            raise RunRefused(f"This project has no what-if named {whatif_id}.") from exc
        index = key_index(self.projects.check(project_id))
        changes = []
        for change in whatif.get("changes", []):
            row = index.get(str(change.get("path")), {})
            changes.append(
                {
                    "path": change.get("path"),
                    "label": row.get("label", change.get("path")),
                    "from": str(row.get("value", "")),
                    "to": str(change.get("value")),
                }
            )
        return {**whatif, "change_labels": changes}

    def _config_inputs(self, version: dict[str, Any]) -> dict[str, Any]:
        return {
            "version": version["version"],
            "digest": version.get("digest", ""),
            "imported_at": version["saved_at"],
            "label": version["label"],
            "words": f"{version['label']}, saved {version['saved_at'][:10]}.",
        }

    @staticmethod
    def _whatif_inputs(whatifs: Sequence[dict[str, Any]]) -> dict[str, Any] | None:
        if not whatifs:
            return None
        if len(whatifs) == 1:
            one = whatifs[0]
            return {
                "id": one["id"],
                "label": one["label"],
                "does": one.get("does", ""),
                "changes": one["change_labels"],
            }
        return {
            "id": "+".join(w["id"] for w in whatifs),
            "label": " + ".join(w["label"] for w in whatifs),
            "does": " ".join(w.get("does", "") for w in whatifs).strip(),
            "changes": [c for w in whatifs for c in w["change_labels"]],
            "parts": [{"id": w["id"], "label": w["label"]} for w in whatifs],
        }

    def _submit_one(
        self,
        project_id: str,
        common: dict[str, Any],
        whatifs: list[dict[str, Any]],
        group: str,
        key: str,
    ) -> dict[str, Any]:
        settings, version = common["settings"], common["config"]["version"]
        whatif = self._whatif_inputs(whatifs)
        state = common["state"]
        labels = {**common, "whatif": whatif}
        row_whatif = None
        if whatif is not None:
            row_whatif = {k: whatif[k] for k in ("id", "label", "parts") if k in whatif}
        proposed = {
            "id": uuid.uuid4().hex,
            "scenario_id": None,
            "project_id": project_id,
            "domain": "process",
            "request": common["request"],
            "state_id": state["id"] if state else None,
            "state_as_of": state["as_of"] if state else None,
            "whatif_id": whatif["id"] if whatif else None,
            "whatif": row_whatif,
            "config_version": version,
            "group": group,
            "status": "queued",
            "created_at": now(),
            "reps": settings["runs"],
            "seed": settings["seed"],
            "horizon_days": settings["horizon_days"],
            "progress": {"done": 0, "of": settings["runs"], "eta_seconds": None},
            "result": None,
            "error": None,
        }
        fingerprint = _digest(
            [
                project_id,
                common["request"],
                proposed["state_id"],
                proposed["whatif_id"],
                version,
                settings,
            ]
        )

        def work(job_id: str, cancelled: Callable[[], bool]) -> dict[str, Any]:
            return self._run(job_id, project_id, labels, [w["id"] for w in whatifs], cancelled)

        return self.workspace.submit_work(key, fingerprint, proposed, work, "process_run")

    # Running -----------------------------------------------------------------------------

    def _folder(self, job_id: str, project_id: str, version: str, whatifs: Sequence[str]) -> Path:
        """A copy of the project with the setup version's files and the what-ifs it needs."""
        folder = self.repository.root / "artifacts" / job_id / "project"
        shutil.rmtree(folder, ignore_errors=True)
        shutil.copytree(self.projects.folder(project_id), folder, symlinks=True)
        for name in CONFIG_FILES:
            (folder / name).unlink(missing_ok=True)
        write_config(folder, self.store.version_files(project_id, version))
        for whatif_id in whatifs:
            target = folder / "whatifs" / f"{whatif_id}.yaml"
            if not target.is_file():
                whatif = self.store.unsaved_whatif(project_id, whatif_id)
                target.parent.mkdir(parents=True, exist_ok=True)
                body = {k: whatif[k] for k in ("label", "does", "kind", "changes")}
                target.write_text(dump_document(body), encoding="utf-8")
        return folder

    def _progress(self, job_id: str) -> Callable[[int, int], None]:
        started = time.monotonic()
        last = [0.0]

        def report(done: int, of: int) -> None:
            moment = time.monotonic()
            if done < of and moment - last[0] < PROGRESS_EVERY_SECONDS:
                return
            last[0] = moment
            elapsed = moment - started
            eta = round(elapsed / done * (of - done), 1) if done else None
            self.repository.transition_job(
                job_id, ("running",), {"progress": {"done": done, "of": of, "eta_seconds": eta}}
            )

        return report

    def _run(
        self,
        job_id: str,
        project_id: str,
        labels: dict[str, Any],
        whatifs: Sequence[str],
        cancelled: Callable[[], bool],
    ) -> dict[str, Any]:
        version = labels["config"]["version"]
        settings = labels["settings"]
        folder = self._folder(job_id, project_id, version, whatifs)
        state = labels["state"]
        result = self.caller.run_project(
            folder,
            request=labels["request"],
            state=self.store.state_path(project_id, state["id"]) if state else None,
            whatifs=[folder / "whatifs" / f"{w}.yaml" for w in whatifs],
            runs=settings["runs"],
            seed=settings["seed"],
            horizon_days=settings["horizon_days"],
            labels=labels,
            progress=self._progress(job_id),
            cancelled=cancelled,
        )
        result = {**result, "config_version": version}
        result.setdefault("request", labels["request"])
        (folder.parent / "result.json").write_text(
            json.dumps(result, indent=2, allow_nan=False), encoding="utf-8"
        )
        return result

    # Live builder (T-291) ------------------------------------------------------------------

    def live_meta(self, project_id: str) -> dict[str, Any]:
        self.projects.view(project_id)
        version = self._version(project_id, None)
        folder = self._live_folder(project_id, version["version"])
        return self.caller.live_meta(folder)

    def _live_folder(self, project_id: str, version: str) -> Path:
        folder = self.store.base(project_id) / "work" / "live"
        shutil.rmtree(folder, ignore_errors=True)
        shutil.copytree(self.projects.folder(project_id), folder, symlinks=True)
        write_config(folder, self.store.version_files(project_id, version))
        return folder

    def live(self, project_id: str, body: dict[str, Any]) -> dict[str, Any]:
        """One live run as a job; its result is the LiveRunResponse."""
        view = self.projects.view(project_id)
        if not self.caller.offers("live_run"):
            raise ProcessUnavailable("This build of twinflow has no live builder yet.")
        version = self._version(project_id, None)
        runs = min(int(body.get("runs") or MAX_LIVE_RUNS), MAX_LIVE_RUNS)
        seed = int(body.get("seed") or 7)
        request = {k: v for k, v in body.items() if k not in ("runs", "seed", "request_key")}
        key = str(body.get("request_key") or uuid.uuid4().hex)
        proposed = {
            "id": uuid.uuid4().hex,
            "scenario_id": None,
            "project_id": project_id,
            "domain": "process",
            "request": "live",
            "state_id": None,
            "state_as_of": None,
            "whatif_id": None,
            "whatif": None,
            "config_version": version["version"],
            "group": None,
            "status": "queued",
            "created_at": now(),
            "reps": runs,
            "seed": seed,
            "progress": {"done": 0, "of": runs, "eta_seconds": None},
            "result": None,
            "error": None,
        }
        fingerprint = _digest([project_id, "live", request, version["version"], runs, seed])

        def work(job_id: str, cancelled: Callable[[], bool]) -> dict[str, Any]:
            folder = self._folder(job_id, project_id, version["version"], [])
            found = self.caller.live_run(folder, request, runs=runs, seed=seed, cancelled=cancelled)
            return {**found, "config_version": version["version"]}

        job = self.workspace.submit_work(key, fingerprint, proposed, work, "process_live")
        return run_row(job, view["label"], detail=True)

    # Reading -----------------------------------------------------------------------------

    def describe(self, job: dict[str, Any], *, detail: bool = False) -> dict[str, Any]:
        project = job.get("project_id")
        label = self.projects.label(project) if isinstance(project, str) else None
        return run_row(job, label, detail=detail)

    def facets(self, project: str | None) -> dict[str, Any]:
        """B.3 filter menus: projects, as_of dates and what-ifs that have runs."""
        filters: list[tuple[tuple[str, ...], str | None, str]] = [
            (("$.domain",), "manufacturing", "process")
        ]
        if project is not None:
            filters.append((("$.project_id",), None, project))
        rows, _ = self.repository.page("jobs", filters=filters, limit=1000)
        projects: dict[str, str] = {}
        as_of: dict[str | None, None] = {}
        whatifs: dict[str, str] = {}
        for job in rows:
            if isinstance(job.get("project_id"), str):
                projects.setdefault(job["project_id"], self.projects.label(job["project_id"]))
            as_of.setdefault(job.get("state_as_of"), None)
            if isinstance(job.get("whatif"), dict):
                whatifs.setdefault(job["whatif"]["id"], job["whatif"]["label"])
        return {
            "projects": [{"id": k, "label": v} for k, v in projects.items()],
            "as_of": sorted((d for d in as_of if d), reverse=True)
            + ([None] if None in as_of else []),
            "whatifs": [{"id": k, "label": v} for k, v in whatifs.items()],
        }

    def jobs(self, ids: builtins.list[str]) -> builtins.list[dict[str, Any]]:
        return [self.repository.get("jobs", job_id) for job_id in ids]
