"""Print how long each quote took. Usage: python turnaround.py OUT_FOLDER"""

import json
import sys

result = json.load(open(f"{sys.argv[1]}/rep-0000/office-result.json"))
hours = [(c["completed_at"] - c["started_at"]) / 3600 for c in result["cases"] if c["completed_at"]]
print(f"{len(hours)} of {len(result['cases'])} quotes done")
print(f"turnaround: mean {sum(hours) / len(hours):.1f} h, slowest {max(hours):.1f} h")
