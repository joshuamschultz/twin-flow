"""Spike (TF-007 T-276): compile a process canvas onto the plant DES and run it.

Throwaway quality. Proves whether a canvas `process.json` can become a normal
twinflow plant model dict (locations, labor pools, stocks, quality gates) and run on
`twinflow.plan.driver.RunDriver` with no engine change. Staff lanes only; levers ignored.

Run:  uv run python scripts/spike_process_compile.py [canvas.json]

Three runs:
  check-a  unlimited capacity, likely values, no variance, every branch taken (AND fork
           and join), rework off. Must equal the canvas critical path with fpy = 1.
  check-b  same, but the rework gates are live. Compared with the canvas expected-value
           lead time (which adds q x rework_wait to each step).
  real     lane calendars (available x hours a day), triangular times, Poisson arrivals at
           volume / win rate, share as an exclusive branch, rework gates, lost quotes drop.
"""

from __future__ import annotations

import json
import sys
import tempfile
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, time
from pathlib import Path

import numpy as np
import polars as pl
import yaml

from twinflow.model import load_model
from twinflow.plan.driver import RunDriver
from twinflow.plan.loader import WorkOrder
from twinflow.primitives.calendar import CalendarConfig, WorkingCalendar, WorkingInterval

DAY = 86400.0
HOUR = 3600.0
BIG = 500  # "unlimited" capacity / headcount
EPS = 1e-6  # seconds for a zero-time node
WEEKDAYS = ["mon", "tue", "wed", "thu", "fri"]
ORIGIN = "2026-01-05T00:00:00-06:00"  # a Monday
TZ = "America/Chicago"
FIXTURE = Path(__file__).resolve().parents[1] / "tests/process/fixtures/blanket-orders.json"


# -- canvas helpers -------------------------------------------------------------------------


def pick(value, mode: str = "likely") -> float:
    """A canvas range `[low, likely, high]` or a single number, at one point (or the
    triangular mean)."""
    if value is None:
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    if mode == "mean":
        return sum(float(x) for x in value) / 3
    return float(value[{"low": 0, "likely": 1, "high": 2}[mode]])


def tri(value) -> tuple[float, float, float]:
    if value is None:
        return (0.0, 0.0, 0.0)
    if isinstance(value, (int, float)):
        return (float(value),) * 3
    low, likely, high = (float(x) for x in value)
    return (low, likely, high)


def canvas_lead_time(canvas: dict, *, ignore_rework: bool = False, mode: str = "likely") -> float:
    """The canvas math (process.js `compute`, likely values): critical path in working days."""
    hpd = canvas["economics"].get("hours_per_day", 8)
    finish: dict[str, float] = {}
    steps = {s["id"]: s for s in canvas["steps"]}

    def ef(step_id: str) -> float:
        if step_id in finish:
            return finish[step_id]
        s = steps[step_id]
        q = 0.0 if ignore_rework else 1 - s.get("fpy", 1) * s.get("pca", 1)
        work_h = pick(s.get("touch"), mode) + q * pick(s.get("rework"), mode)
        work_h += pick(s.get("changeover"), mode) / s.get("batch", 1)
        dur = (
            pick(s.get("wait"), mode)
            + q * pick(s.get("rework_wait"), mode)
            + pick(s.get("elapsed"), mode)
        )
        dur += work_h / s.get("people", 1) / hpd
        start = max((ef(a) for a in s["after"]), default=0.0)
        finish[step_id] = start + dur
        return finish[step_id]

    return max(ef(s) for s in steps)


# -- model builder --------------------------------------------------------------------------


@dataclass
class Node:
    """One engine Location in the making."""

    name: str
    pool: str  # labor skill: a lane id, "latency" or "flow"
    seconds: tuple[float, float, float] = (0.0, 0.0, 0.0)
    input_thing: str | None = None
    succ: list[str] = field(default_factory=list)  # AND successors
    router: list[tuple[float, str | None]] | None = None  # (prob, target or None = drop)
    join_with: str | None = None  # AND join: second input arrives through a stock
    or_join: bool = False  # any one input lets it fire (rework merge, exclusive branches)


@dataclass
class Options:
    unlimited: bool
    deterministic: bool
    and_branches: bool  # share ignored: every branch taken, joins wait for all
    rework: bool
    hpd: float = 8.0


