"""Build example.process-results.json and example.portfolio.json (TF-007 T-289).

Design aid only. The numbers are hand-modelled from the blanket-orders fixture
(tests/process/fixtures/blanket-orders.json) with simple expected-value math so
that every bucket sums to its total. They are NOT engine output. T-282..T-285
replace this with real results; the shape is the contract (DATA-CONTRACT.md).

Run:  python3 docs/design/process-report/tools/make_example.py
"""

from __future__ import annotations

import json
import random
from pathlib import Path


def whole(x):
    return int(x + 0.5)

HERE = Path(__file__).resolve().parent.parent
FIXTURE = HERE.parents[2] / "tests" / "process" / "fixtures" / "blanket-orders.json"
BUCKETS = ["people", "vendor", "agent", "review", "rework", "escapes", "fixed"]
JOBS = 3.0
WIN = 0.5
WORKDAYS = 21.7
RUNS = 30


def mean(v):
    return sum(v) / 3 if isinstance(v, list) else float(v)


def r2(x):
    return round(x + 0.0, 2)


canvas = json.loads(FIXTURE.read_text())
lanes = {lane["id"]: lane for lane in canvas["lanes"]}
QUEUE = {"details": 0.7, "makerq": 0.4, "quote": 1.2, "followup": 0.4, "tell": 0.5,
         "invoice": 0.6, "post": 0.5, "label": 0.7, "po": 0.7, "qc": 0.3, "shipout": 0.4}
ESCAPE_COST = {"makerq": 100, "quote": 500, "followup": 100, "tell": 100, "invoice": 250,
               "post": 100, "label": 900, "po": 900, "shipdirect": 900}
PATH_SHARE = {"shipdirect": 0.5, "toshield": 0.5, "qc": 0.5, "shipout": 0.5}

RESOURCES = {
    "engineer": {"label": "Engineers", "kind": "staff", "people": 3, "avail_h": 58.6,
                 "terms": "$75 an hour, 3 people, about 1 hour a day each for this work", "assumed": True},
    "cfo": {"label": "CFO", "kind": "staff", "people": 1, "avail_h": 18.0,
            "terms": "$95 an hour, 1 person, about 1 hour a day for this work", "assumed": True},
    "coordinator": {"label": "Warehouse coordinator", "kind": "staff", "people": 1, "avail_h": 26.0,
                    "terms": "$32 an hour, 1 person, about 1 hour a day for this work", "assumed": True},
    "order_agent": {"label": "AI agent", "kind": "agent", "people": None, "avail_h": None,
                    "terms": "$0.25 a run, $200 a month, a person approves every run", "assumed": True},
    "overseas_team": {"label": "Overseas team", "kind": "overseas", "people": None, "avail_h": None,
                      "terms": "$28.50 an hour, work comes back the next morning", "assumed": True},
    "bookkeeper_co": {"label": "Outside bookkeeper", "kind": "outsourced", "people": None, "avail_h": None,
                      "terms": "$123.50 an hour, back in 1 to 5 days", "assumed": True},
}
EXTERNAL = {"customer": "Customer", "maker": "Blanket maker", "carrier": "Freight carrier"}


def base_steps():
    """Today's per-step numbers, per won order."""
    out = {}
    for s in canvas["steps"]:
        lane = lanes[s["lane"]]
        ext = bool(lane.get("external"))
        mult = (1 / WIN) if s.get("per_quote") else 1.0
        share = s.get("share", 1.0)
        out[s["id"]] = {
            "id": s["id"], "lane": s["lane"], "external": ext, "mult": mult, "share": share,
            "touch": 0.0 if ext else mean(s["touch"]),
            "rate": lane.get("rate", 0),
            "with_cost": sum(mean(h) * lanes[k]["rate"] for k, h in s.get("with", {}).items()),
            "with_hours": sum(mean(h) for h in s.get("with", {}).values()),
            "wait": mean(s.get("wait", 0)) + mean(s.get("elapsed", 0)),
            "queue": QUEUE.get(s["id"], 0.0),
            "who": s["lane"], "kind": "outside" if ext else "staff",
            "err": 0.0, "catch": 0.0, "review_h": 0.0, "exception": 0.0, "run_cost": 0.0,
            "vendor_rate": 0.0, "handoff": 0.0, "fixed": 0.0,
        }
    out["shipdirect"].update(err=0.12, catch=0.0)   # fpy 0.88, found by the customer
    out["qc"].update(err=0.08, catch=1.0)           # fpy 0.92, found at the check
    return out


def price(st):
    """Bucket dollars and counts for one step, per won order."""
    n = st["mult"] * st["share"]
    labour = st["touch"] * st["rate"]
    c = dict.fromkeys(BUCKETS, 0.0)
    kind = st["kind"]
    made = st["err"] * 100 * st["share"]
    caught = made * st["catch"]
    escaped = made - caught
    redo = labour if kind != "outside" else 0.0
    if st["id"] == "qc":
        redo = mean([0.5, 1, 2]) * st["rate"]
    if kind == "staff":
        c["people"] = n * labour + st["with_cost"]
    elif kind == "agent":
        c["agent"] = n * st["run_cost"]
        c["review"] = n * st["review_h"] * st["rate"]
        c["people"] = n * st["exception"] * labour + st["with_cost"]
        c["fixed"] = st["fixed"]
    elif kind in ("overseas", "outsourced"):
        c["vendor"] = n * st["touch"] * st["vendor_rate"]
        c["people"] = n * st["handoff"] + st["with_cost"]
        redo = st["touch"] * st["vendor_rate"]
    c["rework"] = n * st["err"] * st["catch"] * redo
    c["escapes"] = escaped / 100 * ESCAPE_COST.get(st["id"], 250)
    touch = 0.0
    if kind == "staff":
        touch = n * st["touch"] + st["with_hours"]
    elif kind == "agent":
        touch = n * (st["review_h"] + st["exception"] * st["touch"]) + st["with_hours"]
    elif kind in ("overseas", "outsourced"):
        touch = n * st["handoff"] / 32 + st["with_hours"]
    return c, touch, made, caught, escaped


