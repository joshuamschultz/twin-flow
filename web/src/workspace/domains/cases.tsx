import { DomainResults, type OutcomeConfig } from "../DomainResults";
import type { DomainView } from "./types";

/** Case outcomes in simulation time: the office profile and any domain without its own view. */
export const caseOutcomes: OutcomeConfig = {
  collection: "cases",
  question: "Case completion outcomes",
  sub: "Elapsed simulation time across the modeled tasks and approvals.",
  idColumn: "Case",
  finished: (row) => row.outcome === "completed",
  value: (row) => Number(row.completed_at),
  format: (value) => value.toFixed(1),
  evidenceSummary: "Task, approval, and handoff evidence",
  evidence: (sample) => ({ trace: sample.trace }),
};

export const CaseResults: DomainView["Results"] = ({ result }) => (
  <DomainResults result={result} outcome={caseOutcomes} />
);
