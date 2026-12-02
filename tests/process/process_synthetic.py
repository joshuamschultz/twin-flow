"""A synthetic records maker for any canvas and twin.yaml (TF-007 T-285 tests).

It stands in for the compiler + engine: same records shape, simple rules, keyed random draws
per (replication, job, step) so scenarios share their luck like the real engine (D-168).
It is not a simulator; it exists to fill a full `process-results.json` of real shape.
"""

from __future__ import annotations

import random
from collections.abc import Mapping
from typing import Any

from twinflow.process.canvas import Canvas
from twinflow.process.overlay import Overlay, resolve_assignments, scenario_canvas
from twinflow.process.records import JobRecord, OpRecord, RunFacts, ScenarioRun

HPD = 8.0


def _draw(*key: object) -> random.Random:
    return random.Random(":".join(str(k) for k in key))  # noqa: S311  # test draws, not crypto


def _ops_for_step(
    run_ctx: Mapping[str, Any], rep: int, job: str, won: bool, step: Any
) -> list[OpRecord]:
    canvas: Canvas = run_ctx["canvas"]
    overlay: Overlay = run_ctx["overlay"]
    sid: str = run_ctx["sid"]
    vx: float = run_ctx["volume_x"]
    rates: Mapping[str, float] = run_ctx["error_rates"]
    rng = _draw(rep, job, step.id)
    u = rng.uniform(0.7, 1.4)
    base = {"replication": rep, "scenario_id": sid, "job_id": job, "won": won, "step_id": step.id}
    wait_h = (step.wait.mean + step.elapsed.mean) * HPD * u
    rid = run_ctx["assign"].get(step.id)
    if rid is None:
        return [OpRecord(**base, part="outside", resource_kind="outside", wait_h=wait_h)]
    res: Any = overlay.resources[rid]
    touch = step.touch.mean * u
    queue = rng.uniform(0, 4) * vx * vx
    out: list[OpRecord] = []
    err_rng = _draw(rep, job, step.id, "err")
    roll, catch_roll = err_rng.random(), err_rng.random()
    with_h = {lane: r.mean * u for lane, r in step.with_hours.items()}
    if res.kind in ("staff", "part_time"):
        out.append(
            OpRecord(
                **base,
                part="main",
                resource_id=rid,
                resource_kind=res.kind,
                lane_id=step.lane,
                queue_h=queue,
                wait_h=wait_h,
                work_h=touch,
                labor_h={rid: touch, **with_h},
            )
        )
        if step.fpy is not None and roll > step.fpy:
            out.append(
                OpRecord(
                    **base,
                    part="rework",
                    resource_id=rid,
                    resource_kind=res.kind,
                    work_h=step.rework.mean or touch,
                    labor_h={rid: step.rework.mean or touch},
                    errors_made=1,
                    errors_caught=1,
                )
            )
        return out
    rate = rates.get(rid, getattr(res, "error_rate", 0.02 * getattr(res, "error_factor", 1.0)))
    if res.kind == "agent":
        review_lane = res.review_lane or step.lane
        out.append(
            OpRecord(
                **base,
                part="main",
                resource_id=rid,
                resource_kind="agent",
                wait_h=wait_h,
                work_h=0.03,
                runs=1,
                labor_h=with_h,
            )
        )
        out.append(
            OpRecord(
                **base,
                part="review",
                resource_id=review_lane,
                resource_kind="staff",
                lane_id=review_lane,
                queue_h=queue / 2,
                work_h=0.15 * touch,
                labor_h={review_lane: 0.15 * touch},
            )
        )
        if _draw(rep, job, step.id, "exc").random() < res.exception_rate:
            lane = res.exception_lane or step.lane
            out.append(
                OpRecord(
                    **base,
                    part="exception",
                    resource_id=lane,
                    resource_kind="staff",
                    lane_id=lane,
                    work_h=touch,
                    labor_h={lane: touch},
                )
            )
        fix_lane, fix = review_lane, {"labor_h": {review_lane: touch}}
        catch = res.catch_rate
    else:
        lane = res.handoff_lane or step.lane
        turn = 16.0 if res.kind == "overseas" else res.turnaround.mean * HPD
        out.append(
            OpRecord(
                **base,
                part="handoff",
                resource_id=lane,
                resource_kind="staff",
                lane_id=lane,
                work_h=res.handoff_hours,
                labor_h={lane: res.handoff_hours},
            )
        )
        out.append(
            OpRecord(
                **base,
                part="main",
                resource_id=rid,
                resource_kind=res.kind,
                queue_h=queue / 3,
                wait_h=wait_h + turn,
                work_h=touch,
                vendor_h=touch,
                vendor_jobs=1,
                labor_h=with_h,
            )
        )
        fix_lane, fix = rid, {"vendor_h": touch}
        catch = 0.85
    if roll < rate:
        caught = catch_roll < catch
        kind = "staff" if fix_lane in canvas.step_ids or res.kind == "agent" else res.kind
        out.append(
            OpRecord(
                **base,
                part="rework" if caught else "escape_fix",
                resource_id=fix_lane,
                resource_kind=kind,
                errors_made=1,
                errors_caught=int(caught),
                errors_escaped=int(not caught),
                **fix,
            )
        )
    return out


