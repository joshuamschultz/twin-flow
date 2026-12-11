"""Run the Daily Manna twin across plans and what-ifs, then price the results.

Usage:  python examples/daily-manna/analyze.py [--reps 20]
Writes results/scenarios.csv, results/economics.json and prints a summary.
Run build.py first.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
DATA = HERE / "data"
OUT = HERE / "results"
TWINFLOW = str(Path(sys.executable).parent / "twinflow")

# Steps the baker does by hand. A loaf queued here waits for the baker (busy or off shift).
HAND = ("mix", "preshape", "shape", "score", "pack")

# Money the proof app does not hold.
STRIPE_PCT, STRIPE_FIXED = 0.029, 0.30  # standard card fee; the app records $0 fees
PREHEAT_H = 0.75  # oven preheat per bake session, per oven
OVEN_KW_AVG = 3.5  # average draw; the app's 10 kW is the nameplate peak


def read(name: str) -> list[dict[str, str]]:
    with open(DATA / f"{name}.csv", newline="") as fh:
        return list(csv.DictReader(fh))


# ------------------------------------------------------------------ simulate --
def run(model: Path, plan: Path, reps: int) -> dict:
    proc = subprocess.run(  # noqa: S603 -- fixed argv: our own twinflow binary and our files
        [TWINFLOW, "run", str(model), "--plan", str(plan), "--reps", str(reps)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    run_dir = Path(re.search(r"dir:\s+(\S+)", proc.stdout).group(1))
    detail = json.loads((run_dir / "run_detail.json").read_text())
    kpis = json.loads((run_dir / "kpis.json").read_text())
    out = summarize(detail, kpis, plan, reps)
    out.update(freshness(run_dir, plan))
    return out


def freshness(run_dir: Path, plan: Path) -> dict:
    """Hours from oven to due time, per loaf, over all replications.

    The app allows Original 0 days early and flavors 1-2 days (recipes.maxDaysEarly).
    A loaf baked more than 24 h before it is due counts as stale here.
    """
    import polars as pl

    due = {r["work_order_id"]: int(r["due_date"]) for r in csv.DictReader(open(plan))}
    files = sorted((run_dir / "replications").glob("replication-*/*/events.parquet")) or [
        run_dir / "events.parquet"
    ]
    bakes = pl.concat(
        [pl.read_parquet(f).filter(pl.col("location_id").str.starts_with("bake_")) for f in files]
    )
    ahead = [
        (due[lot] - end) / 3600
        for lot, end in zip(bakes["lot_id"], bakes["actual_end"], strict=True)
        if lot in due
    ]
    if not ahead:
        return {"baked_h_before_due_median": None, "stale_pct": None, "overferment_pct": None}
    return {
        "baked_h_before_due_median": round(statistics.median(ahead), 1),
        "stale_pct": round(100 * sum(a > 24 for a in ahead) / len(ahead), 1),
        "overferment_pct": overferment_pct(files),
    }


# Dough that finishes bulk must be preshaped soon: it sits at room temperature.
OVERFERMENT_GRACE_S = 2 * 3600


def overferment_pct(files: list[Path]) -> float:
    """Share of batches whose dough waited more than 2 h after bulk before preshape."""
    import polars as pl

    late = total = 0
    for f in files:
        ev = pl.read_parquet(f).select("location_id", "lot_id", "actual_start", "actual_end")
        bulk_end = {
            lot: end
            for loc, lot, end in zip(ev["location_id"], ev["lot_id"], ev["actual_end"], strict=True)
            if loc.startswith("bulk_")
        }
        for loc, lot, start in zip(
            ev["location_id"], ev["lot_id"], ev["actual_start"], strict=True
        ):
            if loc.startswith("preshape_") and lot in bulk_end:
                total += 1
                late += start - bulk_end[lot] > OVERFERMENT_GRACE_S
    return round(100 * late / total, 1) if total else 0.0


def summarize(detail: dict, kpis: dict, plan: Path, reps: int) -> dict:
    qty = {r["work_order_id"]: int(r["qty"]) for r in csv.DictReader(open(plan))}
    weeks = max(
        1.0,
        (
            max(int(r["due_date"]) for r in csv.DictReader(open(plan)))
            - min(int(r["start_date"]) for r in csv.DictReader(open(plan)))
        )
        / 604800,
    )
    states = detail["per_rep"]["due_state_by_order"]
    late_loaves = [sum(qty[o] for o, s in states.items() if s[i] == "late") for i in range(reps)]
    lateness = detail["per_rep"]["lateness_by_order"]
    late_h = [v / 3600 for rep in lateness for v in rep.values() if v > 0]
    waits = defaultdict(float)
    for loc, sec in detail["queue_wait_s"].items():
        step = loc.split("_")[0]
        key = (
            "baker"
            if step in HAND
            else {
                "bake": "oven",
                "proof": "fridge",
                "bulk": "tubs",
                "cool": "rack",
                "rest": "bench space",
            }[step]
        )
        waits[key] += sec / 3600
    loaves = sum(qty.values())
    return {
        "loaves": loaves,
        "weeks": round(weeks, 2),
        "on_time_loaves_pct": round(100 * (1 - statistics.mean(late_loaves) / loaves), 1),
        "late_loaves_avg": round(statistics.mean(late_loaves), 1),
        "late_loaves_worst": max(late_loaves),
        "hours_late_median": round(statistics.median(late_h), 1) if late_h else 0.0,
        "baker_hours_per_week": round(
            kpis["labor_hours_by_pool_skill"]["bakers"]["bake"] / weeks, 1
        ),
        "wait_h": {k: round(v, 1) for k, v in sorted(waits.items(), key=lambda kv: -kv[1])},
    }


# ----------------------------------------------------------------- economics --
def unit_costs() -> dict[str, float]:
    """$ per base unit (g or each). Purchases first; the app's avgCost is negative for some."""
    spent, got = Counter(), Counter()
    for p in read("purchases"):
        spent[p["ingredientId"]] += float(p["totalCost"])
        got[p["ingredientId"]] += float(p["baseQuantity"])
    out = {}
    for i in read("ingredients"):
        if got[i["id"]] > 0:
            out[i["id"]] = spent[i["id"]] / got[i["id"]]
        else:
            out[i["id"]] = max(0.0, float(i["avgCost"] or 0))
    return out


