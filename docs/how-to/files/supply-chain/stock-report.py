"""Print the inventory numbers of every stock in a run. Usage: python stock-report.py FOLDER"""

import glob
import sys
from collections import defaultdict

import polars as pl
from twinflow.instrumentation.inventory import compute_inventory_kpis

folder = sys.argv[1]
files = glob.glob(f"{folder}/**/inventory.parquet", recursive=True)
sums: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
for path in files:
    horizon = pl.read_parquet(path.replace("inventory", "events"))["actual_end"].max()
    kpis = compute_inventory_kpis(path, horizon)
    for stock, level in kpis.average_level.items():
        sums[stock]["average level"] += level
        sums[stock]["stockout hours"] += kpis.stockout_seconds[stock] / 3600
        sums[stock]["orders placed"] += kpis.orders_placed[stock]
print(f"{len(files)} replications, mean per replication")
for stock, total in sums.items():
    print(f"  {stock:<11}" + "  ".join(f"{k} {v / len(files):.2f}" for k, v in total.items()))