class Builder:
    def __init__(self, canvas: dict, opt: Options) -> None:
        self.canvas = canvas
        self.opt = opt
        self.nodes: dict[str, Node] = {}
        self.lanes = {lane["id"]: lane for lane in canvas["lanes"]}
        self.steps = {s["id"]: s for s in canvas["steps"]}
        self.entry: dict[str, str] = {}  # step id -> first node
        self.exit: dict[str, str] = {}  # step id -> last node

    # -- nodes

    def add(self, name: str, pool: str, seconds=(0.0, 0.0, 0.0)) -> Node:
        node = Node(name, pool, tuple(seconds))
        self.nodes[name] = node
        return node

    def internal(self, lane_id: str) -> bool:
        lane = self.lanes.get(lane_id, {})
        return not lane.get("external", False)

    def days(self, value) -> tuple[float, float, float]:
        return tuple(x * DAY for x in tri(value))

    def work_seconds(self, hours, lane_id: str, people: float = 1) -> tuple[float, float, float]:
        """Touch hours to engine seconds. Real mode: labor seconds (the calendar spreads
        them over days). Check mode and external lanes: canvas working days (h / hpd)."""
        low, likely, high = (h / people for h in tri(hours))
        if self.internal(lane_id) and not self.opt.unlimited:
            return (low * HOUR, likely * HOUR, high * HOUR)
        scale = DAY / self.opt.hpd
        return (low * scale, likely * scale, high * scale)

    def chain(self, names: list[str]) -> None:
        for a, b in zip(names, names[1:], strict=False):
            self.nodes[a].succ.append(b)

    # -- compile

    def compile_step(self, s: dict) -> None:
        sid, lane = s["id"], s["lane"]
        pool = lane if self.internal(lane) else "latency"
        names: list[str] = [self.add(f"{sid}", "flow").name]  # entry (zero time)
        if pick(s.get("wait")) > 0:
            names.append(self.add(f"{sid}.wait", "latency", self.days(s["wait"])).name)
        touch = tri(s.get("touch"))
        if touch[2] > 0 or self.internal(lane):
            work = self.add(
                f"{sid}.work", pool, self.work_seconds(s.get("touch"), lane, s.get("people", 1))
            )
            names.append(work.name)
            for other_lane, hours in (s.get("with") or {}).items():
                # `with` hours: a parallel location on the other lane, joined after
                other_pool = other_lane if self.internal(other_lane) else "latency"
                helper = self.add(
                    f"{sid}.with.{other_lane}", other_pool, self.work_seconds(hours, other_lane)
                )
                join = self.add(f"{sid}.join.{other_lane}", "flow")
                self.nodes[names[-2]].succ.append(helper.name)  # fork before the work
                helper.succ.append(join.name)
                join.join_with = helper.name
                names.append(join.name)
        if pick(s.get("elapsed")) > 0:
            names.append(self.add(f"{sid}.elapsed", "latency", self.days(s["elapsed"])).name)
        q = 1 - s.get("fpy", 1) * s.get("pca", 1)
        exit_name = f"{sid}.done"
        if self.opt.rework and q > 0:
            # quality gate: pass goes on, fail waits rework_wait, reworks on the lane, goes on
            gate = self.nodes[names[-1]]
            rw_wait = self.add(f"{sid}.rework.wait", "latency", self.days(s.get("rework_wait")))
            rw_work = self.add(f"{sid}.rework.work", pool, self.work_seconds(s.get("rework"), lane))
            gate.router = [(1 - q, exit_name), (q, rw_wait.name)]
            rw_wait.succ.append(rw_work.name)
            rw_work.succ.append(exit_name)
            self.chain(names)
            self.add(exit_name, "flow").or_join = True
        else:
            names.append(self.add(exit_name, "flow").name)
            self.chain(names)
        self.entry[sid], self.exit[sid] = sid, exit_name

    def compile(self) -> dict:
        for s in self.canvas["steps"]:
            self.compile_step(s)
        win_rate = self.canvas["economics"].get("win_rate") or 1.0
        last_quote = self.last_per_quote_step()
        successors: dict[str, list[str]] = defaultdict(list)
        for s in self.canvas["steps"]:
            for a in s["after"]:
                successors[a].append(s["id"])

        for sid, succ in successors.items():
            exit_node = self.nodes[self.exit[sid]]
            shares = [self.steps[t].get("share", 1.0) for t in succ]
            exclusive = (
                not self.opt.and_branches and len(succ) > 1 and abs(sum(shares) - 1.0) < 1e-6
            )
            if sid == last_quote and win_rate < 1:
                # lost quotes stop here: a router with a drop branch
                if len(succ) != 1:
                    raise NotImplementedError("spike: one successor after the last per_quote step")
                exit_node.router = [(win_rate, self.entry[succ[0]]), (1 - win_rate, None)]
            elif exclusive:
                exit_node.router = [(sh, self.entry[t]) for sh, t in zip(shares, succ, strict=True)]
            else:
                for t in succ:
                    share = self.steps[t].get("share", 1.0)
                    correlated = any(self.steps[p].get("share", 1.0) == share for p in [sid])
                    if share < 1 and not self.opt.and_branches and not correlated:
                        raise NotImplementedError("spike: independent skip routers not built")
                    exit_node.succ.append(self.entry[t])

        roots = [s["id"] for s in self.canvas["steps"] if not s["after"]]
        arrive = self.add("arrive", "flow")
        arrive.succ.extend(self.entry[r] for r in roots)
        self.mark_joins()
        return self.to_model()

    def last_per_quote_step(self) -> str | None:
        quote_steps = [s["id"] for s in self.canvas["steps"] if s.get("per_quote")]
        return quote_steps[-1] if quote_steps else None

    def mark_joins(self) -> None:
        """A node with 2 AND predecessors becomes a join: one input in the queue, the
        other pulled from a stock (`material`). OR joins (exclusive branches) need none."""
        preds: dict[str, list[str]] = defaultdict(list)
        for node in self.nodes.values():
            for t in node.succ:
                preds[t].append(node.name)
        for name, ps in preds.items():
            node = self.nodes[name]
            if node.join_with is not None or node.or_join:
                continue
            if len(ps) == 2 and self.opt.and_branches:
                node.join_with = ps[1]
            elif len(ps) > 2:
                raise NotImplementedError(f"spike: {name} has {len(ps)} AND inputs")

    # -- emit the model dict

    def thing_in(self, name: str) -> str:
        return f"in:{name}"

    def to_model(self) -> dict:
        part_types: set[str] = {"request"}
        stocks: list[dict] = []
        locations: list[dict] = []
        routing: list[dict] = []
        consumes: dict[str, str] = {}
        emits: dict[str, list[str]] = defaultdict(list)
        output_stocks: dict[str, dict[str, str]] = defaultdict(dict)
        gates: dict[str, dict] = {}
        material: dict[str, dict] = {}

        # every node consumes one queue thing
        for node in self.nodes.values():
            consumes[node.name] = "request" if node.name == "arrive" else self.thing_in(node.name)
        # routers: emit one gated thing; branch targets must consume it, so router
        # targets get a pass-through node that consumes the router's thing
        for node in list(self.nodes.values()):
            if node.router is None:
                continue
            gated = f"out:{node.name}"
            emits[node.name].append(gated)
            branches = []
            for prob, target in node.router:
                if target is None:
                    branches.append({"prob": round(prob, 12), "to": None})
                    continue
                via = self.add(f"{node.name}>{target}", "flow")
                via.succ.append(target)
                consumes[via.name] = gated
                branches.append({"prob": round(prob, 12), "to": via.name})
            gates[node.name] = {"thing": gated, "branches": branches}
        # AND edges
        for node in list(self.nodes.values()):
            for target in node.succ:
                tnode = self.nodes[target]
                if tnode.join_with == node.name:
                    stock = f"join:{target}"
                    part_types.add(stock)
                    stocks.append({"name": stock, "uom": "job", "initial": 0})
                    emits[node.name].append(stock)
                    output_stocks[node.name][stock] = stock
                    material[target] = {"stock": stock, "qty": 1, "uom": "job"}
                    continue
                thing = self.thing_in(target)
                emits[node.name].append(thing)
                if node.name not in gates:
                    gates[node.name] = {"thing": thing, "branches": [{"prob": 1.0, "to": target}]}
                else:
                    # a fork's second edge: a 2-step routing entry wires it
                    routing.append(
                        {"part": f"edge:{node.name}>{target}", "steps": [node.name, target]}
                    )
                    emits[target].append(f"edge:{node.name}>{target}")
        for name in self.nodes:
            if not emits[name]:
                emits[name].append(f"done:{name}")  # terminal sink
        for name in self.nodes:
            part_types.add(consumes[name])
            part_types.update(emits[name])

        for name, node in self.nodes.items():
            low, likely, high = node.seconds
            if self.opt.deterministic or high <= low:
                # the validator refuses 0 s; a zero-time pass-through gets one microsecond
                time_model = {"kind": "batch_hold", "seconds": max(likely, EPS)}
            else:
                time_model = {
                    "kind": "distribution",
                    "dist": "triangular",
                    "low": low,
                    "mode": likely,
                    "high": high,
                }
            loc = {
                "name": name,
                "consumes": [{"thing": consumes[name], "qty": 1, "uom": "job"}],
                "emits": [{"thing": t, "qty": 1, "uom": "job"} for t in emits[name]],
                "setup_key": "job",
                "time_model": time_model,
                "machine": f"m:{name}",
                "capacity": BIG,
                "labor_skill": node.pool,
                "shift_crossing": "pause",
            }
            if name in gates:
                loc["quality_gate"] = gates[name]
            if name in material:
                loc["material"] = material[name]
            if output_stocks.get(name):
                loc["output_stocks"] = output_stocks[name]
            locations.append(loc)

        routing.append({"part": emits["arrive"][0], "steps": ["arrive"]})
        return {
            "stocks": stocks,
            "part_types": [{"name": p, "uom": "job", "attributes": {}} for p in sorted(part_types)],
            "machines": [{"name": f"m:{n}"} for n in self.nodes],
            "labor": {"pools": self.pools()},
            "locations": locations,
            "routing": routing,
            "processes": [],
            "bom": [],
        }

    def pools(self) -> list[dict]:
        pools = [{"name": "flow", "headcount": BIG, "skills": ["flow"]}]
        latency = {"name": "latency", "headcount": BIG, "skills": ["latency"]}
        if not self.opt.unlimited:
            # validator refuses start == end, so a 24 h weekday is two 12 h intervals
            latency["calendar"] = weekday_calendar("00:00", "12:00")
            latency["calendar"]["weekly"].append(
                {"days": WEEKDAYS, "start": "12:00", "end": "00:00"}
            )
        pools.append(latency)
        for lane in self.canvas["lanes"]:
            if lane.get("external") or lane.get("proposed"):
                continue
            pool = {"name": f"lane:{lane['id']}", "skills": [lane["id"]]}
            if self.opt.unlimited:
                pool["headcount"] = BIG
            else:
                pool["headcount"] = int(lane["people"])
                window_h = lane["hours_per_week"] / 5 * lane.get("available", 1)
                pool["calendar"] = weekday_calendar("08:00", clock(8 + window_h))
            pools.append(pool)
        return pools


