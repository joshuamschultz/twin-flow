"""Canvas + twin.yaml + scenario -> a plant model dict for the one DES engine (TF-007 COMP-170).

No new simulator (D-156). Each canvas step becomes a short chain of engine locations:

    entry (flow, joins) -> wait (latency) -> work block -> elapsed (latency)
        -> check (rework gate) -> done (flow) -> next steps

The work block depends on who does the step (`twin.yaml` assignments, `overlay.py`):

| kind | engine |
|---|---|
| staff, part_time | the resource's labor pool; a daily window of `available` x hours (D-167) |
| machine | an engine machine with `count` slots on its own hours, breakdowns from config |
| outsourced | in-house hand-off, then a no-limit wait for the turnaround; error tags |
| overseas | hand-off, then the team's pool on their own clock (D-165); questions go back |
| agent | `concurrency` slots, no operator; exceptions to a human copy; review catches tags |
| system | no operator, run seconds, error tags |

Waits are latency (D-164): a big pool on a Monday-to-Friday 24 h calendar, so days are
working days and queues come on top. `share` routes with `next` (exclusive branches, skips
D-163), joins wait for every branch that runs, `fpy x pca` rework is a gate, `with` hours
fork a helper on the other lane and join after. Lost quotes drop after the last
`per_quote` step. Draws are keyed by job (D-168). Every number comes from the canvas,
twin.yaml or `process-defaults.yaml` (`compile:` block).
"""

from __future__ import annotations

import itertools
import math
import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

from twinflow.process.canvas import Canvas, Range, Step
from twinflow.process.overlay import Overlay, resolve_assignments, scenario_canvas
from twinflow.process.resources import Machine, Overseas, PartTime, Resource, Staff
from twinflow.process.settings import load_defaults

HOUR = 3600.0
DAY = 86400.0
WEEK = 7 * DAY
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
LATENCY = "latency"
JOB = "job"
REQUEST = "request"
# Engine-only locations start with "@", which a canvas step id never has, so no step clashes.
ARRIVE = "@arrive"
LOST = "@lost"
WIN = "@win"
ERROR_TAG = "err:"
TIMEZONE = "UTC"  # every calendar shares one clock; offsets are hours, not zones


class CompileError(ValueError):
    """The canvas cannot become an engine model; `issues` says where in plain words."""

    def __init__(self, issues: Sequence[Mapping[str, str]]) -> None:
        self.issues = [dict(i) for i in issues]
        super().__init__("; ".join(f"{i.get('path', '$')}: {i['words']}" for i in self.issues))


@dataclass(frozen=True)
class CompileOptions:
    """How literal the model is. The defaults are a real run.

    `unlimited` drops every capacity and calendar (canvas days, D-164 check). `values`
    picks `sample` (triangular draws) or `likely` (the middle number). `branches="all"`
    takes every branch and joins them (the canvas critical path). `rework=False` turns the
    rework gates off.
    """

    unlimited: bool = False
    values: str = "sample"
    branches: str = "share"
    rework: bool = True


CHECK_OPTIONS = CompileOptions(unlimited=True, values="likely", branches="all", rework=False)


WORK_DAYS: tuple[int, ...] = (0, 1, 2, 3, 4)  # the default working week: Monday to Friday


@dataclass(frozen=True)
class CompileSettings:
    """The `compile:` block of process-defaults.yaml."""

    unlimited: int
    day_start_h: float
    vendor_day_start_h: float
    origin: date
    drain_days: float
    min_won_jobs: int = 30
    max_jobs: int = 300
    max_days: float = 1300.0
    workers: int = 0
    parallel_min_jobs: int = 150
    attention: str = "rolling_budget"
    attention_period_days: float = 20.0
    workdays: tuple[int, ...] = WORK_DAYS
    holidays: tuple[str, ...] = ()

    @classmethod
    def load(cls, project_dir: str | Path | None = None) -> CompileSettings:
        block = load_defaults(project_dir).get("compile") or {}
        try:
            workdays = tuple(int(d) for d in block.get("workdays") or WORK_DAYS)
            if any(d not in range(7) for d in workdays):
                raise ValueError("compile.workdays must be weekday numbers 0 to 6")
            return cls(
                unlimited=int(block["unlimited"]),
                day_start_h=_clock_hours(str(block["day_start"])),
                vendor_day_start_h=_clock_hours(str(block["vendor_day_start"])),
                origin=date.fromisoformat(str(block["origin"])),
                drain_days=float(block["drain_days"]),
                min_won_jobs=int(block["window"]["min_won_jobs"]),
                max_jobs=int(block["window"]["max_jobs"]),
                max_days=float(block["window"]["max_days"]),
                workers=int(block["workers"]),
                parallel_min_jobs=int(block["parallel_min_jobs"]),
                attention=_attention(block["attention"]["mode"], "compile.attention.mode"),
                attention_period_days=float(block["attention"]["period_days"]),
                workdays=workdays,
                holidays=tuple(str(d) for d in block.get("holidays") or ()),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"process-defaults.yaml compile block is not right: {exc}") from exc


