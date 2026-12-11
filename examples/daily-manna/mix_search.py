"""Find the best mix time for each delivery day.

For each due weekday in the typical week, try each mix time while the other days stay at
the base rule (04:00 two days before). Score: on-time % minus stale %: a loaf
baked more than 24 h before due counts as bad as a late one. Then run the combined rule.

Usage:  python examples/daily-manna/mix_search.py [--reps 20]
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
from pathlib import Path

from analyze import HERE, run
from build import ORIGIN

# Hours added to "04:00, two days before the due day", with a plain name.
OPTIONS = {
    -24: "04:00 three days before",
    -10: "18:00 three days before",
    0: "04:00 two days before",
    9: "13:00 two days before",
    14: "18:00 two days before",
    24: "04:00 the day before",
}


def due_day(row: dict) -> str:
    return (ORIGIN + dt.timedelta(seconds=int(row["due_date"]))).strftime("%a")


def write(rows: list[dict], shift: dict[str, int], path: Path) -> Path:
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({**r, "start_date": int(r["start_date"]) + shift.get(due_day(r), 0) * 3600})
    return path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=20)
    ap.add_argument("--plan", default="typical-week.csv")
    args = ap.parse_args()
    rows = list(csv.DictReader(open(HERE / "plans" / args.plan)))
    days = sorted(
        {due_day(r) for r in rows}, key=lambda d: "Mon Tue Wed Thu Fri Sat".split().index(d)
    )
    tmp = HERE / "plans" / "_search.csv"
    best: dict[str, int] = {}
    table = []
    for day in days:
        loaves = sum(int(r["qty"]) for r in rows if due_day(r) == day)
        scored = []
        for hours, label in OPTIONS.items():
            res = run(HERE / "model.yaml", write(rows, {day: hours}, tmp), args.reps)
            scored.append((res["on_time_loaves_pct"], -(res["stale_pct"] or 0), hours, label, res))
            table.append(
                {
                    "due_day": day,
                    "loaves": loaves,
                    "mix": label,
                    "on_time_pct": res["on_time_loaves_pct"],
                    "stale_pct": res["stale_pct"],
                }
            )
        # A stale loaf (baked >24 h early) counts as bad as a late one.
        top = max(scored, key=lambda s: (s[0] + s[1], s[0]))
        best[day] = top[2]
        print(
            f"due {day} ({loaves} loaves): best mix {top[3]:26s} "
            f"on-time {top[0]}%  stale {-top[1]}%"
        )
    combined = run(
        HERE / "model.yaml",
        write(rows, best, HERE / "plans" / f"{Path(args.plan).stem}-best-mix.csv"),
        args.reps,
    )
    tmp.unlink()
    print(
        "combined:",
        {
            k: combined[k]
            for k in (
                "on_time_loaves_pct",
                "late_loaves_avg",
                "stale_pct",
                "baked_h_before_due_median",
                "baker_hours_per_week",
            )
        },
    )
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / f"mix_search-{Path(args.plan).stem}.json").write_text(
        json.dumps(
            {
                "best": {d: OPTIONS[h] for d, h in best.items()},
                "combined": combined,
                "tried": table,
            },
            indent=1,
        )
    )


if __name__ == "__main__":
    main()
