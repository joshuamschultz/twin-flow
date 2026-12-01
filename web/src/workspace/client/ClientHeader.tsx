// The header of one client's portfolio (DESIGN.md workspace-process 4.7, mock:
// portfolio.html): back to Projects, chips that say how fresh the processes are, and the
// refresh actions. While a refresh runs it shows "Running 1 of 2" with a bar.
import type { WsPortfolio } from "../../process/portfolio/client";
import { KindTag } from "../KindTag";
import { routeHref } from "../routes";

export type RefreshOnly = "stale" | "missing" | "all";
export type ClientFact = {
  id: string;
  words: string;
  strong: string;
  warn: boolean;
};
export type RefreshChoice = {
  only: RefreshOnly;
  words: string;
  primary: boolean;
};

type Counts = {
  label: string;
  projects: number;
  ran: number;
  failed: number;
  stale: number;
  missing: number;
};

/** The client block, or the same counts from the rows when it is missing. */
export function clientCounts(model: WsPortfolio): Counts {
  const c = model.client;
  const rows = model.processes;
  const count = (status: string) =>
    rows.filter((p) => p.status === status).length;
  return {
    label: c?.label ?? model.about.client,
    projects: c?.projects ?? rows.length,
    ran: c?.ran ?? count("ok"),
    failed: c?.failed ?? count("failed"),
    stale: c?.stale ?? rows.filter((p) => p.stale).length,
    missing: c?.missing ?? count("not_run"),
  };
}

const fact = (id: string, n: number, rest: string, warn = false) => ({
  id,
  words: `${n} ${rest}`,
  strong: String(n),
  warn,
});

export function clientFacts(model: WsPortfolio): ClientFact[] {
  const c = clientCounts(model);
  const facts: ClientFact[] = [
    { id: "label", words: c.label, strong: c.label, warn: false },
    fact("projects", c.projects, c.projects === 1 ? "process" : "processes"),
    fact("ran", c.ran, "counted"),
  ];
  if (c.failed) facts.push(fact("failed", c.failed, "could not run"));
  if (c.missing) facts.push(fact("missing", c.missing, "not run yet", true));
  if (c.stale) facts.push(fact("stale", c.stale, "out of date", true));
  return facts;
}

export function refreshChoices(model: WsPortfolio): RefreshChoice[] {
  const c = clientCounts(model);
  const choices: RefreshChoice[] = [];
  if (c.stale)
    choices.push({
      only: "stale",
      words: `Run the ${c.stale} out of date again`,
      primary: true,
    });
  if (c.missing)
    choices.push({
      only: "missing",
      words: `Run the ${c.missing} not run yet`,
      primary: !c.stale,
    });
  choices.push({
    only: "all",
    words: `Run all ${c.projects} again`,
    primary: false,
  });
  return choices;
}

function FactChip({ fact: f }: { fact: ClientFact }) {
  const at = f.words.indexOf(f.strong);
  return (
    <span
      className={f.warn ? "ws-fact ws-fact-warn" : "ws-fact"}
      data-fact={f.id}
    >
      {f.words.slice(0, at)}
      <b>{f.strong}</b>
      {f.words.slice(at + f.strong.length)}
    </span>
  );
}

export function ClientHeader(props: {
  model: WsPortfolio;
  running: { done: number; of: number } | null;
  onRefresh: (only: RefreshOnly) => void;
  onExport: () => void;
  note?: string;
}) {
  const { running } = props;
  return (
    <div className="ws-runhead ws-clienthead">
      <div>
        <a className="ws-runhead-back" href={routeHref("projects")}>
          ← Projects
        </a>
        <div className="ws-runhead-facts">
          <KindTag kind="config" label="Client" />
          {clientFacts(props.model).map((f) => (
            <FactChip key={f.id} fact={f} />
          ))}
        </div>
      </div>
      <div className="ws-runhead-acts">
        {running ? (
          <div className="ws-client-running" role="status" aria-live="polite">
            <span>
              Running {running.done} of {running.of}
            </span>
            <div
              className="ws-run-bar"
              role="progressbar"
              aria-label="Runs done"
              aria-valuemin={0}
              aria-valuemax={running.of}
              aria-valuenow={running.done}
            >
              <i
                style={{
                  width: `${(running.done / Math.max(1, running.of)) * 100}%`,
                }}
              />
            </div>
          </div>
        ) : (
          refreshChoices(props.model).map((choice) => (
            <button
              key={choice.only}
              type="button"
              className={choice.primary ? "tf-btn tf-primary" : "tf-btn"}
              onClick={() => props.onRefresh(choice.only)}
            >
              {choice.words}
            </button>
          ))
        )}
        <button type="button" className="tf-btn" onClick={props.onExport}>
          Export HTML
        </button>
      </div>
      {props.note && (
        <p className="ws-runhead-note" role="status">
          {props.note}
        </p>
      )}
    </div>
  );
}
