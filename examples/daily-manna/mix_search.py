"""Find the best mix time for each delivery day, then test it at higher volume.

For each delivery weekday in the typical week, try each mix time while the other days
keep the base rule (04:00 two days before). Score: on-time % minus stale % minus
over-ferment %. A loaf baked more than 24 h before it is due, or a batch whose dough
waits more than 2 h after bulk, counts as bad as a late loaf. Then run the combined rule
on the typical week and on the growth plans, with and without each what-if.

Usage:  python examples/daily-manna/mix_search.py [--reps 20]
Writes plans/*-best-mix.csv, results/mix_search.json, results/best_mix_growth.json.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
from pathlib import Path

from analyze import HERE, run
from build import ORIGIN, TZ

# (days before the delivery day, mix hour). Sunday is closed, so a Sunday mix waits.
OPTIONS = [(3, 4), (3, 13), (3, 18), (2, 4), (2, 13), (2, 18), (1, 4)]
DAYS = "Mon Tue Wed Thu Fri Sat Sun".split()
GROWTH = ["growth-1.5x.csv", "growth-2x.csv"]
WHAT_IFS = [
    "oven-6-slots",
    "oven-8-slots",
    "second-baker",
    "straight-04-20",
    "sunday-evening",
    "fridge-24",
    "no-evening",
]


def label(option: tuple[int, int], due_day: str) -> str:
    days, hour = option
    weekday = DAYS[(DAYS.index(due_day) - days) % 7]
    return f"{weekday} {hour:02d}:00"


def due_of(row: dict) -> dt.datetime:
    return ORIGIN + dt.timedelta(seconds=int(row["due_date"]))


def write(rows: list[dict], rule: dict[str, tuple[int, int]], path: Path) -> Path:
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        for r in rows:
            due = due_of(r).astimezone(TZ)
            day = due.strftime("%a")
            if day in rule:
                days, hour = rule[day]
                mix = dt.datetime.combine(due.date() - dt.timedelta(days=days), dt.time(hour), TZ)
                r = {**r, "start_date": int((mix - ORIGIN).total_seconds())}
            w.writerow(r)
    return path


def search(rows: list[dict], reps: int) -> tuple[dict, list]:
    tmp = HERE / "plans" / "_search.csv"
    days = sorted({due_of(r).strftime("%a") for r in rows}, key=DAYS.index)
    best, tried = {}, []
    for day in days:
        loaves = sum(int(r["qty"]) for r in rows if due_of(r).strftime("%a") == day)
        scored = []
        for option in OPTIONS:
            res = run(HERE / "model.yaml", write(rows, {day: option}, tmp), reps)
            bad = (res["stale_pct"] or 0) + (res["overferment_pct"] or 0)
            scored.append((res["on_time_loaves_pct"] - bad, res["on_time_loaves_pct"], option))
            tried.append(
                {
                    "due_day": day,
                    "loaves": loaves,
                    "mix": label(option, day),
                    "on_time_pct": res["on_time_loaves_pct"],
                    "stale_pct": res["stale_pct"],
                    "overferment_pct": res["overferment_pct"],
                }
            )
        top = max(scored)
        best[day] = top[2]
        print(f"due {day} ({loaves:2d} loaves): mix {label(top[2], day)}  score {top[0]:.1f}")
    tmp.unlink()
    return best, tried


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=20)
    args = ap.parse_args()
    week = list(csv.DictReader(open(HERE / "plans" / "typical-week.csv")))
    best, tried = search(week, args.reps)
    keys = ("on_time_loaves_pct", "late_loaves_avg", "stale_pct", "overferment_pct")
    week_path = write(week, best, HERE / "plans" / "typical-week-best-mix.csv")
    combined = run(HERE / "model.yaml", week_path, args.reps)
    print("typical week, best rule:", {k: combined[k] for k in keys})

    growth = {"typical-week.csv model.yaml": combined}
    for plan in GROWTH:
        rows = list(csv.DictReader(open(HERE / "plans" / plan)))
        path = write(rows, best, HERE / "plans" / f"{Path(plan).stem}-best-mix.csv")
        for model in ["model.yaml"] + [f"variants/{v}.yaml" for v in WHAT_IFS]:
            if plan != "growth-2x.csv" and model != "model.yaml":
                continue
            res = run(HERE / model, path, args.reps)
            growth[f"{plan} {model}"] = res
            print(f"  {plan:16s} {model:30s}", {k: res[k] for k in keys})
    for model in ("variants/no-evening.yaml", "variants/sunday-evening.yaml"):
        growth[f"typical-week.csv {model}"] = run(HERE / model, week_path, args.reps)

    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "mix_search.json").write_text(
        json.dumps(
            {
                "best": {d: label(o, d) for d, o in best.items()},
                "best_rule": {d: list(o) for d, o in best.items()},
                "combined": combined,
                "tried": tried,
            },
            indent=1,
        )
    )
    (HERE / "results" / "best_mix_growth.json").write_text(json.dumps(growth, indent=1))


if __name__ == "__main__":
    main()
