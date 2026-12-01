"""Write `process-results.json` and `portfolio.json` (TF-007 T-285, D-170, D-175).

The page only reads these files, so every sentence that states a result is built here and
the CLI, agents and the page say the same thing. Shapes follow
`docs/design/process-report/DATA-CONTRACT.md` and validate against `schema/*.schema.json`.

- `build_results(runs, ...)`: scenario runs (today first) plus break-even rows and volume
  sweeps in, the report model out.
- `build_portfolio(client, results, ...)`: many report models in, one client roll-up out.
- `results_problems(doc)` / `portfolio_problems(doc)`: schema errors plus the contract
  checks of DATA-CONTRACT.md section 4. Empty means the file is safe to write.
"""

from __future__ import annotations

import importlib
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from twinflow import __version__
from twinflow.process.analysis import (
    Delta,
    Forecast,
    Option,
    Pick,
    ScenarioStats,
    Stat,
    analyze,
    build_cost,
    choose,
    contribution_per_job,
    forecast,
    paired_delta,
    payback,
    resource_label,
    run_cost_month,
    work_date,
)
from twinflow.process.canvas import Canvas, Range
from twinflow.process.overlay import AGENTS_SCENARIO, TODAY, Overlay
from twinflow.process.records import BUCKETS, ScenarioRun, with_identity
from twinflow.process.resources import Resource
from twinflow.process.settings import AnalysisSettings
from twinflow.process.sweeps import BreakEvenRow, ScenarioSweep

SCHEMA_VERSION = 1
SCHEMA_DIR = Path(__file__).parent / "schema"

BUCKET_META = (
    ("people", "Your people", "Hours your own people spend, at their hourly cost."),
    ("vendor", "Outside firms", "What an outside firm or overseas team charges."),
    ("agent", "AI agent fees", "What each AI or software run costs."),
    ("review", "Checking", "Time a person spends checking the AI's work."),
    ("rework", "Fixing mistakes", "Doing work again after a mistake is caught."),
    ("escapes", "Mistakes that get through", "What a mistake costs when nobody catches it."),
    ("fixed", "Monthly fees", "Monthly fees, split across the jobs in a month."),
)
SURE_WORDS = {
    "very_likely_better": "Very likely cheaper",
    "maybe_better": "May be cheaper",
    "maybe_worse": "May cost more",
    "very_likely_worse": "Very likely costs more",
}
NUMBER_WORDS = {1: "one", 2: "two", 3: "three"}


# --- formatting ------------------------------------------------------------------------------


def money(x: float, *, cents_under: float = 100) -> str:
    """$1,500 or $0.25: cents only for small amounts that have them."""
    if abs(x) < cents_under and round(x, 2) != round(x):
        return f"${abs(x):,.2f}"
    return f"${round(abs(x)):,}"


def num(x: float) -> str:
    """A plain number: 1 decimal under 10, whole above."""
    if abs(x) >= 10 or round(x, 1) == round(x):
        return f"{round(x):,}"
    return f"{x:.1f}"


def pct(x: float) -> str:
    return f"{x * 100:.0f}%" if x * 100 >= 1 or x == 0 else f"{x * 100:.1f}%"


def r2(x: float) -> float:
    return round(x + 0.0, 2)


def _stat(s: Stat, digits: int) -> dict[str, float]:
    return {
        "mean": round(s.mean, digits),
        "low": round(s.low, digits),
        "high": round(s.high, digits),
    }


def _range_words(r: Range, unit: str) -> str:
    if r.low == r.high:
        return f"{r.likely:g} {unit}"
    return f"{r.low:g} to {r.high:g} {unit}"


def tk(lead: str, body: str, tone: str = "info") -> dict[str, str]:
    return {"lead": lead, "body": body, "tone": tone}


def _plural(unit: str) -> str:
    return unit if unit.endswith("s") else f"{unit}s"


def _soft(label: str) -> str:
    """Lowercase the first letter unless the label starts with an acronym ("AI agent")."""
    if len(label) > 1 and label[1].islower():
        return label[0].lower() + label[1:]
    return label


# --- process context ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Context:
    canvas: Canvas  # today's canvas
    overlay: Overlay
    unit: str
    units: str
    settings: AnalysisSettings

    @classmethod
    def of(cls, run: ScenarioRun) -> Context:
        unit = run.base.process.unit or "job"
        units = str(run.base.process.extra.get("units") or _plural(unit))
        return cls(run.base, run.overlay, unit, units, run.settings)

    @property
    def slower_words(self) -> str:
        return f"{self.settings.slower_limit * 100:g}%"

    @property
    def busy_words(self) -> str:
        return f"{self.settings.busy_limit * 100:g}%"

    def step_label(self, step_id: str) -> str:
        step = next((s for s in self.canvas.steps if s.id == step_id), None)
        if step is None:
            return step_id
        short = step.extra.get("short")
        return str(short) if isinstance(short, str) and short else step.name


# --- static parts ----------------------------------------------------------------------------


def _phases(canvas: Canvas) -> list[dict[str, str]]:
    raw = canvas.extra.get("phases")
    if isinstance(raw, list) and raw:
        return [{"id": str(p.get("id")), "name": str(p.get("name", p.get("id")))} for p in raw]
    ids = list(dict.fromkeys(s.phase for s in canvas.steps if s.phase))
    return [{"id": p, "name": p.replace("_", " ").capitalize()} for p in ids]


def _step_meta(ctx: Context) -> list[dict[str, Any]]:
    return [
        {
            "id": s.id,
            "label": ctx.step_label(s.id),
            "name": s.name,
            "phase": s.phase or "",
            "work": s.work if s.work in ("computer", "brain", "hands", "mixed") else "mixed",
            "external": ctx.canvas.is_external(s.lane),
        }
        for s in ctx.canvas.steps
    ]


def rate(x: float) -> str:
    """A price: keeps its cents ($123.50)."""
    return money(x, cents_under=10_000)


def _hours_a_day(per_week: float, share: float) -> str:
    h = per_week / 5 * share
    word = "hour" if round(h, 1) == 1 else "hours"
    return f"about {num(h)} {word} a day"


def terms(resource: Resource | None) -> str:
    """One plain line with a resource's main numbers."""
    if resource is None:
        return "Not yours to change. Waiting time only."
    r: Any = resource
    if resource.kind in ("staff", "part_time"):
        who = "1 person" if r.people == 1 else f"{num(r.people)} people"
        each = " each" if r.people != 1 else ""
        days = f", {r.days_per_week} days a week" if resource.kind == "part_time" else ""
        return (
            f"{rate(r.rate)} an hour, {who}{days}, "
            f"{_hours_a_day(r.hours_per_week, r.available)}{each} for this work"
        )
    if resource.kind == "outsourced":
        price = (
            f"{rate(r.price_per_job)} a job"
            if r.price_per_job and not r.price_per_hour
            else f"{rate(r.price_per_hour or 0)} an hour"
        )
        return f"{price}, back in {_range_words(r.turnaround, 'days')}"
    if resource.kind == "overseas":
        return f"{rate(r.rate)} an hour, work comes back the next morning"
    if resource.kind == "agent":
        check = {
            "human_approves": "a person approves every run",
            "sample": "a person checks some runs",
        }.get(r.review, "no one checks the runs")
        return f"{rate(r.cost_per_run)} a run, {rate(r.platform_month)} a month, {check}"
    if resource.kind == "system":
        return f"{rate(r.cost_per_run)} a run, {rate(r.platform_month)} a month"
    return f"{rate(r.rate)} an hour, {r.count} machine{'s' if r.count != 1 else ''}"


