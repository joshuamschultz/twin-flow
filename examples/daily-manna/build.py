"""Build the Daily Manna sourdough twin from a snapshot of the proof app's database.

Reads the CSV snapshot in ./data (exported read-only from the proof Postgres on
Railway) and writes:

  model.yaml                  the twin: one chain per bread, shared ovens/fridge/bench/baker
  plans/replay.csv            every real batch baked Oct 3 - Dec 12 2026, with its real due time
  plans/busy-saturday.csv     the biggest real week (Nov 9 - Nov 14, 42-loaf Saturday)
  plans/typical-week.csv      one forward week built from the last 6 weeks of orders
  plans/growth-1.5x.csv       the typical week with 50% more loaves
  plans/growth-2x.csv         the typical week with twice the loaves
  variants/*.yaml             one named change each (the what-ifs)

Usage:  python examples/daily-manna/build.py
Every number that is NOT in the proof data is in ASSUMPTIONS below, in one place.
"""

from __future__ import annotations

import copy
import csv
import datetime as dt
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

HERE = Path(__file__).parent
DATA = HERE / "data"
TZ = ZoneInfo("America/Chicago")
UTC = ZoneInfo("UTC")

# Simulation second 0. A Monday, 04:00 local, before the first real batch.
ORIGIN = dt.datetime(2026, 9, 28, 4, 0, tzinfo=TZ)

# ---------------------------------------------------------------- ASSUMPTIONS --
# Numbers the proof app does not hold. Each one is a what-if in variants/.
# When the baker is really working, read from the times batches were started and
# finished in the app (Oct-Dec 2026). The app's own setting is 04:00-09:00; the taps show
# three windows. variants/app-hours.yaml runs the app's setting instead.
OBSERVED_WINDOWS = [("04:00", "11:00"), ("13:00", "15:00"), ("18:00", "20:00")]

ASSUMPTIONS = {
    "oven_slots": 4,  # 2 GE Cafe ovens x 2 Dutch ovens each. App has no capacity set.
    "fridge_bannetons": 48,  # Garage fridge. App has no capacity set.
    "bulk_tubs": 14,  # App lists 1 "Food Bin"; 12+ doughs bulk at once on big Saturdays.
    "rack_loaves": 60,  # Cooling rack space.
    "starter_jar_g": 6000,  # Most ripe starter on hand after one feed.
    "starter_reorder_g": 2000,
    "bake_load_s": 60,  # Score (6 min per 6 loaves = 1 min/loaf) and load into the oven.
    "cycle_time_cv": 0.10,  # Hand work and ferments vary about +/-10%.
}

# The proof app's Original recipe holds the only full process. Minutes, from process_steps.
# Every bread uses it; the other recipes have no steps of their own in the app.
STEP_MIN = {
    "mix": 10 + 2,  # Mix, then add salt & water
    "bulk_hold": 60 + 4 * 30 + 720,  # autolyse + 4 fold waits + bulk "until it doubles"
    "folds": 4 * 1,  # 4 coil folds, hands-on
    "preshape": 10,
    "bench_rest": 30,
    "shape": 10,  # shape & basket, whole batch
    "proof": 720,  # cold proof in the garage fridge
    "bake": 35,
    "cool": 120,
    "package_per_6": 5,  # package & label, per 6 loaves
}

SLUG = {
    "Original": "original",
    "Roasted Garlic Rosemary": "garlic_rosemary",
    "Jalapeño Cheddar": "jalapeno_cheddar",
    "Pumpkin Cinnamon Sugar": "pumpkin",
    "Blueberry Lemon": "blueberry_lemon",
    "Apple Cinnamon": "apple_cinnamon",
    "Chili Crunch, Cheddar, Scallions": "chili_crunch",
    "Cinnamon Sugar": "cinnamon_sugar",
    "Honey & Oat": "honey_oat",
}


def read(name: str) -> list[dict[str, str]]:
    with open(DATA / f"{name}.csv", newline="") as fh:
        return list(csv.DictReader(fh))


def secs(when: dt.datetime) -> int:
    return int((when - ORIGIN).total_seconds())


def local(ts: str) -> dt.datetime:
    return dt.datetime.fromisoformat(ts).replace(tzinfo=UTC).astimezone(TZ)


def at(day: dt.date, hh: int, mm: int = 0) -> dt.datetime:
    return dt.datetime(day.year, day.month, day.day, hh, mm, tzinfo=TZ)


