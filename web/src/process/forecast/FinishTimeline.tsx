// "Which {units} will be late, and why?" (DESIGN.md 4.5.1, card A). The run viewer's
// OrderRiskList on a date axis: a bar from today to the likely date, a thin line on to
// the safe date, a flagged tick at the due date, and a status pill.
import { useState } from "react";
import { ChartFrame } from "../../decision/ChartFrame";
import { Card, Section, Segmented } from "../../decision/primitives";
import { useViewState } from "../../decision/viewState";
import { TakeawayOf } from "../MoneySection";
import { axisPos, axisTicks, fmtDay } from "./dates";
import { chancePill, FinishRows, FinishTable } from "./FinishTable";
import type { ForecastJob, ForecastResults } from "./types";

/** Rows past this many fold: late and at risk, plus the next 10. */
export const FOLD_AT = 25;

const BAD = new Set<ForecastJob["status"]>(["late", "at_risk", "not_done"]);
export const isBad = (j: ForecastJob) => BAD.has(j.status);

/** The rows to draw and how many are folded away. */
export function visibleJobs(
  jobs: ForecastJob[],
  filter: "all" | "risk",
  expanded: boolean,
): { shown: ForecastJob[]; folded: number } {
  const pool = filter === "risk" ? jobs.filter(isBad) : jobs;
  if (filter === "risk" || expanded || pool.length <= FOLD_AT)
    return { shown: pool, folded: 0 };
  const bad = pool.filter(isBad);
  const rest = pool.filter((j) => !isBad(j));
  const keep = new Set([...bad, ...rest.slice(0, 10)].map((j) => j.id));
  const shown = pool.filter((j) => keep.has(j.id));
  return { shown, folded: pool.length - shown.length };
}

function rowWords(j: ForecastJob): string {
  const due = j.due ? `, due ${fmtDay(j.due)}` : ", no due date";
  return `Likely done ${fmtDay(j.finish.p50)}, safe ${fmtDay(j.finish.p90)}${due}.`;
}

function Timeline({ model }: { model: ForecastResults }) {
  const f = model.forecast!;
  const { units } = model.about.process;
  const [filter] = useViewState("rows", "all");
  const [expanded, setExpanded] = useState(false);
  const which = filter === "risk" ? "risk" : "all";
  const { shown, folded } = visibleJobs(f.jobs, which, expanded);
  const ticks = axisTicks(f.as_of, f.horizon_end);
  const pos = (d: string) => `${axisPos(d, f.as_of, f.horizon_end) * 100}%`;
  return (
    <div className="tfp-tl">
      <div className="tf-legend">
        <span>
          <i className="tfp-key-ok" />
          Done with room
        </span>
        <span>
          <i className="tfp-key-bad" />
          May pass the due date
        </span>
        <span>
          <i className="tfp-key-due" />
          Due date
        </span>
        <span>Thin line: to the safe date (9 in 10 runs)</span>
      </div>
      <div className="tfp-tl-head" aria-hidden="true">
        <span />
        <span className="tfp-tl-axis">
          {ticks.map((t, i) => (
            <span
              key={t.date}
              className={
                i === 0 ? "tfp-first" : t.pos > 0.94 ? "tfp-last" : undefined
              }
              style={{ left: `${t.pos * 100}%` }}
            >
              {t.label}
            </span>
          ))}
        </span>
        <span />
      </div>
      <ul
        className="tfp-tl-list"
        aria-label={`Open ${units}, most likely late first`}
      >
        {shown.map((j) => {
          const bad = isBad(j);
          return (
            <li
              key={j.id}
              className={"tfp-tl-row" + (bad ? " tfp-bad" : "")}
              data-job={j.id}
            >
              <div className="tfp-tl-nm">
                <b title={j.label}>{j.label}</b>
                <small title={j.step_label}>Now: {j.step_label}</small>
              </div>
              <div className="tfp-tl-trk">
                <span className="tf-sr">{rowWords(j)}</span>
                {ticks.slice(1).map((t) => (
                  <i
                    key={t.date}
                    className="tfp-tl-grid"
                    style={{ left: `${t.pos * 100}%` }}
                    aria-hidden="true"
                  />
                ))}
                <i
                  className="tfp-tl-bar"
                  style={{ width: pos(j.finish.p50) }}
                  aria-hidden="true"
                />
                <i
                  className="tfp-tl-wh"
                  style={{
                    left: pos(j.finish.p50),
                    width: `calc(${pos(j.finish.p90)} - ${pos(j.finish.p50)})`,
                  }}
                  aria-hidden="true"
                />
                {j.due && (
                  <i
                    className="tfp-tl-due"
                    style={{ left: pos(j.due) }}
                    aria-hidden="true"
                  />
                )}
              </div>
              <div className="tfp-tl-pill">{chancePill(j, true)}</div>
              {bad && <div className="tfp-tl-why">{j.reason}</div>}
            </li>
          );
        })}
      </ul>
      {folded > 0 && (
        <button
          type="button"
          className="tf-linkbtn tfp-tl-more"
          onClick={() => setExpanded(true)}
        >
          Show {folded} more on time
        </button>
      )}
    </div>
  );
}

export function OrdersSection({ model }: { model: ForecastResults }) {
  const f = model.forecast!;
  const { unit, units } = model.about.process;
  const [filter, setFilter] = useViewState("rows", "all");
  return (
    <Section
      id="orders"
      eyebrow={`${unit} by ${unit}`}
      question={`Which ${units} will be late, and why?`}
      hint={`One row per open ${unit}, most likely late first. The bar ends on the likely finish date. The thin line runs on to the safe date.`}
      actions={
        <Segmented
          label={`Which ${units}`}
          options={[
            { value: "all", label: `All ${f.jobs.length}` },
            { value: "risk", label: "Late and at risk" },
          ]}
          value={filter === "risk" ? "risk" : "all"}
          onChange={setFilter}
        />
      }
    >
      <Card>
        <ChartFrame
          label={`${f.takeaways.jobs.lead} ${f.takeaways.jobs.body}`}
          interactive
          table={() => (
            <FinishRows
              jobs={f.jobs}
              unit={unit}
              label={`The finish timeline as a table`}
            />
          )}
        >
          {() => <Timeline model={model} />}
        </ChartFrame>
        <TakeawayOf t={f.takeaways.jobs} />
      </Card>
      <FinishTable jobs={f.jobs} unit={unit} runs={model.about.runs} />
    </Section>
  );
}