def _is_assumed(ctx: Context, rid: str) -> bool:
    resource = ctx.overlay.resources.get(rid)
    lane = next((lane for lane in ctx.canvas.lanes if lane.id == rid), None)
    return bool(getattr(resource, "assumed", False) or (lane and lane.extra.get("assumed")))


def _resource_meta(ctx: Context, sample: ScenarioRun) -> list[dict[str, Any]]:
    out = []
    lane_ids = [lane.id for lane in ctx.canvas.lanes]
    for rid in [*lane_ids, *(r for r in ctx.overlay.resources if r not in lane_ids)]:
        external = ctx.canvas.is_external(rid)
        resource = None if external else ctx.overlay.resources.get(rid)
        out.append(
            {
                "id": rid,
                "label": resource_label(sample, rid),
                "kind": "outside" if external else (resource.kind if resource else "staff"),
                "terms": terms(resource),
                "assumed": False if external else _is_assumed(ctx, rid),
            }
        )
    return out


# --- one scenario ---------------------------------------------------------------------------


def scenario_kind(run: ScenarioRun) -> str:
    s = run.scenario
    if s.id == TODAY:
        return "today"
    if s.extra.get("custom") or s.id.startswith("custom-"):
        return "custom"
    kinds = {
        run.overlay.resources[r].kind
        for r in s.assign.values()
        if r in run.overlay.resources and not r.startswith("lane:")
    }
    if s.id == AGENTS_SCENARIO or (kinds == {"agent"} and not s.levers):
        return "agents"
    if s.levers and not s.assign:
        return "lever"
    return "mix"


def scenario_label(run: ScenarioRun) -> str:
    s = run.scenario
    if s.name:
        return s.name
    if s.id == TODAY:
        return "Today"
    levers = [lv for lv in run.base.levers if lv.id in s.levers]
    if len(levers) == 1 and not s.assign:
        return levers[0].name
    return s.id.replace("-", " ").replace("_", " ").capitalize()


def _moves(run: ScenarioRun, today: ScenarioRun | None) -> dict[str, list[str]]:
    """Resource id -> steps it takes over from today, in process order."""
    out: dict[str, list[str]] = {}
    for step in run.canvas.steps:
        rid = run.assign.get(step.id)
        was = today.assign.get(step.id) if today else step.lane
        if rid and rid != was:
            out.setdefault(rid, []).append(step.id)
    return out


def _join(words: Sequence[str]) -> str:
    if len(words) <= 2:
        return " and ".join(words)
    return ", ".join(words[:-1]) + f", and {words[-1]}"


def _plan(run: ScenarioRun) -> Mapping[str, Any]:
    levers = [lv for lv in run.base.levers if lv.id in run.scenario.levers]
    if len(levers) == 1 and isinstance(levers[0].extra.get("plan"), Mapping):
        plan: Mapping[str, Any] = levers[0].extra["plan"]
        return plan
    return {}


def _sentence(text: str) -> str:
    text = text.strip().rstrip(".;")
    return f"{text[0].upper()}{text[1:]}." if text else ""


def _names(ctx: Context, steps: Sequence[str]) -> str:
    """Up to three step names, then "and N more"."""
    names = [_soft(ctx.step_label(s)) for s in steps]
    if len(names) > 3:
        return f"{', '.join(names[:3])}, and {len(names) - 3} more"
    return _join(names)


def _hand_over(run: ScenarioRun, rid: str, steps: Sequence[str], ctx: Context) -> list[str]:
    """What the owner does to hand steps to a resource, in plain steps."""
    who = _soft(resource_label(run, rid))
    names = _names(ctx, steps)
    res: Any = run.overlay.resources.get(rid)
    kind = res.kind if res is not None else "staff"
    if kind == "agent":
        out = [f"Set up the {who} for {names}."]
        if res.review == "human_approves":
            out.append("A person approves every run before it goes out.")
        elif res.review == "sample":
            out.append("A person checks some of the runs.")
        if res.exception_rate:
            out.append(
                f"About 1 run in {max(2, round(1 / res.exception_rate))} goes back to a person."
            )
        return out
    if kind == "overseas":
        return [
            "Pack each request at the end of the day.",
            f"The {who} does {names} overnight.",
            "Check what comes back the next morning.",
        ]
    if kind == "outsourced":
        return [f"Send {names} to the {who}.", "Check what comes back."]
    return [f"Move {names} to the {who}."]


def _what(run: ScenarioRun, today: ScenarioRun | None, ctx: Context) -> tuple[str, list[str]]:
    """`one_line` and `does` for a scenario."""
    if run.scenario.id == TODAY:
        return "The process as it runs now.", []
    levers = [lv for lv in run.base.levers if lv.id in run.scenario.levers]
    parts = [_sentence(lv.name) for lv in levers]
    does: list[str] = []
    checklist = _plan(run).get("checklist")
    if isinstance(checklist, list):
        does = [_sentence(str(x)) for x in checklist]
    for rid, steps in _moves(run, today).items():
        n = len(steps)
        what = _names(ctx, steps) if n <= 3 else f"{n} steps: {_names(ctx, steps)}"
        parts.append(f"{resource_label(run, rid)} does {what}.")
        does += _hand_over(run, rid, steps, ctx)
    one_line = " ".join(parts) or "A change to how the work runs."
    return one_line, does[:4]


def _step_row(row: Any) -> dict[str, Any]:
    cost = {b: r2(row.cost[b]) for b in BUCKETS}
    return {
        "step": row.step,
        "present": row.present,
        "who": {"resource": row.resource, "kind": row.kind},
        "cost": cost,
        "cost_total": r2(sum(cost.values())),
        "touch_hours": r2(row.touch_hours),
        "queue_days": r2(row.queue_days),
        "wait_days": r2(row.wait_days),
        "share_of_lead": round(row.share_of_lead, 4),
        "on_longest_chain": round(row.on_longest_chain, 4),
        "mistakes_per_100": round(row.mistakes_per_100, 1),
        "escaped_per_100": round(row.escaped_per_100, 1),
    }


def _resource_row(r: Any) -> dict[str, Any]:
    return {
        "id": r.id,
        "label": r.label,
        "kind": r.kind,
        "people": r.people,
        "hours_per_month": round(r.hours_per_month, 1),
        "hours_free_per_month": None
        if r.hours_free_per_month is None
        else round(r.hours_free_per_month, 1),
        "busy": None if r.busy is None else round(r.busy, 4),
        "cost_per_month": round(r.cost_per_month),
        "queue_days": r2(r.queue_days),
    }