def mix_day(bake_day: dt.date) -> dt.date:
    """Mix two days before the bake (bulk overnight, shape, cold proof overnight).

    Sunday is closed, so a Sunday mix moves back to Saturday.
    """
    day = bake_day - dt.timedelta(days=2)
    return day - dt.timedelta(days=1) if day.weekday() == 6 else day


# ------------------------------------------------------------------ the model --
def starter_per_loaf(recipes, lines) -> dict[str, float]:
    starter_id = next(r["id"] for r in recipes if r["name"] == "Sourdough Starter")
    out = {}
    for r in recipes:
        grams = sum(
            float(line["baseQuantity"])
            for line in lines
            if line["recipeId"] == r["id"] and line["subRecipeId"] == starter_id
        )
        if grams and float(r["yieldQuantity"]):
            out[r["id"]] = grams / float(r["yieldQuantity"])
    return out


def chain(slug: str, starter_g: float) -> list[dict]:
    m = STEP_MIN
    a = ASSUMPTIONS
    hand = {"labor_skill": "bake", "shift_crossing": "pause"}
    clock = {"labor_skill": None}
    steps = [
        # Mix + the 4 coil folds: the baker must be on hand. The folds are charged here.
        (
            "mix",
            {
                "time_model": {"kind": "batch_hold", "seconds": (m["mix"] + m["folds"]) * 60},
                "machine": "bench_m",
                "setup_key": "grp_bench",
                "material": {"stock": "starter", "qty": round(starter_g), "uom": "g"},
                **hand,
            },
        ),
        # Bulk is clock time. The dough is ready when it is ready; it waits for the baker.
        (
            "bulk",
            {
                "time_model": {"kind": "batch_hold", "seconds": m["bulk_hold"] * 60},
                "machine": "tub_m",
                "capacity": a["bulk_tubs"],
                "setup_key": "grp_tub",
                **clock,
            },
        ),
        # Preshape and shape scale with loaves: the app's 10 minutes is for a 6-loaf batch.
        (
            "preshape",
            {
                "time_model": {"kind": "rate_based", "rate": round(6 / (m["preshape"] * 60), 6)},
                "machine": "bench_m",
                "setup_key": "grp_bench",
                "dispatch": "edd",
                **hand,
            },
        ),
        (
            "rest",
            {
                "time_model": {"kind": "batch_hold", "seconds": m["bench_rest"] * 60},
                "machine": "rest_m",
                "capacity": 30,
                "setup_key": "grp_rest",
                **clock,
            },
        ),
        (
            "shape",
            {
                "time_model": {"kind": "rate_based", "rate": round(6 / (m["shape"] * 60), 6)},
                "machine": "bench_m",
                "setup_key": "grp_bench",
                "dispatch": "edd",
                "split_output": True,
                **hand,
            },
        ),
        (
            "proof",
            {
                "time_model": {"kind": "batch_hold", "seconds": m["proof"] * 60},
                "machine": "fridge_m",
                "capacity": a["fridge_bannetons"],
                "setup_key": "grp_fridge",
                **clock,
            },
        ),
        # Score and load needs the baker. The bake itself is clock time: a loaf that goes in
        # at 19:55 comes out at 20:30; the baker does not leave it in the oven overnight.
        (
            "score",
            {
                "time_model": {"kind": "batch_hold", "seconds": a["bake_load_s"]},
                "machine": "score_m",
                "setup_key": "grp_score",
                "dispatch": "edd",
                **hand,
            },
        ),
        (
            "bake",
            {
                "time_model": {"kind": "batch_hold", "seconds": m["bake"] * 60},
                "machine": "oven_m",
                "capacity": a["oven_slots"],
                "setup_key": "grp_oven",
                "dispatch": "edd",
                **clock,
            },
        ),
        (
            "cool",
            {
                "time_model": {"kind": "batch_hold", "seconds": m["cool"] * 60},
                "machine": "rack_m",
                "capacity": a["rack_loaves"],
                "setup_key": "grp_rack",
                **clock,
            },
        ),
        (
            "pack",
            {
                "time_model": {
                    "kind": "rate_based",
                    "rate": round(6 / (m["package_per_6"] * 60), 6),
                },
                "machine": "pack_m",
                "setup_key": "grp_pack",
                "dispatch": "edd",
                **hand,
            },
        ),
    ]
    things = [f"order_{slug}"] + [f"{s}_{slug}" for s, _ in steps[:-1]] + [slug]
    out = []
    for i, (step, body) in enumerate(steps):
        loc = {
            "name": f"{step}_{slug}",
            "consumes": [{"thing": things[i], "qty": 1, "uom": "loaf"}],
            "emits": [{"thing": things[i + 1], "qty": 1, "uom": "loaf"}],
        }
        loc.update(body)
        out.append(loc)
    return out


