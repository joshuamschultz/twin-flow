import type { ComponentType } from "react";
import type { Experiment } from "../api";

export type ExperimentResult = NonNullable<Experiment["result"]>;

/** How the workspace shows one domain (T-308). One entry per domain; no branches. */
export interface DomainView {
  id: string;
  /** The card on the start page that loads an example of this domain. */
  example: { icon: string; blurb: string };
  /** Words and the headline figure on the scenario page. */
  scenario: {
    nodesLabel: string;
    demandLabel: string;
    dueColumn: string;
    headline: (metrics?: Record<string, number>) => number | undefined;
    headlineSuffix: string;
    headlineLabel: string;
  };
  /** The outcomes section of a finished experiment. */
  Results: ComponentType<{ result: ExperimentResult; reps: number }>;
}