def ingredient_cost_per_loaf() -> dict[str, dict]:
    recipes = {r["id"]: r for r in read("recipes")}
    lines = read("recipe_lines")
    cost = unit_costs()
    names = {i["id"]: i["name"] for i in read("ingredients")}
    bag = next(i for i, n in names.items() if n == "Bread Bag")

    def batch_cost(rid: str) -> float:
        total = 0.0
        for line in lines:
            if line["recipeId"] != rid:
                continue
            if line["subRecipeId"]:
                sub = recipes[line["subRecipeId"]]
                total += (
                    batch_cost(sub["id"])
                    / float(sub["yieldQuantity"])
                    * float(line["baseQuantity"])
                )
            else:
                total += cost[line["ingredientId"]] * float(line["baseQuantity"])
        return total

    out = {}
    for rid, r in recipes.items():
        if r["isComponent"] == "t":
            continue
        y = float(r["yieldQuantity"])
        per = batch_cost(rid) / y
        has_bag = any(line["recipeId"] == rid and line["ingredientId"] == bag for line in lines)
        out[r["name"]] = {
            "ingredients": round(per, 2) + (0 if has_bag else round(cost[bag], 2)),
            "retail_price": float(r["sellPrice"] or 0),
        }
    return out


def channel_history() -> dict:
    """Real loaves and dollars by channel, Oct 2 - Dec 12 2026."""
    recipes = {r["id"]: r["name"] for r in read("recipes")}
    items = {i["id"]: i for i in read("drop_items")}
    orders = {o["id"]: o for o in read("orders") if o["status"] == "PAID"}
    retail = Counter()
    retail_rev = 0.0
    for line in read("order_lines"):
        if line["orderId"] in orders:
            retail[recipes[items[line["dropItemId"]]["recipeId"]]] += int(line["quantity"])
            retail_rev += float(line["lineTotal"])
    dropoffs = {d["id"]: d for d in read("dropoffs") if d["status"] != "CANCELLED"}
    accounts = {a["id"]: a["name"] for a in read("wholesale_accounts")}
    wholesale = Counter()
    by_account = Counter()
    wholesale_rev = 0.0
    for line in read("dropoff_lines"):
        if line["dropoffId"] not in dropoffs:
            continue
        q = int(line["quantityDelivered"] or line["quantityPlanned"])
        wholesale[recipes[line["recipeId"]]] += q
        by_account[accounts[dropoffs[line["dropoffId"]]["accountId"]]] += q
        wholesale_rev += q * float(line["unitPrice"])
    return {
        "retail_loaves": sum(retail.values()),
        "retail_revenue": round(retail_rev, 2),
        "retail_orders": len(orders),
        "wholesale_loaves": sum(wholesale.values()),
        "wholesale_revenue": round(wholesale_rev, 2),
        "wholesale_by_account": dict(by_account),
        "loaves_by_bread": dict((retail + wholesale).most_common()),
        "purchases_total": round(sum(float(p["totalCost"]) for p in read("purchases")), 2),
    }