N_STEPS = 10


def build_model(recipes, lines) -> dict:
    per_loaf = starter_per_loaf(recipes, lines)
    batches = [b for b in read("batches") if b["status"] != "CANCELLED"]
    size = defaultdict(list)
    for b in batches:
        size[b["recipeId"]].append(float(b["plannedUnits"]))

    locations, routing, part_types = [], [], []
    for r in recipes:
        if r["name"] not in SLUG:
            continue
        slug = SLUG[r["name"]]
        typical = statistics.median(size[r["id"]]) if size[r["id"]] else float(r["yieldQuantity"])
        locations += chain(slug, per_loaf.get(r["id"], 100.0) * typical)
        routing.append({"part": slug, "steps": [loc["name"] for loc in locations[-N_STEPS:]]})
        part_types += [
            {"name": loc["consumes"][0]["thing"], "uom": "loaf", "attributes": {}}
            for loc in locations[-N_STEPS:]
        ] + [{"name": slug, "uom": "loaf", "attributes": {}}]

    bakery = read("bakery")[0]
    days = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
    work_days = [days[int(d) - 1] for d in bakery["workDays"].strip("{}").split(",")]
    machines = ["bench_m", "tub_m", "rest_m", "fridge_m", "score_m", "oven_m", "rack_m", "pack_m"]
    return {
        "defaults": {"cycle_time_cv": ASSUMPTIONS["cycle_time_cv"]},
        "stocks": [
            {
                "name": "starter",
                "uom": "g",
                "initial": ASSUMPTIONS["starter_jar_g"],
                "reorder_point": ASSUMPTIONS["starter_reorder_g"],
                "refill_to": ASSUMPTIONS["starter_jar_g"],
                "lead_time": 600 * 60,
            }
        ],
        "machines": [{"name": m} for m in machines],
        "labor": {
            "pools": [
                {
                    "name": "bakers",
                    "headcount": int(bakery["bakerCount"]),
                    "skills": ["bake"],
                    "calendar": {
                        "timezone": bakery["timezone"],
                        "origin": ORIGIN.isoformat(),
                        "weekly": [
                            {"days": work_days, "start": a, "end": b} for a, b in OBSERVED_WINDOWS
                        ],
                    },
                }
            ]
        },
        "part_types": [{"name": "starter", "uom": "g", "attributes": {}}] + part_types,
        "locations": locations,
        "routing": routing,
        "processes": [],
        "bom": [],
    }


# ------------------------------------------------------------------- the plans --
def replay_plan(recipes) -> list[dict]:
    """One work order per real batch, released on its mix day, due at its real due time."""
    name = {r["id"]: r["name"] for r in recipes}
    rows = []
    for b in read("batches"):
        if b["status"] == "CANCELLED" or name[b["recipeId"]] not in SLUG:
            continue
        bake = dt.date.fromisoformat(b["bakeDate"])
        due = local(b["dueAt"]) if b["dueAt"] else at(bake, 8)
        bake = min(bake, due.date())  # some batches are due the day before their bakeDate
        start = at(mix_day(bake), 4)
        if secs(start) < 0:
            continue
        rows.append(
            {
                "work_order_id": f"b-{b['id'][-8:]}",
                "part": SLUG[name[b["recipeId"]]],
                "qty": int(float(b["actualUnits"] or b["plannedUnits"])),
                "start_date": secs(start),
                "due_date": secs(due),
                "priority": 0,
                "_bake": bake,
            }
        )
    rows.sort(key=lambda r: (r["start_date"], r["work_order_id"]))
    return rows