def _summary(stats: ScenarioStats) -> dict[str, Any]:
    s = stats.summary
    return {
        "cost_per_job": _stat(s.cost_per_job, 0),
        "lead_days": {
            "p50": round(s.lead_p50, 1),
            "p90": round(s.lead_p90, 1),
            "mean": round(s.lead_mean, 1),
        },
        "jobs_per_month": r2(s.jobs_per_month),
        "jobs_in_flight": round(s.jobs_in_flight, 1),
        "touch_hours_per_job": r2(s.touch_hours_per_job),
        "margin_per_job": None if s.margin_per_job is None else round(s.margin_per_job),
        "margin_per_month": round(s.margin_per_month),
        "escaped_per_100": _stat(s.escaped_per_100, 1),
    }


def _vs_today(d: Delta) -> dict[str, Any]:
    return {
        "cost_per_job": _stat(d.cost_per_job, 2),
        "lead_days_p50": _stat(d.lead_p50, 2),
        "lead_days_p90": _stat(d.lead_p90, 2),
        "escaped_per_100": _stat(d.escaped_per_100, 2),
        "margin_per_month": round(d.margin_per_month),
        "margin_per_year": round(d.margin_per_month * 12 / 100) * 100,
        "sure": {
            "level": d.level,
            "words": SURE_WORDS[d.level],
            "wins": d.wins,
            "runs": d.runs,
            "gaps": [r2(g) for g in d.gaps],
        },
    }


def _months_words(months: float | None) -> str:
    if months is None:
        return "Never pays back. It costs more than today."
    if months == 0:
        return "Nothing to pay back. There is nothing to set up."
    m = max(1, round(months))
    return f"Pays back in about {m} month{'s' if m != 1 else ''}."


# --- takeaways -------------------------------------------------------------------------------


def _money_takeaway(sc: dict[str, Any], t: dict[str, Any], ctx: Context) -> dict[str, str]:
    cost = sc["summary"]["cost_per_job"]["mean"]
    rows = [r for r in sc["steps"] if r["present"]]
    if sc is t:
        top = max(rows, key=lambda r: r["cost_total"])
        share = top["cost_total"] / cost if cost else 0
        return tk(
            f"{ctx.step_label(top['step'])} is the biggest cost: "
            f"{money(top['cost_total'])} of {money(cost)}.",
            f"That is {pct(share)} of the cost of one {ctx.unit}.",
        )
    total = cost - t["summary"]["cost_per_job"]["mean"]
    pairs = [
        (r["cost_total"] - o["cost_total"], r) for r, o in zip(sc["steps"], t["steps"], strict=True)
    ]
    if abs(total) < 0.5:
        return tk("The cost stays about the same.", f"Within a dollar per {ctx.unit} of today.")
    if total < 0:
        d, row = min(pairs, key=lambda p: p[0])
        return tk(
            f"Most of the saving is one step: {ctx.step_label(row['step'])}.",
            f"It costs {money(d)} less per {ctx.unit}. The whole change saves {money(total)}.",
        )
    d, row = max(pairs, key=lambda p: p[0])
    return tk(
        f"It costs more at {ctx.step_label(row['step'])}.",
        f"That step costs {money(d)} more per {ctx.unit}. "
        f"The whole change costs {money(total)} more.",
        "warn",
    )


def _steps_takeaway(sc: dict[str, Any], ctx: Context) -> dict[str, str]:
    big = sorted((r for r in sc["steps"] if r["present"]), key=lambda r: -r["share_of_lead"])[:3]
    days = sc["summary"]["lead_days"]["mean"]
    share = round(sum(r["share_of_lead"] for r in big) * 100)
    count = NUMBER_WORDS.get(len(big), str(len(big))).capitalize()
    waits = sum(r["wait_days"] for r in big)
    queues = sum(r["queue_days"] for r in big)
    why = (
        "Most of that is waiting on others."
        if waits >= queues
        else "Most of that is waiting in line."
    )
    listed = ", ".join(
        f"{ctx.step_label(r['step'])} ({num(r['wait_days'] + r['queue_days'])} days)" for r in big
    )
    touch = sc["summary"]["touch_hours_per_job"]
    return tk(
        f"{count} steps are {share}% of the {num(days)} days.",
        f"{listed}. {why} Your people touch one {ctx.unit} for {touch:g} hours in all.",
    )


def _who_takeaway(sc: dict[str, Any], t: dict[str, Any], ctx: Context) -> dict[str, str]:
    limited = [r for r in sc["resources"] if r["busy"] is not None]
    busiest = max(limited, key=lambda r: r["busy"]) if limited else None
    near = busiest is not None and busiest["busy"] >= ctx.settings.near_full
    line = (
        f"{busiest['label']} is near the {ctx.busy_words} line."
        if near and busiest
        else f"Nobody is near the {ctx.busy_words} line."
    )
    if sc is t:
        if busiest is None:
            return tk(
                "Nobody has a limit on time.", "Every step goes to a helper with no time limit."
            )
        lead = f"{busiest['label']} is close to full." if near else "Nobody is close to full."
        return tk(
            lead,
            f"{busiest['label']} is the busiest, at about {pct(busiest['busy'])} "
            "of the time they have for this work.",
            "warn" if near else "info",
        )
    moved = [
        r
        for r, o in zip(sc["steps"], t["steps"], strict=True)
        if r["who"]["resource"] != o["who"]["resource"]
    ]
    before = {r["id"]: r["hours_per_month"] for r in t["resources"]}
    back = [
        f"{r['label']} {'get' if (r['people'] or 1) > 1 else 'gets'} back about "
        f"{num(before[r['id']] - r['hours_per_month'])} hours a month."
        for r in sc["resources"]
        if r["kind"] in ("staff", "part_time")
        and before.get(r["id"], 0) - r["hours_per_month"] >= 0.1
    ]
    body = " ".join([*back[:2], line])
    if not moved:
        return tk("Nobody's job moves.", "The same people do every step. " + body)
    n = len(moved)
    return tk(
        f"{n} step{'s' if n != 1 else ''} move to someone new.", body, "warn" if near else "info"
    )


def _errors_takeaways(
    sc: dict[str, Any], rows: Sequence[dict[str, Any]], ctx: Context
) -> dict[str, dict[str, str]]:
    mine = [b for b in rows if b["scenario"] == sc["id"]]
    if not mine:
        return {}
    out: dict[str, dict[str, str]] = {}
    tight = sorted((b for b in mine if b["break_even"] is not None), key=lambda b: b["break_even"])
    if not tight and all(b["status"] == "never_pays" for b in mine):
        out["errors_room"] = tk(
            "These steps cost more than today at any mistake rate.",
            "The price is the problem, not the mistakes.",
            "warn",
        )
    elif not tight:
        out["errors_room"] = tk(
            "On money, every step has lots of room.",
            "Each one pays at every mistake rate we tested.",
        )
    else:
        b = tight[0]
        room = b["break_even"] > b["error_rate_now"]
        out["errors_room"] = tk(
            "On money, every step has room." if room else "On money, one step has no room.",
            f"The tightest is {ctx.step_label(b['step'])}: it pays while mistakes stay under "
            f"{pct(b['break_even'])}, and it is at {pct(b['error_rate_now'])} now.",
            "info" if room else "warn",
        )
    vs = sc.get("vs_today")
    more = vs["escaped_per_100"]["mean"] if vs else 0.0
    if more > 1:
        out["errors_through"] = tk(
            "Money is not the problem. Mistakes are.",
            f"Across {len(mine)} steps that adds up to about {num(more)} more wrong {ctx.units} in "
            "100. A better check, or fewer steps on the helper, fixes it.",
            "warn",
        )
    else:
        out["errors_through"] = tk(
            "Mistakes stay close to today.",
            f"{num(max(more, 0))} more in 100 is inside the limit of 1.",
        )
    return out