def loaf_economics(baker_h_per_loaf: float, oven_slot_h_per_loaf: float) -> dict:
    bakery = read("bakery")[0]
    labor_rate = float(bakery["laborRatePerHour"])
    kwh = float(bakery["powerRatePerKwh"])
    eq = {e["name"]: e for e in read("equipment")}
    oven = eq["GE Cafe 1"]
    oven_dep_h = (
        float(oven["purchaseCost"])
        / float(oven["usefulLifeYears"])
        / float(oven["expectedHoursPerYear"])
    )
    # A slot-hour is half an oven-hour (2 loaves per oven). Preheat spread over a 9-loaf session.
    oven_h = oven_slot_h_per_loaf / 2 + PREHEAT_H / 9
    power = oven_h * OVEN_KW_AVG * kwh
    dep = oven_h * oven_dep_h
    labor = baker_h_per_loaf * labor_rate
    ing = ingredient_cost_per_loaf()
    hist = channel_history()
    retail_fee = (
        hist["retail_revenue"] * STRIPE_PCT + hist["retail_orders"] * STRIPE_FIXED
    ) / hist["retail_loaves"]
    out = {
        "labor_per_loaf": round(labor, 2),
        "power_per_loaf": round(power, 2),
        "oven_wear_per_loaf": round(dep, 2),
        "card_fee_per_retail_loaf": round(retail_fee, 2),
        "labor_rate": labor_rate,
        "breads": {},
    }
    for name, row in ing.items():
        base = row["ingredients"] + power + dep
        retail = row["retail_price"] or 12.0
        wholesale = 10.0 if name == "Original" else 12.0
        out["breads"][name] = {
            "ingredients": row["ingredients"],
            "cost_before_labor": round(base, 2),
            "cost_with_labor": round(base + labor, 2),
            "retail_price": retail,
            "retail_margin": round(retail - retail_fee - base - labor, 2),
            "wholesale_price": wholesale,
            "wholesale_margin": round(wholesale - base - labor, 2),
        }
    out["history"] = hist
    return out