def clock(hours: float) -> str:
    minutes = round(hours * 60)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def weekday_calendar(start: str, end: str) -> dict:
    return {
        "timezone": TZ,
        "origin": ORIGIN,
        "weekly": [{"days": WEEKDAYS, "start": start, "end": end}],
    }


# -- run ------------------------------------------------------------------------------------


def arrivals(canvas: dict, months: float, seed: int, *, poisson: bool) -> list[WorkOrder]:
    """Quotes arrive at jobs a month / win rate, in calendar seconds."""
    e = canvas["economics"]
    per_month = e["jobs_per_month"] / (e.get("win_rate") or 1)
    horizon = months * 365 / 12 * DAY
    gap = 365 / 12 * DAY / per_month
    rng = np.random.default_rng(seed)
    t, orders = 0.0, []
    while True:
        t += float(rng.exponential(gap)) if poisson else gap
        if t > horizon:
            return orders
        orders.append(WorkOrder(f"Q{len(orders) + 1:04d}", "in:ask", 1, str(t), str(horizon * 4)))


def run(model: dict, plan: list[WorkOrder], seed: int, workdir: Path) -> pl.DataFrame:
    path = workdir / f"model-{seed}.yaml"
    path.write_text(yaml.safe_dump(model, sort_keys=False))
    compiled = load_model(str(path))
    result = RunDriver(compiled).run(plan, seed=seed, replication_index=0, artifact_dir=workdir)
    return pl.read_parquet(result.event_log_path)