def _volume_takeaway(
    sweep: Mapping[str, Any], ctx: Context, target: float | None
) -> dict[str, str]:
    hit = sorted((b for b in sweep["breaks"] if b["at_x"] is not None), key=lambda b: b["at_x"])
    last = sweep["points"][-1]["jobs_per_month"] if sweep["points"] else 0
    if not hit:
        return tk(
            f"Nobody runs out of time, even at {num(last)} {ctx.units} a month.",
            "This option holds every volume we tried.",
        )
    b = hit[0]
    near = f"near {num(b['at_jobs_per_month'])} {ctx.units} a month"
    lead = f"The {_soft(b['label'])} runs out of time {near}."
    if target and target < b["at_jobs_per_month"]:
        return tk(
            lead,
            f"You are fine at your goal of {num(target)}. Past that, work waits in line.",
            "warn",
        )
    return tk(lead, "Past that, work waits in line and the days climb fast.", "warn")


# --- the page --------------------------------------------------------------------------------


def _verdict(pick: Pick, by_id: Mapping[str, dict[str, Any]], ctx: Context) -> dict[str, Any]:
    rule = (
        "We pick the change with the most money a month. It must not be more than "
        f"{ctx.slower_words} slower than today on a slow {ctx.unit}. It must not let more than "
        f"{ctx.settings.escape_limit:g} extra wrong {ctx.unit} in 100 get through."
    )
    not_picked = [
        {"scenario": n.scenario, "label": n.label, "reason": n.reason} for n in pick.not_picked
    ]
    base = {"kind": pick.kind, "scenario": pick.scenario, "rule": rule, "not_picked": not_picked}
    if pick.scenario is not None:
        sc = by_id[pick.scenario]
        v = sc["vs_today"]
        cost = v["cost_per_job"]["mean"]
        days = -v["lead_days_p50"]["mean"]
        cost_words = f"{money(cost)} {'less' if cost < 0 else 'more'} per {ctx.unit}"
        if abs(days) < 0.05:
            day_words = "about the same days"
        else:
            day_words = f"{num(abs(days))} days {'faster' if days > 0 else 'slower'}"
        pay = _months_words(sc["payback"]["months"]).split(". ")[0].rstrip(".")
        pay = pay[0].lower() + pay[1:]
        verb = "Use" if pick.kind == "switch" else "Try"
        return {
            **base,
            "headline": f"{verb} {_soft(sc['label'])}.",
            "sentence": f"{verb} {_soft(sc['label'])}: {cost_words}, {day_words}, {pay}.",
            "why": (
                "It is the change that adds the most money each month without making slow "
                f"{ctx.units} more than {ctx.slower_words} slower or letting more mistakes through."
                + (
                    ""
                    if pick.kind == "switch"
                    else " The test runs are not yet sure it is cheaper."
                )
            ),
        }
    words = {
        "keep_today": (
            "Keep today's process.",
            "Keep today's process: no change adds money and passes both checks.",
            not_picked[0]["reason"] if not_picked else "No change passed both checks.",
        ),
        "only_today": (
            "Only today's process was run.",
            "Only today's process was run, so there is nothing to compare yet.",
            "Add a change to twin.yaml to compare it with today.",
        ),
        "incomplete": (
            "The run did not finish.",
            "Today's process could not run, so nothing can be compared.",
            "Fix the problem below and run again.",
        ),
    }[pick.kind]
    return {**base, "headline": words[0], "sentence": words[1], "why": words[2]}


def _assumptions(ctx: Context, runs: Sequence[ScenarioRun]) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []

    def add(group: str, name: str, value: str, source: str, assumed: bool, note: str = "") -> None:
        rows.append(
            {
                "group": group,
                "name": name,
                "value": value,
                "source": source,
                "assumed": assumed,
                "note": note,
            }
        )

    econ = ctx.canvas.economics
    guessed = econ.extra.get("assumed") or []
    guessed = guessed if isinstance(guessed, list) else []
    units = ctx.units.capitalize()
    add(
        "Money", f"{units} a month", num(econ.jobs_per_month), "canvas", "jobs_per_month" in guessed
    )
    if econ.target_jobs_per_month != econ.jobs_per_month:
        add(
            "Money",
            f"{units} a month you want",
            num(econ.target_jobs_per_month),
            "canvas",
            "target_jobs_per_month" in guessed,
        )
    if econ.job_value:
        add(
            "Money",
            f"Price of one {ctx.unit}",
            money(econ.job_value),
            "canvas",
            "job_value" in guessed,
        )
        add(
            "Money",
            "Share of the price left after materials",
            pct(econ.contribution_pct),
            "canvas",
            "contribution_pct" in guessed,
        )
    if econ.win_rate is not None:
        add(
            "Money",
            f"Quotes that turn into {ctx.units}",
            pct(econ.win_rate),
            "canvas",
            "win_rate" in guessed,
        )
    default_escape = ctx.overlay.escape_cost == 250
    add(
        "Money",
        "Cost of one mistake that gets through",
        money(ctx.overlay.escape_cost),
        "default" if default_escape else "twin.yaml",
        default_escape,
    )
    lane_ids = {lane.id for lane in ctx.canvas.lanes}
    sample = runs[0]
    for lane in ctx.canvas.internal_lanes:
        add(
            "People",
            lane.name,
            terms(ctx.overlay.resources.get(lane.id)),
            "canvas",
            _is_assumed(ctx, lane.id),
        )
    for rid, res in ctx.overlay.resources.items():
        if rid in lane_ids:
            continue
        assumed = bool(getattr(res, "assumed", False))
        note = f"Default numbers. Test on 20 real {ctx.units} to replace them." if assumed else ""
        add(
            "Other ways to do the work",
            resource_label(sample, rid),
            terms(res),
            "default" if assumed else "twin.yaml",
            assumed,
            note,
        )
    seen: set[str] = set()
    for run in runs:
        for lever in run.base.levers:
            if lever.id in run.scenario.levers and lever.id not in seen and lever.build_cost:
                seen.add(lever.id)
                add(
                    "Changes",
                    f"{lever.name}: cost to set up",
                    f"{money(lever.build_cost)} once",
                    "canvas",
                    bool(lever.extra.get("assumed")),
                )
        extra = run.scenario.extra.get("build_cost")
        if isinstance(extra, int | float) and extra:
            add(
                "Changes",
                f"{scenario_label(run)}: cost to set up",
                f"{money(extra)} once",
                "twin.yaml",
                True,
            )
    for step in ctx.canvas.steps:
        external = ctx.canvas.is_external(step.lane)
        wait = step.elapsed if step.elapsed.high else step.wait
        parts = (
            [] if external or not step.touch.high else [_range_words(step.touch, "hours hands-on")]
        )
        if wait.high:
            parts.append(_range_words(wait, "days waiting"))
        if parts:
            add(
                "Step times",
                ctx.step_label(step.id),
                ", ".join(parts),
                "canvas",
                bool(step.extra.get("assumed")),
            )
    return {"assumed": sum(1 for r in rows if r["assumed"]), "total": len(rows), "rows": rows}


