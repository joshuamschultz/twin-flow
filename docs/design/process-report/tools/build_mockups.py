"""Inline CSS, JS and example data into three self-contained mockup files (TF-007 T-289).

Run:  python3 docs/design/process-report/tools/build_mockups.py
Edit mockups/src/*.css|js or the example JSON, then run this again. Never edit the
built .html files by hand.
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
SRC = HERE / "mockups" / "src"


def page(title: str, script: str, data: dict, live: dict | None = None) -> str:
    def blob(x):
        return json.dumps(x, separators=(",", ":")).replace("</", "<\\/")

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<!-- twinflow process twin: static design mockup (TF-007 T-289). Self-contained. No network.
     Built by tools/build_mockups.py from mockups/src. Example numbers, not engine output. -->
<style>
{(SRC / "mock.css").read_text()}</style></head>
<body><div id="app"></div>
<script>
const DATA = {blob(data)};
const LIVE = {blob(live) if live else "null"};
{(SRC / script).read_text()}</script>
</body></html>
"""


def main() -> None:
    results = json.loads((HERE / "example.process-results.json").read_text())
    portfolio = json.loads((HERE / "example.portfolio.json").read_text())
    live = {"meta": json.loads((HERE / "example.live-meta.json").read_text()),
            "run": json.loads((HERE / "example.live-run.json").read_text())}
    out = HERE / "mockups"
    (out / "process-report.html").write_text(page("Blanket orders: process twin", "process.js", results))
    (out / "process-report-live.html").write_text(page("Blanket orders: process twin (live)", "process.js", results, live))
    (out / "portfolio.html").write_text(page("Acme: process portfolio", "portfolio.js", portfolio))
    for f in sorted(out.glob("*.html")):
        print(f.name, f.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
