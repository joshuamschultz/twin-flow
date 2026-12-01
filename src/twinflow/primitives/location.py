"""COMP-007 Location + COMP-013 PullRule.

Location is the floor node and executor of the fixed eight-step order of operations:
pull from queue, acquire machine then operator, consume material, charge setup,
charge run time, apply scrap rate, emit outputs, release operator then machine.

PullRule decides what a Location takes from its queue and how much (batch threshold in
the thing's own uom); with no rule declared, arrival order applies and the fact is
recorded for the Assumptions block.
"""

from __future__ import annotations

import math
from collections.abc import Generator, Sequence
from dataclasses import replace
from typing import Protocol

import numpy as np
import simpy
from simpy.resources.resource import PriorityRequest

from twinflow.engine.rng import (
    SOURCE_CYCLE_TIME,
    SOURCE_DEFECT,
    SOURCE_OP_DEFECT,
    SOURCE_OP_DETECT,
    SOURCE_OP_GATE,
    SOURCE_OP_TIME,
    SOURCE_ROUTING,
    RngRegistry,
    keyed_generator,
    keyed_uniform,
)
from twinflow.policy import PolicyRuntime, QueueItem
from twinflow.primitives.bundle import Bundle
from twinflow.primitives.cell import Machine, SetupPolicy
from twinflow.primitives.labor import PRIORITY_LOAD, PRIORITY_UNLOAD, LaborPool
from twinflow.primitives.part import PartTypeRegistry
from twinflow.primitives.stock import Stock
from twinflow.primitives.time_model import TimeModel
from twinflow.primitives.transform import DEFECTS_ATTR, Transform, defect_tags

# One ProcessExecution record per firing, in EVENT_LOG_SCHEMA column order
# (instrumentation/event_log.py). Defined here Polars-free so that primitives never
# imports instrumentation (structure.md boundary): Location produces plain tuples;
# the Layer-4 EventLog owns the schema/Enum and the Polars conversion at flush time.
RecordTuple = tuple[str, str, str, str, float, float, float | None, float, float, float, str, float]


def _explode(bundle: Bundle) -> list[Bundle]:
    """A lot bundle to a list of unit bundles (qty 1 each), preserving thing,
    uom and attrs. A whole-number qty N yields N units; a fractional remainder
    (a non-integer qty) trails as one final bundle carrying it, so quantity is
    conserved exactly. qty <= 1 is returned unchanged (nothing to split)."""
    if bundle.qty <= 1.0:
        return [bundle]
    whole = int(bundle.qty)
    units = [bundle.with_qty(1.0) for _ in range(whole)]
    remainder = bundle.qty - whole
    if remainder > 1e-9:
        units.append(bundle.with_qty(remainder))
    return units


class EventSink(Protocol):
    """Minimal structural sink Location appends ProcessExecution records to.

    COMP-021 `EventLog` satisfies this by having `append`. Depending on the Protocol
    rather than importing `instrumentation.event_log` keeps primitives free of
    instrumentation and Polars (structure.md Module Boundaries), while still honouring
    the SDD's COMP-007→COMP-021 data dependency: the run *writes* records, the event
    table is the only interface to instrumentation (D-017), and the writer is injected.
    """

    def append(self, record: RecordTuple) -> None: ...


ResourceTuple = tuple[
    str, str, str, str, float, float, float, float, float, float, float, str, int, str, str, str
]


class ResourceSink(Protocol):
    """Structural sink for per-firing resource attribution, one row per job firing
    (RESOURCE_USAGE_SCHEMA order): resources, times, then lot_id, visit, defects,
    caught and escape (G5/E1, D-166)."""

    def append(self, record: ResourceTuple) -> None: ...