def typical_week(recipes) -> list[dict]:
    """A forward week (Mon Dec 14 - Sat Dec 19) from the last 6 weeks of real demand.

    Demand = wholesale drop-offs + paid retail pre-orders, by weekday of delivery and bread.
    Breads no longer on the menu are counted as the current seasonal flavor (Cinnamon Sugar).
    """
    name = {r["id"]: r["name"] for r in recipes}
    active = {r["id"] for r in recipes if r["isActive"] == "t"}
    seasonal = next(r["id"] for r in recipes if r["name"] == "Cinnamon Sugar")
    since = dt.date(2026, 11, 2)
    weeks = 6
    demand: dict[tuple[int, str], float] = Counter()
    dropoffs = {d["id"]: d for d in read("dropoffs")}
    for line in read("dropoff_lines"):
        d = dropoffs[line["dropoffId"]]
        day = dt.date.fromisoformat(d["deliveryDate"])
        if d["status"] == "CANCELLED" or day < since:
            continue
        rid = line["recipeId"] if line["recipeId"] in active else seasonal
        demand[(day.weekday(), rid)] += int(line["quantityDelivered"] or line["quantityPlanned"])
    drops = {d["id"]: d for d in read("drops")}
    items = {i["id"]: i for i in read("drop_items")}
    orders = {o["id"]: o for o in read("orders") if o["status"] == "PAID"}
    for line in read("order_lines"):
        if line["orderId"] not in orders:
            continue
        item = items[line["dropItemId"]]
        day = dt.date.fromisoformat(drops[item["dropId"]]["dropDate"])
        if day < since:
            continue
        rid = item["recipeId"] if item["recipeId"] in active else seasonal
        demand[(day.weekday(), rid)] += int(line["quantity"])

    monday = dt.date(2026, 12, 14)
    rows = []
    for (wd, rid), total in sorted(demand.items(), key=lambda kv: (kv[0][0], name[kv[0][1]])):
        loaves = math.ceil(total / weeks)
        if wd == 6 or loaves == 0:
            continue
        bake = monday + dt.timedelta(days=wd)
        due = at(bake, 8) if wd == 5 else at(bake, 9, 30)
        rows += batches_for(SLUG[name[rid]], loaves, bake, due, f"tw-{bake:%a}".lower())
    return rows


def batches_for(slug: str, loaves: int, bake: dt.date, due: dt.datetime, tag: str) -> list[dict]:
    """Split loaves into tubs of at most 6, the way the Original recipe is sized."""
    out = []
    n = 0
    while loaves > 0:
        qty = min(6, loaves)
        loaves -= qty
        n += 1
        out.append(
            {
                "work_order_id": f"{tag}-{slug}-{n}",
                "part": slug,
                "qty": qty,
                "start_date": secs(at(mix_day(bake), 4)),
                "due_date": secs(due),
                "priority": 0,
                "_bake": bake,
            }
        )
    return out


def scale_plan(rows: list[dict], factor: float) -> list[dict]:
    per = defaultdict(int)
    meta = {}
    for r in rows:
        key = (r["part"], r["_bake"], r["due_date"])
        per[key] += r["qty"]
        meta[key] = r
    out = []
    for (part, bake, due), qty in per.items():
        tag = f"x{factor:g}-{bake:%a}".lower()
        due_dt = ORIGIN + dt.timedelta(seconds=due)
        out += batches_for(part, math.ceil(qty * factor), bake, due_dt, tag)
    return sorted(out, key=lambda r: (r["start_date"], r["work_order_id"]))


def shift_release(rows: list[dict], hours: float) -> list[dict]:
    """Same orders, mixed `hours` later (negative = earlier) than 04:00 two days before."""
    return [{**r, "start_date": r["start_date"] + int(hours * 3600)} for r in rows]


# Mix-time policies to race: hours added to "04:00, two days before the due day".
MIX_POLICIES = {"mix-1pm": 9, "mix-6pm": 14, "mix-6pm-3-days-out": -10}