def _break_even_json(rows: Sequence[BreakEvenRow]) -> list[dict[str, Any]]:
    out = []
    for b in rows:
        if b.status == "pays_under" and b.break_even is not None:
            words = (
                f"Pays while mistakes stay under {pct(b.break_even)}. Now {pct(b.error_rate_now)}."
            )
        elif b.status == "always_pays":
            words = f"Pays at every mistake rate we tested, up to {pct(b.tested_up_to)}."
        else:
            words = "Costs more than today even with no mistakes."
        out.append(
            {
                "scenario": b.scenario,
                "step": b.step,
                "resource": b.resource,
                "kind": b.kind,
                "error_rate_now": round(b.error_rate_now, 4),
                "break_even": None if b.break_even is None else round(b.break_even, 3),
                "status": b.status,
                "saves_per_job_now": r2(b.saves_per_job_now),
                "tested_up_to": b.tested_up_to,
                "words": words,
            }
        )
    return out


def _sweep_json(sweeps: Sequence[ScenarioSweep]) -> dict[str, Any] | None:
    if not sweeps:
        return None
    return {
        "xs": [p.x for p in sweeps[0].points],
        "busy_limit": sweeps[0].busy_limit,
        "scenarios": [
            {
                "scenario": sw.scenario,
                "points": [
                    {
                        "x": p.x,
                        "jobs_per_month": r2(p.jobs_per_month),
                        "cost_per_job": round(p.cost_per_job),
                        "lead_days_p50": round(p.lead_p50, 1),
                        "lead_days_p90": round(p.lead_p90, 1),
                        "busy": {k: round(v, 3) for k, v in p.busy.items()},
                    }
                    for p in sw.points
                ],
                "breaks": [
                    {
                        "resource": b.resource,
                        "label": b.label,
                        "at_x": b.at_x,
                        "at_jobs_per_month": None
                        if b.at_jobs_per_month is None
                        else r2(b.at_jobs_per_month),
                    }
                    for b in sw.breaks
                ],
            }
            for sw in sweeps
        ],
    }


def _forecast_json(sid: str, fc: Forecast, run: ScenarioRun, ctx: Context) -> dict[str, Any]:
    f = run.facts

    def days(h: float | None) -> float | None:
        return None if h is None else round(h / f.hours_per_day, 2)

    def when(h: float | None) -> str | None:
        if h is None or fc.as_of is None:
            return None
        return work_date(fc.as_of, h / f.hours_per_day, workdays=f.workdays, holidays=f.holidays)

    jobs = [
        {
            "job": j.job_id,
            "priority": j.priority,
            "due_days": days(j.due_h),
            "due_date": when(j.due_h),
            "finish_p50_days": days(j.finish_p50_h),
            "finish_p90_days": days(j.finish_p90_h),
            "finish_p50_date": when(j.finish_p50_h),
            "finish_p90_date": when(j.finish_p90_h),
            "late_chance": None if j.late_chance is None else round(j.late_chance, 3),
        }
        for j in fc.open_jobs
    ]
    n, late = len(fc.open_jobs), len(fc.late)
    headline = (
        f"{late} of {n} open {ctx.units} may be late."
        if late
        else f"All {n} open {ctx.units} look on time."
    )
    parts = [f"Of {n} open {ctx.units}, {late} may be late."]
    if fc.clear_p50_h is not None:
        clear = f"The queue clears in about {num(fc.clear_p50_h / f.hours_per_day)} working days"
        date_words = when(fc.clear_p50_h)
        parts.append(f"{clear}, by {date_words}." if date_words else f"{clear}.")
    elif n:
        parts.append("The queue does not clear inside the run.")
    if fc.on_time_share is not None:
        parts.append(
            f"About {pct(fc.on_time_share)} of {ctx.units} with a due date finish on time."
        )
    return {
        "scenario": sid,
        "open_jobs": n,
        "on_time": None if fc.on_time_share is None else round(fc.on_time_share, 3),
        "jobs_with_due": fc.jobs_with_due,
        "queue_clear": {
            "p50_days": days(fc.clear_p50_h),
            "p90_days": days(fc.clear_p90_h),
            "p50_date": when(fc.clear_p50_h),
            "p90_date": when(fc.clear_p90_h),
        },
        "jobs": jobs,
        "late": list(fc.late),
        "backlog": [
            {"resource": rid, "label": resource_label(run, rid), "hours": round(h, 1)}
            for rid, h in sorted(fc.backlog_h.items(), key=lambda kv: -kv[1])
        ],
        "headline": headline,
        "sentence": " ".join(parts),
    }


def _forecast_block(runs: Sequence[ScenarioRun], ctx: Context) -> dict[str, Any] | None:
    rows = []
    for run in runs:
        if run.problem:
            continue
        fc = forecast(run)
        if fc is not None:
            rows.append(_forecast_json(run.scenario.id, fc, run, ctx))
    if not rows:
        return None
    return {"as_of": runs[0].facts.as_of, "scenarios": rows}


def _method(ctx: Context, run: ScenarioRun) -> list[str]:
    f = run.facts
    econ = ctx.canvas.economics
    months = f.horizon_days / econ.workdays_per_month
    lines = [
        f"We played this process {f.replications} times on a computer, "
        f"about {num(months)} months each time.",
        f"{ctx.units.capitalize()} arrive at random, at {num(econ.jobs_per_month)} a month.",
        "Each person only has the hours they give this work. "
        "When they are busy, work waits in line.",
        "Every option faced the same work with the same luck, so the differences are fair.",
        f"Days are working days. Money per {ctx.unit} includes the cost of quotes that were lost.",
    ]
    if econ.win_rate is not None:
        lines[1] += f" About {pct(1 - econ.win_rate)} of quotes are lost."
    return lines


