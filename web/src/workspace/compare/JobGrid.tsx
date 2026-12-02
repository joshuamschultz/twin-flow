// "Which {units} change?": open {units} whose status differs in any run, a column per run.
// A cell that differs from the compare-with run is tinted. Only when every run is a forecast.
import { Takeaway } from "../../decision/primitives";
import type { Compare } from "../api";

const STATUS: Record<string, [string, string]> = {
  late: ["late", "Late"],
  at_risk: ["risk", "At risk"],
  on_time: ["ok", "On time"],
};

export function JobGrid(props: { compare: Compare; base: string }) {
  const { compare, base } = props;
  const unit = compare.unit[0].toUpperCase() + compare.unit.slice(1);
  return (
    <div className="ws-box">
      <div
        className="ws-og-scroll"
        tabIndex={0}
        role="region"
        aria-label={`${unit} by ${compare.unit}`}
      >
        <table className="ws-og">
          <thead>
            <tr>
              <th scope="col">{unit}</th>
              {compare.runs.map((r) => (
                <th key={r.id} scope="col">
                  {r.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {(compare.jobs ?? []).map((job) => (
              <tr key={job.id}>
                <th scope="row">{job.id}</th>
                {compare.runs.map((r) => {
                  const s = job.status[r.id];
                  const changed = !!s && s !== job.status[base];
                  return (
                    <td key={r.id} className={changed ? "chg" : ""}>
                      {s ? (
                        <span className={`ws-st ${STATUS[s]?.[0] ?? "none"}`}>
                          {STATUS[s]?.[1] ?? s}
                          {changed && <span className="ws-sr"> (differs)</span>}
                        </span>
                      ) : (
                        <span className="ws-hint">Not open yet</span>
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {compare.jobs_same > 0 && (
        <p className="ws-note">
          {compare.jobs_same} more {compare.units} are the same in every run.
        </p>
      )}
      {compare.jobs_takeaway && (
        <Takeaway>
          <b>{compare.jobs_takeaway.lead}</b> {compare.jobs_takeaway.body}
        </Takeaway>
      )}
    </div>
  );
}
