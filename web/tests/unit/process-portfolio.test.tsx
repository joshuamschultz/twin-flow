import { readFileSync } from "node:fs";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { withClient } from "../../src/process/portfolio/client";
import { PortfolioView } from "../../src/process/portfolio/PortfolioView";
import type { Portfolio } from "../../src/process/types";

const read = (path: string) =>
  JSON.parse(
    readFileSync(
      new URL(`../../../docs/design/${path}`, import.meta.url),
      "utf8",
    ),
  );
const portfolio = (): Portfolio =>
  read("process-report/example.portfolio.json");
const client = () => read("workspace-process/example.workspace.json").client;
const text = (html: string) =>
  html
    .replace(/<[^>]+>/g, " ")
    .replace(/&#x27;/g, "'")
    .replace(/&amp;/g, "&")
    .replace(/\s+/g, " ")
    .trim();

describe("portfolio in the workspace (4.7)", () => {
  it("withClient puts the run, setup and stale reason on each row and change", () => {
    const m = withClient(portfolio(), client());
    expect(m.client).toMatchObject({ id: "acme", stale: 2, projects: 7 });
    const spring = m.processes.find((p) => p.id === "spring-production")!;
    expect(spring).toMatchObject({
      project: "acme-spring-routing",
      run_id: "r-0101",
      setup_label: "Setup 2",
      stale: "The setup changed on Nov 30. This run used Setup 2.",
    });
    const order = m.changes.find((c) => c.process === "order-entry")!;
    expect(order).toMatchObject({ run_id: "r-0098", stale: false });
    expect(m.changes.find((c) => c.process === "invoicing")!.stale).toBe(true);
  });

  it("offline: no client fields, the file keeps its own hrefs", () => {
    const html = renderToStaticMarkup(<PortfolioView model={portfolio()} />);
    expect(html).toContain('href="order-entry/twin/process-report.html"');
    expect(text(html)).not.toContain("Run again");
    expect(text(html)).not.toContain("Out of date");
  });

  it("served: stale rows say why, link to the run, and offer run again", () => {
    const m = withClient(portfolio(), client());
    const html = renderToStaticMarkup(
      <PortfolioView
        model={m}
        mode="app"
        links={{
          process: (p) => `?page=projects&id=${p.project}`,
          run: (id) => `?page=run-result&id=${id}`,
          role: (id) => `?page=history&client=acme&role=${id}`,
          fix: (project) => `?page=projects&id=${project}&view=check`,
        }}
        onRunAgain={() => undefined}
      />,
    );
    const t = text(html);
    expect(t).toContain("The setup changed on Nov 30. This run used Setup 2.");
    expect(t).toContain("Run again");
    expect(t).toContain("Out of date");
    expect(t).toContain("Open the run");
    expect(html).toContain('href="?page=run-result&amp;id=r-0098"');
    expect(html).toContain('href="?page=projects&amp;id=acme-spring-routing"');
    expect(html).toContain('href="?page=history&amp;client=acme&amp;role=');
    expect(html).toContain("Fix it");
    expect(html).not.toContain("tf-top-row");
  });

  it("a project with no Improve run is a 'Not run yet' row with Run it", () => {
    const m = withClient(portfolio(), client());
    m.processes.push({
      id: "returns",
      label: "Returns",
      unit: "return",
      kind: "office",
      status: "not_run",
      project: "acme-returns",
    });
    const t = text(
      renderToStaticMarkup(
        <PortfolioView model={m} mode="app" onRunAgain={() => undefined} />,
      ),
    );
    expect(t).toContain("Returns Not run yet");
    expect(t).toContain("Run it");
  });

  it("a refresh in progress shows how many are done", () => {
    const m = withClient(portfolio(), client());
    m.refresh = { done: 1, of: 2 };
    const html = renderToStaticMarkup(<PortfolioView model={m} mode="app" />);
    expect(text(html)).toContain("Running 1 of 2");
    expect(html).toContain('aria-valuenow="1"');
  });
});