# ---------------------------------------------------------------------- main --
SCENARIOS = [
    # (name, model, plan)
    ("replay: real Oct-Dec", "model.yaml", "replay.csv"),
    ("replay: app hours only (04-09)", "variants/app-hours.yaml", "replay.csv"),
    ("replay, mix at 1pm", "model.yaml", "replay-mix-1pm.csv"),
    ("replay, mix at 6pm", "model.yaml", "replay-mix-6pm.csv"),
    ("replay, mix 6pm 3 days out", "model.yaml", "replay-mix-6pm-3-days-out.csv"),
    ("typical week, mix at 1pm", "model.yaml", "typical-week-mix-1pm.csv"),
    ("typical week, mix at 6pm", "model.yaml", "typical-week-mix-6pm.csv"),
    ("typical, mix 6pm 3 days out", "model.yaml", "typical-week-mix-6pm-3-days-out.csv"),
    ("busy real week (Nov 9)", "model.yaml", "busy-week.csv"),
    ("typical week", "model.yaml", "typical-week.csv"),
    ("typical week, no evening window", "variants/no-evening.yaml", "typical-week.csv"),
    ("typical week, 1 loaf per oven", "variants/oven-2-slots.yaml", "typical-week.csv"),
    ("growth 1.5x", "model.yaml", "growth-1.5x.csv"),
    ("growth 1.5x, 3 per oven", "variants/oven-6-slots.yaml", "growth-1.5x.csv"),
    ("growth 1.5x, second baker", "variants/second-baker.yaml", "growth-1.5x.csv"),
    ("growth 2x", "model.yaml", "growth-2x.csv"),
    ("growth 2x, 3 per oven", "variants/oven-6-slots.yaml", "growth-2x.csv"),
    ("growth 2x, third oven (8 slots)", "variants/oven-8-slots.yaml", "growth-2x.csv"),
    ("growth 2x, second baker", "variants/second-baker.yaml", "growth-2x.csv"),
    ("growth 2x, 3 per oven + 2nd baker", "variants/oven-6-second-baker.yaml", "growth-2x.csv"),
    ("growth 2x, fridge 24", "variants/fridge-24.yaml", "growth-2x.csv"),
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=20)
    args = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    rows = []
    for name, model, plan in SCENARIOS:
        res = run(HERE / model, HERE / "plans" / plan, args.reps)
        res = {"scenario": name, **res}
        rows.append(res)
        w = ", ".join(f"{k} {v}h" for k, v in list(res["wait_h"].items())[:3])
        print(
            f"{name:36s} {res['loaves']:4d} loaves  on-time {res['on_time_loaves_pct']:5.1f}%  "
            f"late {res['late_loaves_avg']:5.1f} (worst {res['late_loaves_worst']})  "
            f"baker {res['baker_hours_per_week']:4.1f} h/wk  "
            f"stale {res['stale_pct']}% overferment {res['overferment_pct']}%  waits: {w}"
        )
    with open(OUT / "scenarios.csv", "w", newline="") as fh:
        flat = [
            {
                **{k: v for k, v in r.items() if k != "wait_h"},
                **{f"wait_{k}_h": v for k, v in r["wait_h"].items()},
            }
            for r in rows
        ]
        cols = sorted(
            {k for r in flat for k in r},
            key=lambda k: list(flat[0]).index(k) if k in flat[0] else 99,
        )
        w = csv.DictWriter(fh, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        w.writerows(flat)

    week = next(r for r in rows if r["scenario"] == "typical week")
    # Each loaf holds one oven slot for the 35-minute bake (from the app's process steps).
    econ = loaf_economics(week["baker_hours_per_week"] / week["loaves"], 35 / 60)
    (OUT / "economics.json").write_text(
        json.dumps({"scenarios": rows, "economics": econ}, indent=1)
    )
    print(json.dumps({k: v for k, v in econ.items() if k != "breads"}, indent=1))
    for name, b in econ["breads"].items():
        print(
            f"  {name:34s} ingr ${b['ingredients']:.2f}  all-in ${b['cost_with_labor']:.2f}  "
            f"retail ${b['retail_price']:.0f} -> ${b['retail_margin']:.2f}  "
            f"wholesale ${b['wholesale_price']:.0f} -> ${b['wholesale_margin']:.2f}"
        )


if __name__ == "__main__":
    main()
