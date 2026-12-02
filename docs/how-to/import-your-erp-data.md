# Import your ERP data

![A filing cabinet feeds sheets through a glass funnel into a short process line of desks](../images/headers/how-to-import-your-erp-data.webp)

This guide answers one question. How do I load my ERP orders into twinflow, see what we knew on any day, and check if the data is fresh and the forecasts are right?

## What this does

It turns an ERP extract into events, stores them, and reads them back as a snapshot. A snapshot is the state of the plant as of a day. It also scores old forecasts against what really happened.

## Before you start

- You have an extract of open orders from your ERP, as a CSV. The folder `docs/how-to/files/erp-import/` has a small one.
- You know twinflow stores two times for each fact. `occurred_at` is when it happened in the ERP. `ingested_at` is when you pulled it. A snapshot only sees facts pulled by its `--known-at` time. Full detail is in [Operational data](../enterprise/rm-05/USER-GUIDE.md) and [Data](../data.md).
- For the full ERP planning format (`twinflow.erp/1`), see the [ERP schema](../enterprise/ERP-SCHEMA.md). A small ready-made ERP sample is also planned under `examples/erp-import-sample/`.

## Steps

1. Turn the CSV into event lines. The script `erp_rows_to_events.py` makes one event per row. The command below writes the file `open-orders.jsonl`. It is the same file the folder already holds. It is the first pull, on 3 February. `open-orders-later.jsonl` is a second pull, on 6 February. In the second pull, order SO-2001 moved from 10 February to 17 February.

   ```bash
   python docs/how-to/files/erp-import/erp_rows_to_events.py docs/how-to/files/erp-import/open-orders.csv 2026-02-03T09:00:00Z > docs/how-to/files/erp-import/open-orders.jsonl
   ```

   Each line has `source`, `event_id`, `source_revision`, `entity_type`, `entity_id`, `event_type`, `occurred_at`, `ingested_at` and a `payload`.

2. Load both pulls into a database file.

   ```bash
   twinflow data import --db erp.db docs/how-to/files/erp-import/open-orders.jsonl
   twinflow data import --db erp.db docs/how-to/files/erp-import/open-orders-later.jsonl
   ```

   You will see:

   ```
   {"duplicates": 0, "inserted": 3}
   {"duplicates": 0, "inserted": 1}
   ```

   The real output has one key per line. Run the same import again and you get `"inserted": 0` and `"duplicates": 3`. It is safe to re-run.

3. Read the events known on 4 February. This is the audit trail. It is not the reconciled state.

   ```bash
   twinflow data events --db erp.db --known-at 2026-02-04T00:00:00Z
   ```

   You will see a list of 3 events. The first one is:

   ```
   {
     "entity_id": "SO-2001",
     "event_id": "SO-2001-2026-02-02T08:00:00Z",
     "event_type": "order_updated",
     "ingested_at": "2026-02-03T09:00:00Z",
     "occurred_at": "2026-02-02T08:00:00Z",
     "payload": {"promised_date": "2026-02-10", "quantity": 40, "status": "released"},
     ...
   }
   ```

   Without `--known-at` you get all 4 events.

4. Take a snapshot as of 4 February, and another as of 7 February.

   ```bash
   twinflow data snapshot --db erp.db --known-at 2026-02-04T00:00:00Z
   twinflow data snapshot --db erp.db --known-at 2026-02-07T00:00:00Z --freshness-rules docs/how-to/files/erp-import/freshness-rules.json --save
   ```

   Look at order SO-2001 in each one:

   ```
   known-at 2026-02-04:  "promised_date": "2026-02-10"
   known-at 2026-02-07:  "promised_date": "2026-02-17"
   ```

   On 4 February twinflow did not know about the slip. On 7 February it does. This is how you check what a forecast knew at the time it was made. `--save` keeps the snapshot. It prints a `snapshot_id` like `snap-f72e090898c42bfbf7e6`.

5. Check freshness. The rule file says ERP orders must be less than 2 days old (`maximum_age_seconds: 172800`). Take a snapshot as of 12 February.

   ```bash
   twinflow data snapshot --db erp.db --known-at 2026-02-12T00:00:00Z --freshness-rules docs/how-to/files/erp-import/freshness-rules.json
   ```

   You will see:

   ```
   "freshness": {
     "as_of": "2026-02-12T00:00:00+00:00",
     "items": [{"age_seconds": 489600.0, "latest_occurred_at": "2026-02-06T08:00:00+00:00",
                "name": "erp orders", "status": "stale"}],
     "ready": false
   }
   ```

   `ready` is `true` only when every rule passes. Do not plan on a snapshot that is not ready.

6. Score old forecasts. The file `forecasts.json` has three delivery forecasts made on 3 February. The file `actuals.json` has what happened. Order SO-2003 is not done yet, so it has `censored_at` and is not scored.

   ```bash
   twinflow data validate-forecasts docs/how-to/files/erp-import/forecasts.json docs/how-to/files/erp-import/actuals.json
   ```

   You will see (trimmed):

   ```
   {
     "baseline_improvement_fraction": 0.375,
     "baseline_mean_absolute_error_days": 4.0,
     "censored_count": 1,
     "forecast_count": 3,
     "mean_absolute_error_days": 2.5,
     "scored_count": 2,
     "quantile_coverage": [{"count": 2, "covered": 1, "empirical_coverage": 0.5, "quantile": 0.9}],
     "segments": {...}
   }
   ```

## What you get

The forecast was off by 2.5 days on average. It beat the ERP promise date (the `baseline_date`) by 37.5%. The 90% band covered 1 of 2 orders, so it is too narrow. The miss was SO-2001. It slipped a week after the forecast was made.

## If something goes wrong

- **`inserted: 0` on a new file**: the events have the same `source`, `event_id` and `source_revision` as events already loaded. Change `source_revision` to load a correction.
- **An error on import**: the same identity with different content fails. It does not overwrite.
- **A `delayed_ingestion` warning in a snapshot**: you pulled the data much later than it happened. It is a warning, not an error.

## Next

[Load today's state and forecast](load-todays-state-and-forecast.md) uses a snapshot as the start of a process forecast. [Schedule with the solver](schedule-with-the-solver.md) plans on ERP data.
