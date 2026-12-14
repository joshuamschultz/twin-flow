"""Build the documentation figures with the Schultz Marketplace diagram skill."""

import argparse
import sys
from pathlib import Path


def build_figures(diagram, point):
    def sequence(title, description, rows):
        """Lay out a pipeline in alternating directions so the labels stay legible."""
        canvas = diagram(790, 62 + 94 * len(rows), description)
        canvas.header(24, 27, title, role="grey")
        previous = None
        for row_index, row in enumerate(rows):
            for index, (label, subtitle, role) in enumerate(row):
                column = index if row_index % 2 == 0 else 2 - index
                box = canvas.box(
                    24 + 254 * column, 47 + 94 * row_index, 234, 58,
                    label, subtitle, role=role, tint=role != "neutral",
                )
                if previous and index == 0:
                    canvas.arrow(previous.bottom, box.top, role="grey")
                elif previous and row_index % 2:
                    canvas.arrow(previous.left, box.right, role="grey")
                elif previous:
                    canvas.arrow(previous.right, box.left, role="grey")
                previous = box
        return canvas

    process = diagram(790, 343, "Process setup feeds forecast, analysis and improve.")
    process.header(24, 27, "PROCESS QUESTIONS", role="grey")
    config = process.box(268, 48, 254, 59, "Process setup", "process.json + twin.yaml",
                         role="teal", tint=True)
    for column, (title, subtitle, result) in enumerate([
        ("Forecast", "State + open jobs", "Finish dates and late orders"),
        ("Analysis", "Typical workload", "Cost, lead time and resource load"),
        ("Improve", "Baseline + alternatives", "Options compared with today"),
    ]):
        x = 24 + 254 * column
        question = process.box(x, 155, 234, 58, title, subtitle, role="azure", tint=True)
        output = process.box(x, 253, 234, 52, "Result", result)
        start = config.at("bottom", 0.25 + column * 0.25)
        process.elbow([start, point(start.x, 130), point(question.cx, 130), question.top])
        process.arrow(question.bottom, output.top, role="grey")
    process.strip(24, 313, 742, 23, "Optional what-ifs change an assumption for a run")

    engine = sequence("PLANT SIMULATION", "Plant inputs become event logs and reports.", [
        [("Model + plan", "Routings and order book", "teal"),
         ("Validate and compile", "Resolve inputs and resources", "azure"),
         ("Run replications", "Replay with seeded variation", "azure")],
        [("Event logs", "Record each replication", "teal"),
         ("Metrics and intervals", "Aggregate performance", "azure"),
         ("HTML and JSON", "Review or reuse results", "teal")],
    ])
    engine.strip(24, 217, 742, 24, "Optimization scores the metrics and submits the next candidate")

    roadmap = diagram(790, 431, "Proposed experiment and approved writeback architecture.")
    roadmap.header(24, 27, "PROPOSED ENTERPRISE ARCHITECTURE", role="grey")
    scenario = roadmap.box(24, 47, 234, 58, "Input data", "Portable scenario + source records",
                           role="teal", tint=True)
    validation = roadmap.box(278, 47, 234, 58, "Normalize and validate", "Compile an immutable snapshot")
    registry = roadmap.box(532, 47, 234, 58, "Scenario registry", "Approved model + state versions",
                           role="teal", tint=True)
    api = roadmap.box(532, 140, 234, 58, "Authorized decision API", "Planner UI, agents, SDK and MCP",
                      role="azure", tint=True)
    jobs = roadmap.box(278, 140, 234, 58, "Durable jobs", "Simulation and solver workers",
                       role="azure", tint=True)
    evidence = roadmap.box(24, 140, 234, 58, "Results and evidence", "Uncertainty + run provenance",
                           role="teal", tint=True)
    approve = roadmap.box(532, 270, 234, 58, "Approved action proposal", "Review and authorization",
                          role="orange", tint=True)
    writer = roadmap.box(278, 270, 234, 58, "Separate writeback", "Apply the approved action",
                         role="orange", tint=True)
    systems = roadmap.box(24, 270, 234, 58, "Systems of record", "ERP, MES, PLM and office records",
                          role="teal", tint=True)
    for start, end in [(scenario.right, validation.left), (validation.right, registry.left),
                       (registry.bottom, api.top), (api.left, jobs.right),
                       (jobs.left, evidence.right), (api.bottom, approve.top),
                       (approve.left, writer.right), (writer.left, systems.right)]:
        roadmap.arrow(start, end, role="grey")
    roadmap.elbow([evidence.bottom, point(evidence.cx, 231), point(627, 231),
                   point(627, 198)], dashed=True, role="grey", label="Evidence returned to API",
                  label_at=1, side="below", offset=0)
    roadmap.strip(24, 375, 742, 30, "Source records feed the next snapshot after writeback")

    bakery = sequence("DAILY MANNA DATA PIPELINE", "Snapshot to simulation, analysis and charts.", [
        [("Proof app database", "Postgres on Railway", "teal"),
         ("Read-only export", "railway ssh + psql → data/*.csv", "teal"),
         ("build.py", "Model, plans and variants", "purple")],
        [("Twinflow", "20 replications per case", "azure"),
         ("Analysis scripts", "analyze.py + mix_search.py", "purple"),
         ("Scenario results", "results/*.json and *.csv", "teal")],
    ])
    bakery.strip(24, 217, 742, 24, "charts.py turns the results into images/*.png")

    dough = sequence("DAILY MANNA DOUGH ROUTE", "Timed steps from mixing to packaging.", [
        [("Mix + 4 folds", "16 min · baker", "orange"),
         ("Bulk ferment", "15 h · clock", "neutral"),
         ("Preshape", "10 min per 6 · baker", "orange")],
        [("Bench rest", "30 min · clock", "neutral"),
         ("Shape", "10 min per 6 · baker", "orange"),
         ("Cold proof", "12 h · fridge", "neutral")],
        [("Score + load", "1 min · baker", "orange"),
         ("Bake", "35 min · oven", "neutral"),
         ("Cool", "2 h · rack", "neutral")],
        [("Package", "5 min per 6 · baker", "orange")],
    ])
    return dict(zip(
        ("process-questions", "plant-simulation", "enterprise-architecture",
         "daily-manna-pipeline", "daily-manna-dough"),
        (process, engine, roadmap, bakery, dough),
    ))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path, help="Path to the blackarc-diagram skill")
    parser.add_argument("output", type=Path, help="Where to write the intermediate HTML")
    args = parser.parse_args()
    sys.path.insert(0, str(args.skill.resolve() / "scripts"))
    from diagram import Diagram, P, page

    figures = build_figures(Diagram, P)
    args.output.write_text(page([figure.figure(name) for name, figure in figures.items()]),
                           encoding="utf-8")


if __name__ == "__main__":
    main()
