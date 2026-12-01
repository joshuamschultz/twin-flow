import { readFileSync } from "node:fs";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { Experiment } from "../../src/workspace/api";
import { domainView } from "../../src/workspace/domains";

type Result = NonNullable<Experiment["result"]>;
const text = (html: string) =>
  html
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ")
    .trim();
const result = (fields: Partial<Result>): Result => ({
  metrics: {},
  intervals: {} as Result["intervals"],
  outcomes: [],
  interpretation: "",
  ...fields,
});

describe("domain views registry (T-308)", () => {
  it("falls back to manufacturing without a domain and to a generic view for an unknown one", () => {
    expect(domainView(undefined).id).toBe("manufacturing");
    expect(domainView("manufacturing").id).toBe("manufacturing");
    expect(domainView("make_to_stock").id).toBe("generic");
  });

  it("keeps each domain's scenario words and headline", () => {
    const metrics = {
      on_time_pct: 91.25,
      completed_cases: 4,
      feasible_count: 3,
    };
    const rows = [
      "manufacturing",
      "office",
      "supply_chain",
      "make_to_stock",
    ].map((id) => {
      const view = domainView(id).scenario;
      return [
        view.nodesLabel,
        view.demandLabel,
        view.dueColumn,
        view.headline(metrics),
        view.headlineSuffix,
        view.headlineLabel,
      ];
    });
    expect(rows).toEqual([
      [
        "Processes",
        "Orders in scope",
        "Due · simulation time",
        91.25,
        "%",
        "On-time · simulated",
      ],
      [
        "Processes",
        "Cases in scope",
        "Due · simulation time",
        4,
        "",
        "Completed / feasible",
      ],
      ["Items", "Orders in scope", "Due date", 3, "", "Completed / feasible"],
      [
        "Processes",
        "Orders in scope",
        "Due · simulation time",
        3,
        "",
        "Completed / feasible",
      ],
    ]);
  });

  it("keeps each domain's example card", () => {
    expect(
      ["manufacturing", "office", "supply_chain"].map(
        (id) => domainView(id).example,
      ),
    ).toEqual([
      { icon: "flow", blurb: "Production flow & resource capacity" },
      { icon: "flow", blurb: "Tasks, approvals & information flow" },
      { icon: "box", blurb: "Multi-tier materials, dates & evidence" },
    ]);
  });

  it("renders office case outcomes", () => {
    const { Results } = domainView("office");
    const html = renderToStaticMarkup(
      <Results
        reps={2}
        result={result({
          domain: "office",
          per_replication: [
            {
              cases: [
                { case_id: "C1", outcome: "completed", completed_at: 10 },
              ],
              trace: [],
            },
            {
              cases: [
                { case_id: "C1", outcome: "completed", completed_at: 30 },
              ],
              trace: [],
            },
          ],
        })}
      />,
    );
    expect(text(html)).toContain("Case completion outcomes");
    expect(text(html)).toContain("C1 2 / 2 30.0 30.0 Completed in all runs");
  });

  it("renders supply chain delivery outcomes", () => {
    const { Results } = domainView("supply_chain");
    const html = renderToStaticMarkup(
      <Results
        reps={1}
        result={result({
          domain: "supply_chain",
          per_replication: [
            {
              order_forecasts: [
                {
                  order_id: "SO-1",
                  status: "feasible",
                  delivery_at: "2026-12-04T08:00:00Z",
                },
              ],
            },
          ],
        })}
      />,
    );
    expect(text(html)).toContain("Delivery outlook");
    expect(text(html)).toContain("SO-1 1 / 1 2026-12-04 08:00 UTC");
  });

  it("renders manufacturing completion bands", () => {
    const { Results } = domainView(undefined);
    const html = renderToStaticMarkup(
      <Results
        reps={3}
        result={result({
          intervals: {
            completion_distributions: {
              "WO-1": {
                quantiles: { p10: 1, p50: 2, p90: 3 },
                observed_count: 3,
                censored_count: 0,
                estimability: "estimable",
              },
            },
          } as unknown as Result["intervals"],
        })}
      />,
    );
    expect(text(html)).toContain("Order completion outcomes");
    expect(text(html)).toContain("WO-1 2.0 1.0 3.0 3 / 3");
  });

  it("leaves no domain branches in the workspace views", () => {
    for (const file of [
      "DomainResults.tsx",
      "ScenarioView.tsx",
      "ExperimentView.tsx",
      "WorkspaceApp.tsx",
    ]) {
      const source = readFileSync(
        new URL(`../../src/workspace/${file}`, import.meta.url),
        "utf8",
      );
      expect(source, file).not.toMatch(
        /=== "(office|supply_chain|manufacturing)"/,
      );
    }
  });
});
