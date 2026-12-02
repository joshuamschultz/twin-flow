"""Hand-built engine records for the analysis tests (TF-007 T-282..T-285).

The tiny canvas (conftest): `ask` (customer, external), `enter` (sales, $60/h), `pick`
(ops, $40/h), `bill` (sales, with ops time). One month of 20 working days, no warm-up,
8 clock hours per working day, 2 replications.

Today, per job: enter 0.5 h sales ($30), pick 1 h ops ($40), bill 0.2 h sales + 0.2 h ops
($20). $90 a job.

- Rep 1: three won jobs. Job j2 has a caught mistake at `pick` with 0.75 h ops rework ($30).
- Rep 2: two won jobs and one lost job (j3, stops after `enter`). Job j1 lets one mistake
  through at `bill` (escape cost $20).

`agents` moves `enter` to `order_agent` ($0.50 a run, $30 a month, 0.1 h sales review a run).
Same jobs, same luck (common random numbers), each lead time half a day shorter.

Every expected number in the tests is worked out by hand from these lines.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from process_canvas_helpers import tiny_canvas

from twinflow.process.canvas import Canvas, parse_canvas
from twinflow.process.overlay import Overlay, parse_overlay, scenario_canvas
from twinflow.process.records import JobRecord, OpRecord, RunFacts, ScenarioRun

HPD = 8.0  # clock hours per working day


def canvas() -> Canvas:
    raw = tiny_canvas()
    raw["economics"]["workdays_per_month"] = 20
    raw["economics"]["jobs_per_month"] = 3
    return parse_canvas(raw)


def overlay(base: Canvas | None = None) -> Overlay:
    raw: dict[str, Any] = {
        "replications": 2,
        "horizon_days": 20,
        "warmup_days": 0,
        "escape_cost": 20,
        "resources": {
            "order_agent": {
                "kind": "agent",
                "cost_per_run": 0.5,
                "platform_month": 30,
                "run_minutes": 3,
                "error_rate": 0.05,
                "review": "human_approves",
                "review_hours": 0.1,
                "review_lane": "sales",
            }
        },
        "scenarios": [
            {"id": "today"},
            {"id": "agents", "name": "Agent enters orders", "assign": {"enter": "order_agent"}},
        ],
    }
    return parse_overlay(raw, base or canvas())


def facts() -> RunFacts:
    return RunFacts(seed=7, replications=2, horizon_days=20, warmup_days=0, hours_per_day=HPD)


def op(rep: int, sid: str, job: str, step: str, **kw: Any) -> OpRecord:
    won = kw.pop("won", True)
    return OpRecord(replication=rep, scenario_id=sid, job_id=job, won=won, step_id=step, **kw)


def _job_ops(
    rep: int, sid: str, job: str, *, agent: bool, won: bool = True, stop_after_enter: bool = False
) -> list[OpRecord]:
    out = [
        op(rep, sid, job, "ask", part="outside", resource_kind="outside", wait_h=8, won=won),
    ]
    if agent:
        out += [
            op(
                rep,
                sid,
                job,
                "enter",
                part="main",
                resource_id="order_agent",
                resource_kind="agent",
                work_h=0.05,
                runs=1,
                won=won,
            ),
            op(
                rep,
                sid,
                job,
                "enter",
                part="review",
                resource_id="sales",
                resource_kind="staff",
                lane_id="sales",
                work_h=0.1,
                labor_h={"sales": 0.1},
                won=won,
            ),
        ]
    else:
        out.append(
            op(
                rep,
                sid,
                job,
                "enter",
                part="main",
                resource_id="sales",
                resource_kind="staff",
                lane_id="sales",
                queue_h=4,
                wait_h=8,
                work_h=0.5,
                labor_h={"sales": 0.5},
                won=won,
            )
        )
    if stop_after_enter:
        return out
    out += [
        op(
            rep,
            sid,
            job,
            "pick",
            part="main",
            resource_id="ops",
            resource_kind="staff",
            lane_id="ops",
            work_h=1,
            labor_h={"ops": 1},
        ),
        op(
            rep,
            sid,
            job,
            "bill",
            part="main",
            resource_id="sales",
            resource_kind="staff",
            lane_id="sales",
            work_h=0.2,
            labor_h={"sales": 0.2, "ops": 0.2},
        ),
    ]
    return out


def _rework(rep: int, sid: str) -> OpRecord:
    return op(
        rep,
        sid,
        "j2",
        "pick",
        part="rework",
        resource_id="ops",
        resource_kind="staff",
        lane_id="ops",
        work_h=0.75,
        labor_h={"ops": 0.75},
        errors_made=1,
        errors_caught=1,
    )


def _escape(rep: int, sid: str) -> OpRecord:
    return op(
        rep,
        sid,
        "j1",
        "bill",
        part="escape_fix",
        resource_id="sales",
        resource_kind="staff",
        lane_id="sales",
        errors_made=1,
        errors_escaped=1,
    )


LEADS = {1: {"j1": 2.0, "j2": 3.0, "j3": 4.0}, 2: {"j1": 2.5, "j2": 3.5}}
CHAIN = ("ask", "enter", "pick", "bill")


def records(
    sid: str, *, agent: bool, faster: float = 0.0
) -> tuple[list[OpRecord], list[JobRecord]]:
    ops: list[OpRecord] = []
    jobs: list[JobRecord] = []
    for rep in (1, 2):
        for job in ("j1", "j2", "j3"):
            lost = rep == 2 and job == "j3"
            ops += _job_ops(rep, sid, job, agent=agent, won=not lost, stop_after_enter=lost)
            arrived = {"j1": 0.0, "j2": 40.0, "j3": 80.0}[job]
            if lost:
                jobs.append(
                    JobRecord(rep, sid, job, arrived_h=arrived, finished_h=arrived + 10, won=False)
                )
                continue
            lead = LEADS[rep][job] - faster
            jobs.append(
                JobRecord(
                    rep,
                    sid,
                    job,
                    arrived_h=arrived,
                    finished_h=arrived + lead * HPD,
                    won=True,
                    lead_days=lead,
                    critical_path=CHAIN,
                )
            )
    ops.append(_rework(1, sid))
    ops.append(_escape(2, sid))
    return ops, jobs


def run(sid: str = "today", **overrides: Any) -> ScenarioRun:
    base = canvas()
    ov = overlay(base)
    scenario = ov.scenario(sid)
    agent = sid == "agents"
    ops, jobs = records(sid, agent=agent, faster=0.5 if agent else 0.0)
    assign: Mapping[str, str | None] = {
        "ask": None,
        "enter": "order_agent" if agent else "sales",
        "pick": "ops",
        "bill": "sales",
    }
    fields: dict[str, Any] = {
        "scenario": scenario,
        "canvas": scenario_canvas(base, scenario),
        "base_canvas": base,
        "overlay": ov,
        "assign": assign,
        "ops": tuple(ops),
        "jobs": tuple(jobs),
        "facts": facts(),
    }
    fields.update(overrides)
    return ScenarioRun(**fields)