def _cautions(
    doc: Mapping[str, Any], pick: Pick, ctx: Context, failed: Sequence[dict[str, Any]]
) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    if failed:
        n = len(failed)
        out.append(
            {
                "id": "failed",
                "tone": "warn",
                "title": f"{n} option{'s' if n != 1 else ''} could not run.",
                "body": f"{failed[0]['label']}: {failed[0]['problem']}",
                "section": "options",
            }
        )
    ok = [s for s in doc["scenarios"] if s["status"] == "ok"]
    cheapest = min(ok, key=lambda s: s["summary"]["cost_per_job"]["mean"]) if ok else None
    if (
        cheapest is not None
        and cheapest["kind"] != "today"
        and cheapest["id"] != pick.scenario
        and not cheapest["qualifies"]["ok"]
    ):
        out.append(
            {
                "id": "cheapest_fails",
                "tone": "warn",
                "title": "The cheapest option is not the pick.",
                "body": f"{cheapest['label']} saves "
                f"{money(cheapest['vs_today']['cost_per_job']['mean'])} "
                f"per {ctx.unit}. {cheapest['qualifies']['reasons'][0]}",
                "section": "errors"
                if "wrong" in cheapest["qualifies"]["reasons"][0]
                else "options",
            }
        )
    sweep = doc["volume_sweep"]
    today_sweep = (
        next((s for s in sweep["scenarios"] if s["scenario"] == TODAY), None) if sweep else None
    )
    if today_sweep:
        hit = sorted(
            (b for b in today_sweep["breaks"] if b["at_x"] is not None), key=lambda b: b["at_x"]
        )
        if hit:
            b = hit[0]
            target = doc["economics"]["target_jobs_per_month"]
            tight = target is not None and target >= b["at_jobs_per_month"]
            out.append(
                {
                    "id": "volume",
                    "tone": "warn" if tight else "info",
                    "title": f"The {_soft(b['label'])} runs out of time near "
                    f"{num(b['at_jobs_per_month'])} {ctx.units} a month.",
                    "body": "Today's process breaks at about "
                    f"{num(b['at_jobs_per_month'])} a month."
                    + (f" You want {num(target)} a month." if target else ""),
                    "section": "volume",
                }
            )
    a = doc["assumptions"]
    if a["total"] and a["assumed"] / a["total"] > ctx.settings.mostly_guesses:
        out.append(
            {
                "id": "guesses",
                "tone": "warn",
                "title": "Most of these numbers are guesses.",
                "body": f"{a['assumed']} of {a['total']} numbers are marked as guesses. "
                "Check hourly rates and the hands-on times first.",
                "section": "details",
            }
        )
    return out[: ctx.settings.cautions_max]


def _page_takeaways(doc: Mapping[str, Any], pick: Pick) -> dict[str, dict[str, str]]:
    ok = [s for s in doc["scenarios"] if s["status"] == "ok"]
    cheapest = min(ok, key=lambda s: s["summary"]["cost_per_job"]["mean"]) if ok else None
    by_id = {s["id"]: s for s in ok}
    if cheapest and cheapest["kind"] != "today" and cheapest["id"] != pick.scenario:
        options = tk(
            f"{cheapest['label']} is the cheapest, but it is not the pick.",
            cheapest["qualifies"]["reasons"][0]
            if cheapest["qualifies"]["reasons"]
            else doc["verdict"]["why"],
            "warn",
        )
    elif pick.scenario:
        options = tk(f"{by_id[pick.scenario]['label']} is the pick.", doc["verdict"]["why"])
    else:
        options = tk(
            "No change beats today yet.",
            "Each option fails a check or adds no money. See why under each one.",
        )
    a = doc["assumptions"]
    order = {"People": 0, "Money": 1}
    rows = sorted(
        (r for r in a["rows"] if r["assumed"] and r["group"] in order),
        key=lambda r: order[r["group"]],
    )
    guesses = [r["name"] for r in rows][:3]
    if guesses:
        n = NUMBER_WORDS.get(len(guesses), str(len(guesses)))
        names = _join([_soft(g) for g in guesses])
        assumptions = tk(f"Check {n} first:", f"{names}. They move the answer the most.", "warn")
    else:
        assumptions = tk(
            "The main numbers came from you.", "Only step times and helper numbers are guesses."
        )
    return {"options": options, "assumptions": assumptions}


def _summary_lines(doc: Mapping[str, Any], ctx: Context) -> list[str]:
    today = doc["scenarios"][0]
    lines = [doc["verdict"]["sentence"]]
    if today["status"] == "ok":
        lines.append(
            f"Today one {ctx.unit} costs {money(today['summary']['cost_per_job']['mean'])} "
            f"and takes {num(today['summary']['lead_days']['p50'])} working days."
        )
    lines += [c["body"] for c in doc["cautions"]]
    lines.append(f"{doc['takeaways']['options']['lead']} {doc['takeaways']['options']['body']}")
    lines += doc["about"]["method"]
    return lines[: ctx.settings.summary_max]


