"""Draw the README charts for the Daily Manna twin.

Usage:  python examples/daily-manna/charts.py
Reads data/ and results/ (run analyze.py and mix_search.py first) and runs the twin
once for the week timeline. Writes images/*.png.
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import polars as pl  # noqa: E402
from analyze import ROOT, TWINFLOW, read  # noqa: E402
from build import OBSERVED_WINDOWS, ORIGIN  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

HERE = Path(__file__).parent
IMG = HERE / "images"
RES = HERE / "results"

# Reference palette, light mode, categorical slots in fixed order (dataviz skill).
SURFACE = "#ffffff"
INK = "#191919"
INK_2 = "#666666"
GRID = "#e6e6e6"
S1, S2, S3 = "#257de0", "#f47230", "#00b894"  # blue, orange, aqua: all-pairs safe
WAIT = "#cfd8e3"  # a recessive tint of slot 1 for clock time
WINDOW = "#f2f2f2"

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 10,
        "axes.edgecolor": GRID,
        "axes.labelcolor": INK_2,
        "axes.titlecolor": INK,
        "axes.titlesize": 13,
        "axes.titleweight": "bold",
        "axes.titlelocation": "left",
        "axes.titlepad": 30,
        "xtick.color": INK_2,
        "ytick.color": INK_2,
        "axes.grid": True,
        "grid.color": GRID,
        "grid.linewidth": 1,
        "axes.axisbelow": True,
        "figure.facecolor": SURFACE,
        "axes.facecolor": SURFACE,
        "legend.frameon": False,
        "savefig.dpi": 160,
        "savefig.bbox": "tight",
        "savefig.pad_inches": 0.25,
    }
)


def tidy(ax, grid_axis: str = "y") -> None:
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.grid(axis="x" if grid_axis == "y" else "y", visible=False)
    ax.tick_params(length=0)


def subtitle(ax, text: str) -> None:
    ax.text(0, 1.02, text, transform=ax.transAxes, color=INK_2, fontsize=10, va="bottom")


def save(fig, name: str) -> None:
    IMG.mkdir(exist_ok=True)
    fig.savefig(IMG / name)
    plt.close(fig)
    print(f"  images/{name}")


# --------------------------------------------------------------------- demand --
def weekly_demand() -> None:
    retail, wholesale = Counter(), Counter()
    week = lambda d: d - dt.timedelta(days=d.weekday())  # noqa: E731
    drops = {d["id"]: d for d in read("drops")}
    items = {i["id"]: i for i in read("drop_items")}
    paid = {o["id"] for o in read("orders") if o["status"] == "PAID"}
    for line in read("order_lines"):
        if line["orderId"] in paid:
            day = dt.date.fromisoformat(drops[items[line["dropItemId"]]["dropId"]]["dropDate"])
            retail[week(day)] += int(line["quantity"])
    dropoffs = {d["id"]: d for d in read("dropoffs") if d["status"] != "CANCELLED"}
    for line in read("dropoff_lines"):
        if line["dropoffId"] in dropoffs:
            day = dt.date.fromisoformat(dropoffs[line["dropoffId"]]["deliveryDate"])
            wholesale[week(day)] += int(line["quantityDelivered"] or line["quantityPlanned"])
    weeks = sorted(set(retail) | set(wholesale))
    x = range(len(weeks))
    w = [wholesale[k] for k in weeks]
    r = [retail[k] for k in weeks]
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.bar(x, w, width=0.55, color=S1, label="Wholesale (2 cafes)", edgecolor=SURFACE, lw=2)
    ax.bar(x, r, width=0.55, bottom=w, color=S2, label="Retail pre-orders", edgecolor=SURFACE, lw=2)
    for i, (a, b) in enumerate(zip(w, r, strict=True)):
        ax.text(i, a + b + 1.2, str(a + b), ha="center", color=INK, fontsize=9)
    ax.set_xticks(list(x), [k.strftime("%b %d") for k in weeks])
    ax.set_ylabel("Loaves delivered")
    ax.set_title("Loaves sold per week")
    total = sum(w) + sum(r)
    subtitle(
        ax,
        f"Week starting. {total} loaves in {len(weeks)} weeks; "
        f"wholesale is {100 * sum(w) / total:.0f}% of loaves.",
    )
    ax.legend(loc="upper left", ncols=2, bbox_to_anchor=(0, 1.0))
    ax.set_ylim(0, max(a + b for a, b in zip(w, r, strict=True)) * 1.22)
    tidy(ax)
    save(fig, "demand-weekly.png")


def typical_week() -> None:
    rows = list(csv.DictReader(open(HERE / "plans" / "typical-week.csv")))
    by = Counter()
    for r in rows:
        by[(ORIGIN + dt.timedelta(seconds=int(r["due_date"]))).strftime("%a")] += int(r["qty"])
    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
    vals = [by[d] for d in days]
    fig, ax = plt.subplots(figsize=(7, 3.6))
    ax.bar(days, vals, width=0.5, color=S1)
    for i, v in enumerate(vals):
        ax.text(i, v + 0.4, str(v), ha="center", color=INK, fontsize=10)
    ax.set_ylabel("Loaves due")
    ax.yaxis.set_major_locator(plt.MaxNLocator(integer=True))
    ax.set_title("A typical week: 49 loaves")
    subtitle(ax, "Average of the last 6 weeks of orders, by delivery day.")
    ax.set_ylim(0, max(vals) * 1.25)
    tidy(ax)
    save(fig, "demand-by-day.png")


# ------------------------------------------------------------------- timeline --
STEP_GROUP = {
    "mix": "hands",
    "preshape": "hands",
    "shape": "hands",
    "score": "hands",
    "pack": "hands",
    "bulk": "bulk",
    "rest": "bulk",
    "proof": "proof",
    "bake": "oven",
    "cool": "cool",
}
GROUP_STYLE = {
    "hands": (S2, "Hands-on (baker)"),
    "bulk": (WAIT, "Bulk ferment (clock)"),
    "proof": ("#9fc3ec", "Cold proof in fridge (clock)"),
    "oven": (S1, "In the oven"),
    "cool": ("#d9f2ec", "Cooling (clock)"),
}


def week_timeline() -> None:
    plan = HERE / "plans" / "typical-week-best-mix.csv"
    proc = subprocess.run(  # noqa: S603 -- fixed argv: our own twinflow binary and files
        [TWINFLOW, "run", str(HERE / "model.yaml"), "--plan", str(plan), "--reps", "1"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    run_dir = ROOT / re.search(r"dir:\s+(\S+)", proc.stdout).group(1)
    ev = pl.read_parquet(run_dir / "events.parquet")
    due = {r["work_order_id"]: int(r["due_date"]) for r in csv.DictReader(open(plan))}
    lots = sorted(due, key=lambda o: (due[o], o))
    t0 = min(int(r["start_date"]) for r in csv.DictReader(open(plan)))
    day0 = (ORIGIN + dt.timedelta(seconds=t0)).replace(hour=0, minute=0)
    h = lambda s: ((ORIGIN + dt.timedelta(seconds=s)) - day0).total_seconds() / 3600  # noqa: E731
    span = h(max(due.values())) + 6
    fig, ax = plt.subplots(figsize=(13, 7.5))
    days = int(span // 24) + 1
    for d in range(days):
        for a, b in OBSERVED_WINDOWS:
            if (day0 + dt.timedelta(days=d)).weekday() == 6:
                continue
            ha, hb = (int(a[:2]) + int(a[3:]) / 60), (int(b[:2]) + int(b[3:]) / 60)
            ax.axvspan(d * 24 + ha, d * 24 + hb, color=WINDOW, lw=0, zorder=0)
    for i, lot in enumerate(lots):
        rows = ev.filter(pl.col("lot_id") == lot)
        for r in rows.iter_rows(named=True):
            g = STEP_GROUP[r["location_id"].split("_")[0]]
            s0, s1 = h(r["actual_start"]), h(r["actual_end"])
            width = max(s1 - s0, 0.35) if g == "hands" else s1 - s0
            ax.barh(
                i,
                width,
                left=s0,
                height=0.62,
                color=GROUP_STYLE[g][0],
                zorder=3 if g == "hands" else 2,
            )
        ax.plot(h(due[lot]), i, marker="|", color=INK, markersize=11, mew=2, zorder=4)
    labels = []
    for o in lots:
        day = (ORIGIN + dt.timedelta(seconds=due[o])).strftime("%a")
        labels.append(f"{day} {o.split('-')[2].replace('_', ' ')}")
    ax.set_yticks(range(len(lots)), labels, fontsize=8)
    ax.invert_yaxis()
    ticks = [d * 24 for d in range(days + 1)]
    ax.set_xticks(ticks, [(day0 + dt.timedelta(days=d)).strftime("%a") for d in range(days + 1)])
    ax.set_xlim(0, span)
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=GRID)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.tick_params(length=0)
    ax.set_title("One week in the twin: every batch, mix to package")
    subtitle(
        ax,
        "Best mix rule. Gray bands = baker on shift (04-11, 13-15, 18-20, Mon-Sat). "
        "Black tick = due time. A gap after bulk = dough waiting for the baker.",
    )
    handles = [Patch(color=c, label=n) for c, n in GROUP_STYLE.values()]
    handles.append(Patch(color=WINDOW, label="Baker on shift"))
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.06), ncols=6, fontsize=9)
    save(fig, "week-timeline.png")


def one_batch_clock() -> None:
    """The 28-hour clock of one Original batch against the work windows."""
    steps = [
        ("Mix + folds", 0.27, "hands"),
        ("Bulk ferment 15 h", 15, "bulk"),
        ("Preshape", 0.17, "hands"),
        ("Rest", 0.5, "bulk"),
        ("Shape", 0.17, "hands"),
        ("Cold proof 12 h", 12, "proof"),
        ("Score", 0.1, "hands"),
        ("Bake 35 m", 0.58, "oven"),
        ("Cool 2 h", 2, "cool"),
        ("Pack", 0.1, "hands"),
    ]
    fig, ax = plt.subplots(figsize=(12, 2.6))
    for d in range(3):
        for a, b in OBSERVED_WINDOWS:
            ax.axvspan(d * 24 + int(a[:2]) - 13, d * 24 + int(b[:2]) - 13, color=WINDOW, lw=0)
    t = 0.0
    for name, dur, g in steps:
        ax.barh(0, max(dur, 0.25), left=t, height=0.5, color=GROUP_STYLE[g][0])
        if dur >= 2:
            ax.text(t + dur / 2, 0, name, ha="center", va="center", color=INK, fontsize=9)
        t += dur
    ax.annotate(
        "mix 1 PM",
        xy=(0, 0.28),
        xytext=(0, 0.62),
        ha="left",
        color=INK,
        fontsize=9,
        arrowprops={"arrowstyle": "-", "color": INK_2},
    )
    ax.annotate(
        f"ready {t:.0f} h later",
        xy=(t, 0.28),
        xytext=(t, 0.62),
        ha="right",
        color=INK,
        fontsize=9,
        arrowprops={"arrowstyle": "-", "color": INK_2},
    )
    ax.set_yticks([])
    ax.set_xlim(-1, 48)
    ax.set_ylim(-0.6, 0.9)
    hours = list(range(0, 49, 6))
    ax.set_xticks(hours, [f"{(h + 13) % 24:02d}:00" for h in hours])
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.tick_params(length=0)
    ax.grid(axis="y", visible=False)
    ax.set_title("One batch takes about 31 hours. Only 1 hour of it is hands-on.")
    subtitle(ax, "Original recipe steps from the proof app. Gray = baker on shift.")
    handles = [Patch(color=c, label=n) for c, n in GROUP_STYLE.values()]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.22), ncols=5, fontsize=9)
    save(fig, "batch-clock.png")


# ------------------------------------------------------------------ findings --
def scenarios() -> dict:
    return {r["scenario"]: r for r in json.load(open(RES / "economics.json"))["scenarios"]}


def where_loaves_wait() -> None:
    week = scenarios()["typical week"]
    w = week["wait_h"]
    names = {
        "baker": "Baker (off shift or busy)",
        "oven": "Oven",
        "fridge": "Fridge",
        "tubs": "Bulk tubs",
        "rack": "Cooling rack",
    }
    items = [(names[k], v) for k, v in w.items() if k in names]
    items.sort(key=lambda kv: kv[1])
    fig, ax = plt.subplots(figsize=(8, 3.4))
    ax.barh([n for n, _ in items], [v for _, v in items], height=0.5, color=S1)
    for i, (_, v) in enumerate(items):
        ax.text(v + 1, i, f"{v:.1f} h", va="center", color=INK, fontsize=9)
    ax.set_xlabel("Hours batches spent queued, per week (all batches added up)")
    ax.set_title("Bread waits for the baker's hours, not for equipment")
    subtitle(
        ax, "Typical week, 20 runs. Waiting for the baker is mostly dough ready while nobody is in."
    )
    ax.set_xlim(0, max(v for _, v in items) * 1.15)
    tidy(ax, "x")
    save(fig, "where-loaves-wait.png")


def baker_hours() -> None:
    s = scenarios()
    rows = [
        ("Today (49 loaves)", s["typical week"]["baker_hours_per_week"]),
        ("1.5x (78 loaves)", s["growth 1.5x"]["baker_hours_per_week"]),
        ("2x (98 loaves)", s["growth 2x"]["baker_hours_per_week"]),
    ]
    on_shift = sum(int(b[:2]) - int(a[:2]) for a, b in OBSERVED_WINDOWS) * 6
    fig, ax = plt.subplots(figsize=(8, 3.2))
    ax.barh([n for n, _ in rows], [v for _, v in rows], height=0.45, color=S2)
    for i, (_, v) in enumerate(rows):
        ax.text(v + 0.8, i, f"{v:.0f} h", va="center", color=INK, fontsize=9)
    ax.axvline(on_shift, color=INK_2, lw=1.5, ls=(0, (6, 4)))
    ax.text(
        on_shift - 0.8,
        0,
        f"On shift:\n{on_shift} h/week",
        ha="right",
        va="center",
        color=INK_2,
        fontsize=9,
    )
    ax.set_xlim(0, on_shift * 1.05)
    ax.invert_yaxis()
    ax.set_xlabel("Hands-on hours per week")
    ax.set_title("Hands-on work fills a fifth of the baker's week, even at 2x")
    subtitle(ax, "Mix, folds, shaping, scoring and packing. Ferments and bakes run on their own.")
    tidy(ax, "x")
    save(fig, "baker-hours.png")


def mix_tradeoff() -> None:
    s = scenarios()
    best = json.load(open(RES / "mix_search.json"))["combined"]
    rules = [
        ("4 AM, 2 days before (base)", s["typical week"]),
        ("1 PM, 2 days before", s["typical week, mix at 1pm"]),
        ("6 PM, 2 days before", s["typical week, mix at 6pm"]),
        ("6 PM, 3 days before", s["typical, mix 6pm 3 days out"]),
        ("Best rule per drop day", best),
    ]
    panels = [
        ("on_time_loaves_pct", "Loaves on time", "higher is better"),
        ("stale_pct", "Loaves baked >24 h early", "lower is better"),
        ("overferment_pct", "Batches over-fermented", "dough waited >2 h after bulk"),
    ]
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.8), sharey=True)
    names = [n for n, _ in rules]
    for ax, (key, title, note) in zip(axes, panels, strict=True):
        vals = [r[key] for _, r in rules]
        colors = [S3 if n.startswith("Best") else S1 for n in names]
        ax.barh(names, vals, height=0.5, color=colors)
        for k, v in enumerate(vals):
            ax.text(v + 2, k, f"{v:.0f}%", va="center", color=INK, fontsize=9)
        ax.set_xlim(0, 118)
        ax.set_xticks([0, 50, 100], ["0", "50%", "100%"])
        ax.set_title(title, fontsize=11, pad=8)
        ax.set_xlabel(note, fontsize=9)
        tidy(ax, "x")
    axes[0].invert_yaxis()
    fig.suptitle(
        "When you mix decides on-time, freshness and over-ferment",
        x=0.01,
        ha="left",
        fontsize=13,
        fontweight="bold",
        color=INK,
        y=1.04,
    )
    fig.text(
        0.01,
        0.955,
        "Typical week, 20 runs each. Green = the best rule per drop day.",
        color=INK_2,
        fontsize=10,
    )
    save(fig, "mix-tradeoff.png")


def growth_fixes() -> None:
    g = json.load(open(RES / "best_mix_growth.json"))
    rows = [
        ("Today, best mix rule", g["typical-week.csv model.yaml"]),
        ("1.5x, best mix rule", g["growth-1.5x.csv model.yaml"]),
        ("2x, best mix rule", g["growth-2x.csv model.yaml"]),
        ("2x + 3 loaves per oven", g["growth-2x.csv variants/oven-6-slots.yaml"]),
        ("2x + a third oven", g["growth-2x.csv variants/oven-8-slots.yaml"]),
        ("2x + a second baker", g["growth-2x.csv variants/second-baker.yaml"]),
        ("2x + one long day 04-20", g["growth-2x.csv variants/straight-04-20.yaml"]),
        ("2x + Sunday 6-8 PM", g["growth-2x.csv variants/sunday-evening.yaml"]),
        ("2x with a 24-banneton fridge", g["growth-2x.csv variants/fridge-24.yaml"]),
        ("2x without the evening window", g["growth-2x.csv variants/no-evening.yaml"]),
    ]
    base = rows[2][1]["on_time_loaves_pct"]
    fig, ax = plt.subplots(figsize=(9, 5.2))
    vals = [r["on_time_loaves_pct"] for _, r in rows]
    colors = [S1 if k < 3 else (S2 if v < base else S3) for k, v in enumerate(vals)]
    ax.barh([n for n, _ in rows], vals, height=0.5, color=colors)
    for k, v in enumerate(vals):
        ax.text(v + 0.8, k, f"{v:.0f}%", va="center", color=INK, fontsize=9)
    ax.invert_yaxis()
    ax.set_xlim(0, 108)
    ax.set_xlabel("Loaves on time (%)")
    ax.set_title("Growth: ovens and a helper add only a few points")
    subtitle(ax, "20 runs each, best mix rule. Your hours in the kitchen matter most.")
    handles = [
        Patch(color=S1, label="Volume, no change"),
        Patch(color=S3, label="Helps vs 2x"),
        Patch(color=S2, label="Hurts vs 2x"),
    ]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.4, -0.13), ncols=3, fontsize=9)
    tidy(ax, "x")
    save(fig, "growth-fixes.png")


def cost_per_loaf() -> None:
    econ = json.load(open(RES / "economics.json"))["economics"]
    names = ["Original", "Roasted Garlic Rosemary", "Cinnamon Sugar", "Jalapeño Cheddar"]
    oven = econ["power_per_loaf"] + econ["oven_wear_per_loaf"]
    labor = econ["labor_per_loaf"]
    fig, ax = plt.subplots(figsize=(9, 3.8))
    for i, n in enumerate(names):
        b = econ["breads"][n]
        ing = b["ingredients"]
        ax.barh(i, ing, height=0.5, color=S1, edgecolor=SURFACE, lw=2)
        ax.barh(i, labor, left=ing, height=0.5, color=S2, edgecolor=SURFACE, lw=2)
        ax.barh(i, oven, left=ing + labor, height=0.5, color=S3, edgecolor=SURFACE, lw=2)
        total = ing + labor + oven
        ax.text(total + 0.15, i, f"${total:.2f}", va="center", color=INK, fontsize=9)
        ax.plot(b["wholesale_price"], i, marker="|", color=INK, markersize=16, mew=2)
        ax.text(
            b["wholesale_price"],
            i - 0.36,
            f"wholesale ${b['wholesale_price']:.0f}",
            ha="center",
            color=INK_2,
            fontsize=8,
        )
    ax.set_yticks(range(len(names)), names)
    ax.invert_yaxis()
    ax.set_xlim(0, 13.5)
    ax.set_xlabel("Dollars per loaf")
    ax.set_title("Cost per loaf: labor is the biggest slice")
    subtitle(ax, "Labor at $20/h of hands-on time. Card fees not included. Tick = wholesale price.")
    handles = [
        Patch(color=S1, label="Ingredients + bag"),
        Patch(color=S2, label="Labor"),
        Patch(color=S3, label="Oven power + wear"),
    ]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.18), ncols=3, fontsize=9)
    tidy(ax, "x")
    save(fig, "cost-per-loaf.png")


def main() -> None:
    weekly_demand()
    typical_week()
    one_batch_clock()
    week_timeline()
    where_loaves_wait()
    baker_hours()
    mix_tradeoff()
    growth_fixes()
    cost_per_loaf()


if __name__ == "__main__":
    main()