def to_agent(st, n_runs_total):
    st.update(kind="agent", who="order_agent", run_cost=0.25, review_h=0.15 * st["touch"], exception=0.12,
              err=0.06, catch=0.85, queue=0.15)
    st["fixed"] = (200 / JOBS) * (st["mult"] / n_runs_total)


def to_overseas(st):
    st.update(kind="overseas", who="overseas_team", vendor_rate=28.5, handoff=6.4, err=0.015, catch=0.85,
              queue=0.2, wait=st["wait"] + 0.8)


def to_outsourced(st):
    st.update(kind="outsourced", who="bookkeeper_co", vendor_rate=123.5, handoff=8.0, err=0.03, catch=0.7,
              queue=0.2, wait=st["wait"] + 2.67)


AGENT_STEPS = ["makerq", "quote", "followup", "tell", "invoice", "post", "label", "po"]
OVERSEAS_STEPS = ["invoice", "post", "label", "po"]
OUTSOURCED_STEPS = ["invoice", "post"]


def build(sid):
    st = base_steps()
    if sid == "L1":
        st["makerq"]["touch"] = mean([0.05, 0.1, 0.25])
        st["makerwait"]["wait"] = mean([0, 0.25, 1])
        st["quote"]["touch"] = mean([0.25, 0.5, 1])
        st["quote"]["queue"] = 0.7
        st["makerq"]["queue"] = 0.3
    if sid == "agents-per-canvas":
        total = sum(st[k]["mult"] for k in AGENT_STEPS)
        for k in AGENT_STEPS:
            to_agent(st[k], total)
    if sid == "overseas-paperwork":
        for k in OVERSEAS_STEPS:
            to_overseas(st[k])
    if sid == "custom-1":
        st["makerq"]["touch"] = mean([0.05, 0.1, 0.25])
        st["makerwait"]["wait"] = mean([0, 0.25, 1])
        st["quote"]["touch"] = mean([0.25, 0.5, 1])
        st["quote"]["queue"] = 0.7
        st["makerq"]["queue"] = 0.3
        for k in OUTSOURCED_STEPS:
            to_overseas(st[k])
    if sid == "outside-bookkeeper":
        for k in OUTSOURCED_STEPS:
            to_outsourced(st[k])
    return st


META = {
    "today": dict(label="Today", kind="today", build=0, run=0,
                  one_line="The process as it runs now.", does=[]),
    "L1": dict(label="Standing price sheet", kind="lever", build=1500, run=0,
               one_line="The maker gives one price sheet for the common sizes, so most quotes need no back and forth.",
               does=["Ask the maker for a price per size and rating for the ten most common blankets.",
                     "Add design time and shipping once, in one table.",
                     "Quote from the table. Message the maker only for custom work."],
               owner="Lead engineer", start_week=2),
    "agents-per-canvas": dict(label="AI agent on the computer steps", kind="agents", build=6000, run=200,
                              one_line="An AI agent does the eight computer steps. A person approves each one.",
                              does=["Set up one AI agent for quotes, follow-ups, invoices, labels and POs.",
                                    "An engineer or the CFO approves every run before it goes out.",
                                    "About 1 run in 8 is kicked back for a person to do by hand."]),
    "overseas-paperwork": dict(label="Overseas team does the order paperwork", kind="mix", build=2000, run=0,
                               one_line="An overseas team does the invoice, payment posting, label and PO overnight.",
                               does=["The coordinator packs each request at the end of the day.",
                                     "The overseas team does the work overnight.",
                                     "The coordinator checks what comes back the next morning."]),
    "outside-bookkeeper": dict(label="Outside bookkeeper does invoices", kind="mix", build=500, run=0,
                               one_line="A bookkeeping firm sends the invoice and posts the payment.",
                               does=["Send each order to the bookkeeping firm.",
                                     "The firm invoices the customer and posts the payment.",
                                     "The coordinator checks the return."]),
}
META["custom-1"] = dict(label="My mix 1", kind="custom", build=3500, run=0,
                        one_line="Standing price sheet, plus an overseas team for the invoice and the payment.",
                        does=[])
ORDER = ["today", "L1", "agents-per-canvas", "overseas-paperwork", "outside-bookkeeper", "custom-1"]
RUN_COUNT = {"custom-1": 20}
P50_SHIFT = 2.0   # P50 sits about 2 days under the mean
P90_RATIO = 1.246


def scenario_rows(sid):
    st = build(sid)
    rows, tot = [], dict.fromkeys(BUCKETS, 0.0)
    lead = 0.0
    for s in canvas["steps"]:
        x = st[s["id"]]
        c, touch, made, caught, escaped = price(x)
        path = PATH_SHARE.get(s["id"], 1.0)
        days = (x["queue"] + x["wait"]) * path
        if s["id"] == "shipdirect":
            days += 0.5 * 0.12 * 16.7
        if s["id"] == "qc":
            days += 0.5 * 0.08 * 16.7
        lead += days
        for b in BUCKETS:
            tot[b] += c[b]
        rows.append({"step": s["id"], "present": True,
                     "who": {"resource": x["who"], "kind": x["kind"]},
                     "cost": {b: r2(c[b]) for b in BUCKETS},
                     "cost_total": r2(sum(r2(c[b]) for b in BUCKETS)),
                     "touch_hours": r2(touch), "queue_days": r2(x["queue"] * path),
                     "wait_days": r2(days - x["queue"] * path), "_days": days,
                     "on_longest_chain": path,
                     "mistakes_per_100": round(made, 1),
                     "escaped_per_100": round(escaped, 1)})
    for row in rows:
        row["share_of_lead"] = round(row.pop("_days") / lead, 4)
    return st, rows, tot, lead


def stat(m, spread, digits=0):
    return {"mean": round(m, digits), "low": round(m - spread, digits), "high": round(m + spread, digits)}


