"""A tiny mapper: turn the ERP snapshot into operational events for `twinflow data import`.

Usage: python map_to_events.py erp-snapshot.json > operational-events.jsonl

Twinflow ships no ERP connector. A mapper like this one lives in your own system. It
reads rows from the ERP and writes one JSON event per line. Each event has two times:
`occurred_at` (when it happened) and `ingested_at` (when you learned it). A later
`source_revision` of the same `event_id` replaces the earlier one without deleting it.
"""

import json
import sys
from datetime import datetime, timedelta

snapshot = json.load(open(sys.argv[1]))
as_of = datetime.fromisoformat(snapshot["as_of"])
source = snapshot["source"]["system"]
mes = "ridgeview-mes"


def stamp(moment: datetime) -> str:
    return moment.isoformat()


events = []
for order in snapshot["production_orders"]:
    if order["status"] in ("closed", "complete"):
        continue  # the plan only needs open orders
    released = datetime.fromisoformat(order["release_date"] + "T07:00:00").replace(tzinfo=as_of.tzinfo)
    if released > as_of:
        continue  # not released yet, so nothing has happened
    events.append(
        {
            "source": source,
            "event_id": f"{order['id']}-released",
            "source_revision": "1",
            "occurred_at": stamp(released),
            "ingested_at": stamp(released + timedelta(minutes=2)),
            "entity_type": "order",
            "entity_id": order["id"],
            "event_type": "order_released",
            "payload": {
                "item_id": order["item_id"],
                "quantity": order["quantity"],
                "status": order["status"],
                "due_date": order["due_date"],
            },
            "supersedes_event_id": None,
        }
    )
    if order["status"] == "in_process":
        # The shop floor reports progress. The first count was wrong, so a second revision fixes it.
        progress = released + timedelta(days=3, hours=3)
        done = round(order["quantity"] * 0.4)
        for revision, count, learned in (("1", done + 150, 20), ("2", done, 300)):
            events.append(
                {
                    "source": mes,
                    "event_id": f"{order['id']}-progress",
                    "source_revision": revision,
                    "occurred_at": stamp(progress),
                    "ingested_at": stamp(progress + timedelta(minutes=learned)),
                    "entity_type": "operation",
                    "entity_id": f"{order['id']}-op10",
                    "event_type": "progress_recorded",
                    "payload": {"order_id": order["id"], "completed_quantity": count, "status": "running"},
                    "supersedes_event_id": None,
                }
            )
for event in events:
    print(json.dumps(event, separators=(",", ":")))
