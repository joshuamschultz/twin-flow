import { CaseResults } from "./cases";
import type { DomainView } from "./types";

/** A registered domain without its own view: case outcomes and neutral words. */
export const genericView: DomainView = {
  id: "generic",
  example: { icon: "flow", blurb: "Production flow & resource capacity" },
  scenario: {
    nodesLabel: "Processes",
    demandLabel: "Orders in scope",
    dueColumn: "Due · simulation time",
    headline: (metrics) => metrics?.feasible_count,
    headlineSuffix: "",
    headlineLabel: "Completed / feasible",
  },
  Results: CaseResults,
};