def build_results(
    runs: Sequence[ScenarioRun],
    *,
    break_even: Sequence[BreakEvenRow] = (),
    sweeps: Sequence[ScenarioSweep] = (),
    made_at: str | None = None,
    twinflow_version: str = __version__,
    request: str = "improve",
) -> dict[str, Any]:
    """The `process-results.json` model. `runs[0]` must be today. `request` (D-181) picks
    the sections: `forecast` (forecast and summaries), `analysis` (summary, steps,
    resources, volume) or `improve` (everything: scenarios, verdict, break-even)."""
    if request not in REQUESTS:
        raise ValueError(f"request must be one of {', '.join(REQUESTS)}, not {request!r}")
    if not runs or runs[0].scenario.id != TODAY:
        raise ValueError("The first scenario run must be today.")
    ctx = Context.of(runs[0])
    stats: dict[str, ScenarioStats] = {}
    problems: list[dict[str, str]] = []
    for run in runs:
        try:
            stats[run.scenario.id] = analyze(run)
        except ValueError as exc:
            problems.append({"scenario": run.scenario.id, "words": str(exc)})
    today = stats.get(TODAY)
    scenarios: list[dict[str, Any]] = []
    failed: list[dict[str, Any]] = []
    options: list[Option] = []
    for run in runs:
        one_line, does = _what(run, runs[0], ctx)
        plan = _plan(run)
        sc: dict[str, Any] = {
            "id": run.scenario.id,
            "label": scenario_label(run),
            "kind": scenario_kind(run),
            "one_line": one_line,
            "does": does,
            "owner": plan.get("owner") if isinstance(plan.get("owner"), str) else None,
            "start_week": plan.get("week") if isinstance(plan.get("week"), int | float) else None,
            "tags": ["today"] if run.scenario.id == TODAY else [],
        }
        if sc["kind"] == "custom":
            sc["based_on"] = str(run.scenario.extra.get("based_on", TODAY))
            sc["tags"] = ["yours"]
        st = stats.get(run.scenario.id)
        if st is None:
            words = next(p["words"] for p in problems if p["scenario"] == run.scenario.id)
            sc.update(status="failed", problem=words)
            failed.append(sc)
            scenarios.append(sc)
            continue
        delta = None
        if today is not None and run.scenario.id != TODAY:
            delta = paired_delta(st, today)
            options.append(
                Option(sc["id"], sc["label"], st, delta, eligible=sc["kind"] != "custom")
            )
        build = build_cost(run)
        pay = payback(build, delta.margin_per_month) if delta else None
        sc.update(
            status="ok",
            volume_x=run.volume_x,
            build_cost=round(build),
            run_cost_month=round(run_cost_month(run)),
            summary=_summary(st),
            cost_by_bucket={b: r2(st.cost_by_bucket[b]) for b in BUCKETS},
            steps=[_step_row(r) for r in st.steps],
            resources=[_resource_row(r) for r in st.resources],
            vs_today=_vs_today(delta) if delta else None,
            payback=None
            if pay is None
            else {
                "months": None if pay.months is None else round(pay.months, 1),
                "gain_per_month": round(pay.gain_per_month),
                "words": _months_words(pay.months),
            },
        )
        scenarios.append(sc)
    pick = choose(today, options, unit=ctx.unit)
    for sc in scenarios:
        if sc["status"] != "ok":
            continue
        check = pick.checks.get(sc["id"])
        sc["qualifies"] = (
            {"ok": check.ok, "reasons": list(check.reasons)}
            if check
            else {"ok": True, "reasons": []}
        )
    ok = [s for s in scenarios if s["status"] == "ok" and s["kind"] != "custom"]
    if ok:
        cheapest = min(ok, key=lambda s: s["summary"]["cost_per_job"]["mean"])["id"]
        fastest = min(ok, key=lambda s: s["summary"]["lead_days"]["p50"])["id"]
        for sc in ok:
            tags = [t for t in sc["tags"] if t == "today"]
            tags += [
                t
                for t, hit in (
                    ("pick", sc["id"] == pick.scenario),
                    ("cheapest", sc["id"] == cheapest),
                    ("fastest", sc["id"] == fastest),
                )
                if hit
            ]
            sc["tags"] = tags
    be_json = _break_even_json(break_even)
    sweep_json = _sweep_json(sweeps)
    by_id = {s["id"]: s for s in scenarios}
    t_sc = by_id.get(TODAY)
    target = runs[0].base.economics.target_jobs_per_month
    target_out = None if target == runs[0].base.economics.jobs_per_month else target
    for sc in scenarios:
        if sc["status"] != "ok" or t_sc is None or t_sc["status"] != "ok":
            continue
        tks = {
            "money": _money_takeaway(sc, t_sc, ctx),
            "steps": _steps_takeaway(sc, ctx),
            "who": _who_takeaway(sc, t_sc, ctx),
            **_errors_takeaways(sc, be_json, ctx),
        }
        sw = next(
            (s for s in (sweep_json or {}).get("scenarios", []) if s["scenario"] == sc["id"]), None
        )
        if sw:
            tks["volume"] = _volume_takeaway(sw, ctx, target_out)
        sc["takeaways"] = tks
    if today is None and t_sc is not None:
        t_sc.pop("qualifies", None)
    econ = ctx.canvas.economics
    today_run = runs[0]
    identity = with_identity(today_run)
    doc: dict[str, Any] = {
        "view": "process",
        "schema_version": SCHEMA_VERSION,
        "about": {
            "title": ctx.canvas.process.name,
            "client": str(ctx.canvas.extra.get("client", "")),
            "process": {
                "id": ctx.canvas.process.id,
                "name": ctx.canvas.process.name,
                "purpose": str(ctx.canvas.process.extra.get("purpose", "")),
                "unit": ctx.unit,
                "units": ctx.units,
            },
            "made_at": made_at or date.today().isoformat(),
            "canvas_date": str(ctx.canvas.extra.get("date", "")),
            "status": "incomplete"
            if failed or today_run.facts.incomplete or any(r.facts.incomplete for r in runs)
            else "complete",
            "seed": today_run.facts.seed,
            "runs": today_run.facts.replications,
            "horizon_days": round(today_run.facts.horizon_days),
            "warmup_days": round(today_run.facts.warmup_days),
            "jobs_counted": sum(r.won for r in today.per_rep.values()) if today else 0,
            "twinflow_version": twinflow_version,
            "method": _method(ctx, today_run),
            "config_digest": identity.config_digest,
            "state_as_of": identity.state_as_of,
            "whatif_id": identity.whatif_id,
        },
        "economics": {
            "jobs_per_month": econ.jobs_per_month,
            "target_jobs_per_month": target_out,
            "job_value": econ.job_value or None,
            "contribution_per_job": contribution_per_job(today_run),
            "win_rate": econ.win_rate,
        },
        "phases": _phases(ctx.canvas),
        "steps": _step_meta(ctx),
        "resources": _resource_meta(ctx, today_run),
        "buckets": [{"id": b, "label": label, "words": words} for b, label, words in BUCKET_META],
        "scenarios": scenarios,
        "break_even": be_json,
        "volume_sweep": sweep_json,
        "forecast": _forecast_block(runs, ctx),
        "assumptions": _assumptions(ctx, runs),
        "warnings": [n for r in runs for n in r.facts.notes],
        "problems": problems,
    }
    doc["verdict"] = _verdict(pick, by_id, ctx)
    doc["cautions"] = _cautions(doc, pick, ctx, failed)
    doc["takeaways"] = _page_takeaways(doc, pick)
    doc["agent_summary"] = _summary_lines(doc, ctx)
    doc["request"] = request
    return _for_request(doc, request, ctx)


REQUESTS = ("forecast", "analysis", "improve")
_SECTIONS = {
    "forecast": ("about", "economics", "steps", "resources", "scenarios", "forecast"),
    "analysis": (
        "about",
        "economics",
        "phases",
        "steps",
        "resources",
        "buckets",
        "scenarios",
        "volume_sweep",
        "assumptions",
    ),
}
_SCENARIO_KEYS = {
    "forecast": ("id", "label", "kind", "status", "summary"),
    "analysis": (
        "id",
        "label",
        "kind",
        "status",
        "summary",
        "cost_by_bucket",
        "steps",
        "resources",
        "takeaways",
    ),
}
_ANALYSIS_TAKEAWAYS = ("money", "steps", "who", "volume")
_HEAD = ("view", "schema_version", "request")
_TAIL = ("agent_summary", "warnings", "problems")


def _slim_scenario(sc: Mapping[str, Any], request: str) -> dict[str, Any]:
    if sc["status"] != "ok":
        return {k: sc[k] for k in ("id", "label", "kind", "status", "problem")}
    out = {k: sc[k] for k in _SCENARIO_KEYS[request]}
    if "takeaways" in out:
        out["takeaways"] = {k: v for k, v in out["takeaways"].items() if k in _ANALYSIS_TAKEAWAYS}
    return out


def _slim_summary(doc: Mapping[str, Any], request: str, ctx: Context) -> list[str]:
    lines: list[str] = []
    if request == "forecast":
        block = doc["forecast"]
        lines += (
            [s["sentence"] for s in block["scenarios"]]
            if block
            else [f"No open {ctx.units} were loaded, so there is nothing to forecast."]
        )
    today = doc["scenarios"][0]
    if today["status"] == "ok":
        lines.append(
            f"Today one {ctx.unit} costs {money(today['summary']['cost_per_job']['mean'])} "
            f"and takes {num(today['summary']['lead_days']['p50'])} working days."
        )
        if request == "analysis":
            lines += [f"{t['lead']} {t['body']}" for t in today.get("takeaways", {}).values()]
    lines += doc["about"]["method"]
    return lines[: ctx.settings.summary_max]


