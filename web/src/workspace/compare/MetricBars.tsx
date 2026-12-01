// "Where are the gaps biggest?": a small card for each charted number, one bar per run
// on a shared scale, a dashed line at the compare-with value. "Show as table" for each.
import { useState } from "react";
import { Takeaway } from "../../decision/primitives";
import type { Compare } from "../api";
import { barRows } from "./deltas";

export function MetricBars(props: { compare: Compare; base: string }) {
  const { compare, base } = props;
  const baseLabel =
    compare.runs.find((r) => r.id === base)?.label ?? "the compare-with run";
  return (
    <div className="ws-mm">
      {compare.metrics
        .filter((m) => m.chart)
        .map((m) => (
          <BarCard
            key={m.id}
            metric={m}
            compare={compare}
            base={base}
            baseLabel={baseLabel}
          />
        ))}
    </div>
  );
}

function BarCard(props: {
  metric: Compare["metrics"][number];
  compare: Compare;
  base: string;
  baseLabel: string;
}) {
  const { metric, compare, base } = props;
  const [table, setTable] = useState(false);
  const bars = barRows(metric, compare.runs, base);
  return (
    <div className="ws-box">
      <h3>{metric.question ?? metric.label}</h3>
      <p className="ws-sub">
        {metric.label}. The dashed line is "{props.baseLabel}".
      </p>
      {table ? (
        <table className="ws-og ws-bar-table">
          <caption className="ws-sr">{metric.label}</caption>
          <thead>
            <tr>
              <th scope="col">Run</th>
              <th scope="col">{metric.label}</th>
            </tr>
          </thead>
          <tbody>
            {bars.rows.map((r) => (
              <tr key={r.id}>
                <td>{r.label}</td>
                <td>{r.value}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <div
          role="img"
          aria-label={
            metric.takeaway ??
            `${metric.label}: ${bars.rows.map((r) => `${r.label} ${r.value}`).join(", ")}.`
          }
        >
          {bars.rows.map((r) => (
            <div className="ws-mbar" key={r.id}>
              <span className={"nm" + (r.tone === "base" ? " b" : "")}>
                {r.label}
              </span>
              <span className="trk">
                <i className={r.tone} style={{ width: `${r.width}%` }} />
                <u style={{ left: `${bars.line}%` }} />
              </span>
              <span className="val">{r.value}</span>
            </div>
          ))}
        </div>
      )}
      <button
        type="button"
        className="ws-linkbtn ws-show-table"
        aria-pressed={table}
        onClick={() => setTable(!table)}
      >
        {table ? "Show as bars" : "Show as table"}
      </button>
      {metric.takeaway && <Takeaway>{metric.takeaway}</Takeaway>}
    </div>
  );
}