def synthetic_run(
    canvas: Canvas,
    overlay: Overlay,
    sid: str,
    *,
    replications: int = 4,
    volume_x: float = 1.0,
    error_rates: Mapping[str, float] | None = None,
) -> ScenarioRun:
    scenario = overlay.scenario(sid)
    scen = scenario_canvas(canvas, scenario)
    assign, _ = resolve_assignments(canvas, overlay, sid)
    facts = RunFacts(
        seed=overlay.seed,
        replications=replications,
        horizon_days=43.4,
        warmup_days=0,
        hours_per_day=HPD,
    )
    econ = scen.economics
    win = econ.win_rate if any(s.per_quote for s in scen.steps) else None
    arrivals = (
        econ.jobs_per_month * volume_x / (win or 1.0) * facts.horizon_days / econ.workdays_per_month
    )
    ctx = {
        "canvas": scen,
        "overlay": overlay,
        "sid": sid,
        "volume_x": volume_x,
        "error_rates": error_rates or {},
        "assign": assign,
    }
    ops: list[OpRecord] = []
    jobs: list[JobRecord] = []
    for rep in range(1, replications + 1):
        for n in range(round(arrivals)):
            job = f"j{n}"
            won = win is None or _draw(rep, job, "won").random() < win
            steps = [s for s in scen.steps if won or s.per_quote]
            steps = [
                s
                for s in steps
                if s.share is None or _draw(rep, job, s.id, "share").random() < s.share
            ]
            job_ops = [o for s in steps for o in _ops_for_step(ctx, rep, job, won, s)]
            ops += job_ops
            lead = sum(o.days_h for o in job_ops) / HPD * 0.8
            arrived = n * facts.horizon_days * HPD / max(round(arrivals), 1)
            jobs.append(
                JobRecord(
                    rep,
                    sid,
                    job,
                    arrived_h=arrived,
                    finished_h=arrived + lead * HPD,
                    won=won,
                    lead_days=lead if won else None,
                    critical_path=tuple(s.id for s in steps) if won else (),
                )
            )
    return ScenarioRun(
        scenario=scenario,
        canvas=scen,
        base_canvas=canvas,
        overlay=overlay,
        assign=assign,
        ops=tuple(ops),
        jobs=tuple(jobs),
        facts=facts,
        volume_x=volume_x,
    )


def blanket_overlay_raw() -> dict[str, Any]:
    computer = ["makerq", "quote", "followup", "tell", "invoice", "post", "label", "po"]
    return {
        "replications": 4,
        "escape_cost": 250,
        "resources": {
            "order_agent": {
                "kind": "agent",
                "cost_per_run": 0.25,
                "platform_month": 200,
                "error_rate": 0.06,
                "review": "human_approves",
                "review_lane": "engineer",
                "exception_lane": "engineer",
                "assumed": True,
            },
            "overseas_team": {
                "kind": "overseas",
                "rate": 28.5,
                "handoff_lane": "coordinator",
                "assumed": True,
            },
            "bookkeeper_co": {
                "kind": "outsourced",
                "price_per_hour": 123.5,
                "turnaround": [1, 2, 5],
                "handoff_lane": "cfo",
                "assumed": True,
            },
        },
        "scenarios": [
            {"id": "today"},
            {"id": "L1", "lever": "L1"},
            {
                "id": "agents-per-canvas",
                "name": "AI agent on the computer steps",
                "assign": dict.fromkeys(computer, "order_agent"),
                "build_cost": 6000,
            },
            {
                "id": "overseas-paperwork",
                "name": "Overseas team does the order paperwork",
                "assign": dict.fromkeys(["invoice", "post", "label", "po"], "overseas_team"),
                "build_cost": 2000,
            },
            {
                "id": "outside-bookkeeper",
                "name": "Outside bookkeeper does invoices",
                "assign": {"invoice": "bookkeeper_co", "post": "bookkeeper_co"},
                "build_cost": 500,
            },
        ],
    }
