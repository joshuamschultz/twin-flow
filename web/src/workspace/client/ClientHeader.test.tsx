// W22: the client page parts (DESIGN.md workspace-process 4.7).
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import portfolioJson from "../../../../docs/design/process-report/example.portfolio.json";
import workspaceJson from "../../../../docs/design/workspace-process/example.workspace.json";
import {
  withClient,
  type ClientBlock,
  type WsPortfolio,
} from "../../process/portfolio/client";
import type { Portfolio } from "../../process/types";
import { ClientHeader, clientFacts, refreshChoices } from "./ClientHeader";
import { ClientView } from "./ClientView";

const text = (html: string) =>
  html
    .replace(/<[^>]+>/g, " ")
    .replace(/&#x27;/g, "'")
    .replace(/&amp;/g, "&")
    .replace(/\s+/g, " ")
    .trim();

/** The example with one process never run (blanket orders). */
function model(): WsPortfolio {
  const m = withClient(
    structuredClone(portfolioJson) as unknown as Portfolio,
    structuredClone(workspaceJson.client) as ClientBlock,
  );
  m.client = { ...m.client!, ran: 5, missing: 1 };
  m.processes = m.processes.map((p) =>
    p.id === "blanket-orders"
      ? {
          id: p.id,
          label: p.label,
          unit: p.unit,
          kind: p.kind,
          status: "not_run",
          project: "acme-blanket-orders",
          run_id: null,
        }
      : p,
  );
  return m;
}

describe("client header (4.7)", () => {
  it("names the client and how fresh its processes are", () => {
    expect(clientFacts(model())).toEqual([
      { id: "label", words: "Acme", strong: "Acme", warn: false },
      { id: "projects", words: "7 processes", strong: "7", warn: false },
      { id: "ran", words: "5 counted", strong: "5", warn: false },
      { id: "failed", words: "1 could not run", strong: "1", warn: false },
      { id: "missing", words: "1 not run yet", strong: "1", warn: true },
      { id: "stale", words: "2 out of date", strong: "2", warn: true },
    ]);
  });

  it("offers to run the out of date, the not run, or all again", () => {
    expect(refreshChoices(model())).toEqual([
      { only: "stale", words: "Run the 2 out of date again", primary: true },
      { only: "missing", words: "Run the 1 not run yet", primary: false },
      { only: "all", words: "Run all 7 again", primary: false },
    ]);
    const fresh = model();
    fresh.client = { ...fresh.client!, stale: 0, missing: 0 };
    expect(refreshChoices(fresh)).toEqual([
      { only: "all", words: "Run all 7 again", primary: false },
    ]);
  });

  it("shows the refresh as a bar while runs are going", () => {
    const html = renderToStaticMarkup(
      <ClientHeader
        model={model()}
        running={{ done: 1, of: 2 }}
        onRefresh={() => {}}
        onExport={() => {}}
      />,
    );
    expect(text(html)).toContain("Running 1 of 2");
    expect(html).toContain('aria-valuenow="1"');
    expect(html).toContain('href="?page=projects"');
    expect(text(html)).not.toContain("Run the 2 out of date again");
  });
});

describe("client view rows (4.7)", () => {
  it("stale rows say why and offer run again; not-run rows offer run it", () => {
    const html = renderToStaticMarkup(
      <ClientView
        clientId="acme"
        model={model()}
        running={null}
        onRefresh={() => {}}
        onRunAgain={() => {}}
        onExport={() => {}}
      />,
    );
    const words = text(html);
    expect(words).toContain(
      "Out of date. The setup changed on Nov 30. This run used Setup 2.",
    );
    expect(words).toContain("Run again");
    expect(words).toContain("Not run yet");
    expect(words).toContain("Run it");
    expect(html).toContain('href="?page=projects&amp;id=acme-spring-routing"');
    expect(html).toContain('href="?page=run-result&amp;id=r-0098"');
    expect(html).toContain('href="?page=projects&amp;id=acme-changeover"');
  });
});
