// Picks the page from the inlined model: a process view by its question (forecast,
// analysis, improve) through the same entry as the workspace, or the portfolio.
import { EmptyState } from "../decision/primitives";
import { ShellContext } from "../decision/viewState";
import { PortfolioView } from "./portfolio/PortfolioView";
import type { Portfolio, ProcessResults } from "./types";
import { ProcessResultView } from "./views";

export type AnyModel = { view?: string; [key: string]: unknown };

export function readModel(doc: Document): AnyModel | null {
  const text = doc.getElementById("twinflow-data")?.textContent ?? "";
  if (!text.trim() || text.includes("__TWINFLOW_DATA__")) return null;
  try {
    return JSON.parse(text) as AnyModel;
  } catch {
    return null;
  }
}

function Missing({ title, body }: { title: string; body: string }) {
  return (
    <main className="tf-root tf-wrap" style={{ padding: "48px 32px" }}>
      <EmptyState title={title} body={<p>{body}</p>} />
    </main>
  );
}

export function ProcessApp({ model }: { model: AnyModel | null }) {
  if (!model)
    return (
      <Missing
        title="This report has no data."
        body="Make it again with twinflow."
      />
    );
  return (
    <ShellContext.Provider value="offline">
      {model.view === "process" ? (
        <ProcessResultView
          result={model as unknown as ProcessResults}
          mode="offline"
        />
      ) : model.view === "portfolio" ? (
        <PortfolioView model={model as unknown as Portfolio} />
      ) : (
        <Missing
          title={`This file holds a ${model.view ?? "unknown"} view.`}
          body="This version of the report cannot show it yet. Update twinflow and make the file again."
        />
      )}
    </ShellContext.Provider>
  );
}