def loads(st, rows):
    hours = {}
    cost = {}
    for row in rows:
        x = st[row["step"]]
        if x["kind"] == "outside":
            continue
        n = x["mult"] * x["share"]
        lane = x["lane"]
        if x["kind"] == "staff":
            hours[lane] = hours.get(lane, 0) + n * x["touch"]
        elif x["kind"] == "agent":
            hours[lane] = hours.get(lane, 0) + n * (x["review_h"] + x["exception"] * x["touch"])
            hours["order_agent"] = hours.get("order_agent", 0) + n * 2 / 60
        else:
            hours["coordinator"] = hours.get("coordinator", 0) + n * x["handoff"] / 32
            hours[x["who"]] = hours.get(x["who"], 0) + n * x["touch"]
        if x["with_hours"]:
            hours["engineer"] = hours.get("engineer", 0) + x["with_hours"]
        if row["step"] == "qc":
            hours["coordinator"] = hours.get("coordinator", 0) + 0.5 * 0.08 * mean([0.5, 1, 2])
    rate = {"engineer": 75, "cfo": 95, "coordinator": 32, "overseas_team": 28.5, "bookkeeper_co": 123.5}
    out = []
    for rid in ["engineer", "cfo", "coordinator", "order_agent", "overseas_team", "bookkeeper_co"]:
        if rid not in hours and rid not in ("engineer", "cfo", "coordinator"):
            continue
        res = RESOURCES[rid]
        h = hours.get(rid, 0.0) * JOBS
        dollars = h * rate.get(rid, 0)
        if rid == "order_agent":
            dollars = 200 + sum(st[k]["mult"] for k in AGENT_STEPS) * 0.25 * JOBS
        busy = round(h / res["avail_h"], 4) if res["avail_h"] else None
        qd = [r["queue_days"] for r in rows if r["who"]["resource"] == rid and r["queue_days"] > 0]
        out.append({"id": rid, "label": res["label"], "kind": res["kind"], "people": res["people"],
                    "hours_per_month": round(h, 1), "hours_free_per_month": res["avail_h"], "busy": busy,
                    "cost_per_month": round(dollars), "queue_days": r2(sum(qd) / len(qd)) if qd else 0.0})
    return out


def sweep_points(rows, tot, lead, res):
    points = []
    variable = sum(tot.values()) - tot["fixed"]
    queue = sum(r["queue_days"] for r in rows)
    busy0 = {x["id"]: x["busy"] for x in res if x["busy"] is not None}
    worst0 = max(busy0.values())
    for m in [0.5, 0.75, 1, 1.5, 2, 3]:
        busy = {k: round(min(v * m, 1.5), 3) for k, v in busy0.items()}
        worst = min(worst0 * m, 0.93)
        factor = (1 - worst0) / (1 - worst)
        mean_lead = lead - queue + queue * factor
        points.append({"x": m, "jobs_per_month": round(JOBS * m, 2),
                       "cost_per_job": round(variable + tot["fixed"] / m),
                       "lead_days_p50": round(mean_lead - P50_SHIFT, 1),
                       "lead_days_p90": round((mean_lead - P50_SHIFT) * P90_RATIO, 1), "busy": busy})
    breaks = []
    for rid, b0 in busy0.items():
        hit = next((p for p in points if p["busy"][rid] >= 0.9), None)
        breaks.append({"resource": rid, "label": RESOURCES[rid]["label"],
                       "at_x": hit["x"] if hit else None,
                       "at_jobs_per_month": hit["jobs_per_month"] if hit else None})
    return points, breaks


def tk(lead, body, tone="info"):
    return {"lead": lead, "body": body, "tone": tone}


