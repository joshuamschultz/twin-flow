import { renderToStaticMarkup } from "react-dom/server";
import forecastJson from "../../../docs/design/workspace-process/example.forecast.json";
import resultsJson from "../../../docs/design/process-report/example.process-results.json";
import { describe, expect, it } from "vitest";
import type { RunJob } from "./api";
import { RunHeader, isRunActive, runFacts } from "./RunHeader";

const docs: Record<string, unknown> = {
  "workspace-process/example.forecast.json": forecastJson,
  "process-report/example.process-results.json": resultsJson,
};
const read = (path: string) => structuredClone(docs[path]);
const text = (html: string) =>
  html
    .replace(/<[^>]+>/g, " ")
    .replace(/&#x27;/g, "'")
    .replace(/&amp;/g, "&")
    .replace(/\s+/g, " ")
    .trim();

function job(result: unknown, extra: Partial<RunJob> = {}): RunJob {
  return {
    id: "r-0116",
    group: null,
    project: "acme-blanket-orders",
    project_label: "Acme · Blanket orders",
    domain: "process",
    request: "forecast",
    state_as_of: "2026-12-01",
    whatif: null,
    config_version: "c3",
    status: "done",
    progress: null,
    created_at: "2026-12-01T10:00:00",
    finished_at: "2026-12-01T10:01:00",
    sentence: "",
    level: null,
    problem: null,
    runs: 30,
    seed: 7,
    result,
    ...extra,
  };
}

describe("RunHeader facts (4.5)", () => {
  it("names the three inputs from result.inputs", () => {
    const facts = runFacts(
      job(read("workspace-process/example.forecast.json")),
    );
    expect(facts.map((f) => f.words)).toEqual([
      "Acme · Blanket orders",
      "Setup 3",
      "From Dec 1, 2026",
      "What-if none",
      "30 test runs",
    ]);
  });

  it("falls back to the job row when the result has no inputs", () => {
    const facts = runFacts(
      job(read("process-report/example.process-results.json"), {
        request: "improve",
        state_as_of: null,
        whatif: { id: "w1", label: "Two engineers" },
      }),
    );
    expect(facts.map((f) => f.words)).toEqual([
      "Acme · Blanket orders",
      "A normal month",
      "What-if Two engineers",
      "30 test runs",
    ]);
  });

  it("is active while queued or running", () => {
    expect(isRunActive("queued")).toBe(true);
    expect(isRunActive("running")).toBe(true);
    expect(isRunActive("completed")).toBe(false);
    expect(isRunActive("done")).toBe(false);
  });

  it("draws the question tag, facts, status and the four actions", () => {
    const html = renderToStaticMarkup(
      <RunHeader
        job={job(read("workspace-process/example.forecast.json"), {
          status: "running",
        })}
        question="forecast"
      />,
    );
    const words = text(html);
    expect(words).not.toContain("Export HTML");
    const doneHtml = renderToStaticMarkup(
      <RunHeader
        job={job(read("workspace-process/example.forecast.json"))}
        question="forecast"
      />,
    );
    expect(text(doneHtml)).toContain("Export HTML");
    expect(text(doneHtml)).not.toContain("Running");
    expect(words).toContain("← Run history");
    expect(words).toContain("Forecast");
    expect(words).toContain("Running");
    expect(words).toContain("Run again with a change");
    expect(words).toContain("Compare with…");
    expect(doneHtml).toContain('href="/api/workspace/jobs/r-0116/export"');
    expect(html).toContain(
      'href="?page=history&amp;project=acme-blanket-orders"',
    );
  });
});
