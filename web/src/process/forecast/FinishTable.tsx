// "When will each {unit} be done?" (DESIGN.md 4.5.1, card B). Also the "Show as table"
// form of the finish timeline. Same table style as the decision FullTable.
import { useState } from "react";
import { Card } from "../../decision/primitives";
import { capital } from "../words";
import { dayNumber, fmtDay, workingDaysLate } from "./dates";
import type { ForecastJob } from "./types";

type SortKey = "chance" | "unit" | "due" | "likely" | "safe";

/** "BO-1044 · Harbor Linen" → ["BO-1044", "Harbor Linen"]. */
export function splitLabel(label: string): [string, string] {
  const at = label.indexOf(" · ");
  return at < 0 ? [label, ""] : [label.slice(0, at), label.slice(at + 3)];
}

/** "With CFO" or "Waiting on Blanket maker". */
export const whereWords = (j: ForecastJob) =>
  `${j.waiting_outside ? "Waiting on" : "With"} ${j.lane_label}`;

export function chancePill(j: ForecastJob, long: boolean) {
  if (j.status === "no_due_date" || j.late_chance === null)
    return <span className="tf-status tfp-nodue">No due date</span>;
  const pct = `${Math.round(j.late_chance * 100)}%`;
  if (j.status === "not_done")
    return (
      <span className="tf-status tf-late">
        <span aria-hidden="true">●</span> {long ? `Not done · ${pct}` : pct}
      </span>
    );
  const kind =
    j.status === "late" ? "late" : j.status === "at_risk" ? "risk" : "ok";
  const word =
    j.status === "late"
      ? "Late"
      : j.status === "at_risk"
        ? "At risk"
        : "On time";
  return (
    <span className={`tf-status tf-${kind}`}>
      <span aria-hidden="true">●</span> {long ? `${word} · ${pct}` : pct}
      {!long && <span className="tf-sr"> {word}</span>}
    </span>
  );
}

const value = (j: ForecastJob, key: SortKey): number | string => {
  switch (key) {
    case "unit":
      return j.id;
    case "due":
      return j.due ? dayNumber(j.due) : Number.MAX_SAFE_INTEGER;
    case "likely":
      return dayNumber(j.finish.p50);
    case "safe":
      return dayNumber(j.finish.p90);
    default:
      return -(j.late_chance ?? -1);
  }
};

export function FinishRows({
  jobs,
  unit,
  label,
}: {
  jobs: ForecastJob[];
  unit: string;
  label: string;
}) {
  const [sort, setSort] = useState<SortKey>("chance");
  const rows =
    sort === "chance"
      ? jobs
      : [...jobs].sort((a, b) => {
          const x = value(a, sort);
          const y = value(b, sort);
          return x < y ? -1 : x > y ? 1 : 0;
        });
  const head = (key: SortKey, words: string) => (
    <th
      scope="col"
      aria-sort={sort === key ? "ascending" : undefined}
      key={key}
    >
      <button
        type="button"
        className="tfp-fc-sort"
        onClick={() => setSort(key)}
      >
        {words}
      </button>
    </th>
  );
  return (
    <div className="tf-scroll" tabIndex={0} role="region" aria-label={label}>
      <table
        className="tf-table tf-det-table tfp-fin"
        data-testid="finish-table"
      >
        <thead>
          <tr>
            {head("unit", capital(unit))}
            <th scope="col">Where it is now</th>
            {head("due", "Due")}
            {head("likely", "Likely done")}
            {head("safe", "Safe date")}
            {head("chance", "Chance late")}
          </tr>
        </thead>
        <tbody>
          {rows.map((j) => {
            const [id, who] = splitLabel(j.label);
            const late = workingDaysLate(j.days_late.p50);
            const safeLate =
              j.due !== null && dayNumber(j.finish.p90) > dayNumber(j.due);
            return (
              <tr key={j.id} data-job={j.id}>
                <td className="tfp-fin-id">
                  {id}
                  {who && <small>{who}</small>}
                </td>
                <td>
                  {j.step_label}
                  <small>{whereWords(j)}</small>
                </td>
                <td className="tfp-fin-d">{j.due ? fmtDay(j.due) : "None"}</td>
                <td className={"tfp-fin-d" + (late ? " tfp-lateish" : "")}>
                  {fmtDay(j.finish.p50)}
                  {late && <small>{late}</small>}
                </td>
                <td className={"tfp-fin-d" + (safeLate ? " tfp-lateish" : "")}>
                  {fmtDay(j.finish.p90)}
                </td>
                <td>{chancePill(j, false)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function FinishTable({
  jobs,
  unit,
  runs,
}: {
  jobs: ForecastJob[];
  unit: string;
  runs: number;
}) {
  return (
    <Card
      className="tfp-stack"
      question={`When will each ${unit} be done?`}
      sub={`Give the customer the safe date when the ${unit} must not be late.`}
    >
      <FinishRows
        jobs={jobs}
        unit={unit}
        label={`Every open ${unit}, with its dates`}
      />
      <p className="tfp-note">
        Working days. "Likely" is the middle of {runs} test runs. "Safe" is the
        date 9 in 10 runs beat.
      </p>
    </Card>
  );
}