def write_plan(path: Path, rows: list[dict], note: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    cols = ["work_order_id", "part", "qty", "start_date", "due_date", "priority"]
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    loaves = sum(r["qty"] for r in rows)
    print(f"  {path.relative_to(HERE)}: {len(rows)} batches, {loaves} loaves  ({note})")


# ---------------------------------------------------------------- what-ifs --
def set_capacity(model: dict, machine: str, value: int) -> dict:
    m = copy.deepcopy(model)
    for loc in m["locations"]:
        if loc.get("machine") == machine:
            loc["capacity"] = value
    return m


def set_windows(model: dict, windows: list[tuple[str, str]]) -> dict:
    m = copy.deepcopy(model)
    cal = m["labor"]["pools"][0]["calendar"]
    days = cal["weekly"][0]["days"]
    cal["weekly"] = [{"days": days, "start": a, "end": b} for a, b in windows]
    return m


def add_sunday(model: dict) -> dict:
    m = copy.deepcopy(model)
    m["labor"]["pools"][0]["calendar"]["weekly"].append(
        {"days": ["sun"], "start": "18:00", "end": "20:00"}
    )
    return m


def set_headcount(model: dict, n: int) -> dict:
    m = copy.deepcopy(model)
    m["labor"]["pools"][0]["headcount"] = n
    return m


def dump(path: Path, model: dict, header: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as fh:
        fh.write(header)
        yaml.safe_dump(model, fh, sort_keys=False, width=120, allow_unicode=True)


HEADER = """# DAILY MANNA -- sourdough twin built from the proof app's production data.
# Generated by build.py. Do not edit by hand: change build.py or the data, then rebuild.
#
# One baker, two GE Cafe ovens, one garage fridge, one bench. Every bread runs the
# Original recipe's 20-step process from the proof app (the only recipe with steps):
#   mix 12m + 4 coil folds -> bulk 15h -> preshape 10m/6 loaves -> rest 30m -> shape
#   10m/6 loaves (split into loaves) -> cold proof 12h -> score 1m -> bake 35m -> cool 2h
#   -> package ~1m/loaf
# Batch-level steps run once per batch; after `shape` each loaf flows on its own.
# Baker hours: Mon-Sat 04-11, 13-15, 18-20 (read from app tap times; the app setting is 04-09).
# Waits (bulk, proof, bake, cool) are clock time. Hands-on steps need the baker on shift.
# Capacities NOT in the app (see ASSUMPTIONS in build.py): oven 4 loaves at once,
# fridge 48 bannetons, 14 bulk tubs, 60 loaves of rack.
"""


def main() -> None:
    recipes = read("recipes")
    lines = read("recipe_lines")
    model = build_model(recipes, lines)
    dump(HERE / "model.yaml", model, HEADER)
    print("  model.yaml written")

    replay = replay_plan(recipes)
    write_plan(HERE / "plans/replay.csv", replay, "every real batch Oct 3 - Dec 12")
    busy = [r for r in replay if dt.date(2026, 11, 9) <= r["_bake"] <= dt.date(2026, 11, 14)]
    write_plan(HERE / "plans/busy-week.csv", busy, "real week of Nov 9, 42-loaf Saturday")
    week = typical_week(recipes)
    write_plan(HERE / "plans/typical-week.csv", week, "forward week from last 6 weeks of demand")
    write_plan(HERE / "plans/growth-1.5x.csv", scale_plan(week, 1.5), "typical week x1.5")
    write_plan(HERE / "plans/growth-2x.csv", scale_plan(week, 2.0), "typical week x2")
    for name, hours in MIX_POLICIES.items():
        write_plan(
            HERE / f"plans/replay-{name}.csv", shift_release(replay, hours), f"replay, {name}"
        )
        write_plan(
            HERE / f"plans/typical-week-{name}.csv", shift_release(week, hours), f"typical, {name}"
        )

    variants = {
        "oven-6-slots": (set_capacity(model, "oven_m", 6), "3 loaves per oven instead of 2"),
        "oven-2-slots": (set_capacity(model, "oven_m", 2), "1 loaf per oven"),
        "oven-8-slots": (set_capacity(model, "oven_m", 8), "a third oven or a deck oven"),
        "fridge-24": (set_capacity(model, "fridge_m", 24), "a smaller fridge, 24 bannetons"),
        "app-hours": (set_windows(model, [("04:00", "09:00")]), "only the app's 04:00-09:00 day"),
        "no-evening": (
            set_windows(model, OBSERVED_WINDOWS[:2]),
            "drop the 18:00-20:00 evening window",
        ),
        "afternoon-13-17": (
            set_windows(model, [("04:00", "11:00"), ("13:00", "17:00"), ("18:00", "20:00")]),
            "a longer afternoon window, 13:00-17:00",
        ),
        "evening-17-21": (
            set_windows(model, [("04:00", "11:00"), ("13:00", "15:00"), ("17:00", "21:00")]),
            "a longer evening window, 17:00-21:00",
        ),
        "straight-04-20": (set_windows(model, [("04:00", "20:00")]), "one long day, 04:00-20:00"),
        "sunday-evening": (add_sunday(model), "add Sunday 18:00-20:00"),
        "second-baker": (set_headcount(model, 2), "a second baker on the same hours"),
    }
    variants["oven-6-second-baker"] = (
        set_headcount(set_capacity(model, "oven_m", 6), 2),
        "3 per oven and a second baker",
    )
    for name, (m, why) in variants.items():
        dump(
            HERE / f"variants/{name}.yaml",
            m,
            f"# WHAT-IF {name}: {why}. Everything else as model.yaml.\n",
        )
    print(f"  variants/: {len(variants)} what-ifs")


if __name__ == "__main__":
    main()
