import { CaseResults } from "./cases";
import type { DomainView } from "./types";

export const officeView: DomainView = {
  id: "office",
  example: { icon: "flow", blurb: "Tasks, approvals & information flow" },
  scenario: {
    nodesLabel: "Processes",
    demandLabel: "Cases in scope",
    dueColumn: "Due · simulation time",
    headline: (metrics) => metrics?.completed_cases,
    headlineSuffix: "",
    headlineLabel: "Completed / feasible",
  },
  Results: CaseResults,
};