def _for_request(doc: Mapping[str, Any], request: str, ctx: Context) -> dict[str, Any]:
    if request == "improve":
        return {k: doc[k] for k in _ORDER}
    out: dict[str, Any] = {k: doc[k] for k in _HEAD + _SECTIONS[request]}
    out["scenarios"] = [_slim_scenario(sc, request) for sc in doc["scenarios"]]
    out["agent_summary"] = _slim_summary(doc, request, ctx)
    out["warnings"], out["problems"] = doc["warnings"], doc["problems"]
    return out


_ORDER = (
    "view",
    "schema_version",
    "request",
    "about",
    "economics",
    "phases",
    "steps",
    "resources",
    "buckets",
    "verdict",
    "cautions",
    "takeaways",
    "scenarios",
    "break_even",
    "volume_sweep",
    "forecast",
    "assumptions",
    "agent_summary",
    "warnings",
    "problems",
)


# --- checks ----------------------------------------------------------------------------------


def schema_errors(doc: Any, name: str) -> list[str]:
    """Errors of `doc` against `schema/<name>.schema.json`. Needs jsonschema (a dev
    dependency); without it the schema check is skipped and only the contract checks run."""
    try:
        jsonschema: Any = importlib.import_module("jsonschema")
    except ImportError:
        return []
    schema = json.loads((SCHEMA_DIR / f"{name}.schema.json").read_text())
    root = _REQUEST_ROOTS.get(str(doc.get("request"))) if isinstance(doc, Mapping) else None
    if name == "results" and root:
        schema = {"$schema": schema["$schema"], "$defs": schema["$defs"], "$ref": f"#/$defs/{root}"}
    validator = jsonschema.Draft202012Validator(schema)
    return [f"{list(e.absolute_path)}: {e.message}" for e in validator.iter_errors(doc)]


_REQUEST_ROOTS = {"forecast": "ForecastResults", "analysis": "AnalysisResults"}

_SENTENCE_KEYS = frozenset(
    {"headline", "sentence", "why", "rule", "reason", "one_line", "lead", "body", "title", "words"}
)


def _sentences(node: Any, key: str = "") -> list[str]:
    if isinstance(node, str):
        return [node] if key in _SENTENCE_KEYS else []
    if isinstance(node, Mapping):
        return [s for k, v in node.items() for s in _sentences(v, str(k))]
    if isinstance(node, list):
        return [s for v in node for s in _sentences(v, key)]
    return []


def _machine_ids(doc: Mapping[str, Any]) -> set[str]:
    """Ids that look like machine names (have _ - or a digit); plain-word ids are not checked."""
    ids = [s["id"] for s in doc.get("steps", [])] + [r["id"] for r in doc.get("resources", [])]
    ids += [s["id"] for s in doc.get("scenarios", [])]
    return {i for i in ids if re.search(r"[_\-\d]", i) and len(i) > 2}


def contract_errors(doc: Mapping[str, Any]) -> list[str]:
    """DATA-CONTRACT.md section 4: what Python checks before it writes the file."""
    errors: list[str] = []
    scenarios = doc["scenarios"]
    for sc in scenarios:
        if sc["status"] != "ok" or "cost_by_bucket" not in sc:
            continue
        mean = sc["summary"]["cost_per_job"]["mean"]
        if abs(sum(sc["cost_by_bucket"].values()) - mean) > 1:
            errors.append(f"{sc['id']}: cost kinds do not add up to the cost per job")
        if abs(sum(r["cost_total"] for r in sc["steps"]) - mean) > 1:
            errors.append(f"{sc['id']}: step costs do not add up to the cost per job")
        for r in sc["steps"]:
            if abs(sum(r["cost"].values()) - r["cost_total"]) > 0.011:
                errors.append(f"{sc['id']}.{r['step']}: step cost kinds do not add up")
    if not scenarios or scenarios[0]["kind"] != "today":
        errors.append("the first scenario is not today")
    if "verdict" in doc:
        errors += _verdict_errors(doc)
    step_ids = {s["id"] for s in doc["steps"]}
    res_ids = {r["id"] for r in doc["resources"]}
    for sc in scenarios:
        for r in sc.get("steps", []):
            if r["step"] not in step_ids or r["who"]["resource"] not in res_ids:
                errors.append(f"{sc['id']}.{r['step']}: unknown step or resource")
    for b in doc.get("break_even", []):
        if b["step"] not in step_ids or b["resource"] not in res_ids:
            errors.append(f"break_even {b['step']}: unknown step or resource")
    sweep = doc.get("volume_sweep")
    if sweep:
        for sw in sweep["scenarios"]:
            if [p["x"] for p in sw["points"]] != sweep["xs"]:
                errors.append(f"volume sweep {sw['scenario']}: points do not match xs")
            for p in sw["points"]:
                if set(p["busy"]) - res_ids:
                    errors.append(f"volume sweep {sw['scenario']}: unknown resource in busy")
    ids = _machine_ids(doc)
    for text in _sentences(doc):
        if "—" in text:
            errors.append(f"em dash in: {text}")
        hit = [i for i in ids if re.search(rf"(?<![\w-]){re.escape(i)}(?![\w-])", text)]
        if hit:
            errors.append(f"id {hit[0]} in: {text}")
    a = doc.get("assumptions")
    if a and a["assumed"] != sum(1 for r in a["rows"] if r["assumed"]):
        errors.append("assumptions.assumed does not match the rows")
    return errors


def _verdict_errors(doc: Mapping[str, Any]) -> list[str]:
    errors = []
    scenarios = doc["scenarios"]
    if sum("today" in s["tags"] for s in scenarios) != 1:
        errors.append("exactly one scenario must have the today tag")
    picks = [s["id"] for s in scenarios if "pick" in s["tags"]]
    if len(picks) > 1 or (picks and picks[0] != doc["verdict"]["scenario"]):
        errors.append("the pick tag does not match the verdict")
    expected = {
        s["id"]
        for s in scenarios
        if s["status"] == "ok" and s["kind"] != "today" and s["id"] != doc["verdict"]["scenario"]
    }
    if {n["scenario"] for n in doc["verdict"]["not_picked"]} != expected:
        errors.append("verdict.not_picked must hold every other ok scenario")
    return errors


def results_problems(doc: Mapping[str, Any]) -> list[str]:
    return schema_errors(doc, "results") + contract_errors(doc)


def write_results(doc: Mapping[str, Any], path: str | Path) -> Path:
    """Check then write. Raises ValueError with every problem when the file is not safe."""
    problems = results_problems(doc)
    if problems:
        raise ValueError("process-results.json is not valid:\n" + "\n".join(problems))
    target = Path(path)
    target.write_text(json.dumps(doc, indent=1) + "\n")
    return target


# --- portfolio -------------------------------------------------------------------------------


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
            f"{_soft(changes[0]['process_label'])}."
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
                _soft(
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
    for text in _sentences(doc):
        if "—" in text:
            errors.append(f"em dash in: {text}")
    return errors
