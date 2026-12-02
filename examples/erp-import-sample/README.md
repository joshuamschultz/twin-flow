# ERP import sample

**The question: I have an ERP export. What do I hand to twinflow, and how do I know it took?**

Ridgeview Spring is an invented coil-spring shop. This folder is what a small shop's ERP
mapper would hand to twinflow. It has two kinds of data.

- A **snapshot** of the plant at one moment: items, routings, machines, calendars, open
  production orders, sales lines, vendors, stock. It uses the `twinflow.erp/1` format. Twinflow
  ships no ERP connector. A small mapper in your own system writes this file.
- A stream of **events**: what happened and when you learned it. Twinflow stores them, rebuilds
  what you knew at any past moment, and scores your delivery forecasts when the outcomes arrive.

## What is in this folder

| File | What it is |
|---|---|
| `erp-snapshot.json` | One ERP snapshot, as of 2026-10-12: 20 production orders, 6 work centers, 10 machines, 3 calendars. The digest inside the file proves nobody changed it. |
| `map_to_events.py` | A short mapper. It turns the open production orders in the snapshot into events. Plain Python, no extra packages. |
| `operational-events.jsonl` | The 21 events the mapper wrote: orders released, and shop-floor progress with a correction. |
| `freshness-rules.json` | How old each source may be before a snapshot calls it stale. |
| `forecasts.json` | Four delivery-date forecasts made on October 8. |
| `actuals.json` | What really happened: three finish dates and one order not done yet. |

All names and numbers here are invented. The snapshot was generated from the same shop used
in the ERP tests, with the source renamed.

## 1. Check the snapshot

`twinflow.erp/1` is checked by `validate_snapshot`. The service route `/erp/validate` and the
MCP tools run the same check. A hard issue stops a plan. A soft issue is a warning.

```
$ python -c "from twinflow.erp.schema import ErpSnapshot; from twinflow.erp.profile import load_planning_profile; from twinflow.erp.validate import validate_snapshot; s = ErpSnapshot.model_validate_json(open('examples/erp-import-sample/erp-snapshot.json').read()); r = validate_snapshot(s, load_planning_profile('')); print(r.validity, 'hard:', r.hard_count, 'soft:', r.soft_count); print(sorted({i.code for i in r.issues}))"
provisional hard: 0 soft: 16
['inactive_machine_option', 'no_due_date', 'po_past_due', 'unknown_priority_class']
```

No hard issues, so the snapshot can feed a plan. The soft issues are warnings that the data
is thin in places: an order class the profile does not know, a machine option marked inactive.
Each one points back to the exact ERP row. The full field list is in
[`docs/enterprise/ERP-SCHEMA.md`](../../docs/enterprise/ERP-SCHEMA.md).

## 2. Write the events

The mapper reads the snapshot and writes one JSON event per line. Each event has two times.
`occurred_at` is when it happened. `ingested_at` is when you learned it.

```
$ python examples/erp-import-sample/map_to_events.py examples/erp-import-sample/erp-snapshot.json | head -2
{"source":"ridgeview-erp","event_id":"MO-0001-released","source_revision":"1","occurred_at":"2026-10-04T07:00:00-05:00","ingested_at":"2026-10-04T07:02:00-05:00","entity_type":"order","entity_id":"MO-0001","event_type":"order_released","payload":{"item_id":"SPR-008","quantity":1600.0,"status":"in_process","due_date":"2026-10-17"},"supersedes_event_id":null}
{"source":"ridgeview-mes","event_id":"MO-0001-progress","source_revision":"1","occurred_at":"2026-10-07T10:00:00-05:00","ingested_at":"2026-10-07T10:20:00-05:00","entity_type":"operation","entity_id":"MO-0001-op10","event_type":"progress_recorded","payload":{"order_id":"MO-0001","completed_quantity":790,"status":"running"},"supersedes_event_id":null}
```

The file in this folder is the full output. Run it again to make your own.

## 3. Import the events

Use a scratch database, not a file in the repo. Delete it first to start clean.

```
$ rm -f /tmp/twinflow-erp-sample.db; twinflow data import --db /tmp/twinflow-erp-sample.db examples/erp-import-sample/operational-events.jsonl
{
  "duplicates": 0,
  "inserted": 21
}
```

Run the same command again. A second run is safe.

```
$ twinflow data import --db /tmp/twinflow-erp-sample.db examples/erp-import-sample/operational-events.jsonl
{
  "duplicates": 21,
  "inserted": 0
}
```

All 21 events were seen before, so none is added.

## 4. What did we know at 10:30 on October 7?

`--known-at` replays the past. It shows only what had been learned by that moment. The shop
floor reported progress on order MO-0001 at 10:00, and the first count was wrong. First, the
view at 10:30:

