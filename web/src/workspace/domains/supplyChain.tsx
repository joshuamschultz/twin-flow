import { DomainResults, type OutcomeConfig } from "../DomainResults";
import type { DomainView } from "./types";

const deliveryOutcomes: OutcomeConfig = {
  collection: "order_forecasts",
  question: "Delivery outlook",
  sub: "Material availability and configured gates. Dates exclude finite production capacity.",
  idColumn: "Order",
  finished: (row) => row.status === "feasible",
  value: (row) => Date.parse(String(row.delivery_at)),
  format: (value) =>
    new Date(value).toISOString().replace("T", " ").slice(0, 16) + " UTC",
  evidenceSummary: "Shortages, gates, and affected orders",
  evidence: (sample) => ({
    shortages: sample.shortages,
    gates: sample.gate_results,
    affected_orders: sample.affected_orders,
  }),
};

export const supplyChainView: DomainView = {
  id: "supply_chain",
  example: { icon: "box", blurb: "Multi-tier materials, dates & evidence" },
  scenario: {
    nodesLabel: "Items",
    demandLabel: "Orders in scope",
    dueColumn: "Due date",
    headline: (metrics) => metrics?.feasible_count,
    headlineSuffix: "",
    headlineLabel: "Completed / feasible",
  },
  Results: ({ result }) => (
    <DomainResults result={result} outcome={deliveryOutcomes} />
  ),
};
