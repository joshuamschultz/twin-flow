"""Count defects made, caught and escaped under a run folder, by tag.

Usage: python escapes.py FOLDER
Reads the `defects`, `caught` and `escape` columns of every resource_usage.parquet.
"""

import glob
import sys

import polars as pl

TAGS = ("burr", "leak")
folder = sys.argv[1]
files = glob.glob(f"{folder}/**/resource_usage.parquet", recursive=True)
rows = pl.concat([pl.read_parquet(path) for path in files])
made = rows.filter(pl.col("location_id") == "mill").height
print(f"replications: {len(files)}   jobs made: {made}")
for tag in TAGS:
    at = {"burr": "mill", "leak": "assemble"}[tag]
    tagged = rows.filter(pl.col("location_id") == at, pl.col("defects").str.contains(tag)).height
    caught = rows.filter(pl.col("caught").str.contains(tag)).height
    escaped = rows.filter(pl.col("escape") != "", pl.col("defects").str.contains(tag)).height
    print(f"{tag}: made {tagged}   caught {caught}   escaped {escaped}")
total = rows.filter(pl.col("escape") != "").height
print(f"escaped jobs: {total} ({total / made:.1%} of jobs)")