class PullRule:
    """Selects the list[Bundle] to process as one job; empty when nothing is eligible.

    With no ``spec`` declared, arrival order applies (D-037/D-040: a
    dispatch-rule engine chosen on the client's behalf moves their promised
    dates on the strength of your pick, arrival order, always). The fact
    that the default applied is recorded on ``default_applied`` so the
    report's Assumptions block can name it (D-027).

    A declared ``spec`` is a batch threshold expressed in the thing's own
    unit of measure, e.g. ``"200 pieces"`` or ``"500 lb"``: eligible bundles
    accumulate in arrival order until the summed qty reaches the threshold.
    """

    def __init__(self, setup_key_of: dict[str, str], spec: str | None = None) -> None:
        self.setup_key_of = setup_key_of
        self.default_applied = spec is None
        self._threshold: float = 0.0
        if spec is not None:
            value_str, _uom = spec.split(maxsplit=1)
            self._threshold = float(value_str)

    def select(self, queue: Sequence[Bundle], current_setup: str | None) -> list[Bundle]:
        """Return the eligible bundles to pull, per D-051 order-of-operations step 1.

        Eligibility (D-047/D-012): a bundle is eligible only if
        ``setup_key_of[bundle.thing]`` matches ``current_setup``. When
        ``current_setup`` is ``None``, nothing is eligible. An ineligible
        bundle is skipped entirely, never selected, never counted toward a
        batch total, and arrival order among the remaining bundles holds.
        Never mutates ``queue``.
        """
        if current_setup is None:
            return []
        eligible = [b for b in queue if self.setup_key_of[b.thing] == current_setup]
        if self.default_applied:
            # No batch declared: a work center pulls the NEXT job only (one bundle,
            # arrival order), then loops for the next. Taking the whole queue as one
            # firing would collapse real queue dynamics - the bottleneck would never
            # build a backlog and nothing downstream would starve. Batching is opt-in
            # via `batch_size`, never the default.
            return eligible[:1]
        selected: list[Bundle] = []
        total = 0.0
        for bundle in eligible:
            if total >= self._threshold:
                break
            selected.append(bundle)
            total += bundle.qty
        return selected


class Detect:
    """A gate's defect detection (E2, D-166): a job carrying any of `tags` is caught
    with chance `catch_rate`; the caught tags are cleared and the job goes to `sink`."""

    def __init__(self, tags: frozenset[str], catch_rate: float, sink: Stock | list[Bundle]):
        self.tags = tags
        self.catch_rate = catch_rate
        self.sink = sink


class RoutingPolicy:
    """Probabilistic quality gate: routes one output `thing` among weighted sinks.

    Distinct from a fixed scrap rate (D-043): a scrap rate splits a firing's qty
    into good/scrap bundles every time, whereas a quality gate sends the WHOLE
    output down a single pass/fail branch by chance (inspection, rework). One draw
    from the SOURCE_ROUTING stream per firing (CRN, D-033) picks the branch; the
    caller (Location) owns the draw so the primitive stays a pure decision function.

    Branch probabilities are validated to sum to 1.0 at Layer 2 (model/validate.py),
    so `choose` treats the declared order as an exhaustive cumulative partition.
    """

    def __init__(
        self,
        branches: list[tuple[float, Stock | list[Bundle]]],
        detect: Detect | None = None,
    ) -> None:
        self._branches = branches
        self.detect = detect

    def choose(self, u: float) -> Stock | list[Bundle]:
        """Return the sink for a uniform draw `u` in [0, 1) by cumulative probability.
        A draw landing exactly on the upper edge falls to the last branch."""
        cumulative = 0.0
        for prob, sink in self._branches:
            cumulative += prob
            if u < cumulative:
                return sink
        return self._branches[-1][1]


Sink = Stock | list[Bundle]


class ForkPolicy:
    """Graph routing for one output `thing` (G2): a list of edges, each sending a copy.

    An edge `(prob, sink, else_sink)` with `prob is None` always takes a copy, so two
    such edges fork the job. With a `prob`, one uniform draw per edge decides: below
    `prob` the copy goes to `sink`, otherwise to `else_sink` (a skip), or nowhere when
    that is `None`. The caller (Location) owns the draws, as with `RoutingPolicy`.
    """

    def __init__(self, edges: list[tuple[float | None, Sink, Sink | None]]) -> None:
        self.edges = edges

    def targets(self, draws: list[float | None]) -> list[Sink]:
        """The sinks one output goes to, given one draw per edge (None where unused)."""
        chosen: list[Sink] = []
        for (prob, sink, else_sink), u in zip(self.edges, draws, strict=True):
            if prob is None or (u is not None and u < prob):
                chosen.append(sink)
            elif else_sink is not None:
                chosen.append(else_sink)
        return chosen


