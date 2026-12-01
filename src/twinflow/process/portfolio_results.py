"""Write `portfolio.json`: every process of one client rolled up (TF-007 REQ-255, D-170).

Reads finished `process-results.json` models (from `results.py`), never engine records, so a
client page can be rebuilt from saved files. Shape: DATA-CONTRACT.md section 3.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from twinflow.process.records import BUCKETS
from twinflow.process.results import (
    BUCKET_META,
    NUMBER_WORDS,
    SCHEMA_VERSION,
    money,
    num,
    pct,
    schema_errors,
    sentence_texts,
    soft_label,
    tk,
)
from twinflow.process.settings import AnalysisSettings


@dataclass(frozen=True)
class FailedProcess:
    id: str
    label: str
    unit: str
    words: str
    kind: str = "office"


def _best(doc: Mapping[str, Any]) -> dict[str, Any] | None:
    pick = doc["verdict"]["scenario"]
    sc = next((s for s in doc["scenarios"] if s["id"] == pick), None)
    if sc is None:
        return None
    v = sc["vs_today"]
    return {
        "scenario_label": sc["label"],
        "cost_per_job_delta": round(v["cost_per_job"]["mean"], 2),
        "lead_days_delta": round(v["lead_days_p50"]["mean"], 1),
        "escaped_per_100_delta": round(v["escaped_per_100"]["mean"], 1),
        "gain_per_month": round(v["margin_per_month"]),
        "payback_months": sc["payback"]["months"],
        "build_cost": sc["build_cost"],
    }


def _process_row(doc: Mapping[str, Any], kind: str, href: str | None) -> dict[str, Any]:
    about = doc["about"]["process"]
    today = doc["scenarios"][0]
    if today["status"] != "ok":
        return {
            "id": about["id"],
            "label": about["name"],
            "unit": about["unit"],
            "kind": kind,
            "status": "failed",
            "problem": today["problem"],
            "report_href": href,
        }
    jobs = today["summary"]["jobs_per_month"]
    buckets = {b: round(today["cost_by_bucket"][b] * jobs) for b in BUCKETS}
    return {
        "id": about["id"],
        "label": about["name"],
        "unit": about["unit"],
        "kind": kind,
        "status": "ok",
        "jobs_per_month": jobs,
        "cost_per_job": today["summary"]["cost_per_job"]["mean"],
        "cost_per_month": sum(buckets.values()),
        "lead_days_p50": today["summary"]["lead_days"]["p50"],
        "escaped_per_100": today["summary"]["escaped_per_100"]["mean"],
        "cost_by_bucket": buckets,
        "best": _best(doc),
        "report_href": href,
    }


def _roles(docs: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    roles: dict[str, dict[str, Any]] = {}
    for doc in docs:
        today = doc["scenarios"][0]
        if today["status"] != "ok":
            continue
        for r in today["resources"]:
            if r["kind"] not in ("staff", "part_time"):
                continue
            role = roles.setdefault(
                r["label"].lower(),
                {
                    "id": r["id"],
                    "label": r["label"],
                    "people": 0.0,
                    "hours_per_month": 0.0,
                    "hours_free_per_month": 0.0,
                    "cost_per_month": 0.0,
                    "by_process": [],
                },
            )
            role["people"] = max(role["people"], r["people"] or 0)
            role["hours_per_month"] += r["hours_per_month"]
            role["hours_free_per_month"] += r["hours_free_per_month"] or 0
            role["cost_per_month"] += r["cost_per_month"]
            role["by_process"].append(
                {"process": doc["about"]["process"]["id"], "hours": r["hours_per_month"]}
            )
    out = []
    for role in roles.values():
        free = role["hours_free_per_month"]
        role["busy"] = round(role["hours_per_month"] / free, 3) if free else 0.0
        role["hours_per_month"] = round(role["hours_per_month"], 1)
        role["hours_free_per_month"] = round(free, 1)
        role["cost_per_month"] = round(role["cost_per_month"])
        role["by_process"].sort(key=lambda x: -x["hours"])
        out.append(role)
    return sorted(out, key=lambda r: -r["hours_per_month"])


def build_portfolio(
    client: str,
    results: Sequence[Mapping[str, Any]],
    *,
    failed: Sequence[FailedProcess] = (),
    kinds: Mapping[str, str] | None = None,
    hrefs: Mapping[str, str] | None = None,
    made_at: str | None = None,
    settings: AnalysisSettings | None = None,
) -> dict[str, Any]:
    """The `portfolio.json` model: every process of one client rolled up (REQ-255)."""
    s = settings or AnalysisSettings.default()
    kinds = kinds or {}
    hrefs = hrefs or {}
    rows = [
        _process_row(
            d,
            kinds.get(d["about"]["process"]["id"], "office"),
            hrefs.get(d["about"]["process"]["id"]),
        )
        for d in results
    ]
    rows += [
        {
            "id": f.id,
            "label": f.label,
            "unit": f.unit,
            "kind": f.kind,
            "status": "failed",
            "problem": f.words,
            "report_href": None,
        }
        for f in failed
    ]
    good = [r for r in rows if r["status"] == "ok"]
    bad = [r for r in rows if r["status"] != "ok"]
    roles = _roles(results)
    changes = sorted(
        (
            {
                "process": p["id"],
                "process_label": p["label"],
                "label": p["best"]["scenario_label"],
                "unit": p["unit"],
                "gain_per_month": p["best"]["gain_per_month"],
                "cost_per_job_delta": p["best"]["cost_per_job_delta"],
                "lead_days_delta": p["best"]["lead_days_delta"],
                "escaped_per_100_delta": p["best"]["escaped_per_100_delta"],
                "payback_months": p["best"]["payback_months"],
                "build_cost": p["best"]["build_cost"],
                "report_href": p["report_href"],
            }
            for p in good
            if p["best"] and p["best"]["gain_per_month"] > 0
        ),
        key=lambda c: -c["gain_per_month"],
    )[: s.changes_max]
    for i, c in enumerate(changes):
        c["rank"] = i + 1
    top = changes[: s.top_n]
    cost_month = sum(p["cost_per_month"] for p in good)
    gain_top = sum(c["gain_per_month"] for c in top)
    n_word = NUMBER_WORDS.get(len(top), str(len(top)))
    if top:
        headline = f"Start with {n_word} change{'s' if len(top) != 1 else ''}."
        sentence = (
            f"{headline[:-1]}. Together they save about {money(gain_top)} a month, out of "
            f"{money(cost_month)} a month these {len(good)} processes cost to run."
        )
    else:
        headline = "Keep every process as it is."
        sentence = f"No change beats today in any of the {len(good)} processes that ran."
    cautions: list[dict[str, str]] = []
    if bad:
        cautions.append(
            {
                "id": "failed",
                "tone": "warn",
                "title": f"{len(bad)} process{'es' if len(bad) != 1 else ''} could not run.",
                "body": f"{bad[0]['label']}: {bad[0]['problem']} It is not in the totals.",
                "section": "details",
            }
        )
    tight = max(roles, key=lambda r: r["busy"]) if roles else None
    if tight and tight["busy"] >= s.almost_full:
        cautions.append(
            {
                "id": "busy",
                "tone": "warn",
                "title": f"{tight['label']} is almost full.",
                "body": f"They spend {num(tight['hours_per_month'])} of their "
                f"{num(tight['hours_free_per_month'])} hours a month on these processes.",
                "section": "roles",
            }
        )
    guessy = [
        d
        for d in results
        if d["assumptions"]["total"]
        and d["assumptions"]["assumed"] / d["assumptions"]["total"] > s.mostly_guesses
    ]
    if guessy:
        cautions.append(
            {
                "id": "guesses",
                "tone": "info",
                "title": f"Numbers are mostly guesses in {len(guessy)} of {len(results)} "
                "processes.",
                "body": "Hourly costs and step times came from defaults. "
                "Check them before you act on small gains.",
                "section": "details",
            }
        )
    by_cost = sorted(good, key=lambda p: -p["cost_per_month"])
    takeaways = {
        "changes": tk(
            f"{changes[0]['label']} is the biggest change."
            if changes
            else "No change beats today.",
            f"It saves {money(changes[0]['gain_per_month'])} a month in "
            f"{soft_label(changes[0]['process_label'])}."
            if changes
            else "Every process keeps its current way of working.",
        ),
        "processes": tk(
            f"{by_cost[0]['label']} costs the most." if by_cost else "No process ran.",
            f"It costs {money(by_cost[0]['cost_per_month'])} of the {money(cost_month)} a month."
            if by_cost
            else "Fix the problems below and run again.",
        ),
        "roles": tk(
            f"{tight['label']} is the tightest role, at {pct(tight['busy'])}."
            if tight
            else "No roles to show.",
            "Most of their time goes to "
            + (
                soft_label(
                    next(p["label"] for p in good if p["id"] == tight["by_process"][0]["process"])
                )
                + "."
            )
            if tight and tight["by_process"]
            else "No process gave hours to a role.",
            "warn" if tight and tight["busy"] >= s.almost_full else "info",
        ),
    }
    runs = max((d["about"]["runs"] for d in results), default=0)
    return {
        "view": "portfolio",
        "schema_version": SCHEMA_VERSION,
        "about": {
            "client": client,
            "made_at": made_at or date.today().isoformat(),
            "status": "incomplete" if bad else "complete",
            "processes_found": len(rows),
            "processes_run": len(good),
            "runs": runs,
            "method": [
                f"Each process was played {runs} times on a computer, then added up.",
                "A role that works in many processes is added up by its name.",
                "Each change is the best one from that process's own page.",
            ],
        },
        "totals": {
            "cost_per_month": cost_month,
            "hours_per_month": round(sum(r["hours_per_month"] for r in roles)),
            "top_n": len(top),
            "gain_per_month_top": gain_top,
            "gain_per_month_all": sum(c["gain_per_month"] for c in changes),
            "build_cost_top": sum(c["build_cost"] for c in top),
        },
        "headline": headline,
        "sentence": sentence,
        "buckets": [{"id": b, "label": label, "words": words} for b, label, words in BUCKET_META],
        "processes": rows,
        "roles": roles,
        "changes": changes,
        "cautions": cautions[: s.cautions_max],
        "takeaways": takeaways,
        "agent_summary": [sentence]
        + [
            f"{c['rank']}. {c['process_label']}: {c['label']}. "
            f"About {money(c['gain_per_month'])} a month."
            for c in top
        ],
        "warnings": [],
        "problems": [{"process": r["id"], "words": r["problem"]} for r in bad],
    }


def portfolio_problems(doc: Mapping[str, Any]) -> list[str]:
    errors = schema_errors(doc, "portfolio")
    for p in doc["processes"]:
        if p["status"] == "ok" and sum(p["cost_by_bucket"].values()) != p["cost_per_month"]:
            errors.append(f"{p['id']}: cost kinds do not add up to the cost a month")
    for text in sentence_texts(doc):
        if "—" in text:
            errors.append(f"em dash in: {text}")
    return errors