```
$ twinflow data events --db /tmp/twinflow-erp-sample.db --known-at 2026-10-07T10:30:00-05:00 | grep -A12 '"event_id": "MO-0001-progress"' | grep -E 'event_id|source_revision|completed_quantity'
    "event_id": "MO-0001-progress",
      "completed_quantity": 790,
    "source_revision": "1",
    "supersedes_event_id": null
```

The correction landed at 15:00. At the end of the day the same question shows both revisions. Revision 2 holds the right count:

```
$ twinflow data events --db /tmp/twinflow-erp-sample.db --known-at 2026-10-07T23:59:59-05:00 | grep -A12 '"event_id": "MO-0001-progress"' | grep -E 'event_id|source_revision|completed_quantity'
    "event_id": "MO-0001-progress",
      "completed_quantity": 790,
    "source_revision": "1",
    "supersedes_event_id": null
    "event_id": "MO-0001-progress",
      "completed_quantity": 640,
    "source_revision": "2",
    "supersedes_event_id": null
```

The wrong count is not deleted. Revision 2 supersedes it, and revision 1 is still on file.
You can always see what a plan was built on.

## 5. Is the data fresh?

A snapshot at a moment rebuilds the latest value of every order and operation as it was
known then. It also checks each source against its freshness rule. Here is that part of
the answer:

```
$ twinflow data snapshot --db /tmp/twinflow-erp-sample.db --known-at 2026-10-12T05:00:00Z --freshness-rules examples/erp-import-sample/freshness-rules.json --save | grep -A22 '"freshness"'
  "freshness": {
    "as_of": "2026-10-12T05:00:00+00:00",
    "items": [
      {
        "age_seconds": 147600.0,
        "latest_occurred_at": "2026-10-10T12:00:00+00:00",
        "name": "erp orders",
        "status": "fresh"
      },
      {
        "age_seconds": 50400.0,
        "latest_occurred_at": "2026-10-11T15:00:00+00:00",
        "name": "MES progress",
        "status": "fresh"
      }
    ],
    "ready": true
  },
  "known_at": "2026-10-12T05:00:00+00:00",
  "occurred_through": "2026-10-12T05:00:00+00:00",
  "quality": {
    "diagnostics": [],
    "error_count": 0,
```

Both sources are fresh, so `ready` is true. If the shop floor had gone quiet for more than a
day, the MES rule would say `stale` and `ready` would be false. `--save` keeps the snapshot,
so a plan can say which snapshot it used.

## 6. Were the forecasts any good?

```
$ twinflow data validate-forecasts examples/erp-import-sample/forecasts.json examples/erp-import-sample/actuals.json
{
  "baseline_count": 2,
  "baseline_improvement_fraction": -0.6666666666666666,
  "baseline_mean_absolute_error_days": 1.5,
  "censored_count": 1,
  "forecast_count": 4,
  "matched_count": 4,
  "mean_absolute_error_days": 2.0,
  "median_absolute_error_days": 1.0,
  "missing_count": 0,
  "quantile_coverage": [
    {
      "count": 3,
      "covered": 3,
      "empirical_coverage": 1.0,
      "quantile": 0.9
    }
  ],
  "scored_count": 3,
  "segments": {
    "coil": {
      "baseline_count": 2,
      "baseline_improvement_fraction": -0.6666666666666666,
      "baseline_mean_absolute_error_days": 1.5,
      "censored_count": 0,
      "forecast_count": 2,
      "matched_count": 2,
      "mean_absolute_error_days": 2.5,
      "median_absolute_error_days": 2.5,
      "missing_count": 0,
      "quantile_coverage": [
        {
          "count": 2,
          "covered": 2,
          "empirical_coverage": 1.0,
          "quantile": 0.9
        }
      ],
      "scored_count": 2,
      "segments": {}
    },
    "plated": {
      "baseline_count": 0,
      "baseline_improvement_fraction": null,
      "baseline_mean_absolute_error_days": null,
      "censored_count": 1,
      "forecast_count": 2,
      "matched_count": 2,
      "mean_absolute_error_days": 1.0,
      "median_absolute_error_days": 1.0,
      "missing_count": 0,
      "quantile_coverage": [
        {
          "count": 1,
          "covered": 1,
          "empirical_coverage": 1.0,
          "quantile": 0.9
        }
      ],
      "scored_count": 1,
      "segments": {}
    }
  }
}
```

The shop's own baseline beat the forecasts here (a negative improvement), so the next step is to
look at the `coil` segment first. One order is not done yet, so it is counted as censored, not
as a miss.

## Try your own

- Write a mapper for your ERP that fills the same fields. Keep `occurred_at` and `ingested_at` apart.
- Run `twinflow data import` on your file with a scratch database.
- Put your sources in `freshness-rules.json` and set `maximum_age_seconds` for each.
- Log each delivery forecast when you make it. Score it with `validate-forecasts` when the order ships.
