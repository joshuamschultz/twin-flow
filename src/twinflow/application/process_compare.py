"""Compare two to six process runs (TF-007 T-310, API-NEEDS B.4, A.3).

Reads only finished job records: their labels and `result.metrics`. Differences that make a
comparison unfair are named, not refused: each mismatch says which runs, why, and the body to
run the odd one again on the baseline's settings. Deltas are worked out in the page.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import date
from typing import Any

from twinflow.application.process_runs import as_dict
from twinflow.application.repository import WorkspaceRepository

# id, label (with {units}), unit, better, chart; the A.3 keys the screens read.
METRICS: tuple[tuple[str, str, str, str, bool], ...] = (
    ("on_time_count", "Open {units} done on time", "count", "higher", True),
    ("likely_late", "{Units} likely late", "count", "lower", True),
    ("at_risk", "{Units} at risk", "count", "lower", False),
    ("clears_days", "Backlog gone, likely", "date", "lower", True),
    ("clears_days_p90", "Backlog gone, to be safe", "date", "lower", False),
    ("busiest_weeks", "Most work waiting on one role", "weeks", "lower", False),
    ("cost_per_job", "Cost of one {unit}", "dollars", "lower", True),
    ("lead_days_p50", "Days to finish one {unit}, likely", "days", "lower", True),
    ("lead_days_p90", "Days to finish one {unit}, to be safe", "days", "lower", False),
    ("escapes_per_100", "Mistakes that reach the customer, per 100", "count", "lower", True),
    ("jobs_per_month", "{Units} a month", "count", "higher", False),
    ("busiest_util", "Busiest role, share of the week", "share", "lower", False),
    ("margin_month_vs_today", "Money a month against today", "dollars", "higher", True),
)
DATES = {"clears_days": "clears_date", "clears_days_p90": "clears_date_p90"}
FORECAST_ONLY = frozenset(
    {"on_time_count", "likely_late", "at_risk", "clears_days", "clears_days_p90", "busiest_weeks"}
)
REQUEST_WORDS = {"forecast": "a forecast", "analysis": "an analysis", "improve": "an improve run"}
REQUEST_NAMES = {"forecast": "Forecast", "analysis": "Analysis", "improve": "Improve"}
# Checks that only mean something between runs of the same question.
SAME_QUESTION = frozenset({"state", "horizon"})


class CompareRefused(ValueError):
    """The ids cannot be compared at all: plain words for a 409."""


def _metrics(job: dict[str, Any]) -> dict[str, Any]:
    return as_dict(as_dict(job.get("result")).get("metrics"))


def _run_label(job: dict[str, Any]) -> str:
    if job.get("_label"):
        return str(job["_label"])
    whatif = job.get("whatif")
    return str(whatif["label"]) if isinstance(whatif, dict) else "No change"


def _named(jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """When the runs answer different questions, each name starts with its question."""
    if len({j.get("request") for j in jobs}) < 2:
        return jobs
    return [
        {**j, "_label": f"{REQUEST_NAMES.get(str(j.get('request')), 'Run')} · {_run_label(j)}"}
        for j in jobs
    ]


def _start(as_of: Any) -> str:
    """ "2026-12-01" → "Dec 1"; no date → "a normal month"."""
    if not as_of:
        return "a normal month"
    try:
        day = date.fromisoformat(str(as_of)[:10])
    except ValueError:
        return str(as_of)
    return f"{day:%b} {day.day}"


def _setup(job: dict[str, Any]) -> str:
    """The setup label the run recorded ("Setup 3"), else its version id."""
    inputs = as_dict(as_dict(job.get("result")).get("inputs"))
    label = as_dict(inputs.get("config")).get("label")
    return str(label or f"setup {job.get('config_version')}")


def _plural(count: int, word: str) -> str:
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


class ProcessCompare:
    """The `Compare` model of API-NEEDS B.4."""

    def __init__(
        self,
        repository: WorkspaceRepository,
        units: Callable[[str], tuple[str, str]],
    ) -> None:
        self.repository = repository
        self.units = units

    def compare(self, ids: Sequence[str], baseline: str | None) -> dict[str, Any]:
        """KeyError when a run is missing; CompareRefused when they cannot be read together."""
        if not 2 <= len(ids) <= 6 or len(set(ids)) != len(ids):
            raise CompareRefused("Pick from 2 to 6 different runs to compare.")
        base_id = baseline or ids[0]
        if base_id not in ids:
            raise CompareRefused("The baseline must be one of the runs you compare.")
        jobs = _named([self.repository.get("jobs", i) for i in ids])
        if any(j.get("domain") != "process" for j in jobs):
            raise CompareRefused("Only process runs compare this way.")
        unfinished = [_run_label(j) for j in jobs if j["status"] != "completed"]
        if unfinished:
            raise CompareRefused(f'"{unfinished[0]}" has not finished. Compare it when it is done.')
        base = next(j for j in jobs if j["id"] == base_id)
        project = base.get("project_id")
        unit, units = self.units(project) if isinstance(project, str) else ("job", "jobs")
        mismatches = self._mismatches(base, jobs)
        paired = not any(m["id"] in ("runs", "seed") for m in mismatches)
        metrics = self._metric_rows(jobs, unit, units, paired)
        jobs_rows, same = self._job_rows(jobs)
        headline, sentence = self._words(base, jobs, metrics)
        return {
            "baseline": base_id,
            "unit": unit,
            "units": units,
            "runs": [
                {
                    "id": j["id"],
                    "label": _run_label(j),
                    "request": j.get("request"),
                    "state_as_of": j.get("state_as_of"),
                    "whatif": j.get("whatif_id"),
                    "config_version": j.get("config_version"),
                    "runs": j["reps"],
                    "seed": j["seed"],
                    "status": j["status"],
                }
                for j in jobs
            ],
            "headline": headline,
            "sentence": sentence,
            "mismatches": mismatches,
            "metrics": metrics,
            "jobs": jobs_rows,
            "jobs_same": same,
            "jobs_takeaway": self._jobs_takeaway(jobs_rows, base, jobs),
        }

    # Mismatches -------------------------------------------------------------------------

    def _mismatches(self, base: dict[str, Any], jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        checks: tuple[tuple[str, str, str], ...] = (
            ("project", "project_id", "block"),
            ("request", "request", "warn"),
            ("state", "state_as_of", "warn"),
            ("config", "config_version", "warn"),
            ("horizon", "horizon_days", "warn"),
            ("runs", "reps", "info"),
            ("seed", "seed", "info"),
        )
        found = []
        for kind, field, tone in checks:
            odd = [
                j
                for j in jobs
                if j.get(field) != base.get(field)
                and (kind not in SAME_QUESTION or j.get("request") == base.get("request"))
            ]
            if odd:
                found.append(self._mismatch(kind, tone, base, odd))
        return found

    def _mismatch(
        self, kind: str, tone: str, base: dict[str, Any], odd: list[dict[str, Any]]
    ) -> dict[str, Any]:
        names = ", ".join(f'"{_run_label(j)}"' for j in odd)
        one = len(odd) == 1
        lead = "One run" if one else f"{len(odd)} runs"
        asked = REQUEST_WORDS.get(str(base.get("request")), "the same kind of run")
        texts = {
            "project": (
                f"{lead} {'is' if one else 'are'} from another project.",
                f"{names} ran on another project. Numbers from two processes do not line up.",
                None,
            ),
            "request": (
                f"{lead} answered another question.",
                f"{names} {'is' if one else 'are'} not {asked}. Some numbers are only in one kind.",
                None,
            ),
            "state": (
                f"{lead} {'starts' if one else 'start'} from other numbers.",
                f"{names} {'starts' if one else 'start'} from "
                f"{_start(odd[0].get('state_as_of'))}. The baseline starts from "
                f"{_start(base.get('state_as_of'))}. Part of the gap is the start, "
                "not a change.",
                f"Run it again from {_start(base.get('state_as_of'))}",
            ),
            "config": (
                f"{lead} used another setup.",
                f"{names} used {_setup(odd[0])}. The baseline used "
                f"{_setup(base)}. Part of the gap is the setup.",
                "Run it again on the setup of the baseline",
            ),
            "horizon": (
                f"{lead} {'looks' if one else 'look'} ahead another number of days.",
                f"{names} {'looks' if one else 'look'} ahead {odd[0].get('horizon_days')} days. "
                f"The baseline looks ahead {base.get('horizon_days')}.",
                "Run it again with the same look-ahead",
            ),
            "runs": (
                f"{lead} {'has' if one else 'have'} another number of test runs.",
                f"{names} {'has' if one else 'have'} {odd[0]['reps']} test runs. The baseline has "
                f"{base['reps']}. Ranges are not paired, so they are left out.",
                f"Run it again with {base['reps']} test runs",
            ),
            "seed": (
                f"{lead} {'uses' if one else 'use'} another seed.",
                f"{names} {'uses' if one else 'use'} seed {odd[0]['seed']}. The baseline uses "
                f"{base['seed']}. Ranges are not paired, so they are left out.",
                f"Run it again with seed {base['seed']}",
            ),
        }
        title, words, fix = texts[kind]
        rerun = None
        if fix is not None and isinstance(odd[0].get("project_id"), str):
            rerun = {"run": odd[0]["id"], "body": self._rerun_body(base, odd[0])}
        return {
            "id": kind,
            "tone": tone,
            "runs": [j["id"] for j in odd],
            "title": title,
            "words": words,
            "fix": fix,
            "rerun": rerun,
        }

    @staticmethod
    def _rerun_body(base: dict[str, Any], odd: dict[str, Any]) -> dict[str, Any]:
        settings: dict[str, Any] = {"runs": base["reps"], "seed": base["seed"]}
        if base.get("horizon_days") is not None:
            settings["horizon_days"] = base["horizon_days"]
        return {
            "request": base.get("request"),
            "state": base.get("state_id"),
            "whatifs": [odd.get("whatif_id")],
            "config_version": base.get("config_version"),
            "settings": settings,
            "request_key": f"rerun-{odd['id']}-{base['id']}",
        }

    # Metrics ----------------------------------------------------------------------------

    def _metric_rows(
        self, jobs: list[dict[str, Any]], unit: str, units: str, paired: bool
    ) -> list[dict[str, Any]]:
        rows = []
        requests = {j.get("request") for j in jobs}
        for key, label, kind, better, chart in METRICS:
            values = {j["id"]: _metrics(j).get(key) for j in jobs}
            if all(v is None for v in values.values()):
                if key in FORECAST_ONLY and "forecast" not in requests:
                    continue
                if key not in FORECAST_ONLY and requests == {"forecast"} and key != "cost_per_job":
                    continue
            row: dict[str, Any] = {
                "id": key,
                "label": label.format(unit=unit, units=units, Units=units.capitalize()),
                "unit": kind,
                "better": better,
                "chart": chart,
                "values": values,
            }
            self._extras(row, key, jobs, paired)
            rows.append(row)
        # charts: the first three charted numbers that at least two runs have
        charted = [
            r for r in rows if r["chart"] and sum(v is not None for v in r["values"].values()) >= 2
        ][:3]
        for row in rows:
            row["chart"] = row in charted
        return rows

    @staticmethod
    def _extras(row: dict[str, Any], key: str, jobs: list[dict[str, Any]], paired: bool) -> None:
        if key in DATES:
            row["dates"] = {j["id"]: _metrics(j).get(DATES[key]) for j in jobs}
        if key == "on_time_count":
            row["of"] = {j["id"]: _metrics(j).get("on_time_of") for j in jobs}
        if key in ("busiest_weeks", "busiest_util"):
            row["who"] = {j["id"]: _metrics(j).get("busiest_lane") for j in jobs}
        lows = {j["id"]: _metrics(j).get(f"{key}_low") for j in jobs}
        highs = {j["id"]: _metrics(j).get(f"{key}_high") for j in jobs}
        if paired and all(v is not None for v in [*lows.values(), *highs.values()]):
            row["low"], row["high"] = lows, highs
        missing = [j for j in jobs if row["values"][j["id"]] is None]
        if missing:
            kinds = {j.get("request") for j in missing}
            if key in FORECAST_ONLY and "forecast" not in kinds:
                words = "Only a forecast looks at open work. Run a forecast to see it."
            elif kinds == {"forecast"} and key == "cost_per_job":
                words = "A forecast does not work out cost. Run an analysis to see it."
            elif kinds == {"forecast"}:
                words = "A forecast does not work this out. Run an analysis to see it."
            else:
                words = "Not in this run. This kind of run does not work it out."
            row["missing"] = words

    # Jobs -------------------------------------------------------------------------------

    @staticmethod
    def _job_rows(jobs: list[dict[str, Any]]) -> tuple[list[dict[str, Any]] | None, int]:
        tables = {}
        for job in jobs:
            result = job.get("result") or {}
            forecast = result.get("forecast") if isinstance(result, dict) else None
            if not isinstance(forecast, dict):
                return None, 0
            tables[job["id"]] = {row["id"]: row for row in forecast.get("jobs", [])}
        ids = list(dict.fromkeys(k for table in tables.values() for k in table))
        rows, same = [], 0
        for job_id in ids:
            status = {r: (t[job_id]["status"] if job_id in t else None) for r, t in tables.items()}
            if len(set(status.values())) == 1:
                same += 1
                continue
            label = next(t[job_id].get("label", job_id) for t in tables.values() if job_id in t)
            rows.append({"id": job_id, "label": label, "status": status})
        return rows, same

    @staticmethod
    def _jobs_takeaway(
        rows: list[dict[str, Any]] | None, base: dict[str, Any], jobs: list[dict[str, Any]]
    ) -> dict[str, str] | None:
        if not rows:
            return None
        names = {j["id"]: _run_label(j) for j in jobs}
        saved = {
            run: sum(
                1
                for row in rows
                if row["status"].get(base["id"]) in ("late", "at_risk")
                and row["status"].get(run) == "on_time"
            )
            for run in names
            if run != base["id"]
        }
        best = max(saved, key=lambda run: saved[run])
        if saved[best] == 0:
            return {
                "lead": "No run saves a late order.",
                "body": "The differences are smaller moves.",
                "tone": "same",
            }
        return {
            "lead": f'"{names[best]}" brings {_plural(saved[best], "order")} back on time.',
            "body": "Those rows are late or at risk in the baseline and on time in that run.",
            "tone": "good",
        }

    # Words ------------------------------------------------------------------------------

    @staticmethod
    def _words(
        base: dict[str, Any], jobs: list[dict[str, Any]], metrics: list[dict[str, Any]]
    ) -> tuple[str, str]:
        lead = next(
            (m for m in metrics if m["chart"] and m["values"].get(base["id"]) is not None), None
        )
        others = [j for j in jobs if j["id"] != base["id"]]
        if lead is None:
            return (
                f"{len(jobs)} runs side by side.",
                "These runs share no number to compare. Look at each run on its own.",
            )
        scored = [j for j in others if lead["values"].get(j["id"]) is not None]
        if not scored:
            return (
                f"{len(jobs)} runs side by side.",
                f'Only "{_run_label(base)}" has {lead["label"].lower()}.',
            )
        sign = 1 if lead["better"] == "higher" else -1
        best = max(scored, key=lambda j: sign * lead["values"][j["id"]])
        base_value, best_value = lead["values"][base["id"]], lead["values"][best["id"]]
        if sign * (best_value - base_value) <= 0:
            return (
                f'None of these beats "{_run_label(base)}" on {lead["label"].lower()}.',
                f"It has {base_value}. The best of the others has {best_value}.",
            )
        return (
            f'"{_run_label(best)}" is the best of these on {lead["label"].lower()}.',
            f'It has {best_value}, against {base_value} for "{_run_label(base)}".',
        )
