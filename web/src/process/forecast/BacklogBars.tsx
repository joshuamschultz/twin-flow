// "Who has the most work waiting?" (DESIGN.md 4.5.1). One row per in-house role, most
// weeks first. The bar is weeks of work waiting on a shared axis, so a role with few
// hours but little time shows as loaded.
import { ChartFrame } from "../../decision/ChartFrame";
import { Card, Section } from "../../decision/primitives";
import { TakeawayOf } from "../MoneySection";
import { n1, plural } from "../words";
import { dayRange } from "./dates";
import type { ForecastLane, ForecastResults } from "./types";

/** Whole weeks from 0 to the biggest bar, at least 4. */
export function weekTicks(maxWeeks: number): number[] {
  const top = Math.max(4, Math.ceil(maxWeeks + 0.25));
  return Array.from({ length: top + 1 }, (_, i) => i);
}

const weekWord = (w: number) => (w === 0 ? "0" : `${w} ${plural(w, "week")}`);

function LaneTable({ lanes }: { lanes: ForecastLane[] }) {
  return (
    <table className="tf-table">
      <thead>
        <tr>
          <th scope="col">Role</th>
          <th scope="col">Weeks of work</th>
          <th scope="col">Hours waiting</th>
          <th scope="col">Hours a week</th>
          <th scope="col">Waiting</th>
          <th scope="col">Out</th>
        </tr>
      </thead>
      <tbody>
        {lanes.map((l) => (
          <tr key={l.id}>
            <td>{l.label}</td>
            <td>{n1(l.weeks_of_work)}</td>
            <td>{n1(l.backlog_hours)}</td>
            <td>{n1(l.hours_per_week)}</td>
            <td>{l.jobs_waiting}</td>
            <td>
              {l.out.length
                ? l.out.map((o) => dayRange(o.from, o.to)).join(", ")
                : "No"}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Bars({
  lanes,
  unit,
  units,
}: {
  lanes: ForecastLane[];
  unit: string;
  units: string;
}) {
  const ticks = weekTicks(Math.max(0, ...lanes.map((l) => l.weeks_of_work)));
  const top = ticks[ticks.length - 1];
  const at = (w: number) => `${(Math.min(w, top) / top) * 100}%`;
  return (
    <div data-testid="backlog-bars">
      <div className="tfp-ln-axis" aria-hidden="true">
        <span />
        <div className="tfp-ln-trk">
          {ticks.map((t, i) => (
            <span
              key={t}
              style={{
                left: at(t),
                transform:
                  i === 0
                    ? "none"
                    : i === ticks.length - 1
                      ? "translateX(-100%)"
                      : undefined,
              }}
            >
              {weekWord(t)}
            </span>
          ))}
        </div>
        <span />
      </div>
      {lanes.map((l) => (
        <div
          className={"tfp-ln" + (l.status === "over" ? " tfp-over" : "")}
          key={l.id}
          data-lane={l.id}
        >
          <div className="tfp-ln-nm">
            <b>{l.label}</b>
            <small>
              {l.jobs_waiting} {plural(l.jobs_waiting, unit, units)} waiting
            </small>
          </div>
          <div className="tfp-ln-trk" aria-hidden="true">
            {ticks.slice(1, -1).map((t) => (
              <i key={t} className="tfp-tl-grid" style={{ left: at(t) }} />
            ))}
            <i className="tfp-ln-bar" style={{ width: at(l.weeks_of_work) }} />
          </div>
          <div className="tfp-ln-val">
            <b>{n1(l.weeks_of_work)}</b>{" "}
            {plural(Math.round(l.weeks_of_work * 10) / 10, "week")}
            <small>{n1(l.backlog_hours)} hours</small>
          </div>
          <div className="tfp-ln-words">{l.words}</div>
        </div>
      ))}
    </div>
  );
}

export function RolesSection({ model }: { model: ForecastResults }) {
  const f = model.forecast!;
  const { unit, units } = model.about.process;
  const lanes = [...f.lanes].sort((a, b) => b.weeks_of_work - a.weeks_of_work);
  return (
    <Section
      id="roles"
      eyebrow="Your people"
      question="Who has the most work waiting?"
      hint="Hours of hands-on work in line for each role today, and how many weeks that is at the time they have."
    >
      <Card>
        <ChartFrame
          label={`${f.takeaways.lanes.lead} ${f.takeaways.lanes.body}`}
          table={() => <LaneTable lanes={lanes} />}
        >
          {() => <Bars lanes={lanes} unit={unit} units={units} />}
        </ChartFrame>
        {f.waiting_outside.jobs > 0 && (
          <p className="tfp-note">{f.waiting_outside.words}</p>
        )}
        <TakeawayOf t={f.takeaways.lanes} />
      </Card>
    </Section>
  );
}
