// The portfolio as the workspace serves it (workspace-process/API-NEEDS.md B.7): the CLI
// portfolio plus optional client, run, freshness and refresh fields. All optional, so the
// offline file is unchanged.
import type {
  ChangeRow,
  Portfolio,
  ProcessRowFailed,
  ProcessRowOk,
} from "../types";

/** Where a row came from in the workspace. */
export type RowSource = {
  project?: string | null;
  run_id?: string | null;
  run_at?: string | null;
  setup_label?: string | null;
  /** Plain reason when the setup changed after that run. */
  stale?: string | null;
};

export type ProcessRowNotRun = {
  id: string;
  label: string;
  unit: string;
  kind: "office" | "floor";
  status: "not_run";
  report_href?: null;
};

export type WsProcessRow = (
  ProcessRowOk | ProcessRowFailed | ProcessRowNotRun
) &
  RowSource;

export type WsChangeRow = ChangeRow & {
  run_id?: string | null;
  stale?: boolean;
};

export type PortfolioClient = {
  id: string;
  label: string;
  projects: number;
  ran: number;
  failed: number;
  stale: number;
  missing?: number;
  made_from: string;
};

export type WsPortfolio = Omit<Portfolio, "processes" | "changes"> & {
  processes: WsProcessRow[];
  changes: WsChangeRow[];
  client?: PortfolioClient;
  refresh?: null | { done: number; of: number };
};

/** The client block of example.workspace.json: rows keyed by process id. */
export type ClientBlock = Omit<PortfolioClient, "missing"> & {
  missing?: number;
  processes: Record<
    string,
    {
      project: string;
      run_id: string | null;
      run_at: string | null;
      setup: string | null;
      stale: string | null;
    }
  >;
};

/** Puts a client block (keyed by process id) onto the portfolio's rows and changes. */
export function withClient(
  model: Portfolio | WsPortfolio,
  block: ClientBlock,
): WsPortfolio {
  const { processes: rows, ...client } = block;
  return {
    ...model,
    client,
    processes: model.processes.map((p) => {
      const r = rows[p.id];
      return r
        ? {
            ...p,
            project: r.project,
            run_id: r.run_id,
            run_at: r.run_at,
            setup_label: r.setup,
            stale: r.stale,
          }
        : p;
    }),
    changes: model.changes.map((c) => {
      const r = rows[c.process];
      return r ? { ...c, run_id: r.run_id, stale: Boolean(r.stale) } : c;
    }),
  };
}
