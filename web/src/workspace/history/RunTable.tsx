// One row per run, newest first. The sentence is the answer, from the run itself.
import { Fragment, useState } from "react";
import type { RunRow } from "../api";
import { LEVEL } from "../DecisionPages";
import { KindTag } from "../KindTag";
import { clock, day } from "../projects/words";
import { routeHref } from "../routes";
import { canPick, fromLine } from "./filters";

export function RunTable(props: {
  rows: RunRow[];
  picked: string[];
  onPick: (id: string) => void;
  onStop: (id: string) => void;
}) {
  const [why, setWhy] = useState<string | null>(null);
  return (
    <div className="ws-box ws-htable" role="table" aria-label="Runs">
      <div className="ws-hrow head" role="row">
        <span role="columnheader">
          <span className="ws-sr">Pick</span>
        </span>
        <span role="columnheader">When</span>
        <span role="columnheader">Question</span>
        <span role="columnheader">Project, start, change</span>
        <span role="columnheader">Answer</span>
        <span role="columnheader">
          <span className="ws-sr">Open</span>
        </span>
      </div>
      {props.rows.map((row) => {
        const picked = props.picked.includes(row.id);
        const level = row.level ? LEVEL[row.level] : undefined;
        const running = row.status === "running" || row.status === "queued";
        const failed = row.status === "failed";
        const percent = Math.round((row.progress ?? 0) * 100);
        return (
          <Fragment key={row.id}>
            <div
              className="ws-hrow"
              role="row"
              aria-selected={picked}
              data-status={row.status}
              data-run={row.id}
            >
              <span role="cell">
                <input
                  type="checkbox"
                  aria-label={`Pick this run to compare: ${row.sentence}`}
                  checked={picked}
                  disabled={!canPick(row)}
                  onChange={() => props.onPick(row.id)}
                />
              </span>
              <span role="cell" className="when">
                {day(row.created_at)}
                <small>{clock(row.created_at)}</small>
              </span>
              <span role="cell" className="q">
                <KindTag
                  kind={row.request ?? "other"}
                  label={row.request ? undefined : row.domain}
                />
              </span>
              <span role="cell" className="from">
                <b>{row.project_label ?? row.project ?? row.domain}</b>
                {row.request && <small>{fromLine(row)}</small>}
              </span>
              <span role="cell" className={"ans" + (failed ? " fail" : "")}>
                {row.sentence}
                <span className="ws-ans-st">
                  {running && (
                    <span
                      className="ws-prog"
                      role="progressbar"
                      aria-valuenow={percent}
                      aria-valuemin={0}
                      aria-valuemax={100}
                      aria-label="Test runs done"
                    >
                      <i style={{ width: `${percent}%` }} />
                    </span>
                  )}
                  {running && (
                    <span className="ws-st run">
                      {row.status === "queued" ? "Waiting" : "Running"}
                    </span>
                  )}
                  {failed && <span className="ws-st late">Did not finish</span>}
                  {row.status === "cancelled" && (
                    <span className="ws-st none">Stopped</span>
                  )}
                  {row.status === "done" && level && (
                    <span className={`ws-st ${level.kind}`}>{level.label}</span>
                  )}
                </span>
              </span>
              <span role="cell" className="open">
                {running ? (
                  <button
                    type="button"
                    className="ws-btn sm"
                    onClick={() => props.onStop(row.id)}
                  >
                    Stop
                  </button>
                ) : failed ? (
                  <button
                    type="button"
                    className="ws-btn sm"
                    aria-expanded={why === row.id}
                    onClick={() => setWhy(why === row.id ? null : row.id)}
                  >
                    Why
                  </button>
                ) : row.status === "done" ? (
                  <a
                    className="ws-btn sm"
                    href={routeHref("run-result", { id: row.id })}
                  >
                    Open
                  </a>
                ) : null}
              </span>
            </div>
            {why === row.id && row.problem && (
              <div className="ws-hrow why" role="row">
                <span role="cell" className="ws-why-cell">
                  <b>{row.problem.words}</b>
                  {(row.problem.file || row.problem.row) && (
                    <small>
                      {[
                        row.problem.file,
                        row.problem.row ? `row ${row.problem.row}` : "",
                        row.problem.column
                          ? `column "${row.problem.column}"`
                          : "",
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                    </small>
                  )}
                  <span>{row.problem.fix}</span>
                </span>
              </div>
            )}
          </Fragment>
        );
      })}
    </div>
  );
}
