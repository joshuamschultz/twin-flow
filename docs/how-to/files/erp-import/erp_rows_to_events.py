"""Turn an ERP extract (CSV) into twinflow event lines (JSONL).

Usage: python erp_rows_to_events.py open-orders.csv PULLED_AT > open-orders.jsonl
PULLED_AT is the time you pulled the extract, like 2026-02-03T09:00:00Z.

One row becomes one event. `occurred_at` is when the change happened in the ERP.
`ingested_at` is when you pulled it: that is the day twinflow learned it.
"""

import csv
import json
import sys

pulled_at = sys.argv[2]
for row in csv.DictReader(open(sys.argv[1])):
    print(json.dumps({
        "source": "my-erp",
        "event_id": f"{row['order_id']}-{row['changed_at']}",
        "source_revision": "1",
        "entity_type": "order",
        "entity_id": row["order_id"],
        "event_type": "order_updated",
        "occurred_at": row["changed_at"],
        "ingested_at": pulled_at,
        "payload": {"quantity": int(row["qty"]), "promised_date": row["promised_date"], "status": row["status"]},
    }))
