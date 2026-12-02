"""Ask a what-if through the twinflow service: what if the floor had only 2 people?

Usage: python sdk_demo.py SERVICE_URL
The service must be running. If it needs a token, set TWINFLOW_CALLER_TOKEN.
"""

import json
import os
import sys
import time
import uuid

from twinflow.sdk import TwinflowClient

client = TwinflowClient(sys.argv[1], token=os.environ.get("TWINFLOW_CALLER_TOKEN"))


def run(scenario_id: str) -> dict:
    """A run is a job. Start it with a fresh key, then poll until it stops."""
    job = client.evaluate(scenario_id, uuid.uuid4().hex, reps=5, seed=42)
    while job["status"] not in {"completed", "failed", "canceled", "interrupted"}:
        time.sleep(0.2)
        job = client.job(job["id"])
    return job


baseline = client.load_example("cnc-shop")
today = run(baseline["id"])
print("today:      ", today["result"]["metrics"])

capsule = client.request(f"/scenarios/{baseline['id']}/export")
capsule["model"]["labor"]["pools"][0]["headcount"] = 2
branch = client.branch(baseline["id"], "two-people", json.dumps(capsule))
smaller = run(branch["id"])
print("two people: ", smaller["result"]["metrics"])

print("difference: ", client.compare(today["id"], smaller["id"])["delta"])