def lead_times(
    events: pl.DataFrame, plan: list[WorkOrder], calendar: WorkingCalendar | None
) -> list[float]:
    """Working days from arrival to `received` done, per won job."""
    start = {o.work_order_id: float(o.start_date) for o in plan}
    done = events.filter(pl.col("location_id") == "received.done")
    out = []
    for lot, end in zip(done["lot_id"], done["release_time"], strict=True):
        s = start[lot]
        out.append((calendar.on_shift_seconds(s, end) if calendar else end - s) / DAY)
    return out


def main() -> None:
    canvas = json.loads(Path(sys.argv[1] if len(sys.argv) > 1 else FIXTURE).read_text())
    hpd = canvas["economics"].get("hours_per_day", 8)
    workdir = Path(tempfile.mkdtemp(prefix="spike-process-"))
    weekdays = WorkingCalendar(
        CalendarConfig(
            timezone=TZ,
            origin=datetime.fromisoformat(ORIGIN),
            weekly=(WorkingInterval(frozenset(range(5)), time(0), time(0)),),
        )
    )

    # check A: exact structural check
    opt = Options(unlimited=True, deterministic=True, and_branches=True, rework=False, hpd=hpd)
    model = Builder(canvas, opt).compile()
    no_drop = {**canvas, "economics": {**canvas["economics"], "win_rate": 1.0}}
    model_a = Builder(no_drop, opt).compile()
    plan = arrivals(no_drop, months=1, seed=1, poisson=False)
    lead_a = lead_times(run(model_a, plan, 1, workdir), plan, None)
    print(f"locations compiled: {len(model['locations'])} (from {len(canvas['steps'])} steps)")
    print(f"check-a canvas lead (fpy=1): {canvas_lead_time(canvas, ignore_rework=True):.4f} days")
    print(f"check-a DES lead: n={len(lead_a)} min={min(lead_a):.4f} max={max(lead_a):.4f}")

    # check B: rework gates live, expected-value canvas math
    opt_b = Options(unlimited=True, deterministic=True, and_branches=True, rework=True, hpd=hpd)
    model_b = Builder(no_drop, opt_b).compile()
    plan_b = arrivals(no_drop, months=200, seed=2, poisson=False)
    lead_b = lead_times(run(model_b, plan_b, 2, workdir), plan_b, None)
    print(f"check-b canvas lead (expected value): {canvas_lead_time(canvas):.4f} days")
    print(
        f"check-b DES lead: n={len(lead_b)} mean={np.mean(lead_b):.4f} p50={np.median(lead_b):.4f}"
    )

    # real-likely: lane calendars and exclusive branches, but no variance (likely values)
    opt_l = Options(unlimited=False, deterministic=True, and_branches=False, rework=True, hpd=hpd)
    plan_l = arrivals(canvas, months=6, seed=7, poisson=True)
    ev_l = run(Builder(canvas, opt_l).compile(), plan_l, 7, workdir)
    lt_l = lead_times(ev_l, plan_l, weekdays)
    print(
        f"real-likely: won={len(lt_l)} lead p50={np.median(lt_l):.1f} "
        f"mean={np.mean(lt_l):.1f} working days"
    )
    print(f"canvas lead with triangular means: {canvas_lead_time(canvas, mode='mean'):.1f} days")

    # real: calendars, variance, Poisson, exclusive branches, lost quotes
    opt_r = Options(unlimited=False, deterministic=False, and_branches=False, rework=True, hpd=hpd)
    model_r = Builder(canvas, opt_r).compile()
    stats = []
    for rep in range(5):
        plan_r = arrivals(canvas, months=6, seed=100 + rep, poisson=True)
        ev = run(model_r, plan_r, 100 + rep, workdir)
        lt = lead_times(ev, plan_r, weekdays)
        stats.append((len(plan_r), len(lt), np.median(lt), np.percentile(lt, 90), np.mean(lt)))
        if rep == 0:
            ops = ev.filter(pl.col("location_id").str.ends_with(".work"))
            queue = (ops["actual_start"] - ops["queue_arrival_time"]) / DAY
            resource = pl.read_parquet(
                next(workdir.glob(f"run-{100 + rep}-0-*/resource_usage.parquet"))
            )
            print(
                f"real rep0: event rows={ev.height}, resource rows={resource.height}, "
                f"lot ids={ev['lot_id'].n_unique()}, first lot={ev['lot_id'][0]}"
            )
            print(
                f"real rep0: per-op rows={ev.height}, work ops={ops.height}, "
                f"mean queue at work steps={queue.mean():.2f} calendar days"
            )
    for quotes, won, p50, p90, mean in stats:
        print(
            f"real: quotes={quotes} won={won} lead p50={p50:.1f} p90={p90:.1f} "
            f"mean={mean:.1f} working days"
        )
    print(f"artifacts: {workdir}")


if __name__ == "__main__":
    main()