class MaterialRequirementLike(Protocol):
    """Structural shape `spec.material_requirement` must have (COMP-007 contract).

    An additional Stock pulled from at step 3, distinct from the step-1 queue,
    e.g. glue, fasteners, feedstock. `LocationCompiler` (COMP-016) does not exist
    yet, so this is a duck-typed contract, not a class Location constructs itself.
    """

    stock: Stock
    qty: float
    thing: str
    uom: str


class LocationSpecLike(Protocol):
    """Structural shape `spec` must have (COMP-007 contract; see COMP-016 note above).

    `destinations` maps an output bundle's `thing` to where it routes: a `Stock`
    (put back into it, e.g. a scrap destination) or a plain list (a sink standing
    in for "routed onward" until a downstream Location graph exists).
    """

    location_id: str
    machine: Machine
    setup_policy: SetupPolicy
    pull_rule: PullRule
    time_model: TimeModel
    transform: Transform
    registry: PartTypeRegistry
    labor_skill: str | None
    material_requirement: MaterialRequirementLike | None
    destinations: dict[str, Stock | list[Bundle]]


class Location:
    """Executes the fixed eight-step order of operations; one event record per firing.

    Step order (structure.md D-045; the "fixed eight-step order of operations"):
    pull from queue, acquire machine then operator, consume material, charge setup,
    charge run time, apply scrap rate, emit outputs, release operator then machine.
    """

    def __init__(
        self,
        spec: LocationSpecLike,
        env: simpy.Environment,
        machine_pool: simpy.PriorityResource,
        labor_pool: LaborPool | None,
        event_log: EventSink,
        rng: RngRegistry,
        resource_log: ResourceSink | None = None,
        decision_runtime: PolicyRuntime | None = None,
        available_machines: list[Machine] | None = None,
    ) -> None:
        self.spec = spec
        self.env = env
        self.machine_pool = machine_pool
        self.labor_pool = labor_pool
        self.event_log = event_log
        self.rng = rng
        self.resource_log = resource_log
        self.decision_runtime = decision_runtime
        self._queue: list[Bundle] = []
        self._arrival_times: dict[int, float] = {}
        self._arrival_event: simpy.Event = env.event()
        self._lot_counter = 0
        self._capacity: int = getattr(spec, "capacity", 1)
        base_machine = spec.machine
        self._available_machines = (
            available_machines
            if available_machines is not None
            else [
                Machine(
                    machine_id=(
                        base_machine.machine_id
                        if self._capacity == 1
                        else f"{base_machine.machine_id}-{index + 1}"
                    ),
                    initial_setup=base_machine.current_setup,
                )
                for index in range(self._capacity)
            ]
        )
        # Every machine this location owns, busy or idle: `_fire` pops a busy machine
        # off `_available_machines`, so setup reads go through this list (D-137).
        self._machines: tuple[Machine, ...] = tuple(self._available_machines)
        self._in_flight = 0
        self._free_event: simpy.Event | None = None
        # Active-control dispatch rule (A1): which queued job this center runs next.
        # Default "fifo" reproduces arrival order exactly. The accepted names are
        # `twinflow.policy.DISPATCH_NAMES`; ordering stays native here, while the
        # optional typed policy runtime supplies only the dispatch name chosen at a
        # real queue boundary.
        self._dispatch: str = getattr(spec, "dispatch", "fifo")
        self._queue_revision = 0
        self._decision_revision = -1
        # Keyed draws (D-168): firings per job at this location, so a rework loop's
        # second visit gets its own draw.
        self._keyed: bool = bool(getattr(spec, "keyed_draws", False))
        self._visits: dict[str, int] = {}
        self._start_counter = 0

    def current_setups(self) -> dict[str, str | None]:
        """The current setup group of every machine, busy or idle, by machine id (D-137).

        Read-only: a fresh dict each call, so a caller (a state observer) cannot change
        the floor. A machine that has run nothing yet reads `None`.
        """
        return {machine.machine_id: machine.current_setup for machine in self._machines}

    def enqueue(self, bundle: Bundle) -> None:
        """Append `bundle` to the queue, stamping its queue_arrival_time. Non-blocking."""
        self._queue.append(bundle)
        self._queue_revision += 1
        self._arrival_times[id(bundle)] = self.env.now
        if not self._arrival_event.triggered:
            self._arrival_event.succeed()

    def run(self) -> Generator[simpy.Event, None, None]:
        """Dispatch loop: pull the next job (a single puller, so no queue race),
        then run its firing concurrently on one of the center's `capacity`
        machines. With capacity 1 this is exactly the old one-job-at-a-time loop;
        with capacity N up to N firings run in parallel (COMP-030)."""
        while True:
            selected = yield from self._wait_for_selection()
            self.env.process(self._fire_and_release(selected))
            self._in_flight += 1
            while self._in_flight >= self._capacity:
                self._free_event = self.env.event()
                yield self._free_event

    def _fire_and_release(self, selected: list[Bundle]) -> Generator[simpy.Event, None, None]:
        """Run one firing, then free the machine so the dispatcher can pull again."""
        try:
            yield from self._fire(selected)
        finally:
            self._in_flight -= 1
            if self._free_event is not None and not self._free_event.triggered:
                self._free_event.succeed()
                self._free_event = None

    def _target_setup(self, ordered: list[Bundle]) -> str | None:
        """The setup group this firing should select against.

        A warm machine (`current_setup` already set) interleaves within its own
        group. A cold machine (D-047: "each machine tracks its own last-processed
        part" starts at `None`) has no established group yet, so the group is read
        off the head of the DISPATCH-ORDERED queue, the job the active-control rule
        would run first sets the machine's initial setup.

        The current group is a preference, never a lock (D-047: a job outside the
        current setup pays the changeover). Locations that share one machine each
        stamp their own `setup_key` on it, so the machine can sit idle in another
        location's group that none of this queue belongs to. Holding out for that
        group would park the queue until an arrival that can never match, so the
        head of the dispatch order sets the target instead.
        """
        if not ordered:
            return None
        setup_key_of = self.spec.pull_rule.setup_key_of
        current = (
            self._available_machines[0].current_setup
            if len(self._available_machines) == 1
            else None
        )
        if current is not None and any(setup_key_of[b.thing] == current for b in ordered):
            return current
        return setup_key_of[ordered[0].thing]

    def _dispatch_order(self) -> list[Bundle]:
        """The queue re-sequenced by the active-control dispatch rule (A1).

        Every rule shares one key `(rush_rank, policy_value, arrival_time)`: a job
        with a higher `priority` attribute (a rush order) always sorts first; then
        the policy value (EDD = due date, SPT = estimated processing time, critical
        ratio = slack per unit work, FIFO = arrival time); ties break by arrival
        order. With the default FIFO rule and no priorities stamped this is exactly
        the original arrival order (a stable sort on the insertion sequence), so a
        model that declares no `dispatch` behaves identically to before.
        """
        now = self.env.now
        if (
            self.decision_runtime is not None
            and self._queue
            and self._decision_revision != self._queue_revision
        ):
            observed = tuple(
                QueueItem(
                    order_id=(
                        str(bundle.attrs["order_id"]) if "order_id" in bundle.attrs else None
                    ),
                    thing=bundle.thing,
                    qty=bundle.qty,
                    due_date=(
                        float(bundle.attrs["due_date"]) if "due_date" in bundle.attrs else None
                    ),
                    priority=float(bundle.attrs.get("priority", 0.0)),
                    arrival_time=self._arrival_times.get(id(bundle), 0.0),
                )
                for bundle in self._queue
            )
            self._dispatch = self.decision_runtime.choose(
                self.spec.location_id, now, self._dispatch, observed
            )
            self._decision_revision = self._queue_revision

        def key(bundle: Bundle) -> tuple[float, float, float]:
            arrival = self._arrival_times.get(id(bundle), 0.0)
            rush_rank = -float(bundle.attrs.get("priority", 0.0))
            due = float(bundle.attrs.get("due_date", math.inf))
            if self._dispatch == "edd":
                policy_value = due
            elif self._dispatch == "spt":
                policy_value = self.spec.time_model.estimate(bundle)
            elif self._dispatch == "critical_ratio":
                processing = max(self.spec.time_model.estimate(bundle), 1e-9)
                policy_value = (due - now) / processing
            else:  # fifo
                policy_value = arrival
            return (rush_rank, policy_value, arrival)

        return sorted(self._queue, key=key)

    def _wait_for_selection(self) -> Generator[simpy.Event, None, list[Bundle]]:
        """Step 1: pull the dispatch-preferred job per the pull rule, or wait."""
        while True:
            ordered = self._dispatch_order()
            join = getattr(self.spec, "join", None)
            if join is not None:
                selected = _join_selection(ordered, join.inputs, join.key)
            else:
                selected = self.spec.pull_rule.select(ordered, self._target_setup(ordered))
            if selected:
                selected_ids = {id(bundle) for bundle in selected}
                self._queue = [b for b in self._queue if id(b) not in selected_ids]
                self._queue_revision += 1
                return selected
            if self._arrival_event.triggered:
                self._arrival_event = self.env.event()
            yield self._arrival_event

    def _transform_inputs(self, selected: list[Bundle]) -> list[Bundle]:
        """A join (G3) fires once for one job: its inputs are copies of that job, so
        the transform sees one unit of the basis thing. Otherwise the selection."""
        join = getattr(self.spec, "join", None)
        if join is None:
            return selected
        head = selected[0]
        return [Bundle(qty=head.qty, thing=join.basis_thing, uom=head.uom, attrs=head.attrs)]

    def _request_operator(
        self, priority: int
    ) -> Generator[simpy.Event, None, PriorityRequest | None]:
        """Hold an operator for this firing, or nothing for a labor-free step (G4)."""
        if self.labor_pool is None or self.spec.labor_skill is None:
            return None
        return (yield from self.labor_pool.request(self.spec.labor_skill, priority))

    def _work(self, seconds: float, crossing: str) -> Generator[simpy.Event, None, None]:
        """Spend work time: on the labor pool's calendar, or plain clock time when the
        step has no labor (G4); a zero-time labor-free step adds no event."""
        if self.labor_pool is None:
            if seconds > 0.0:
                yield self.env.timeout(seconds)
            return
        yield from self.labor_pool.work(seconds, crossing)

    def _chance(self, keyed_source: str, key: str) -> float:
        """One uniform draw for a defect or detection (D-166): the shared defect stream,
        or keyed by job when keyed draws are on (D-168)."""
        if not self._keyed:
            return float(self.rng.generator(SOURCE_DEFECT).random())
        return keyed_uniform(self.rng.base_seed, self.rng.replication_index, keyed_source, key)

    def _new_defects(self, draw_key: str) -> set[str]:
        """Tags this firing adds: each declared `defect` rule tags by chance (E2)."""
        added: set[str] = set()
        for rate, tag in getattr(self.spec, "defect_rules", ()):
            if self._chance(SOURCE_OP_DEFECT, f"{draw_key}\x1f{tag}") < rate:
                added.add(tag)
        return added

    def _time_generator(self, draw_key: str) -> np.random.Generator:
        """The run-time stream: the shared cycle-time stream, or with keyed draws a
        generator seeded by (seed, replication, job, location, visit) only (D-168)."""
        if not self._keyed:
            return self.rng.generator(SOURCE_CYCLE_TIME)
        return keyed_generator(
            self.rng.base_seed, self.rng.replication_index, SOURCE_OP_TIME, draw_key
        )

    def _gate_uniform(self, key: str) -> float:
        """One uniform routing draw: the shared routing stream, or keyed by job (D-168)."""
        if not self._keyed:
            return float(self.rng.generator(SOURCE_ROUTING).random())
        return keyed_uniform(self.rng.base_seed, self.rng.replication_index, SOURCE_OP_GATE, key)

    def _fire(self, selected: list[Bundle]) -> Generator[simpy.Event, None, None]:
        """Execute steps 2-8 of the fixed order for one selected job."""
        queue_arrival_time = min(self._arrival_times.pop(id(b)) for b in selected)
        self._start_counter += 1
        lot_id = str(
            selected[0].attrs.get("lot_id", f"{self.spec.location_id}-start-{self._start_counter}")
        )
        visit = self._visits.get(lot_id, 0) + 1
        self._visits[lot_id] = visit
        draw_key = f"{lot_id}\x1f{self.spec.location_id}\x1f{visit}"

        # Step 2: acquire machine, THEN operator, fixed global order (D-045).
        # D-053: Location is the sole dual-acquire site and owns this order:
        # machine first, then operator via LaborPool's shift-gated
        # request(skill, priority); release runs in reverse (operator, then
        # machine). One site, one order, so no deadlock cycle can form.
        machine_request = self.machine_pool.request()
        yield machine_request
        machine = self._available_machines.pop(0)
        operator_handle: PriorityRequest | None = None
        try:
            operator_handle = yield from self._request_operator(PRIORITY_LOAD)

            # Step 3: pull and consume required input material, if any is declared.
            job_bundle = selected[0]
            active_wip = job_bundle.attrs.get("active_wip") is True
            material_ready_time: float | None = None
            material_requirement = self.spec.material_requirement
            if material_requirement is not None and not active_wip:
                yield from material_requirement.stock.pull(
                    material_requirement.thing, material_requirement.qty, material_requirement.uom
                )
                material_ready_time = self.env.now

            # T-021 v1 simplification: use the first selected bundle as the job
            # for setup/time sampling. A batch spanning multiple `thing`s inside
            # one setup group (D-047) is out of scope until a real batch case
            # exercises it.
            setup_start = self.env.now

            # Step 4: charge setup, if the job's setup group differs from the
            # machine's current one (D-045: setup sits after material pull).
            setup_seconds, new_setup = self.spec.setup_policy.changeover(
                machine.current_setup, job_bundle
            )
            if active_wip:
                setup_seconds = 0.0
            crossing = getattr(self.spec, "shift_crossing", "overtime")
            yield from self._work(setup_seconds, crossing)
            machine.current_setup = new_setup

            actual_start = self.env.now

            # Step 5: charge run time.
            phase_times = self.spec.time_model.sample(job_bundle, self._time_generator(draw_key))
            remaining_time = job_bundle.attrs.get("remaining_time")
            if remaining_time is not None:
                phase_times = replace(
                    phase_times,
                    load=0.0,
                    run=float(remaining_time),
                    unload=0.0,
                )
            run_seconds = phase_times.load + phase_times.run + phase_times.unload
            labor_seconds = setup_seconds + run_seconds
            if self.labor_pool is None:
                labor_seconds = 0.0
                yield from self._work(run_seconds, crossing)
            elif crossing == "finish_unattended":
                yield from self._work(phase_times.load, crossing)
                if operator_handle is not None:
                    self.labor_pool.release(operator_handle)
                operator_handle = None
                yield self.env.timeout(phase_times.run)
                operator_handle = yield from self._request_operator(PRIORITY_UNLOAD)
                yield from self._work(phase_times.unload, crossing)
                labor_seconds = setup_seconds + phase_times.load + phase_times.unload
            else:
                yield from self._work(run_seconds, crossing)

            actual_end = self.env.now

            # Steps 6-7: scrap is an ordinary output bundle, never a special case
            # (D-043), apply the transform, then emit every output to its
            # declared destination (a Stock is put() into; a list sink appended).
            outputs = self.spec.transform.apply(
                self._transform_inputs(selected), self.spec.registry
            )
            if getattr(self.spec, "split_output", False):
                # Explode each produced lot into individual unit bundles, the
                # inverse of a `batch_size` accumulation. A step that turns a lot
                # of 6 into 6 units (divide dough into loaves, cut a coil into
                # blanks, singulate a tray) so each unit then flows, queues, holds
                # its own capacity slot and is tracked to its order on its own.
                # Every unit inherits the lot's attrs (order_id, due_date, ...),
                # so within one order the split preserves that order's identity.
                outputs = [unit for bundle in outputs for unit in _explode(bundle)]
            tags = defect_tags(selected) | self._new_defects(draw_key)
            if tags or any(DEFECTS_ATTR in bundle.attrs for bundle in selected):
                outputs = [_with_defects(bundle, tags) for bundle in outputs]
            caught: set[str] = set()
            shipped = False
            routers = getattr(self.spec, "routers", {})
            forks: dict[str, ForkPolicy] = getattr(self.spec, "forks", {})
            for output_bundle in outputs:
                fork = forks.get(output_bundle.thing)
                if fork is not None:
                    draws = [
                        None
                        if prob is None
                        else self._gate_uniform(
                            f"{draw_key}\x1fnext{index}\x1f{output_bundle.thing}"
                        )
                        for index, (prob, _sink, _else) in enumerate(fork.edges)
                    ]
                    for sink in fork.targets(draws):
                        shipped |= bool(tags) and _is_terminal(sink)
                        _send(
                            sink,
                            Bundle(
                                output_bundle.qty,
                                output_bundle.thing,
                                output_bundle.uom,
                                output_bundle.attrs,
                            ),
                        )
                    continue
                router = routers.get(output_bundle.thing)
                if router is not None:
                    # Probabilistic quality gate: one draw from the dedicated
                    # SOURCE_ROUTING stream picks a whole-unit pass/fail branch.
                    draw = self._gate_uniform(f"{draw_key}\x1fgate\x1f{output_bundle.thing}")
                    destination = router.choose(draw)
                    found = _caught_tags(router.detect, output_bundle)
                    if found and router.detect is not None:
                        u = self._chance(SOURCE_OP_DETECT, f"{draw_key}\x1fdetect")
                        if u < router.detect.catch_rate:
                            caught |= found
                            output_bundle = _with_defects(
                                output_bundle, defect_tags([output_bundle]) - found
                            )
                            destination = router.detect.sink
                else:
                    destination = self.spec.destinations[output_bundle.thing]
                if defect_tags([output_bundle]) and _is_terminal(destination):
                    shipped = True
                _send(destination, output_bundle)

            release_time = self.env.now

            self._lot_counter += 1
            record_lot_id = str(
                job_bundle.attrs.get("lot_id", f"{self.spec.location_id}-{self._lot_counter}")
            )
            self.event_log.append(
                (
                    self.spec.location_id,
                    job_bundle.thing,
                    record_lot_id,
                    "transform",
                    selected[0].qty
                    if getattr(self.spec, "join", None) is not None
                    else sum(bundle.qty for bundle in selected),
                    queue_arrival_time,
                    material_ready_time,
                    actual_start,
                    actual_end,
                    release_time,
                    "complete",
                    setup_seconds,
                )
            )
            if self.resource_log is not None:
                self.resource_log.append(
                    (
                        self.spec.location_id,
                        machine.machine_id,
                        self.labor_pool.name if self.labor_pool is not None else "",
                        self.spec.labor_skill or "",
                        setup_start,
                        actual_start,
                        actual_end,
                        release_time,
                        setup_seconds,
                        run_seconds,
                        labor_seconds,
                        record_lot_id,
                        visit,
                        ",".join(sorted(tags)),
                        ",".join(sorted(caught)),
                        _escape(
                            bool(getattr(self.spec, "finds_escapes", False)) and bool(tags), shipped
                        ),
                    )
                )
        finally:
            # Step 8: release operator, THEN machine, the reverse of the
            # acquisition order, and symmetric on any mid-firing failure
            # (D-053): release only whatever leg was actually acquired.
            if operator_handle is not None and self.labor_pool is not None:
                self.labor_pool.release(operator_handle)
            self._available_machines.append(machine)
            self.machine_pool.release(machine_request)


