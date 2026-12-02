// Link targets a host passes to the process views. The workspace passes them; the offline
// file passes none, and every button that needs one is left out.
export type Question = "forecast" | "analysis" | "improve";

export type ProcessViewLinks = {
  /** The page of another run. */
  run?: (runId: string) => string;
  /** This run compared with another one. */
  compare?: (runId: string) => string;
  /** The run panel, filled with this run's start and the question and what-if given. */
  newRun?: (opts: { request?: Question; whatif?: string }) => string;
};