def takeaways(sc, t, be_rows, sweep, labels):
    """One-sentence takeaways per section for one option. Python builds them so the CLI,
    agents and the page say the same thing."""
    out = {}
    cost = sc["summary"]["cost_per_job"]["mean"]
    top = max(sc["steps"], key=lambda r: r["cost_total"])
    if sc is t:
        out["money"] = tk(f"{labels[top['step']]} is the biggest cost: ${round(top['cost_total'])} of ${round(cost)}.",
                          "You write two quotes for each order you win, so half of that is work on quotes you lose.")
    else:
        pairs = [(r["cost_total"] - o["cost_total"], r) for r, o in zip(sc["steps"], t["steps"])]
        d, row = min(pairs, key=lambda x: x[0]) if cost < t["summary"]["cost_per_job"]["mean"] else max(pairs, key=lambda x: x[0])
        total = cost - t["summary"]["cost_per_job"]["mean"]
        if total < 0:
            out["money"] = tk(f"Most of the saving is one step: {labels[row['step']]}.",
                              f"It costs ${round(-d)} less per order. The whole change saves ${round(-total)}.")
        else:
            out["money"] = tk(f"It costs more at {labels[row['step']]}.",
                              f"That step costs ${round(d)} more per order. The whole change costs ${round(total)} more.", "warn")
    big = sorted(sc["steps"], key=lambda r: -r["share_of_lead"])[:3]
    touch = sc["summary"]["touch_hours_per_job"]
    half = round(sum(r["share_of_lead"] for r in big) * 100)
    out["steps"] = tk(f"Three steps are {half}% of the {round(sc['summary']['lead_days']['mean'])} days.",
                      ", ".join(f"{labels[r['step']]} ({round(r['wait_days'] + r['queue_days'])} days)" for r in big)
                      + f". Most of that is waiting on others. Your people touch one order for {touch:g} hours in all.")
    moved = [r for r, o in zip(sc["steps"], t["steps"]) if r["who"]["resource"] != o["who"]["resource"]]
    eng = t["resources"][0]["hours_per_month"] - sc["resources"][0]["hours_per_month"]
    cfo = t["resources"][1]["hours_per_month"] - sc["resources"][1]["hours_per_month"]
    got = [f"{who} about {h:.1f}" for who, h in (("the engineers", eng), ("the CFO", cfo)) if h >= 0.1]
    back = ""
    if got:
        back = (got[0].replace(" about ", " get back about ", 1) if got[0].startswith("the eng")
                else got[0].replace(" about ", " gets back about ", 1)) + " hours a month"
        back = back[0].upper() + back[1:] + (" and " + got[1] if len(got) > 1 else "") + "."
    if sc is t:
        out["who"] = tk("Nobody is close to full.", "The CFO is the busiest role, at about a third of the time they have for this work.")
    elif not moved:
        out["who"] = tk("Nobody's job moves.", "The same people do every step. " + back)
    else:
        out["who"] = tk(f"{len(moved)} steps move to someone new.", back + " Nobody is near the 90% line.")
    mine = [b for b in be_rows if b["scenario"] == sc["id"]]
    if mine:
        tight = sorted([b for b in mine if b["break_even"] is not None], key=lambda b: b["break_even"])
        if not tight and all(b["status"] == "never_pays" for b in mine):
            out["errors_room"] = tk("These steps cost more than today at any mistake rate.", "The price is the problem, not the mistakes.", "warn")
        elif not tight:
            out["errors_room"] = tk("On money, every step has lots of room.", "Each one pays at every mistake rate we tested.")
        else:
            b = tight[0]
            out["errors_room"] = tk("On money, every step has room.",
                                    f"The tightest is {labels[b['step']]}: it pays while mistakes stay under "
                                    f"{round(b['break_even'] * 100)}%, and it is at {b['error_rate_now'] * 100:g}% now.")
        de = sc["vs_today"]["escaped_per_100"]["mean"]
        n = len(mine)
        if de > 1:
            out["errors_through"] = tk("Money is not the problem. Mistakes are.",
                                       f"Each step lets a few through. Across {n} steps that adds up to about {round(de)} more wrong "
                                       "orders in 100. A better check, or fewer steps on the helper, fixes it.", "warn")
        else:
            out["errors_through"] = tk("Mistakes stay close to today.", f"{abs(de):.1f} more in 100 is inside the limit of 1.")
    if sweep:
        hit = sorted([b for b in sweep["breaks"] if b["at_x"]], key=lambda b: b["at_x"])
        last = sweep["points"][-1]["jobs_per_month"]
        if hit:
            out["volume"] = tk(f"The {hit[0]['label']} runs out of time near {hit[0]['at_jobs_per_month']:g} orders a month.",
                               "You are fine at your goal of 6. Past that, orders wait in line and the days climb fast.", "warn")
        else:
            out["volume"] = tk(f"Nobody runs out of time, even at {last:g} orders a month.",
                               "Today the CFO would be full near 9.")
    return out


