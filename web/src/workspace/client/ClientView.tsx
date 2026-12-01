// The client page body without data loading: the header, then the approved portfolio
// page with workspace links (DESIGN.md workspace-process 4.7).
import { EmptyState } from "../../decision/primitives";
import type { WsPortfolio } from "../../process/portfolio/client";
import {
  PortfolioView,
  type PortfolioLinks,
} from "../../process/portfolio/PortfolioView";
import { routeHref } from "../routes";
import { ClientHeader, clientCounts, type RefreshOnly } from "./ClientHeader";

export function clientLinks(clientId: string): PortfolioLinks {
  return {
    process: (row) =>
      row.project
        ? routeHref("projects", { id: row.project })
        : (row.report_href ?? ""),
    run: (id) => routeHref("run-result", { id }),
    role: (role) => routeHref("history", { client: clientId, role }),
    fix: (project) => routeHref("projects", { id: project }),
  };
}

export function ClientView(props: {
  clientId: string;
  model: WsPortfolio;
  running: { done: number; of: number } | null;
  onRefresh: (only: RefreshOnly) => void;
  onRunAgain: (project: string) => void;
  onExport: () => void;
  note?: string;
}) {
  const { model } = props;
  const counts = clientCounts(model);
  const nothingRan = model.processes.every((p) => p.status === "not_run");
  return (
    <>
      <div className="ws-tw">
        <ClientHeader
          model={model}
          running={props.running}
          onRefresh={props.onRefresh}
          onExport={props.onExport}
          note={props.note}
        />
      </div>
      {nothingRan ? (
        <div className="tf-root ws-tw">
          <EmptyState
            title="No process has been run yet."
            body={
              props.running ? undefined : (
                <button
                  type="button"
                  className="tf-btn tf-primary"
                  onClick={() => props.onRefresh("all")}
                >
                  Run all {counts.projects}
                </button>
              )
            }
          />
        </div>
      ) : (
        <PortfolioView
          model={model}
          mode="app"
          links={clientLinks(props.clientId)}
          onRunAgain={props.running ? undefined : props.onRunAgain}
        />
      )}
    </>
  );
}
