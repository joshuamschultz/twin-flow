"""COMP-012 LaborPool, a named, skilled pool of operators gated by shift calendars.

Unload requests outrank fresh load requests so machines get unblocked before new lots.
"""

from __future__ import annotations

from collections.abc import Generator
from dataclasses import dataclass
from typing import Protocol

import simpy
from simpy.resources.resource import PriorityRequest

PRIORITY_UNLOAD = 0
PRIORITY_LOAD = 10


class ShiftCalendar(Protocol):
    """Protocol LaborPool consults for availability; not owned by primitives."""

    def is_on_shift(self, t: float) -> bool: ...

    def next_shift_start(self, t: float) -> float: ...

    def current_shift_end(self, t: float) -> float: ...


@dataclass(frozen=True)
class LaborBudget:
    """A rolling budget (TF-007, D-167 revised): the pool gives at most `share` of its
    on-shift time to this work over `period` on-shift seconds per head. People work at full
    speed while budget is left; when it runs out, new work waits for it to refill. Off by
    default; a pool without a budget runs exactly as before."""

    share: float
    period: float


class LaborPool:
    """request(skill, priority) -> operator handle; shift calendar gates availability."""

    def __init__(
        self,
        name: str,
        headcount: int,
        skills: frozenset[str],
        shift_calendar: ShiftCalendar,
        env: simpy.Environment,
        budget: LaborBudget | None = None,
    ) -> None:
        self.name = name
        self.budget = budget
        self._tokens = 0.0 if budget is None else budget.share * headcount * budget.period
        self._tokens_at = env.now
        self.headcount = headcount
        self.skills = skills
        self.shift_calendar = shift_calendar
        self.env = env
        self._resource = simpy.PriorityResource(env, capacity=headcount)

    @property
    def available(self) -> int:
        """Operators free right now, 0 whenever off-shift, held or not."""
        if not self.shift_calendar.is_on_shift(self.env.now):
            return 0
        return int(self._resource.capacity) - self._resource.count

    def request(self, skill: str, priority: int) -> Generator[simpy.Event, None, PriorityRequest]:
        """Block until on-shift and a slot is free, then return a request handle.

        Drive with `yield from`. Location calls this only after it holds a machine
        (fixed machine-then-operator order, D-045). Raises ValueError for a skill
        this pool does not carry (fail-closed) before waiting on anything.
        """
        if skill not in self.skills:
            raise ValueError(f"{self.name!r} labor pool has no {skill!r} skill")

        while not self.shift_calendar.is_on_shift(self.env.now):
            next_start = self.shift_calendar.next_shift_start(self.env.now)
            yield self.env.timeout(next_start - self.env.now)

        request = self._resource.request(priority=priority)
        yield request
        if self.budget is not None:
            yield from self._wait_for_budget()
        return request

    def _on_shift(self, a: float, b: float) -> float:
        measure = getattr(self.shift_calendar, "on_shift_seconds", None)
        return float(measure(a, b)) if measure is not None else b - a

    def _refill(self) -> float:
        """Tokens now: the last level plus share x heads per on-shift second, capped."""
        budget = self.budget
        if budget is None:
            return 0.0
        cap = budget.share * self.headcount * budget.period
        gained = budget.share * self.headcount * self._on_shift(self._tokens_at, self.env.now)
        self._tokens = min(cap, self._tokens + gained)
        self._tokens_at = self.env.now
        return self._tokens

    def _wait_for_budget(self) -> Generator[simpy.Event, None, None]:
        budget = self.budget
        if budget is None:
            return
        while self._refill() <= 1e-9:
            rate = budget.share * self.headcount
            yield self.env.timeout(max(-self._tokens / rate, 1e-6))
            while not self.shift_calendar.is_on_shift(self.env.now):
                next_start = self.shift_calendar.next_shift_start(self.env.now)
                yield self.env.timeout(next_start - self.env.now)

    def release(self, handle: PriorityRequest) -> None:
        """Release a handle returned by `request()`."""
        self._resource.release(handle)

    def work(self, seconds: float, crossing: str) -> Generator[simpy.Event, None, None]:
        """Consume elapsed work under the declared shift-crossing policy. A budget pays
        for the whole task up front (it may go below zero; the next task waits)."""
        if self.budget is not None:
            self._refill()
            self._tokens -= seconds
        if crossing in {"overtime", "finish_unattended"}:
            yield self.env.timeout(seconds)
            return
        remaining = seconds
        while remaining > 1e-9:
            if not self.shift_calendar.is_on_shift(self.env.now):
                next_start = self.shift_calendar.next_shift_start(self.env.now)
                yield self.env.timeout(next_start - self.env.now)
            available = self.shift_calendar.current_shift_end(self.env.now) - self.env.now
            worked = min(remaining, available)
            yield self.env.timeout(worked)
            remaining -= worked