def main():
    rng = random.Random(7)
    data = {sid: scenario_rows(sid) for sid in ORDER}
    t_st, t_rows, t_tot, t_lead = data["today"]
    t_cost = sum(t_tot.values())
    t_esc = sum(r["escaped_per_100"] for r in t_rows)
    contribution = canvas["economics"]["job_value"] * canvas["economics"]["contribution_pct"]
    scenarios, sweeps, break_even = [], [], []
    for sid in ORDER:
        st, rows, tot, lead = data[sid]
        m = META[sid]
        cost = sum(tot.values())
        esc = sum(r["escaped_per_100"] for r in rows)
        p50 = lead - P50_SHIFT
        p90 = p50 * P90_RATIO
        res = loads(st, rows)
        margin_job = contribution - cost
        margin_month = margin_job * JOBS
        sc = {
            "id": sid, "label": m["label"], "kind": m["kind"], "one_line": m["one_line"], "does": m["does"],
            "owner": m.get("owner"), "start_week": m.get("start_week"), "status": "ok",
            "volume_x": 1, "build_cost": m["build"], "run_cost_month": m["run"],
            "summary": {
                "cost_per_job": stat(cost, cost * 0.03), "lead_days": {"p50": round(p50, 1), "p90": round(p90, 1),
                                                                      "mean": round(lead, 1)},
                "jobs_per_month": JOBS, "jobs_in_flight": round(JOBS * lead / WORKDAYS, 1),
                "touch_hours_per_job": round(sum(r["touch_hours"] for r in rows), 1),
                "margin_per_job": round(margin_job), "margin_per_month": round(margin_month),
                "escaped_per_100": stat(esc, 1.1, 1),
            },
            "cost_by_bucket": {b: round(tot[b], 2) for b in BUCKETS},
            "steps": rows, "resources": res,
        }
        if sid == "today":
            sc["vs_today"] = None
            sc["payback"] = None
            sc["qualifies"] = {"ok": True, "reasons": []}
        else:
            d_cost = cost - t_cost
            d50 = p50 - (t_lead - P50_SHIFT)
            d90 = p90 - (t_lead - P50_SHIFT) * P90_RATIO
            spread = max(abs(d_cost) * 0.13, 6)
            gaps = [round(d_cost + rng.gauss(0, spread * 1.6)) for _ in range(RUNS)]
            wins = sum(1 for g in gaps if g < 0)
            level = ("very_likely_better" if wins >= 28 else "maybe_better" if wins >= 16
                     else "maybe_worse" if wins >= 3 else "very_likely_worse")
            words = {"very_likely_better": "Very likely cheaper", "maybe_better": "May be cheaper",
                     "maybe_worse": "May cost more", "very_likely_worse": "Very likely costs more"}[level]
            gain_month = -d_cost * JOBS
            sc["vs_today"] = {
                "cost_per_job": stat(d_cost, spread), "lead_days_p50": stat(d50, 0.9, 1),
                "lead_days_p90": stat(d90, 1.6, 1), "escaped_per_100": stat(esc - t_esc, 0.8, 1),
                "margin_per_month": round(gain_month), "margin_per_year": round(gain_month * 12 / 100) * 100,
                "sure": {"level": level, "words": words, "wins": wins, "runs": RUNS, "gaps": gaps},
            }
            months = round(m["build"] / gain_month, 1) if gain_month > 0 else None
            sc["payback"] = {"months": months, "gain_per_month": round(gain_month),
                             "words": (f"Pays back in about {whole(months)} months." if months
                                       else "Never pays back. It costs more than today.")}
            reasons = []
            if d90 > 0.10 * (t_lead - P50_SHIFT) * P90_RATIO:
                reasons.append("It is more than 10% slower than today on a slow order.")
            if esc - t_esc > 1.0:
                reasons.append(f"About {round(esc - t_esc)} more wrong orders in 100 reach the customer.")
            if d_cost >= 0:
                reasons.append(f"It costs ${round(d_cost)} more per order than today.")
            sc["qualifies"] = {"ok": not reasons, "reasons": reasons}
        scenarios.append(sc)
        points, breaks = sweep_points(rows, tot, lead, res)
        sweeps.append({"scenario": sid, "points": points, "breaks": breaks})
        # break-even error rate per non-staff step
        for row in rows:
            x = st[row["step"]]
            if x["kind"] not in ("agent", "overseas", "outsourced"):
                continue
            today_row = next(r for r in t_rows if r["step"] == row["step"])
            flat = sum(v for k, v in row["cost"].items() if k not in ("rework", "escapes"))
            n = x["mult"]
            redo = x["touch"] * (x["rate"] if x["kind"] == "agent" else x["vendor_rate"])
            slope = x["catch"] * n * redo + (1 - x["catch"]) * ESCAPE_COST.get(row["step"], 250)
            be = (today_row["cost_total"] - flat) / slope
            status = "never_pays" if be <= 0 else "always_pays" if be > 0.6 else "pays_under"
            saves = round(today_row["cost_total"] - row["cost_total"])
            if status == "pays_under":
                words = f"Pays while mistakes stay under {round(be * 100)}%. Now {x['err'] * 100:g}%."
            elif status == "always_pays":
                words = "Pays at every mistake rate we tested, up to 60%."
            else:
                words = "Costs more than today even with no mistakes."
            break_even.append({"scenario": sid, "step": row["step"], "resource": x["who"],
                               "kind": x["kind"], "error_rate_now": x["err"],
                               "break_even": round(be, 3) if status == "pays_under" else None,
                               "status": status, "saves_per_job_now": saves, "tested_up_to": 0.6, "words": words})

    custom = scenarios.pop()
    custom_sweep = sweeps.pop()
    custom_be = [b for b in break_even if b["scenario"] == "custom-1"]
    break_even = [b for b in break_even if b["scenario"] != "custom-1"]
    custom["tags"] = ["yours"]
    custom["based_on"] = "L1"
    custom["vs_today"]["sure"]["runs"] = 20
    custom["vs_today"]["sure"]["gaps"] = custom["vs_today"]["sure"]["gaps"][:20]
    custom["vs_today"]["sure"]["wins"] = sum(1 for g in custom["vs_today"]["sure"]["gaps"] if g < 0)
    labels = {x["id"]: x["short"] for x in canvas["steps"]}
    for sc, sw in zip(scenarios, sweeps):
        sc["takeaways"] = takeaways(sc, scenarios[0], break_even, sw, labels)
    custom["takeaways"] = takeaways(custom, scenarios[0], custom_be, None, labels)
    by_id = {s["id"]: s for s in scenarios}
    ok = [s for s in scenarios if s["id"] != "today" and s["qualifies"]["ok"]]
    pick = max(ok, key=lambda s: s["summary"]["margin_per_month"])
    cheapest = min(scenarios, key=lambda s: s["summary"]["cost_per_job"]["mean"])
    fastest = min(scenarios, key=lambda s: s["summary"]["lead_days"]["p50"])
    for s in scenarios:
        s["tags"] = [t for t, cond in (("today", s["id"] == "today"), ("pick", s is pick),
                                       ("cheapest", s is cheapest), ("fastest", s is fastest)) if cond]
    v = pick["vs_today"]
    d_cost = -v["cost_per_job"]["mean"]
    d_days = -v["lead_days_p50"]["mean"]
    a = by_id["agents-per-canvas"]
    today = by_id["today"]
    verdict = {
        "kind": "switch", "scenario": pick["id"],
        "headline": f"Use the {pick['label'].lower()}.",
        "sentence": (f"Use the {pick['label'].lower()}: ${round(d_cost)} less per order, "
                     f"{round(d_days)} days faster, pays back in about {whole(pick['payback']['months'])} months."),
        "why": ("It is the change that adds the most money each month without making orders slower "
                "or letting more mistakes reach the customer."),
        "rule": ("We pick the change with the most money a month. It must not be more than 10% slower than "
                 "today on a slow order. It must not let more than 1 extra wrong order in 100 reach the customer."),
        "not_picked": [{"scenario": s["id"], "label": s["label"],
                        "reason": (s["qualifies"]["reasons"][0] if s["qualifies"]["reasons"]
                                   else f"It saves less: ${round(-s['vs_today']['cost_per_job']['mean'])} per order.")}
                       for s in scenarios if s["id"] not in ("today", pick["id"])],
    }
    cautions = [
        {"id": "cheapest_fails", "tone": "warn", "title": "The cheapest mix lets mistakes through.",
         "body": (f"The AI agent mix saves ${round(-a['vs_today']['cost_per_job']['mean'])} per order. But about "
                  f"{round(a['summary']['escaped_per_100']['mean'])} in 100 orders reach the customer wrong, up from "
                  f"{round(today['summary']['escaped_per_100']['mean'])}."), "section": "errors"},
        {"id": "guesses", "tone": "warn", "title": "Most of these numbers are guesses.",
         "body": "31 of 36 numbers are marked as guesses. Check hourly rates and the hands-on time for quotes first.",
         "section": "details"},
        {"id": "volume", "tone": "info", "title": "The CFO runs out of time near 9 orders a month.",
         "body": "You want 6 a month. Today's process holds at 6. It breaks at about 9.", "section": "volume"},
    ]
    assumptions = []

    def add(group, name, value, source, assumed, note=""):
        assumptions.append({"group": group, "name": name, "value": value, "source": source,
                            "assumed": assumed, "note": note})

    add("Money", "Orders a month", "3", "canvas", True)
    add("Money", "Orders a month you want", "6", "canvas", True)
    add("Money", "Price of one order", "$5,000", "canvas", False)
    add("Money", "Share of the price left after materials", "35%", "canvas", True)
    add("Money", "Quotes that turn into orders", "1 in 2", "canvas", True)
    add("Money", "Cost of one wrong order that reaches the customer", "$900", "twin.yaml", True)
    add("Money", "Cost of one paperwork mistake found later", "$100 to $500", "twin.yaml", True)
    for rid in ["engineer", "cfo", "coordinator"]:
        add("People", RESOURCES[rid]["label"], RESOURCES[rid]["terms"], "canvas", True)
    add("Other ways to do the work", "AI agent", "$0.25 a run, $200 a month, wrong 6 in 100 times, "
        "a person catches 85 of 100 mistakes, 12 in 100 runs go back to a person", "default", True,
        "Default numbers. Test on 20 real orders to replace them.")
    add("Other ways to do the work", "Overseas team", "$28.50 an hour, back next morning, 1 in 5 needs a question, "
        "wrong 1.5 in 100 times", "default", True)
    add("Other ways to do the work", "Outside bookkeeper", "$123.50 an hour, back in 1 to 5 days, wrong 3 in 100 "
        "times", "default", True)
    add("Changes", "Standing price sheet: cost to set up", "$1,500 once", "canvas", True)
    add("Changes", "AI agent: cost to set up", "$6,000 once", "twin.yaml", True)
    add("Changes", "Overseas team: cost to set up", "$2,000 once", "twin.yaml", True)
    n_steps = 0
    for s in canvas["steps"]:
        if lanes[s["lane"]].get("external") and not mean(s.get("wait", 0)) and not s.get("elapsed"):
            continue
        n_steps += 1
        t = s["touch"]
        hands = (f"{t[0]:g} to {t[2]:g} hours hands-on" if isinstance(t, list) else f"{t:g} hours hands-on")
        w = s.get("elapsed") or s.get("wait")
        wait = (f", {w[0]:g} to {w[2]:g} days waiting" if isinstance(w, list) else "")
        add("Step times", s["short"], (hands if not lanes[s["lane"]].get("external") else "") + wait
            if not lanes[s["lane"]].get("external") else wait.lstrip(", "), "canvas", bool(s.get("assumed")))
    assumed_n = sum(1 for x in assumptions if x["assumed"])
    cautions[1]["body"] = (f"{assumed_n} of {len(assumptions)} numbers are marked as guesses. "
                           "Check hourly rates and the hands-on time for quotes first.")

    result = {
        "view": "process", "schema_version": 1,
        "about": {
            "title": "Blanket orders", "client": canvas["client"],
            "process": {"id": canvas["process"]["id"], "name": canvas["process"]["name"],
                        "unit": "order", "units": "orders", "purpose": canvas["process"]["purpose"]},
            "made_at": "2026-12-01", "canvas_date": canvas["date"], "status": "complete",
            "seed": 7, "runs": RUNS, "horizon_days": 130, "warmup_days": 20, "jobs_counted": 540,
            "twinflow_version": "0.7.0",
            "method": [
                "We played this process 30 times on a computer, about six months each time.",
                "Orders arrive at random, at 3 a month. Half of all quotes are lost.",
                "Each person only has the hours they give this work. When they are busy, work waits in line.",
                "Every option faced the same orders with the same luck, so the differences are fair.",
                "Days are working days. Money per order includes the cost of quotes that were lost.",
            ],
        },
        "economics": {"jobs_per_month": JOBS, "target_jobs_per_month": 6, "job_value": 5000,
                      "contribution_per_job": contribution, "win_rate": WIN},
        "phases": canvas["phases"],
        "steps": [{"id": s["id"], "label": s["short"], "name": s["name"], "phase": s["phase"],
                   "work": s["work"], "external": bool(lanes[s["lane"]].get("external"))} for s in canvas["steps"]],
        "resources": [{"id": k, "label": v["label"], "kind": v["kind"], "terms": v["terms"],
                       "assumed": v["assumed"]} for k, v in RESOURCES.items()]
        + [{"id": k, "label": v, "kind": "outside", "terms": "Not yours to change. Waiting time only.",
            "assumed": False} for k, v in EXTERNAL.items()],
        "buckets": [
            {"id": "people", "label": "Your people", "words": "Hours your own people spend, at their hourly cost."},
            {"id": "vendor", "label": "Outside firms", "words": "What an outside firm or overseas team charges."},
            {"id": "agent", "label": "AI agent fees", "words": "What each AI run costs."},
            {"id": "review", "label": "Checking", "words": "Time a person spends checking the AI's work."},
            {"id": "rework", "label": "Fixing mistakes", "words": "Doing work again after a mistake is caught."},
            {"id": "escapes", "label": "Mistakes that get through", "words": "What a mistake costs when nobody catches it in time."},
            {"id": "fixed", "label": "Monthly fees", "words": "Monthly fees, split across the orders in a month."},
        ],
        "verdict": verdict, "cautions": cautions,
        "takeaways": {
            "options": tk("The AI agent mix is the cheapest, but it is not the pick.",
                          "It lets about 7 more wrong orders in 100 reach the customer. The price sheet is next best "
                          "on money and changes nothing else."),
            "assumptions": tk("Check three first:", "what an hour of an engineer really costs, how long a quote really "
                              "takes, and how often a blanket arrives wrong. They move the answer the most.", "warn"),
        },
        "scenarios": scenarios,
        "break_even": break_even,
        "volume_sweep": {"xs": [0.5, 0.75, 1, 1.5, 2, 3], "busy_limit": 0.9, "scenarios": sweeps},
        "assumptions": {"assumed": assumed_n, "total": len(assumptions), "rows": assumptions},
        "agent_summary": [
            verdict["sentence"],
            f"Today one order costs ${round(t_cost)} in people time and mistakes and takes {round(t_lead - P50_SHIFT)} working days.",
            cautions[0]["body"], cautions[2]["body"], cautions[1]["body"],
        ],
        "warnings": [], "problems": [],
    }
    (HERE / "example.process-results.json").write_text(json.dumps(result, indent=1) + "\n")

    internal = [s for s in canvas["steps"] if not lanes[s["lane"]].get("external")]
    people = ["engineer", "cfo", "coordinator"]
    meta = {
        "live": True, "max_runs": 20, "typical_seconds": 6,
        "volume": {"min_x": 0.5, "max_x": 3, "step_x": 0.25, "jobs_per_month": JOBS},
        "start_from": [{"id": s["id"], "label": s["label"]} for s in scenarios],
        "steps": [{"id": s["id"],
                   "can_use": people + ([] if s["work"] == "hands" else ["order_agent"])
                   + ["overseas_team"] + (["bookkeeper_co"] if s["lane"] == "cfo" else []),
                   "warn": ({"order_agent": "This step is part thinking, part computer. Check the AI's work."}
                            if s["work"] == "brain" else {}),
                   "locked": None} for s in internal]
        + [{"id": s["id"], "can_use": [], "warn": {},
            "locked": f"{EXTERNAL[s['lane']]} does this. You cannot change it."}
           for s in canvas["steps"] if lanes[s["lane"]].get("external")],
    }
    (HERE / "example.live-meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    run = {"request": {"label": "My mix 1", "based_on": "L1",
                       "assign": {"invoice": "overseas_team", "post": "overseas_team"}, "volume_x": 1,
                       "include": ["break_even"]},
           "response": {"scenario": custom, "break_even": custom_be, "volume_sweep": None,
                        "beats_pick": custom["summary"]["margin_per_month"] > pick["summary"]["margin_per_month"]
                        and custom["qualifies"]["ok"],
                        "twin_yaml": "- id: my-mix-1\n  levers: [L1]\n  assign: {invoice: overseas_team, post: overseas_team}\n",
                        "seconds": 5.2}}
    (HERE / "example.live-run.json").write_text(json.dumps(run, indent=1) + "\n")
    del custom_sweep

    # ---------------- portfolio ----------------
    def proc(pid, name, unit, kind, jobs, cost, lead, esc, best, buckets, status="ok"):
        return {"id": pid, "label": name, "unit": unit, "kind": kind, "status": status,
                "jobs_per_month": jobs, "cost_per_job": cost, "cost_per_month": round(jobs * cost),
                "lead_days_p50": lead, "escaped_per_100": esc, "cost_by_bucket": buckets, "best": best,
                "report_href": f"{pid}/twin/process-report.html"}

    def best(label, per_job, days, months, jobs, build, esc=0.0):
        return {"scenario_label": label, "cost_per_job_delta": per_job, "lead_days_delta": days,
                "gain_per_month": round(-per_job * jobs), "payback_months": months, "build_cost": build,
                "escaped_per_100_delta": esc}

    procs = [
        proc("order-entry", "Order entry", "order", "office", 420, 38, 2.1, 3.2,
             best("AI agent keys the orders", -17, -0.8, 1.7, 420, 12000, 0.6),
             {"people": 14900, "vendor": 0, "agent": 0, "review": 0, "rework": 640, "escapes": 420, "fixed": 0}),
        proc("spring-production", "Spring production routing", "work order", "floor", 310, 61, 9.4, 2.1,
             best("Second coiler setter on day shift", -9, -2.6, 3.2, 310, 9000),
             {"people": 15800, "vendor": 1400, "agent": 0, "review": 0, "rework": 1200, "escapes": 510, "fixed": 0}),
        proc("invoicing", "Invoicing", "invoice", "office", 380, 21, 6.0, 1.4,
             best("Overseas team posts payments", -8, 0.5, 0.7, 380, 2000, 0.3),
             {"people": 7100, "vendor": 0, "agent": 0, "review": 0, "rework": 520, "escapes": 360, "fixed": 0}),
        proc("quote-to-cash", "Quote to cash", "quote", "office", 95, 74, 18.5, 4.0,
             best("Quote from a price table", -22, -5.0, 1.2, 95, 2500),
             {"people": 6300, "vendor": 0, "agent": 0, "review": 0, "rework": 350, "escapes": 380, "fixed": 0}),
        proc("payroll", "Payroll", "pay run", "office", 2, 610, 3.0, 0.0, None,
             {"people": 940, "vendor": 280, "agent": 0, "review": 0, "rework": 0, "escapes": 0, "fixed": 0}),
        proc("blanket-orders", "Blanket orders", "order", "office", 3, round(t_cost), round(t_lead - P50_SHIFT, 1),
             round(t_esc, 1), best(pick["label"], round(-d_cost), round(-d_days, 1), pick["payback"]["months"], 3,
                                   1500),
             {b: round(t_tot[b] * JOBS) for b in BUCKETS}),
        {"id": "changeover", "label": "Coiler changeover", "unit": "changeover", "kind": "floor",
         "status": "failed", "problem": "Step \"swap tooling\" comes after a step that does not exist. Fix the canvas and run again.",
         "report_href": None},
    ]
    for p in procs:
        if p["status"] == "ok":
            p["report_href"] = f"{p['id']}/twin/process-report.html"
    good = [p for p in procs if p["status"] == "ok"]
    roles = [
        ("csr", "Customer service", 2, [("order-entry", 212), ("quote-to-cash", 38), ("invoicing", 14)], 34, 300),
        ("engineer", "Engineers", 3, [("quote-to-cash", 41), ("blanket-orders", 15.6), ("spring-production", 22)], 75, 120),
        ("cfo", "CFO", 1, [("invoicing", 31), ("payroll", 9), ("blanket-orders", 6), ("quote-to-cash", 8)], 95, 75),
        ("bookkeeper", "Bookkeeper", 1, [("invoicing", 96), ("payroll", 5), ("order-entry", 18)], 38, 150),
        ("setter", "Coiler setters", 4, [("spring-production", 418)], 31, 620),
        ("coordinator", "Warehouse coordinator", 1, [("spring-production", 44), ("blanket-orders", 2.3), ("order-entry", 21)], 32, 140),
    ]
    role_rows = []
    for rid, label, people, parts, rate, free in roles:
        h = sum(x for _, x in parts)
        role_rows.append({"id": rid, "label": label, "people": people, "hours_per_month": round(h, 1),
                          "hours_free_per_month": free, "busy": round(h / free, 3),
                          "cost_per_month": round(h * rate),
                          "by_process": [{"process": p, "hours": x} for p, x in parts]})
    changes = sorted(
        [{"process": p["id"], "process_label": p["label"], "label": p["best"]["scenario_label"],
          "gain_per_month": p["best"]["gain_per_month"], "cost_per_job_delta": p["best"]["cost_per_job_delta"],
          "unit": p["unit"], "lead_days_delta": p["best"]["lead_days_delta"],
          "payback_months": p["best"]["payback_months"], "build_cost": p["best"]["build_cost"],
          "escaped_per_100_delta": p["best"]["escaped_per_100_delta"], "report_href": p["report_href"]}
         for p in good if p["best"]], key=lambda c: -c["gain_per_month"])
    for i, c in enumerate(changes):
        c["rank"] = i + 1
    top3 = changes[:3]
    portfolio = {
        "view": "portfolio", "schema_version": 1,
        "about": {"client": "Acme", "made_at": "2026-12-01", "status": "incomplete", "processes_found": len(procs),
                  "processes_run": len(good), "runs": 30,
                  "method": ["Each process was played 30 times on a computer, then added up.",
                             "A role that works in many processes is added up by its name.",
                             "Each change is the best one from that process's own page."]},
        "totals": {"cost_per_month": sum(p["cost_per_month"] for p in good),
                   "hours_per_month": round(sum(r["hours_per_month"] for r in role_rows)),
                   "gain_per_month_top": sum(c["gain_per_month"] for c in top3),
                   "gain_per_month_all": sum(c["gain_per_month"] for c in changes),
                   "build_cost_top": sum(c["build_cost"] for c in top3), "top_n": 3},
        "headline": "Start with three changes.",
        "sentence": (f"Start with three changes. Together they save about ${sum(c['gain_per_month'] for c in top3):,} "
                     f"a month, out of ${sum(p['cost_per_month'] for p in good):,} a month these six processes cost to run."),
        "buckets": result["buckets"], "processes": procs, "roles": role_rows, "changes": changes,
        "cautions": [
            {"id": "failed", "tone": "warn", "title": "1 process could not run.",
             "body": "Coiler changeover has a broken step link. It is not in the totals.", "section": "details"},
            {"id": "busy", "tone": "warn", "title": "Customer service is almost full.",
             "body": "They spend 264 of their 300 hours a month on these processes. One more busy month will make a line.",
             "section": "roles"},
            {"id": "guesses", "tone": "info", "title": "Rates are guesses in 4 of 6 processes.",
             "body": "Hourly costs came from defaults. Check them before you act on small gains.", "section": "details"},
        ],
        "agent_summary": [], "warnings": [],
        "problems": [{"process": "changeover", "words": procs[-1]["problem"]}],
    }
    by_cost = sorted(good, key=lambda p: -p["cost_per_month"])
    tight = max(role_rows, key=lambda r: r["busy"])
    portfolio["takeaways"] = {
        "changes": tk("One change is about half the money.",
                      f"An AI agent keying orders saves ${changes[0]['gain_per_month']:,} a month because order entry "
                      f"runs {good[0]['jobs_per_month']} times a month. Small savings on busy processes beat big "
                      "savings on rare ones."),
        "processes": tk("Two processes are two thirds of the cost.",
                        f"{by_cost[0]['label']} and {by_cost[1]['label'].lower()} cost "
                        f"${by_cost[0]['cost_per_month'] + by_cost[1]['cost_per_month']:,} of the "
                        f"${portfolio['totals']['cost_per_month']:,} a month. Nearly all of it is your own people's time."),
        "roles": tk(f"{tight['label']} is the tightest role, at {round(tight['busy'] * 100)}%.",
                    "Most of it is order entry. The first change on the list gives back about 95 of those hours "
                    "a month.", "warn"),
    }
    portfolio["agent_summary"] = [portfolio["sentence"]] + [
        f"{c['rank']}. {c['process_label']}: {c['label']}. About ${c['gain_per_month']:,} a month." for c in top3]
    (HERE / "example.portfolio.json").write_text(json.dumps(portfolio, indent=1) + "\n")

    for s in scenarios:
        v = s["vs_today"]
        print(f"{s['id']:22s} cost {s['summary']['cost_per_job']['mean']:6.0f} p50 {s['summary']['lead_days']['p50']:5.1f} "
              f"p90 {s['summary']['lead_days']['p90']:5.1f} esc {s['summary']['escaped_per_100']['mean']:4.1f} "
              f"touch {s['summary']['touch_hours_per_job']:4.1f} tags {s['tags']} ok {s['qualifies']}"
              + (f" d$ {v['cost_per_job']['mean']} wins {v['sure']['wins']} pay {s['payback']['months']}" if v else ""))
    print(verdict["sentence"], "| assumed", assumed_n, len(assumptions))
    print([(b["step"], b["kind"], b["break_even"], b["status"], b["saves_per_job_now"]) for b in break_even])
    for sw in sweeps:
        print(sw["scenario"], [(p["x"], p["cost_per_job"], p["lead_days_p50"]) for p in sw["points"]], sw["breaks"])
    print(portfolio["sentence"])


if __name__ == "__main__":
    main()
