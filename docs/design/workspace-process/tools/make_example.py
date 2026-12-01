"""Write the example JSON files for the workspace process screens (TF-007 T-309, T-303).

Run:  python3 docs/design/workspace-process/tools/make_example.py
Hand-modelled from the blanket-orders fixture. Believable sizes. Not engine output.
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
AS_OF = "2026-12-01"

# id, customer, step id, step label, lane id, lane label, outside, won, due, left h, p50, p90, late chance, reason
JOBS = [
    ("BO-1044", "Harbor Linen", "post", "Post the payment", "cfo", "CFO", False, True, "2026-12-22", 2.6,
     "2026-12-29", "2027-01-06", 0.86, "It waits in line for the CFO, who is out Dec 8 to 12."),
    ("BO-1046", "Northgate Hotels", "invoice", "Invoice, full prepay under 10k", "cfo", "CFO", False, True,
     "2027-01-08", 3.4, "2027-01-09", "2027-01-16", 0.55, "It is behind BO-1044 in the CFO's line."),
    ("BO-1047", "Pine Street Inn", "quote", "Add design and shipping, quote", "engineer", "Engineers", False,
     None, "2027-01-15", 5.1, "2027-01-12", "2027-01-20", 0.31,
     "The quote is not written yet. A slow answer from the maker would push it past the date."),
    ("BO-1050", "Lakeside Clinic", "followup", "Follow up on the quote", "engineer", "Engineers", False, None,
     "2027-02-05", 5.8, "2027-02-02", "2027-02-10", 0.24, "It still waits for the customer to say yes."),
    ("BO-1043", "Alder Spa", "sew", "Maker makes and labels", "maker", "Blanket maker", True, True,
     "2026-12-18", 0.9, "2026-12-15", "2026-12-19", 0.12, "The maker has it. Only checking and shipping are left."),
    ("BO-1048", "Summit Lodge", "makerwait", "Maker sends a price", "maker", "Blanket maker", True, None,
     "2027-01-22", 6.2, "2027-01-14", "2027-01-21", 0.08, "It has room. The maker's price is due this week."),
    ("BO-1049", "Bayview Suites", "details", "Confirm size and rating", "engineer", "Engineers", False, None,
     "2027-01-29", 6.9, "2027-01-22", "2027-01-28", 0.06, "It has a week of room."),
    ("BO-1051", "Cedar House", "ask", "Customer asks for a blanket", "customer", "Customer", True, None,
     "2027-02-19", 7.9, "2027-02-09", "2027-02-17", 0.05, "It just came in. It has room."),
    ("BO-1041", "Riverbend Hotel", "shipout", "Repack and ship out", "coordinator", "Warehouse coordinator",
     False, True, "2026-12-04", 0.5, "2026-12-03", "2026-12-04", 0.04, "Only shipping is left."),
]


def status(chance: float) -> str:
    return "late" if chance >= 0.5 else "at_risk" if chance >= 0.2 else "on_time"


def jobs() -> list[dict]:
    out = []
    for (jid, cust, step, step_label, lane, lane_label, outside, won, due, left, p50, p90, chance, why) in JOBS:
        out.append({
            "id": jid, "label": f"{jid} · {cust}", "step": step, "step_label": step_label,
            "lane": lane, "lane_label": lane_label, "waiting_outside": outside, "won": won,
            "due": due, "priority": 1 if jid == "BO-1046" else 0, "left_hours": left,
            "finish": {"p50": p50, "p90": p90}, "late_chance": chance,
            "days_late": {"p50": {"BO-1044": 4, "BO-1046": 1}.get(jid, 0), "p90": {"BO-1044": 9, "BO-1046": 6, "BO-1047": 3, "BO-1050": 3, "BO-1043": 1}.get(jid, 0)},
            "status": status(chance), "reason": why,
        })
    return out


BURN = [  # date, open likely, low, high
    ("2026-12-01", 9, 9, 9), ("2026-12-04", 8, 8, 9), ("2026-12-15", 8, 7, 8), ("2026-12-19", 7, 7, 8),
    ("2026-12-29", 6, 6, 7), ("2027-01-09", 5, 5, 6), ("2027-01-14", 4, 4, 6), ("2027-01-22", 2, 2, 4),
    ("2027-02-02", 1, 1, 3), ("2027-02-09", 0, 0, 2), ("2027-02-17", 0, 0, 0),
]

FORECAST = {
    "view": "process",
    "schema_version": 1,
    "request": "forecast",
    "about": {
        "title": "Blanket orders", "client": "Acme",
        "process": {"id": "blanket-orders", "name": "Blanket orders", "unit": "order", "units": "orders"},
        "made_at": AS_OF, "status": "complete", "seed": 7, "runs": 30, "horizon_days": 60,
        "warmup_days": 0, "twinflow_version": "0.7.0",
        "method": [
            "We loaded the 9 open orders from your table, each at the step it is on today.",
            "We played the next 60 working days 30 times on a computer. Each time, the hours and the waits were a little different, the way real weeks are.",
            "The likely date is the middle result. The safe date is later. 9 runs in 10 were done by then.",
            "New orders keep coming in at your normal 3 a month and share the same people.",
            "An order counts as late when it is done after its due date.",
        ],
    },
    "inputs": {
        "project": {"id": "acme-blanket-orders", "label": "Acme · Blanket orders"},
        "config": {"version": "c3", "digest": "9b267f45", "imported_at": "2026-12-01T09:14:00",
                   "label": "Setup 3", "words": "Setup as imported on Dec 1."},
        "state": {"id": "s-2026-12-01", "as_of": AS_OF, "open_jobs": 9,
                  "out": [{"who": "cfo", "label": "CFO", "from": "2026-12-08", "to": "2026-12-12"}],
                  "down": [], "words": "9 open orders. The CFO is out Dec 8 to 12."},
        "whatif": None,
        "settings": {"runs": 30, "seed": 7, "horizon_days": 60},
    },
    "forecast": {
        "as_of": AS_OF,
        "horizon_end": "2027-02-23",
        "headline": "7 of 9 open orders should finish on time.",
        "sentence": "Two orders are likely late, both waiting on the CFO. The last open order should be done by Feb 9.",
        "on_time": {"count": {"mean": 6.7, "low": 6.0, "high": 7.3}, "of": 9, "with_due_date": 9,
                    "pct": {"mean": 0.74, "low": 0.67, "high": 0.81}},
        "late": {"likely": 2, "at_risk": 2, "worst_job": "BO-1044", "worst_days": 4},
        "clears": {"p50": "2027-02-09", "p90": "2027-02-17", "working_days_p50": 48, "working_days_p90": 54,
                   "inside_horizon": True,
                   "words": "The last of today's 9 orders is likely done by Feb 9. To be safe, plan on Feb 17."},
        "first_action": {
            "title": "Cover the CFO's work on Dec 8 to 12.",
            "body": "Both late orders wait on the CFO. Posting one payment and sending one invoice is about 6 hours of work.",
            "lane": "cfo", "jobs": ["BO-1044", "BO-1046"], "whatif": "cfo-covered",
        },
        "jobs": jobs(),
        "burn": [{"date": d, "open": {"mean": m, "low": lo, "high": hi}} for d, m, lo, hi in BURN],
        "lanes": [
            {"id": "cfo", "label": "CFO", "kind": "staff", "backlog_hours": 11.0, "hours_per_week": 4.5,
             "weeks_of_work": 2.4, "jobs_waiting": 2, "out": [{"from": "2026-12-08", "to": "2026-12-12"}],
             "status": "over", "words": "11 hours of work is waiting. The CFO has 4.5 hours a week for it, and is out one week."},
            {"id": "engineer", "label": "Engineers", "kind": "staff", "backlog_hours": 14.5, "hours_per_week": 13.5,
             "weeks_of_work": 1.1, "jobs_waiting": 3, "out": [], "status": "ok",
             "words": "14.5 hours is waiting. Three engineers have 13.5 hours a week for it."},
            {"id": "coordinator", "label": "Warehouse coordinator", "kind": "staff", "backlog_hours": 3.0,
             "hours_per_week": 6.0, "weeks_of_work": 0.5, "jobs_waiting": 1, "out": [], "status": "ok",
             "words": "3 hours is waiting. There are 6 hours a week for it."},
        ],
        "waiting_outside": {"jobs": 3, "words": "3 orders wait on the maker or the customer. Your people cannot speed those up."},
        "takeaways": {
            "jobs": {"lead": "Two orders are likely late, and both wait on the CFO.",
                     "body": "BO-1044 is likely 4 working days late. BO-1046 is likely 1 day late.", "tone": "warn"},
            "clears": {"lead": "Today's backlog is likely gone by Feb 9.",
                       "body": "In 9 of 10 runs it was gone by Feb 17. New orders that come in after today are not counted here.", "tone": "info"},
            "lanes": {"lead": "The CFO has the most work waiting: 2.4 weeks of it.",
                      "body": "The engineers have more hours waiting but also more time, so they clear it in about a week.", "tone": "warn"},
        },
        "what_ifs": [
            {"run_id": "r-0113", "whatif": "cfo-covered", "label": "The bookkeeper covers the CFO",
             "does": "A part-time bookkeeper does the CFO's steps on Dec 8 to 12.",
             "on_time_count": 8, "vs_this": {"on_time_count": 1, "likely_late": -1, "clears_days": 0},
             "sentence": "1 more order on time. The backlog clears on the same day.", "tone": "good"},
            {"run_id": "r-0114", "whatif": "maker-slow", "label": "The maker is 5 days slow",
             "does": "Every order at the maker takes 5 more working days.",
             "on_time_count": 5, "vs_this": {"on_time_count": -2, "likely_late": 2, "clears_days": 6},
             "sentence": "2 fewer orders on time. The backlog clears 6 working days later.", "tone": "bad"},
            {"run_id": None, "whatif": "two-engineers", "label": "Two engineers, not three",
             "does": "One engineer moves to other work from Dec 1.",
             "on_time_count": None, "vs_this": None, "sentence": "Not run on these numbers yet.", "tone": "none"},
        ],
        "previous": {"run_id": "r-0109", "as_of": "2026-11-24", "on_time_count": 7, "of": 8,
                     "words": "Last week's numbers said 7 of 8 on time. One more order is likely late now."},
        "vs_no_change": None,
    },
    "cautions": [
        {"id": "cfo-out", "tone": "warn", "title": "The CFO is out for one week in December.",
         "body": "That week is why two orders slip. Someone else posting payments would fix one of them.", "section": "roles"},
        {"id": "outside", "tone": "info", "title": "Three orders wait on other people.",
         "body": "The maker and the customers set those dates. The model uses their usual speed.", "section": "orders"},
        {"id": "guesses", "tone": "info", "title": "The hours left on each order are estimates.",
         "body": "4 of the 9 orders had no hours left in the table, so we used the share that is done.", "section": "details"},
    ],
    "agent_summary": [
        "Forecast for Acme blanket orders from the state of Dec 1, 2026, with no what-if.",
        "7 of 9 open orders should finish on time. The likely range is 6 to 7.",
        "BO-1044 and BO-1046 are likely late. Both wait on the CFO, who is out Dec 8 to 12.",
        "BO-1047 and BO-1050 are at risk.",
        "The last open order is likely done by Feb 9, 2027, and by Feb 17 in 9 of 10 runs.",
        "The CFO has 11 hours of work waiting, which is 2.4 weeks at 4.5 hours a week.",
        "Covering the CFO that week puts 8 of 9 orders on time.",
    ],
    "warnings": ["4 open orders had no hours left. We used the share done."],
    "problems": [],
}

WORKSPACE = {
    "projects": [
        {"id": "acme-blanket-orders", "label": "Acme · Blanket orders", "process_type": "Front office",
         "status": "needs_fixes", "problems": 2, "warnings": 1, "files": 10, "state_as_of": AS_OF,
         "runs": 8, "last_run": "2026-12-01T10:42:00"},
        {"id": "acme-spring-routing", "label": "Acme · Spring production", "process_type": "Floor",
         "status": "ready", "problems": 0, "warnings": 0, "files": 8, "state_as_of": "2026-11-30",
         "runs": 5, "last_run": "2026-11-30T16:05:00"},
        {"id": "acme-quote-to-cash", "label": "Acme · Quote to cash", "process_type": "Back office",
         "status": "ready", "problems": 0, "warnings": 3, "files": 7, "state_as_of": None,
         "runs": 2, "last_run": "2026-11-26T11:20:00"},
    ],
    "project": {
        "id": "acme-blanket-orders", "label": "Acme · Blanket orders", "status": "needs_fixes",
        "imported": {"config_version": "c3", "at": "2026-12-01T09:14:00"},
        "files": [
            {"path": "twin.yaml", "kind": "config", "status": "warn", "facts": "7 roles and helpers · 13 options", "changed": False},
            {"path": "process.json", "kind": "canvas", "status": "ok", "facts": "19 steps · 7 lanes", "changed": False},
            {"path": "process-defaults.yaml", "kind": "config", "status": "ok", "facts": "4 numbers changed from the standard", "changed": False},
            {"path": "state.yaml", "kind": "state", "status": "ok", "facts": "As of Dec 1, 2026 · 1 person out", "changed": True},
            {"path": "data/open-jobs.xlsx", "kind": "table", "table": "open_jobs", "status": "problem", "facts": "9 rows · sheet Open", "changed": True},
            {"path": "data/labor.csv", "kind": "table", "table": "labor", "status": "ok", "facts": "5 rows", "changed": False},
            {"path": "data/calendar-exceptions.csv", "kind": "table", "table": "calendar_exceptions", "status": "problem", "facts": "3 rows", "changed": True},
            {"path": "whatifs/cfo-covered.yaml", "kind": "whatif", "status": "ok", "facts": "The bookkeeper covers the CFO", "changed": False},
            {"path": "whatifs/maker-slow.yaml", "kind": "whatif", "status": "ok", "facts": "The maker is 5 days slow", "changed": False},
            {"path": "whatifs/two-engineers.yaml", "kind": "whatif", "status": "ok", "facts": "Two engineers, not three", "changed": False},
        ],
        "issues": [
            {"level": "problem", "file": "data/open-jobs.xlsx", "row": 7, "column": "step",
             "words": "\"Post payment\" is not a step in this process.", "fix": "Did you mean \"Post the payment\"? Change the cell and replace the file."},
            {"level": "problem", "file": "data/calendar-exceptions.csv", "row": 3, "column": "to",
             "words": "The end date, Dec 5, is before the start date, Dec 8.", "fix": "Swap the two dates or fix one."},
            {"level": "warning", "file": "twin.yaml", "path": "resources.engineer.rate",
             "words": "The engineers' $75 an hour is a guess.", "fix": "You can import now. Check the number when you can."},
        ],
        "states": [
            {"id": "s-2026-12-01", "as_of": AS_OF, "open_jobs": 9, "words": "9 open orders. The CFO is out Dec 8 to 12.", "newest": True},
            {"id": "s-2026-11-24", "as_of": "2026-11-24", "open_jobs": 8, "words": "8 open orders. Nobody out."},
        ],
        "whatifs": [
            {"id": "cfo-covered", "label": "The bookkeeper covers the CFO", "does": "A part-time bookkeeper does the CFO's steps on Dec 8 to 12.", "kind": "labor"},
            {"id": "maker-slow", "label": "The maker is 5 days slow", "does": "Every order at the maker takes 5 more working days.", "kind": "timing"},
            {"id": "two-engineers", "label": "Two engineers, not three", "does": "One engineer moves to other work from Dec 1.", "kind": "labor"},
        ],
        "key_numbers": [
            {"group": "People", "rows": [
                {"path": "lanes[engineer].people", "label": "Engineers", "what": "people", "value": 3, "unit": "people", "new": 2},
                {"path": "lanes[engineer].available", "label": "Engineers", "what": "share of their week on this work", "value": 0.10, "unit": "share", "new": None},
                {"path": "lanes[cfo].people", "label": "CFO", "what": "people", "value": 1, "unit": "people", "new": None},
                {"path": "lanes[coordinator].hours_per_week", "label": "Warehouse coordinator", "what": "hours a week", "value": 40, "unit": "hours", "new": None}]},
            {"group": "Pay rates", "rows": [
                {"path": "lanes[engineer].rate", "label": "Engineers", "what": "cost per hour", "value": 75, "unit": "dollars", "guess": True, "new": None},
                {"path": "lanes[cfo].rate", "label": "CFO", "what": "cost per hour", "value": 95, "unit": "dollars", "guess": True, "new": None}]},
            {"group": "Mistakes", "rows": [
                {"path": "steps[quote].fpy", "label": "Add design and shipping, quote", "what": "right the first time", "value": 0.85, "unit": "share", "new": 0.92},
                {"path": "resources[order_agent].error_rate", "label": "AI agent", "what": "wrong answers", "value": 0.05, "unit": "share", "guess": True, "new": None}]},
            {"group": "Times", "rows": [
                {"path": "steps[quote].touch", "label": "Add design and shipping, quote", "what": "hands-on minutes", "value": [45, 70, 120], "unit": "minutes", "new": None},
                {"path": "steps[sew].elapsed", "label": "Maker makes and labels", "what": "days at the maker", "value": [8, 10, 15], "unit": "days", "new": None}]},
        ],
    },
    "runs": [
        {"id": "r-0117", "project": "acme-blanket-orders", "project_label": "Acme · Blanket orders", "request": "improve",
         "state_as_of": AS_OF, "whatif": {"id": "edit-1", "label": "Two engineers, quotes right 92%"}, "status": "running",
         "progress": 0.62, "created_at": "2026-12-01T10:42:00", "sentence": "18 of 30 test runs done.", "level": None},
        {"id": "r-0116", "project": "acme-blanket-orders", "project_label": "Acme · Blanket orders", "request": "improve",
         "state_as_of": None, "whatif": None, "status": "done", "created_at": "2026-12-01T10:31:00",
         "sentence": "Use the standing price sheet. Each order costs $110 less and is done 4.2 days sooner.", "level": "very_likely_better"},
        {"id": "r-0115", "project": "acme-blanket-orders", "project_label": "Acme · Blanket orders", "request": "analysis",
         "state_as_of": None, "whatif": None, "status": "done", "created_at": "2026-12-01T10:24:00",
         "sentence": "One order costs $650 and takes 59 working days. Writing the quote costs the most.", "level": None},
        {"id": "r-0114", "project": "acme-blanket-orders", "project_label": "Acme · Blanket orders", "request": "forecast",
         "state_as_of": AS_OF, "whatif": {"id": "maker-slow", "label": "The maker is 5 days slow"}, "status": "done",
         "created_at": "2026-12-01T09:52:00", "sentence": "5 of 9 open orders should finish on time.", "level": "many_late"},
        {"id": "r-0113", "project": "acme-blanket-orders", "project_label": "Acme · Blanket orders", "request": "forecast",
         "state_as_of": AS_OF, "whatif": {"id": "cfo-covered", "label": "The bookkeeper covers the CFO"}, "status": "done",
         "created_at": "2026-12-01T09:52:00", "sentence": "8 of 9 open orders should finish on time.", "level": "most_on_time"},
        {"id": "r-0112", "project": "acme-blanket-orders", "project_label": "Acme · Blanket orders", "request": "forecast",
         "state_as_of": AS_OF, "whatif": None, "status": "done", "created_at": "2026-12-01T09:51:00",
         "sentence": "7 of 9 open orders should finish on time.", "level": "most_on_time"},
        {"id": "r-0110", "project": "acme-blanket-orders", "project_label": "Acme · Blanket orders", "request": "forecast",
         "state_as_of": AS_OF, "whatif": None, "status": "failed", "created_at": "2026-12-01T09:20:00",
         "sentence": "Could not finish. Row 7 of open-jobs.xlsx names a step that is not in the process.", "level": None},
        {"id": "r-0104", "project": "acme-spring-routing", "project_label": "Acme · Spring production", "request": "forecast",
         "state_as_of": "2026-11-30", "whatif": {"id": "coiler-down", "label": "Coiler 2 down for 3 days"}, "status": "done",
         "created_at": "2026-11-30T16:05:00", "sentence": "31 of 40 open work orders should finish on time.", "level": "many_late"},
        {"id": "r-0109", "project": "acme-blanket-orders", "project_label": "Acme · Blanket orders", "request": "forecast",
         "state_as_of": "2026-11-24", "whatif": None, "status": "done", "created_at": "2026-11-24T08:40:00",
         "sentence": "7 of 8 open orders should finish on time.", "level": "most_on_time"},
    ],
    "compare": {
        "baseline": "r-0112",
        "unit": "order", "units": "orders",
        "runs": [
            {"id": "r-0112", "label": "No change", "request": "forecast", "state_as_of": AS_OF, "whatif": None, "config_version": "c3", "runs": 30, "seed": 7},
            {"id": "r-0113", "label": "The bookkeeper covers the CFO", "request": "forecast", "state_as_of": AS_OF, "whatif": "cfo-covered", "config_version": "c3", "runs": 30, "seed": 7},
            {"id": "r-0114", "label": "The maker is 5 days slow", "request": "forecast", "state_as_of": AS_OF, "whatif": "maker-slow", "config_version": "c3", "runs": 30, "seed": 7},
            {"id": "r-0109", "label": "No change, last week", "request": "forecast", "state_as_of": "2026-11-24", "whatif": None, "config_version": "c2", "runs": 20, "seed": 7},
        ],
        "headline": "Covering the CFO is the best of these: 8 of 9 orders on time.",
        "sentence": "That is 1 more than with no change. A slow maker costs 2 orders.",
        "mismatches": [
            {"id": "state", "tone": "warn", "runs": ["r-0109"], "title": "One run starts from older numbers.",
             "words": "\"No change, last week\" starts from Nov 24 with 8 open orders. The others start from Dec 1 with 9. Part of its gap is the older numbers, not a change.", "fix": "Run it again from Dec 1"},
            {"id": "config", "tone": "warn", "runs": ["r-0109"], "title": "One run used an older setup.",
             "words": "\"No change, last week\" ran before you changed the setup on Dec 1 (the CFO's hours went from 6 to 4.5 a week).", "fix": "Run it again on the setup of today"},
            {"id": "runs", "tone": "info", "runs": ["r-0109"], "title": "One run has fewer test runs.",
             "words": "\"No change, last week\" has 20 test runs. The others have 30. Its ranges are a little wider.", "fix": "Run it again with 30 test runs"},
        ],
        "metrics": [
            {"id": "on_time_count", "label": "Open orders done on time", "unit": "count", "better": "higher", "chart": True,
             "values": {"r-0112": 7, "r-0113": 8, "r-0114": 5, "r-0109": 7}, "of": {"r-0112": 9, "r-0113": 9, "r-0114": 9, "r-0109": 8}},
            {"id": "likely_late", "label": "Orders likely late", "unit": "count", "better": "lower", "chart": True,
             "values": {"r-0112": 2, "r-0113": 1, "r-0114": 4, "r-0109": 1}},
            {"id": "clears_days", "label": "Backlog gone, likely", "unit": "date", "better": "lower", "chart": True,
             "values": {"r-0112": 48, "r-0113": 48, "r-0114": 54, "r-0109": 45},
             "dates": {"r-0112": "2027-02-09", "r-0113": "2027-02-09", "r-0114": "2027-02-17", "r-0109": "2027-01-28"}},
            {"id": "clears_days_p90", "label": "Backlog gone, to be safe", "unit": "date", "better": "lower", "chart": False,
             "values": {"r-0112": 54, "r-0113": 53, "r-0114": 61, "r-0109": 51},
             "dates": {"r-0112": "2027-02-17", "r-0113": "2027-02-16", "r-0114": "2027-02-26", "r-0109": "2027-02-05"}},
            {"id": "busiest_weeks", "label": "Most work waiting on one role", "unit": "weeks", "better": "lower", "chart": False,
             "values": {"r-0112": 2.4, "r-0113": 1.2, "r-0114": 2.4, "r-0109": 1.6}, "who": {"r-0112": "CFO", "r-0113": "Engineers", "r-0114": "CFO", "r-0109": "CFO"}},
            {"id": "cost_per_job", "label": "Cost of one order", "unit": "dollars", "better": "lower", "chart": False,
             "values": {"r-0112": None, "r-0113": None, "r-0114": None, "r-0109": None}, "missing": "A forecast does not work out cost. Run an analysis to see it."},
        ],
        "jobs": [
            {"id": "BO-1044", "status": {"r-0112": "late", "r-0113": "on_time", "r-0114": "late", "r-0109": "at_risk"}},
            {"id": "BO-1046", "status": {"r-0112": "late", "r-0113": "at_risk", "r-0114": "late", "r-0109": "on_time"}},
            {"id": "BO-1047", "status": {"r-0112": "at_risk", "r-0113": "at_risk", "r-0114": "late", "r-0109": "on_time"}},
            {"id": "BO-1050", "status": {"r-0112": "at_risk", "r-0113": "at_risk", "r-0114": "at_risk", "r-0109": None}},
            {"id": "BO-1043", "status": {"r-0112": "on_time", "r-0113": "on_time", "r-0114": "late", "r-0109": "on_time"}},
            {"id": "BO-1048", "status": {"r-0112": "on_time", "r-0113": "on_time", "r-0114": "at_risk", "r-0109": "on_time"}},
        ],
        "jobs_same": 3,
    },
}

SETUP = {
    "project": {"id": "acme-spring-routing", "label": "Acme · Spring production", "unit": "work order"},
    "based_on": {"version": "c3", "label": "Setup 3", "saved_at": "2026-11-30T15:40:00", "note": "Second coiler added"},
    "next_label": "Setup 4",
    "groups": [
        {"id": "roles", "label": "Your people", "items": [
            {"id": "setter", "label": "Coiler setters", "kind": "staff", "used_by": "3 steps", "fields": [
                {"path": "lanes[setter].people", "label": "People", "value": 3, "was": 2, "unit": "people"},
                {"path": "lanes[setter].hours_per_week", "label": "Hours a week, each", "value": 40, "unit": "hours"},
                {"path": "lanes[setter].available", "label": "Share of the week on this work", "value": "100%", "unit": "share"},
                {"path": "lanes[setter].rate", "label": "Cost per hour", "value": "$34", "unit": "dollars", "guess": True}]},
            {"id": "furnace_operator", "label": "Furnace operator", "kind": "staff", "used_by": "2 steps", "fields": [
                {"path": "lanes[furnace_operator].people", "label": "People", "value": 1, "unit": "people"},
                {"path": "lanes[furnace_operator].hours_per_week", "label": "Hours a week, each", "value": 40, "unit": "hours"},
                {"path": "lanes[furnace_operator].available", "label": "Share of the week on this work", "value": "120%", "was": "60%", "unit": "share",
                 "problem": "The share of the week must be between 0% and 100%."},
                {"path": "lanes[furnace_operator].rate", "label": "Cost per hour", "value": "$29", "unit": "dollars"}]},
            {"id": "order_desk", "label": "Order desk", "kind": "staff", "used_by": "2 steps", "source": "data/labor.csv",
             "fields": [
                {"path": "lanes[order_desk].people", "label": "People", "value": 1, "unit": "people", "locked": True},
                {"path": "lanes[order_desk].hours_per_week", "label": "Hours a week, each", "value": 40, "unit": "hours", "locked": True},
                {"path": "lanes[order_desk].available", "label": "Share of the week on this work", "value": "30%", "unit": "share", "locked": True},
                {"path": "lanes[order_desk].rate", "label": "Cost per hour", "value": "$27", "unit": "dollars", "locked": True}]},
        ]},
        {"id": "machines", "label": "Machines", "items": [
            {"id": "coiler", "label": "Coilers", "kind": "machine", "used_by": "2 steps", "fields": [
                {"path": "resources[coiler].count", "label": "Machines", "value": 2, "unit": "count"},
                {"path": "resources[coiler].cost_per_hour", "label": "Cost per running hour", "value": "$18", "unit": "dollars", "guess": True},
                {"path": "resources[coiler].setup_minutes", "label": "Minutes to change over", "value": [25, 40, 75], "unit": "minutes"},
                {"path": "resources[coiler].mtbf_hours", "label": "Breaks down about every", "value": 90, "was": 120, "unit": "running hours"},
                {"path": "resources[coiler].repair_hours", "label": "Hours to fix a breakdown", "value": [1, 2, 6], "unit": "hours"},
                {"path": "resources[coiler].planned_stop_hours_week", "label": "Planned stops", "value": 2, "unit": "hours a week"}]},
        ]},
        {"id": "helpers", "label": "Helpers", "items": [
            {"id": "order_agent", "label": "Order agent", "kind": "agent", "used_by": "1 step", "fields": [
                {"path": "resources[order_agent].cost_per_run", "label": "Cost per run", "value": "$0.25", "unit": "dollars", "guess": True},
                {"path": "resources[order_agent].platform_month", "label": "Monthly fee", "value": "$200", "unit": "dollars"},
                {"path": "resources[order_agent].run_minutes", "label": "Minutes per run", "value": [0.5, 2, 6], "unit": "minutes"},
                {"path": "resources[order_agent].error_rate", "label": "Wrong answers", "value": "6%", "unit": "share", "guess": True},
                {"path": "resources[order_agent].exception_rate", "label": "Sent to a person instead", "value": "12%", "unit": "share", "guess": True},
                {"path": "resources[order_agent].review", "label": "Checking", "value": "A person approves each one", "unit": "choice",
                 "choices": ["Nobody checks", "A person approves each one", "A person checks a sample"]},
                {"path": "resources[order_agent].review_lane", "label": "Who checks", "value": "Order desk", "unit": "choice"},
                {"path": "resources[order_agent].review_hours", "label": "Minutes to check one", "value": [2, 4, 8], "unit": "minutes"},
                {"path": "resources[order_agent].catch_rate", "label": "Mistakes the check catches", "value": "85%", "unit": "share", "guess": True}]},
            {"id": "heat_treat_shop", "label": "Heat treat shop", "kind": "outsourced", "used_by": "0 steps", "fields": [
                {"path": "resources[heat_treat_shop].price_per_job", "label": "Price per work order", "value": "$42", "unit": "dollars"},
                {"path": "resources[heat_treat_shop].turnaround", "label": "Days to get it back", "value": [1, 2, 5], "unit": "days"},
                {"path": "resources[heat_treat_shop].error_rate", "label": "Mistakes", "value": "3%", "unit": "share", "guess": True},
                {"path": "resources[heat_treat_shop].handoff_hours", "label": "Hours to hand off and check", "value": 0.25, "unit": "hours"},
                {"path": "resources[heat_treat_shop].handoff_lane", "label": "Who hands it off", "value": "Furnace operator", "unit": "choice"}]},
        ]},
    ],
    "steps": [
        {"id": "enter", "label": "Enter the work order", "who": "Order agent", "who_kind": "agent", "who_was": "Order desk",
         "touch": [8, 12, 20], "wait_days": 0.2, "fpy": "96%"},
        {"id": "schedule", "label": "Schedule the coiler", "who": "Order desk", "who_kind": "staff", "touch": [5, 10, 20], "wait_days": 0.5, "fpy": "98%"},
        {"id": "setup", "label": "Set up the coiler", "who": "Coiler setters", "who_kind": "staff", "with": "Coilers", "touch": [25, 40, 75], "wait_days": 0, "fpy": "95%"},
        {"id": "coil", "label": "Coil the springs", "who": "Coilers", "who_kind": "machine", "with": "Coiler setters", "touch": [30, 45, 70], "wait_days": 0, "fpy": "97%", "batch": 500},
        {"id": "heat", "label": "Heat treat", "who": "Furnace operator", "who_kind": "staff", "touch": [20, 30, 45], "wait_days": 0.5, "fpy": "99%"},
    ],
    "steps_total": 9,
    "tables": [
        {"path": "data/labor.csv", "table": "labor", "feeds": "setup", "facts": "6 rows. Sets the numbers for Order desk and Inspector."},
        {"path": "data/open-jobs.xlsx", "table": "open_jobs", "feeds": "state", "facts": "40 rows. Numbers from Nov 30."},
        {"path": "data/calendar-exceptions.csv", "table": "calendar_exceptions", "feeds": "state", "facts": "2 rows."},
    ],
    "diff": [
        {"path": "lanes[setter].people", "group": "Coiler setters", "words": "People: 2 → 3", "file": "twin.yaml", "line": 6},
        {"path": "resources[coiler].mtbf_hours", "group": "Coilers", "words": "Breaks down about every: 120 → 90 running hours", "file": "twin.yaml", "line": 12},
        {"path": "assign.enter", "group": "Enter the work order", "words": "Done by: Order desk → Order agent (AI agent)", "file": "twin.yaml", "line": 17},
        {"path": "lanes[furnace_operator].available", "group": "Furnace operator", "words": "Share of the week on this work: 60% → 120%", "file": "twin.yaml", "line": 7, "problem": True},
    ],
    "issues": [
        {"level": "problem", "file": "twin.yaml", "line": 7, "path": "resources.furnace_operator.available", "group": "Furnace operator",
         "words": "The share of the week must be between 0% and 100%.", "fix": "You typed 120%. Did you mean 100%?"},
        {"level": "warning", "file": "twin.yaml", "line": 17, "path": "assign.enter", "group": "Enter the work order",
         "words": "The Order agent's numbers are guesses.", "fix": "You can save. Check its wrong answers and cost when you have real runs."},
    ],
    "versions": [
        {"version": "c3", "label": "Setup 3", "saved_at": "2026-11-30T15:40:00", "note": "Second coiler added", "runs": 5, "current": True},
        {"version": "c2", "label": "Setup 2", "saved_at": "2026-11-18T10:05:00", "note": "Real pay rates from payroll", "runs": 3},
        {"version": "c1", "label": "Setup 1", "saved_at": "2026-11-12T09:30:00", "note": "First import", "runs": 2},
    ],
    "yaml": {"file": "twin.yaml", "lines": [
        [" ", "canvas: process.json"], [" ", "seed: 7"], [" ", "replications: 30"], [" ", ""], [" ", "resources:"],
        ["-", "  setter:           {kind: staff, rate: 34, people: 2, hours_per_week: 40, available: 1.0, assumed: true}"],
        ["+", "  setter:           {kind: staff, rate: 34, people: 3, hours_per_week: 40, available: 1.0, assumed: true}"],
        ["-", "  furnace_operator: {kind: staff, rate: 29, people: 1, hours_per_week: 40, available: 0.6}"],
        ["!", "  furnace_operator: {kind: staff, rate: 29, people: 1, hours_per_week: 40, available: 1.2}"],
        [" ", "  coiler:"], [" ", "    kind: machine"], [" ", "    count: 2"], [" ", "    cost_per_hour: 18"],
        ["-", "    mtbf_hours: 120"], ["+", "    mtbf_hours: 90"], [" ", "    repair_hours: [1, 2, 6]"], [" ", "    setup_minutes: [25, 40, 75]"],
        [" ", "  order_agent:      {kind: agent, cost_per_run: 0.25, platform_month: 200, error_rate: 0.06, ...}"],
        [" ", ""], ["-", "assign: {}"], ["+", "assign: {enter: order_agent}"]]},
}

CLIENT = {
    "id": "acme", "label": "Acme", "projects": 7, "ran": 6, "failed": 1, "stale": 2,
    "made_from": "The newest Improve run of each process.",
    "processes": {
        "order-entry": {"project": "acme-order-entry", "run_id": "r-0098", "run_at": "2026-11-28", "setup": "Setup 2", "stale": None},
        "spring-production": {"project": "acme-spring-routing", "run_id": "r-0101", "run_at": "2026-11-29", "setup": "Setup 2",
                              "stale": "The setup changed on Nov 30. This run used Setup 2."},
        "invoicing": {"project": "acme-invoicing", "run_id": "r-0090", "run_at": "2026-11-25", "setup": "Setup 1", "stale": "The setup changed on Nov 29. This run used Setup 1."},
        "quote-to-cash": {"project": "acme-quote-to-cash", "run_id": "r-0095", "run_at": "2026-11-26", "setup": "Setup 1", "stale": None},
        "payroll": {"project": "acme-payroll", "run_id": "r-0088", "run_at": "2026-11-24", "setup": "Setup 1", "stale": None},
        "blanket-orders": {"project": "acme-blanket-orders", "run_id": "r-0116", "run_at": "2026-12-01", "setup": "Setup 3", "stale": None},
        "changeover": {"project": "acme-changeover", "run_id": None, "run_at": None, "setup": "Setup 1", "stale": None},
    },
}


def main() -> None:
    (HERE / "example.forecast.json").write_text(json.dumps(FORECAST, indent=2) + "\n")
    WORKSPACE["setup"] = SETUP
    WORKSPACE["client"] = CLIENT
    (HERE / "example.workspace.json").write_text(json.dumps(WORKSPACE, indent=2, ensure_ascii=False) + "\n")
    print("wrote example.forecast.json, example.workspace.json")


if __name__ == "__main__":
    main()
