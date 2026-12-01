import { Card } from "../../decision/primitives";
import type { DomainView } from "./types";

const CompletionResults: DomainView["Results"] = ({ result, reps }) => (
  <Card
    question="Order completion outcomes"
    sub="Simulation seconds from the scenario origin. Bands describe outcome spread, not certainty about a promise."
  >
    <table className="tf-table ws-table-left">
      <thead>
        <tr>
          <th>Order</th>
          <th>Median</th>
          <th>P10</th>
          <th>P90</th>
          <th>Observed</th>
        </tr>
      </thead>
      <tbody>
        {Object.entries(result.intervals?.completion_distributions ?? {}).map(
          ([id, band]) => (
            <tr key={id}>
              <td>{id}</td>
              <td>
                {band.quantiles
                  ? band.quantiles.p50.toFixed(1)
                  : "Not estimable"}
              </td>
              <td>{band.quantiles ? band.quantiles.p10.toFixed(1) : "-"}</td>
              <td>{band.quantiles ? band.quantiles.p90.toFixed(1) : "-"}</td>
              <td>
                {band.observed_count} / {reps}
              </td>
            </tr>
          ),
        )}
      </tbody>
    </table>
  </Card>
);

export const manufacturingView: DomainView = {
  id: "manufacturing",
  example: { icon: "flow", blurb: "Production flow & resource capacity" },
  scenario: {
    nodesLabel: "Processes",
    demandLabel: "Orders in scope",
    dueColumn: "Due · simulation time",
    headline: (metrics) => metrics?.on_time_pct,
    headlineSuffix: "%",
    headlineLabel: "On-time · simulated",
  },
  Results: CompletionResults,
};