def _send(sink: Sink, bundle: Bundle) -> None:
    """Deliver one output bundle: a Stock is put into, a list sink appended."""
    if isinstance(sink, Stock):
        sink.put(bundle)
    else:
        sink.append(bundle)


def _join_selection(ordered: list[Bundle], inputs: int, key: str) -> list[Bundle]:
    """The first job (in dispatch order) with `inputs` bundles queued under the same
    `key` value, or [] when no job is complete yet (G3). Waiting holds nothing."""
    groups: dict[str, list[Bundle]] = {}
    for bundle in ordered:
        group = groups.setdefault(str(bundle.attrs.get(key, id(bundle))), [])
        group.append(bundle)
        if len(group) == inputs:
            return group
    return []


def _with_defects(bundle: Bundle, tags: set[str]) -> Bundle:
    """The bundle with its `defects` attr set to `tags` (comma-joined, sorted)."""
    attrs = dict(bundle.attrs)
    attrs[DEFECTS_ATTR] = ",".join(sorted(tags))
    return Bundle(qty=bundle.qty, thing=bundle.thing, uom=bundle.uom, attrs=attrs)


def _caught_tags(detect: Detect | None, bundle: Bundle) -> set[str]:
    """The bundle's tags a gate's detection looks for (empty when none or no detect)."""
    if detect is None:
        return set()
    return defect_tags([bundle]) & detect.tags


def _is_terminal(sink: Sink) -> bool:
    """A sink where the job ends: not a stock, not a sink that routes onward."""
    return not isinstance(sink, Stock) and not getattr(sink, "routes_onward", False)


def _escape(found: bool, shipped: bool) -> str:
    """The escape column (E2): found at a finds_escapes step, else shipped, else ""."""
    if found:
        return "found"
    return "shipped" if shipped else ""
