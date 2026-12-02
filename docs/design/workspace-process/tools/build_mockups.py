"""Inline CSS, JS and example data into eight self-contained mockup files (TF-007 T-309, T-303).

Run:  python3 docs/design/workspace-process/tools/build_mockups.py
Edit mockups/src/ws.css, ws.js or tools/make_example.py, then run this again. Never edit the
built .html files by hand. The base tokens and report parts come from the approved process
report mockup CSS, so the two designs cannot drift.
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
SRC = HERE / "mockups" / "src"
BASE_CSS = HERE.parent / "process-report" / "mockups" / "src" / "mock.css"

SCREENS = {
    "projects": "Projects",
    "run-panel": "New run",
    "history": "Run history",
    "compare": "Compare runs",
    "forecast": "Forecast",
    "setup-editor": "Setup editor",
    "setup-file": "Setup editor, file view",
    "portfolio": "Client portfolio",
}


def blob(x: object) -> str:
    return json.dumps(x, separators=(",", ":")).replace("</", "<\\/")


def page(screen: str, title: str, forecast: dict, workspace: dict, portfolio: dict) -> str:
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}: twinflow workspace</title>
<!-- twinflow workspace process screens: static design mockup (TF-007 T-309, T-303).
     Self-contained. No network. Built by tools/build_mockups.py. Example numbers, not engine output. -->
<style>
{BASE_CSS.read_text()}
{(SRC / "ws.css").read_text()}</style></head>
<body><div id="app"></div>
<script>
const SCREEN = {json.dumps(screen)};
const FORECAST = {blob(forecast)};
const WS = {blob(workspace)};
const PF = {blob(portfolio)};
{(SRC / "ws.js").read_text()}</script>
</body></html>
"""


def main() -> None:
    forecast = json.loads((HERE / "example.forecast.json").read_text())
    workspace = json.loads((HERE / "example.workspace.json").read_text())
    portfolio = json.loads((HERE.parent / "process-report" / "example.portfolio.json").read_text())
    out = HERE / "mockups"
    for screen, title in SCREENS.items():
        target = out / f"{screen}.html"
        target.write_text(page(screen, title, forecast, workspace, portfolio))
        print(target.name, target.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