ATTENTION_MODES = ("rolling_budget", "daily_window")


def _attention(value: Any, where: str) -> str:
    if value not in ATTENTION_MODES:
        raise ValueError(f"{where} must be one of {', '.join(ATTENTION_MODES)}, not {value!r}")
    return str(value)


def attention_mode(resource: Resource | None, settings: CompileSettings) -> str:
    """How a role's `available` share works (D-167 revised).

    - `rolling_budget` (default): `available` is a long-run share. People work at full speed
      within their day while a rolling budget of `available` x on-shift hours over
      `period_days` working days lasts; when it is used up, new work waits for it.
    - `daily_window`: `available` x hours a day is one block at the start of each day (the
      first D-167). A long step then spreads over many days.

    Set for all roles in process-defaults.yaml (`compile.attention.mode`), or per role in
    twin.yaml (`attention:` on the resource)."""
    own = resource.extra.get("attention") if resource is not None else None
    if own is None:
        return settings.attention
    return _attention(own, f"resources.{resource.id}.attention" if resource else "attention")


def _clock_hours(text: str) -> float:
    hours, _, minutes = text.partition(":")
    return int(hours) + int(minutes or 0) / 60


@dataclass(frozen=True)
class NodeInfo:
    """What one engine location means in process words (for records)."""

    step_id: str | None  # None for arrive, lost, and the win gate
    part: str  # an OpRecord part, or "flow" (no record)
    resource_id: str | None = None
    kind: str = "outside"
    lane_id: str | None = None
    skill: str | None = None  # labor pool skill; LATENCY for waits
    people: float = 1.0  # labor hours = labor seconds x people
    vendor_h: float = 0.0  # hours billed per firing (outsourced)
    vendor_jobs: float = 0.0
    runs: float = 0.0  # agent or system runs per firing
    error_tag: str | None = None  # defect tag set here
    rework_gate: bool = False  # a firing of this node is a mistake made and caught


@dataclass(frozen=True)
class CompiledProcess:
    """The engine model dict plus what each location means."""

    model: dict[str, Any]
    nodes: Mapping[str, NodeInfo]
    canvas: Canvas  # the scenario canvas (levers and economics applied)
    assign: Mapping[str, str | None]
    step_entry: Mapping[str, str]  # step id -> first location of the step
    step_work: Mapping[str, str]  # step id -> location where its main work waits (WIP)
    after: Mapping[str, tuple[str, ...]]  # step id -> steps before it (scenario canvas)
    win_gate: str | None  # location that drops lost quotes
    options: CompileOptions
    settings: CompileSettings
    origin: date
    hours_per_day: float  # canvas hours in one working day
    warnings: tuple[str, ...] = ()

    joins: Mapping[str, int] = field(default_factory=dict)  # step id -> branches it waits for

    def wip_tokens(self, step_id: str) -> list[str]:
        """Join locations a job already at `step_id` must also hold a token at: the inputs
        of a later join that come from branches the job is not on (it passed the fork)."""
        succ: dict[str, list[str]] = defaultdict(list)
        for sid, befores in self.after.items():
            for a in befores:
                succ[a].append(sid)
        reach, frontier = {step_id}, [step_id]
        while frontier:
            for nxt in succ.get(frontier.pop(), []):
                if nxt not in reach:
                    reach.add(nxt)
                    frontier.append(nxt)
        out: list[str] = []
        for sid, inputs in self.joins.items():
            if sid == step_id or sid not in reach:
                continue
            arriving = sum(1 for a in self.after[sid] if a in reach)
            out += [self.step_entry[sid]] * max(0, inputs - arriving)
        return out

    @property
    def end_steps(self) -> tuple[str, ...]:
        has_next = {a for befores in self.after.values() for a in befores}
        return tuple(s.id for s in self.canvas.steps if s.id not in has_next)


@dataclass
class _Node:
    name: str
    info: NodeInfo
    seconds: Range = Range(0.0, 0.0, 0.0)
    capacity: int | None = None
    machine: str | None = None
    edges: list[dict[str, Any]] = field(default_factory=list)  # `next` edges
    gate: dict[str, Any] | None = None  # quality_gate
    join: int | None = None
    defect: dict[str, Any] | None = None
    breakdown: dict[str, Any] | None = None
    consumes: str = JOB


