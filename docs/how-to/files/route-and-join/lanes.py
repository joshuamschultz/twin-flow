"""Show how jobs moved through one run. Usage: python lanes.py FOLDER"""

import glob
import sys

import polars as pl

folder = sys.argv[1]
usage_files = glob.glob(f"{folder}/**/resource_usage.parquet", recursive=True)
used = pl.concat([pl.read_parquet(p) for p in usage_files])
events = pl.concat([pl.read_parquet(p.replace("resource_usage", "events")) for p in usage_files])
jobs = events.filter(pl.col("location_id") == "intake").height
print("step           jobs  share  mean wait (min)")
for step in ["intake", "build", "review", "paperwork", "customer_wait", "assemble", "hand_off", "ship"]:
    rows = events.filter(pl.col("location_id") == step)
    wait = (rows["actual_start"] - rows["queue_arrival_time"]).mean() / 60
    print(f"{step:<14}{rows.height:>5}  {rows.height / jobs:>5.0%}  {wait:>8.1f}")
hands_on = used.group_by("location_id").agg(pl.col("labor_seconds").sum() / 3600).sort("location_id")
print("\nhands-on hours by step:", {r[0]: round(r[1], 1) for r in hands_on.iter_rows()})
