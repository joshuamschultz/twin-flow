"""Write a small two-stage schedule request. Usage: python make_problem.py OBJECTIVE > file.json

Ten jobs each cut, then assemble. Two cutting machines (one slow), two benches.
OBJECTIVE is makespan or max_lateness.
"""

import json
import sys

objective = sys.argv[1]
sizes = [9, 3, 7, 5, 12, 4, 8, 6, 10, 2]   # pieces per job
dues = [60, 25, 55, 40, 90, 35, 70, 45, 85, 20]
jobs = []
for number, (size, due) in enumerate(zip(sizes, dues), start=1):
    jobs.append({
        "id": f"job-{number:02d}",
        "release": 0,
        "due": due,
        "operations": [
            {"id": f"cut-{number:02d}", "work_center_id": "cutting", "quantity": size,
             "options": [
                 {"machine_id": "saw-1", "fixed_seconds": 2, "unit_seconds": 2, "preference_cost": 0},
                 {"machine_id": "saw-2", "fixed_seconds": 2, "unit_seconds": 3, "preference_cost": 0}]},
            {"id": f"assemble-{number:02d}", "work_center_id": "assembly", "quantity": size,
             "options": [
                 {"machine_id": "bench-1", "fixed_seconds": 1, "unit_seconds": 2, "preference_cost": 0},
                 {"machine_id": "bench-2", "fixed_seconds": 1, "unit_seconds": 2, "preference_cost": 0}],
             "predecessors": [{"operation_id": f"cut-{number:02d}"}]},
        ],
    })
print(json.dumps({
    "schema_version": "2.0",
    "problem": {
        "id": "two-stage-shop",
        "jobs": jobs,
        "machines": [{"id": m, "work_center_id": w} for m, w in
                     [("saw-1", "cutting"), ("saw-2", "cutting"), ("bench-1", "assembly"), ("bench-2", "assembly")]],
        "work_centers": [{"id": "cutting"}, {"id": "assembly"}],
    },
    "profile": {"objective": {"mode": "lexicographic", "levels": [{"kind": objective}]}},
}, indent=1))
