"""Labor pool rolling budget: a share of on-shift time over a period (TF-007, D-167 revised)."""

from __future__ import annotations

import simpy

from twinflow.primitives.labor import LaborBudget, LaborPool


class _Always:
    def is_on_shift(self, t: float) -> bool:
        return True

    def next_shift_start(self, t: float) -> float:
        return t

    def current_shift_end(self, t: float) -> float:
        return t + 1e12

    def on_shift_seconds(self, a: float, b: float) -> float:
        return b - a


def _jobs(pool: LaborPool, env: simpy.Environment, seconds: float, n: int, ends: list[float]):
    for _ in range(n):
        handle = yield from pool.request("s", 10)
        yield from pool.work(seconds, "pause")
        pool.release(handle)
        ends.append(env.now)


def test_full_speed_while_the_budget_lasts() -> None:
    env = simpy.Environment()
    pool = LaborPool("p", 1, frozenset({"s"}), _Always(), env, budget=LaborBudget(0.1, 200.0))
    ends: list[float] = []
    env.process(_jobs(pool, env, 16.0, 1, ends))
    env.run()
    assert ends == [16.0]  # budget 20 s; a 16 s task runs at once at full speed


def test_long_run_use_stays_at_the_share() -> None:
    env = simpy.Environment()
    pool = LaborPool("p", 1, frozenset({"s"}), _Always(), env, budget=LaborBudget(0.1, 200.0))
    ends: list[float] = []
    env.process(_jobs(pool, env, 10.0, 200, ends))
    env.run()
    used = 200 * 10.0
    assert used / ends[-1] < 0.1 * 1.02  # long-run use at most the share (one task over)
    assert used / ends[-1] > 0.1 * 0.95


def test_no_budget_runs_as_before() -> None:
    env = simpy.Environment()
    pool = LaborPool("p", 1, frozenset({"s"}), _Always(), env)
    ends: list[float] = []
    env.process(_jobs(pool, env, 10.0, 3, ends))
    env.run()
    assert ends == [10.0, 20.0, 30.0]
