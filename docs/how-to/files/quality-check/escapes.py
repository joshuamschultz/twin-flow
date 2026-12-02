"""Count the escapes under a run folder. Usage: python escapes.py FOLDER"""

import glob
import sys

import polars as pl

folder = sys.argv[1]
files = glob.glob(f"{folder}/**/resource_usage.parquet", recursive=True)
rows = pl.concat([pl.read_parquet(path) for path in files])
jobs = rows.filter(pl.col("location_id") == "make").height
tagged = rows.filter(pl.col("location_id") == "make", pl.col("defects") != "").height
caught = rows.filter(pl.col("caught") != "").height
escaped = rows.filter(pl.col("escape") != "").height
print(f"replications: {len(files)}   jobs made: {jobs}")
print(f"defects made: {tagged}   caught at inspect: {caught}   escaped: {escaped}")
print(f"escape rate: {escaped / jobs:.1%} of jobs")
