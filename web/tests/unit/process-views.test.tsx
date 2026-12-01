import { readFileSync } from "node:fs";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { ProcessResults } from "../../src/process/types";
import {
  processViews,
  ProcessResultView,
  questionOf,
} from "../../src/process/views";

const read = (path: string) =>
  JSON.parse(
    readFileSync(
      new URL(`../../../docs/design/${path}`, import.meta.url),
      "utf8",
    ),
  );
const improve = (): ProcessResults =>
  read("process-report/example.process-results.json");
const forecast = () => read("workspace-process/example.forecast.json");

/** The approved example cut down to today, as an Analysis run (API-NEEDS A.1). */
export function analysis(): ProcessResults {
  const m = improve();
  m.request = "analysis" as never;
  m.scenarios = m.scenarios.filter((s) => s.kind === "today");
  m.verdict = {
    ...m.verdict,
    kind: "only_today",
    scenario: null,
    headline: "One order costs $650 and takes 59 working days.",
    not_picked: [],
  };
  m.break_even = [];
  if (m.volume_sweep)
    m.volume_sweep.scenarios = m.volume_sweep.scenarios.filter(
      (s) => s.scenario === "today",
    );
  return m;
}

const tabs = (html: string) =>
  [...html.matchAll(/<nav[^>]*aria-label="Sections"[^>]*>(.*?)<\/nav>/gs)][0][1]
    .match(/>([^<]+)<\/a>/g)!
    .map((t) => t.slice(1, -4));

describe("process view entry", () => {
  it("maps request to a view; a file without request is improve", () => {
    expect(Object.keys(processViews).sort()).toEqual([
      "analysis",
      "forecast",
      "improve",
    ]);
    expect(questionOf({ request: "forecast" })).toBe("forecast");
    expect(questionOf({ request: "analysis" })).toBe("analysis");
    expect(questionOf({})).toBe("improve");
    expect(questionOf({ request: null })).toBe("improve");
  });

  it("improve keeps the report order offline and puts Time and cost second in the app", () => {
    const off = renderToStaticMarkup(
      <ProcessResultView result={improve()} mode="offline" />,
    );
    expect(tabs(off).slice(0, 3)).toEqual([
      "Decision",
      "Money",
      "Time and cost",
    ]);
    const app = renderToStaticMarkup(
      <ProcessResultView result={improve()} mode="app" />,
    );
    expect(tabs(app)).toEqual([
      "Decision",
      "Time and cost",
      "Money",
      "Steps",
      "Who does it",
      "Mistakes",
      "Getting busier",
      "Guesses and method",
    ]);
    const order = [...app.matchAll(/<section[^>]* id="([a-z]+)"/g)].map(
      (m) => m[1],
    );
    expect(order.slice(0, 2)).toEqual(["options", "money"]);
  });

  it("the app mode leaves out the top row: the workspace header holds it", () => {
    const app = renderToStaticMarkup(
      <ProcessResultView result={forecast()} mode="app" />,
    );
    expect(app).not.toContain("tf-top-row");
    const off = renderToStaticMarkup(
      <ProcessResultView result={forecast()} mode="offline" />,
    );
    expect(off).toContain("tf-top-row");
  });

  it("forecast and analysis draw their own tabs", () => {
    expect(
      tabs(
        renderToStaticMarkup(
          <ProcessResultView result={forecast()} mode="app" />,
        ),
      ),
    ).toEqual([
      "Forecast",
      "Orders",
      "Backlog",
      "Who is loaded",
      "What-ifs",
      "Details",
    ]);
    const html = renderToStaticMarkup(
      <ProcessResultView result={analysis()} mode="app" />,
    );
    expect(tabs(html)).toEqual([
      "Answer",
      "Money",
      "Steps",
      "Who is busy",
      "Getting busier",
      "Guesses and method",
    ]);
    expect(html).not.toContain("Compare today with");
    expect(html).toContain("One order costs $650 and takes 59 working days.");
  });

  it("analysis: New run only with a link", () => {
    const html = renderToStaticMarkup(
      <ProcessResultView
        result={analysis()}
        mode="app"
        links={{ newRun: (o) => `?page=new-run&request=${o.request}` }}
      />,
    );
    expect(html).toContain('href="?page=new-run&amp;request=improve"');
    expect(
      renderToStaticMarkup(
        <ProcessResultView result={analysis()} mode="offline" />,
      ),
    ).not.toContain("page=new-run");
  });
});