class _Builder:
    def __init__(
        self,
        base: Canvas,
        overlay: Overlay,
        scenario_id: str,
        options: CompileOptions,
        error_rates: Mapping[str, float],
        settings: CompileSettings,
        calendar_exceptions: Mapping[str, Sequence[Mapping[str, Any]]],
        origin: date,
    ) -> None:
        scenario = overlay.scenario(scenario_id)
        self.canvas = scenario_canvas(base, scenario)
        assign, issues = resolve_assignments(base, overlay, scenario_id)
        errors = [i for i in issues if i.severity == "error"]
        if errors:
            raise CompileError([{"path": i.path, "words": i.message} for i in errors])
        self.assign = assign
        self.overlay = overlay
        self.options = options
        self.error_rates = dict(error_rates)
        self.settings = settings
        self.exceptions = calendar_exceptions
        self.origin = origin
        self.hpd = self.canvas.economics.hours_per_day
        self.big = settings.unlimited
        self.nodes: dict[str, _Node] = {}
        self.entry: dict[str, str] = {}
        self.work: dict[str, str] = {}
        self.exit: dict[str, str] = {}
        self.skills: dict[str, Resource | None] = {}  # pools to build: skill -> resource
        self.warnings: list[str] = []
        self.steps = {s.id: s for s in self.canvas.steps}

    # -- numbers ----------------------------------------------------------------------------

    def resource(self, rid: str | None) -> Resource | None:
        return self.overlay.resources.get(rid or "")

    def internal(self, lane_id: str | None) -> bool:
        if lane_id is None:
            return False
        if self.canvas.is_external(lane_id):
            return False
        return lane_id in self.overlay.resources

    def hours(self, value: Range, people: float = 1.0, speed: float = 1.0) -> Range:
        """Touch hours -> engine seconds. Real runs: hands-on seconds (calendars spread them).
        Unlimited runs: canvas working days (hours / hours_per_day)."""
        scale = DAY / self.hpd if self.options.unlimited else HOUR
        return value.scaled(scale / max(people, 1e-9) / speed)

    def days(self, value: Range) -> Range:
        return value.scaled(DAY)

    def add(self, name: str, info: NodeInfo, seconds: Range | None = None, **kw: Any) -> _Node:
        if name in self.nodes:
            raise CompileError([{"path": name, "words": f"Two engine steps are named {name}."}])
        node = _Node(name, info, seconds or Range(0.0, 0.0, 0.0), **kw)
        self.nodes[name] = node
        if info.skill is not None:
            self.skills.setdefault(info.skill, self.resource(info.skill))
        return node

    def flow(self, name: str, step_id: str | None) -> _Node:
        return self.add(name, NodeInfo(step_id, "flow"))

    def go(self, src: str, dst: str | None) -> None:
        self.nodes[src].edges.append({"to": dst})

    def latency(self, name: str, step: Step, part: str, value: Range, **info: Any) -> _Node:
        return self.add(
            name,
            NodeInfo(step.id, part, lane_id=step.lane, skill=LATENCY, **info),
            self.days(value),
        )

    def labor(
        self,
        name: str,
        step: Step,
        part: str,
        rid: str,
        hours: Range,
        *,
        people: float = 1.0,
        lane_id: str | None = None,
    ) -> _Node:
        """Work on an in-house pool (staff, part-time, overseas, machine) by resource id."""
        resource = self.resource(rid)
        kind = resource.kind if resource is not None else "staff"
        speed = float(getattr(resource, "speed_factor", 1.0) or 1.0)
        info = NodeInfo(
            step.id, part, rid, kind, lane_id or step.lane, skill=rid, people=max(people, 1.0)
        )
        node = self.add(name, info, self.hours(hours, people, speed))
        if isinstance(resource, Machine) and not self.options.unlimited:
            node.machine = f"machine:{rid}"
            node.capacity = int(resource.count)
            node.breakdown = _breakdown(resource)
            setup = float(resource.extra.get("setup_minutes", 0) or 0)
            if setup:
                node.seconds = Range(
                    node.seconds.low + setup * 60,
                    node.seconds.likely + setup * 60,
                    node.seconds.high + setup * 60,
                )
        return node

    def in_house(self, lane: str | None, fallback: str) -> str | None:
        """The resource that does in-house work for a lane: its own id when it is in-house."""
        for candidate in (lane, fallback):
            if candidate and self.internal(candidate):
                return candidate
        return None

    def error_rate(self, rid: str, default: float) -> float:
        return float(self.error_rates.get(rid, default))

    # -- one step ---------------------------------------------------------------------------

    def compile_step(self, step: Step) -> None:
        sid = step.id
        done = self.flow(f"{sid}.done", sid).name
        then = done
        q = step.rework_chance if self.options.rework else 0.0
        rid = self.assign.get(sid)
        resource = self.resource(rid)
        kind = resource.kind if resource is not None else "outside"
        q = self.rework_chance(step, rid, kind, q)
        if q > 0:
            then = self.rework(step, rid, q, then)
        if step.elapsed.high > 0:
            node = self.latency(f"{sid}.elapsed", step, "latency", step.elapsed)
            self.go(node.name, then)
            then = node.name
        first = self.work_block(step, rid, resource, then)
        then = first
        if step.wait.high > 0:
            node = self.latency(f"{sid}.wait", step, "latency", step.wait)
            self.go(node.name, then)
            then = node.name
        entry = self.flow(sid, sid)
        self.go(entry.name, then)
        self.entry[sid] = sid
        self.exit[sid] = done

    def rework_chance(self, step: Step, rid: str | None, kind: str, q: float) -> float:
        if q <= 0 or kind in ("agent", "system", "outsourced"):
            return 0.0  # helpers' own error rates replace the canvas rework (D-166)
        resource = self.resource(rid)
        if rid is not None and rid in self.error_rates:
            return min(self.error_rates[rid], 1.0)
        factor = float(getattr(resource, "error_factor", 1.0) or 1.0)
        return min(q * factor, 1.0)

    def rework(self, step: Step, rid: str | None, q: float, then: str) -> str:
        """A gate: pass goes on, fail waits `rework_wait` and redoes `rework` hours."""
        sid = step.id
        check = self.add(f"{sid}.check", NodeInfo(sid, "flow"))
        target = then
        doer = rid if rid is not None and self.resource(rid) is not None else None
        if doer is not None and step.rework.high > 0:
            work = self.labor(f"{sid}.rework", step, "rework", doer, step.rework)
            work = self.nodes[work.name]
            work.info = _with(work.info, rework_gate=True)
            self.go(work.name, then)
            target = work.name
        else:
            marker = self.add(f"{sid}.rework", NodeInfo(sid, "rework", rid, rework_gate=True))
            self.go(marker.name, then)
            target = marker.name
        if step.rework_wait.high > 0:
            wait = self.latency(f"{sid}.rework.wait", step, "latency", step.rework_wait)
            self.go(wait.name, target)
            target = wait.name
        check.gate = {"branches": [{"prob": 1 - q, "to": then}, {"prob": q, "to": target}]}
        return check.name

    def work_block(self, step: Step, rid: str | None, resource: Resource | None, then: str) -> str:
        """The step's work; returns its first location. `then` is where the job goes after."""
        sid = step.id
        if resource is None:
            if step.touch.high <= 0:
                return then
            node = self.latency(f"{sid}.work", step, "outside", step.touch.scaled(1 / self.hpd))
            self.go(node.name, then)
            self.work[sid] = node.name
            return node.name
        kind = resource.kind
        if rid is None:
            raise CompileError([{"path": sid, "words": f"Step {sid} has no one to do it."}])
        if kind in ("staff", "part_time", "machine"):
            node = self.labor(
                f"{sid}.work", step, "main", rid, self.touch(step), people=step.people
            )
            self.work[sid] = node.name
            node.edges.append({"to": then})
            return self.with_helpers(step, node.name, then)
        if kind == "outsourced":
            return self.outsourced(step, rid, resource, then)
        if kind == "overseas":
            return self.overseas(step, rid, resource, then)
        if kind == "agent":
            return self.agent(step, rid, resource, then)
        return self.system(step, rid, resource, then)

    def touch(self, step: Step) -> Range:
        extra = step.changeover.scaled(1 / max(step.batch, 1e-9))
        t = step.touch
        return Range(t.low + extra.low, t.likely + extra.likely, t.high + extra.high)

    def with_helpers(self, step: Step, work: str, then: str) -> str:
        """`with` hours: fork a helper on each other lane before the work, join after."""
        if not step.with_hours:
            return work
        sid = step.id
        fork = self.flow(f"{sid}.fork", sid)
        join = self.flow(f"{sid}.join", sid)
        join.join = 1 + len(step.with_hours)
        self.nodes[work].edges = [{"to": join.name}]
        self.work[sid] = fork.name  # open work restarts here so the join sees every part
        self.go(fork.name, work)
        for lane_id, hours in step.with_hours.items():
            doer = self.in_house(lane_id, "")
            name = f"{sid}.with.{lane_id}"
            if doer is None:
                helper = self.latency(name, step, "outside", hours.scaled(1 / self.hpd))
            else:
                helper = self.labor(name, step, "main", doer, hours, lane_id=lane_id)
            self.go(fork.name, helper.name)
            self.go(helper.name, join.name)
        self.go(join.name, then)
        return fork.name

    def handoff(self, step: Step, lane: str | None, hours: float, then: str) -> str:
        doer = self.in_house(lane, step.lane)
        if doer is None or hours <= 0:
            return then
        node = self.labor(f"{step.id}.handoff", step, "handoff", doer, Range.of(hours))
        self.go(node.name, then)
        return node.name

    def outsourced(self, step: Step, rid: str, r: Any, then: str) -> str:
        sid = step.id
        billed = self.pick(step.touch)
        node = self.add(
            f"{sid}.work",
            NodeInfo(
                sid,
                "outside",
                rid,
                "outsourced",
                step.lane,
                skill=LATENCY,
                vendor_h=billed if r.price_per_hour else 0.0,
                vendor_jobs=1.0 if r.price_per_job else 0.0,
                error_tag=_tag(sid),
            ),
            self.days(r.turnaround),
        )
        if r.capacity and not self.options.unlimited:
            node.machine, node.capacity = f"vendor:{rid}", int(r.capacity)
        node.defect = {"rate": self.error_rate(rid, r.error_rate), "tag": _tag(sid)}
        self.work[sid] = node.name
        self.go(node.name, then)
        return self.handoff(step, r.handoff_lane, r.handoff_hours, node.name)

    def overseas(self, step: Step, rid: str, r: Any, then: str) -> str:
        sid = step.id
        work = self.labor(f"{sid}.work", step, "main", rid, self.touch(step), people=step.people)
        self.work[sid] = work.name
        after = then
        asker = self.in_house(r.handoff_lane, step.lane)
        if r.question_rate > 0 and asker is not None:
            answer = self.labor(
                f"{sid}.question", step, "handoff", asker, Range.of(r.handoff_hours)
            )
            back = self.labor(f"{sid}.answer", step, "handoff", rid, Range.of(0.0))
            self.go(answer.name, back.name)
            self.go(back.name, then)
            work.edges.append({"to": answer.name, "prob": r.question_rate, "else": then})
        else:
            work.edges.append({"to": after})
        return self.handoff(step, r.handoff_lane, r.handoff_hours, work.name)

    def agent(self, step: Step, rid: str, r: Any, then: str) -> str:
        sid = step.id
        run = self.add(
            f"{sid}.work",
            NodeInfo(sid, "main", rid, "agent", step.lane, runs=1.0),
            r.run_minutes.scaled(60.0),
        )
        run.machine = f"agent:{rid}"
        run.capacity = self.big if self.options.unlimited else int(r.concurrency)
        self.work[sid] = run.name
        human = self.in_house(r.exception_lane, step.lane)
        ok = self.add(f"{sid}.result", NodeInfo(sid, "flow", rid, "agent", error_tag=_tag(sid)))
        ok.defect = {"rate": self.error_rate(rid, r.error_rate), "tag": _tag(sid)}
        if human is not None and r.exception_rate > 0:
            exc = self.labor(f"{sid}.exception", step, "exception", human, self.touch(step))
            self.go(exc.name, then)
            run.edges.append({"to": exc.name, "prob": r.exception_rate, "else": ok.name})
        else:
            self.go(run.name, ok.name)
        reviewer = self.in_house(r.review_lane, step.lane)
        if r.review == "none" or reviewer is None:
            self.go(ok.name, then)
            return run.name
        hours = r.review_hours or self.touch(step).scaled(r.review_touch_share)
        review = self.labor(f"{sid}.review", step, "review", reviewer, hours)
        fixer = self.in_house(r.exception_lane, reviewer) or reviewer
        fix = self.labor(f"{sid}.fix", step, "rework", fixer, self.touch(step))
        self.go(fix.name, then)
        review.gate = {
            "branches": [{"prob": 1.0, "to": then}],
            "detect": {"tags": [_tag(sid)], "catch_rate": r.catch_rate, "route": fix.name},
        }
        if r.review == "sample":
            ok.edges.append({"to": review.name, "prob": r.sample_rate, "else": then})
        else:
            self.go(ok.name, review.name)
        return run.name

    def system(self, step: Step, rid: str, r: Any, then: str) -> str:
        sid = step.id
        node = self.add(
            f"{sid}.work",
            NodeInfo(sid, "main", rid, "system", step.lane, runs=1.0, error_tag=_tag(sid)),
            r.run_seconds,
        )
        node.defect = {"rate": self.error_rate(rid, r.error_rate), "tag": _tag(sid)}
        self.work[sid] = node.name
        self.go(node.name, then)
        return node.name

    def pick(self, value: Range) -> float:
        return value.likely if self.options.values == "likely" else value.mean

    # -- the graph --------------------------------------------------------------------------

    def compile(self) -> None:
        for step in self.canvas.steps:
            self.compile_step(step)
        self.wire()
        self.mark_joins()

    def successors(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = defaultdict(list)
        for s in self.canvas.steps:
            for a in s.after:
                out[a].append(s.id)
        return out

    def last_quote_step(self) -> str | None:
        win = self.canvas.economics.win_rate
        if win is None or win >= 1:
            return None
        quotes = [s.id for s in self.canvas.steps if s.per_quote]
        return quotes[-1] if quotes else None

    def shares(self, succ: Sequence[str]) -> list[float]:
        out = []
        for t in succ:
            share = self.steps[t].share
            out.append(1.0 if share is None else float(share))
        return out

    def exclusive(self, succ: Sequence[str]) -> bool:
        if self.options.branches == "all" or len(succ) < 2:
            return False
        return abs(sum(self.shares(succ)) - 1.0) < 1e-6

    def wire(self) -> None:
        succ_map = self.successors()
        last_quote = self.last_quote_step()
        self.win_gate: str | None = None
        self.choice: dict[str, list[str]] = {}  # router step -> branch steps
        self.skips: dict[str, str] = {}  # skipped step -> where the job goes instead
        for sid in self.steps:
            exit_node = self.nodes[self.exit[sid]]
            succ = succ_map.get(sid, [])
            src = exit_node
            if sid == last_quote and succ:
                gate = self.add(WIN, NodeInfo(None, "flow"))
                self.add(LOST, NodeInfo(None, "flow"))  # a lost quote ends here
                win = float(self.canvas.economics.win_rate or 1.0)
                self.go(exit_node.name, gate.name)
                gate.gate = {"branches": [{"prob": win, "to": None}, {"prob": 1 - win, "to": LOST}]}
                self.win_gate = gate.name
                src = gate
            if not succ:
                continue
            if self.exclusive(succ):
                self.choice[sid] = list(succ)
                branches = [
                    {"prob": share, "to": self.entry[t]}
                    for share, t in zip(self.shares(succ), succ, strict=True)
                ]
                if src.gate is not None:  # the win gate: winners go on to a chooser
                    chooser = self.add(f"{sid}.choose", NodeInfo(sid, "flow"))
                    src.gate["branches"][0]["to"] = chooser.name
                    src = chooser
                src.gate = {"branches": _round_probs(branches)}
                continue
            if src.gate is not None:
                fan = self.add(f"{sid}.fan", NodeInfo(sid, "flow"))
                src.gate["branches"][0]["to"] = fan.name
                src = fan
            for t in succ:
                src.edges.append(self.edge(sid, t))
        arrive = self.add(ARRIVE, NodeInfo(None, "flow"), consumes=REQUEST)
        for s in self.canvas.steps:
            if not s.after:
                share = self.shares([s.id])[0]
                if share < 1 and self.options.branches != "all":
                    target = self.skip_target(s.id)  # a first step that runs by chance
                    arrive.edges.append({"to": self.entry[s.id], "prob": share, "else": target})
                else:
                    arrive.edges.append({"to": self.entry[s.id]})
        if not arrive.edges:
            raise CompileError([{"path": "$.steps", "words": "No step starts the process."}])

    def edge(self, sid: str, t: str) -> dict[str, Any]:
        """The edge from step `sid` to step `t`: always, or by chance for an independent skip
        (D-163). A skipped step also skips the steps that follow it with the same share."""
        share = self.shares([t])[0]
        follows = self.steps[sid].share == self.steps[t].share
        if share < 1 and self.options.branches != "all" and not follows:
            return {"to": self.entry[t], "prob": share, "else": self.skip_target(t)}
        return {"to": self.entry[t]}

    def skip_region(self, t: str) -> list[str]:
        """`t` and the steps that run only after it with the same share (its followers)."""
        succ_map = self.successors()
        region = [t]
        frontier = [t]
        while frontier:
            x = frontier.pop()
            for u in succ_map.get(x, []):
                step = self.steps[u]
                if u in region or step.share != self.steps[t].share:
                    continue
                if all(a in region for a in step.after):
                    region.append(u)
                    frontier.append(u)
        return region

    def skip_target(self, t: str) -> str:
        """Where a job goes when step `t` is skipped: past `t` and its followers, to every
        step the region would have fed, so joins get the same number of inputs."""
        if t in self.skips:
            return self.skips[t]
        region = self.skip_region(t)
        if len(region) == 1:
            self.skips[t] = self.exit[t]
            return self.exit[t]
        succ_map = self.successors()
        outside = [(x, y) for x in region for y in succ_map.get(x, []) if y not in region]
        if not outside:
            ends = [x for x in region if not succ_map.get(x)]
            self.skips[t] = self.exit[ends[0] if ends else t]
            return self.skips[t]
        ghost = self.add(f"{t}.@skip", NodeInfo(None, "flow"))
        self.skips[t] = ghost.name
        for x, y in outside:
            ghost.edges.append(self.edge(x, y))
        return ghost.name

    def conditions(self) -> dict[str, frozenset[tuple[str, str]]]:
        """For each step, the exclusive choices that must go its way for it to run."""
        out: dict[str, frozenset[tuple[str, str]]] = {}
        order = list(self.canvas.steps)
        for step in order:
            if not step.after:
                out[step.id] = frozenset()
                continue
            parts = []
            for a in step.after:
                cond = out.get(a, frozenset())
                if a in self.choice:
                    cond = cond | {(a, step.id)}
                parts.append(cond)
            common = frozenset.intersection(*parts) if parts else frozenset()
            out[step.id] = common if len(set(parts)) > 1 else parts[0]
        return out

    def join_inputs(self, step: Step, cond: Mapping[str, frozenset[tuple[str, str]]]) -> int:
        """How many branches reach a step for one job: the same for every way the choices
        go, or 1 with a warning when it is not."""
        conds = []
        for a in step.after:
            c = cond.get(a, frozenset())
            if a in self.choice:
                c = c | {(a, step.id)}
            conds.append(c)
        routers = sorted({r for c in conds for r, _ in c})
        if not routers:
            return len(conds)
        options = [self.choice.get(r, []) for r in routers]
        counts = set()
        for combo in itertools.product(*options):
            picked = set(zip(routers, combo, strict=True))
            counts.add(sum(1 for c in conds if c <= picked))
        if len(counts) == 1:
            return counts.pop()
        self.warnings.append(
            f"Step {step.id} waits for steps that do not always run; it starts on the first."
        )
        return 1

    def mark_joins(self) -> None:
        cond = self.conditions()
        for step in self.canvas.steps:
            if len(step.after) < 2:
                continue
            inputs = self.join_inputs(step, cond)
            if inputs >= 2:
                self.nodes[self.entry[step.id]].join = inputs

    # -- emit --------------------------------------------------------------------------------

    def time_model(self, seconds: Range) -> dict[str, Any]:
        if self.options.values == "likely" or seconds.high <= seconds.low:
            return {"kind": "batch_hold", "seconds": round(seconds.likely, 6)}
        return {
            "kind": "distribution",
            "dist": "triangular",
            "low": seconds.low,
            "mode": seconds.likely,
            "high": seconds.high,
        }

    def location(self, node: _Node) -> dict[str, Any]:
        loc: dict[str, Any] = {
            "name": node.name,
            "consumes": [{"thing": node.consumes, "qty": 1, "uom": JOB}],
            "emits": [{"thing": JOB, "qty": 1, "uom": JOB}],
            "setup_key": JOB,
            "time_model": self.time_model(node.seconds),
            "machine": node.machine or f"m:{node.name}",
            "capacity": node.capacity or self.big,
            "labor_skill": node.info.skill,
            "shift_crossing": "pause",
        }
        if node.gate is not None:
            if node.edges:
                raise CompileError(
                    [{"path": node.name, "words": "An engine step has a gate and edges."}]
                )
            loc["quality_gate"] = node.gate
        elif node.edges:
            loc["next"] = [dict(e) for e in node.edges]
        if node.join:
            loc["join"] = {"inputs": node.join}
        if node.defect and node.defect["rate"] > 0:
            loc["defect"] = dict(node.defect)
        if node.breakdown:
            loc["breakdown"] = node.breakdown
        return loc

    def pools(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for skill in sorted(self.skills):
            pool: dict[str, Any] = {"name": f"pool:{skill}", "skills": [skill]}
            resource = self.skills[skill]
            if self.options.unlimited:
                pool["headcount"] = self.big
            elif skill == LATENCY:
                pool["headcount"] = self.big
                pool["calendar"] = self.calendar(_weekday_windows(0.0, 24.0), skill)
            else:
                heads, windows = self.windows(resource)
                pool["headcount"] = heads
                pool["calendar"] = self.calendar(windows, skill)
                budget = self.budget(resource)
                if budget is not None:
                    pool["budget"] = budget
            out.append(pool)
        return out

    def windows(self, r: Resource | None) -> tuple[int, list[tuple[int, float, float]]]:
        """Heads and weekly (day, start hour, end hour) windows of an in-house pool."""
        start = self.settings.day_start_h
        if r is None:
            return 1, _weekday_windows(start, start + 8.0)
        if isinstance(r, Machine):
            per_day = r.hours_per_week / 5 * r.available
            return self.big, _weekday_windows(start, start + per_day)
        heads = max(1, round(float(getattr(r, "people", 1.0))))
        share = self.window_share(r)
        if isinstance(r, PartTime):
            per_day = r.hours_per_week / r.days_per_week * share
            return heads, _weekday_windows(start, start + per_day, days=r.days_per_week)
        if isinstance(r, Overseas):
            per_day = r.hours_per_week / 5
            vendor_start = self.settings.vendor_day_start_h - r.tz_offset_hours
            return heads, _shifted_windows(vendor_start, per_day)
        hours = float(getattr(r, "hours_per_week", 40.0))
        per_day = hours / 5 * share
        return heads, _weekday_windows(start, start + per_day)

    def window_share(self, r: Resource) -> float:
        """The share of the day the calendar window shows: `available` for a daily window,
        the whole day for a rolling budget (the budget holds the share)."""
        if isinstance(r, Staff | PartTime) and attention_mode(r, self.settings) == "daily_window":
            return float(r.available)
        if isinstance(r, Staff | PartTime):
            return 1.0
        return float(getattr(r, "available", 1.0))

    def budget(self, r: Resource | None) -> dict[str, float] | None:
        """A rolling budget for a staff or part-time pool with `available` under 1."""
        if not isinstance(r, Staff | PartTime) or r.available >= 1:
            return None
        if attention_mode(r, self.settings) != "rolling_budget":
            return None
        days = r.days_per_week if isinstance(r, PartTime) else 5
        per_day = r.hours_per_week / days
        period = self.settings.attention_period_days * per_day * HOUR
        return {"share": float(r.available), "period": period}

    def calendar(self, windows: list[tuple[int, float, float]], skill: str) -> dict[str, Any]:
        weekly = [
            {"days": [WEEKDAYS[d]], "start": _clock(a), "end": _clock(b % 24)}
            for d, a, b in windows
            if b > a
        ]
        cal: dict[str, Any] = {
            "timezone": TIMEZONE,
            "origin": datetime(self.origin.year, self.origin.month, self.origin.day).isoformat()
            + "+00:00",
            "weekly": weekly,
        }
        extra = self.exceptions.get(skill)
        if extra:
            cal["exceptions"] = [dict(e) for e in extra]
        return cal

    def to_model(self) -> dict[str, Any]:
        machines: dict[str, dict[str, Any]] = {}
        for node in self.nodes.values():
            name = node.machine or f"m:{node.name}"
            machines.setdefault(name, {"name": name})
        model: dict[str, Any] = {
            "defaults": {"draws": "keyed"},
            "stocks": [],
            "part_types": [
                {"name": REQUEST, "uom": JOB, "attributes": {}},
                {"name": JOB, "uom": JOB, "attributes": {}},
            ],
            "machines": list(machines.values()),
            "labor": {"pools": self.pools()},
            "locations": [self.location(n) for n in self.nodes.values()],
            "routing": [{"part": JOB, "steps": [ARRIVE]}],
            "processes": [],
            "bom": [],
        }
        return model


def _with(info: NodeInfo, **changes: Any) -> NodeInfo:
    from dataclasses import replace

    return replace(info, **changes)


def _tag(step_id: str) -> str:
    return f"{ERROR_TAG}{step_id}"


def _round_probs(branches: list[dict[str, Any]]) -> list[dict[str, Any]]:
    total = sum(b["prob"] for b in branches)
    out = [{**b, "prob": round(b["prob"] / total, 12)} for b in branches]
    out[-1]["prob"] = round(1.0 - sum(b["prob"] for b in out[:-1]), 12)
    return out


def _breakdown(r: Resource) -> dict[str, Any] | None:
    mtbf = r.extra.get("mtbf_hours")
    repair = r.extra.get("repair_hours")
    if not isinstance(mtbf, int | float) or not isinstance(repair, int | float) or mtbf <= 0:
        return None
    return {
        "mtbf": float(mtbf) * HOUR,
        "mttr": {"dist": "exponential", "mean": float(repair) * HOUR},
    }


def _clock(hours: float) -> str:
    minutes = round(hours * 60) % (24 * 60)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _weekday_windows(start: float, end: float, *, days: int = 5) -> list[tuple[int, float, float]]:
    """(day, start, end) windows Monday on. A 24 h day is two halves (the engine refuses
    a window that ends where it starts)."""
    out: list[tuple[int, float, float]] = []
    for d in range(days):
        if end - start >= 24:
            out += [(d, 0.0, 12.0), (d, 12.0, 24.0)]
        elif end > start:
            out.append((d, start, min(end, 24.0)))
    return out


def _shifted_windows(start: float, length: float) -> list[tuple[int, float, float]]:
    """Five working days of `length` hours starting at `start` (in-house hours, may be
    negative or past 24: the team's day falls on our evening or night), split at midnight."""
    out: list[tuple[int, float, float]] = []
    for d in range(5):
        a = d * 24 + start
        b = a + min(length, 24.0)
        while a < b - 1e-9:
            day = math.floor(a / 24)
            cut = min(b, (day + 1) * 24)
            out.append(((day % 7), a - day * 24, cut - day * 24))
            a = cut
    return out


def compile_process(
    canvas: Canvas,
    overlay: Overlay,
    scenario_id: str = "today",
    *,
    options: CompileOptions | None = None,
    error_rates: Mapping[str, float] | None = None,
    project_dir: str | Path | None = None,
    calendar_exceptions: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
    origin: date | None = None,
) -> CompiledProcess:
    """The engine model for one scenario. `error_rates` (resource id -> rate) override the
    helpers' error rates (break-even). `calendar_exceptions` (pool skill -> engine calendar
    exceptions) come from a state file: who is out, what is down. Config is never changed."""
    settings = CompileSettings.load(project_dir)
    builder = _Builder(
        canvas,
        overlay,
        scenario_id,
        options or CompileOptions(),
        error_rates or {},
        settings,
        calendar_exceptions or {},
        origin or settings.origin,
    )
    builder.compile()
    model = builder.to_model()
    return CompiledProcess(
        model=model,
        nodes={name: node.info for name, node in builder.nodes.items()},
        canvas=builder.canvas,
        assign=builder.assign,
        step_entry=dict(builder.entry),
        step_work={**builder.entry, **builder.work},
        joins={
            sid: int(builder.nodes[name].join or 0)
            for sid, name in builder.entry.items()
            if builder.nodes[name].join
        },
        after={s.id: tuple(s.after) for s in builder.canvas.steps},
        win_gate=builder.win_gate,
        options=builder.options,
        settings=settings,
        origin=builder.origin,
        hours_per_day=builder.hpd,
        warnings=tuple(builder.warnings),
    )


def set_engine_path(model: dict[str, Any], path: str, value: Any) -> None:
    """Set `locations[name].field` (or `labor.pools[name].field`) in a model dict."""
    m = re.match(r"^(?P<group>[a-z_.]+)\[(?P<id>[^\]]+)\]\.(?P<field>[a-z_]+)$", path)
    if m is None:
        raise ValueError(f"{path} is not an engine path")
    node: Any = model
    for key in m["group"].split("."):
        node = node[key]
    for entry in node:
        if entry.get("name") == m["id"]:
            entry[m["field"]] = value
            return
    raise ValueError(f'The model has no {m["group"]} named "{m["id"]}".')
