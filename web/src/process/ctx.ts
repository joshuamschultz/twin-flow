// What every section of the process page reads: the model, every option (the file's and
// the reader's own mixes), today, the selected option and how to change it.
import { createContext, useContext } from "react";
import type {
  BreakEven,
  ProcessResults,
  Scenario,
  ScenarioOk,
  SweepScenario,
} from "./types";

export type PageCtx = {
  model: ProcessResults;
  all: Scenario[];
  today: ScenarioOk;
  pick: ScenarioOk | null;
  /** The option every section compares with today. Null only when today is alone. */
  sel: ScenarioOk | null;
  select: (id: string) => void;
  /** Break-even rows of the file and of the reader's mixes. */
  breakEven: BreakEven[];
  /** Volume sweeps that arrived for mixes. */
  sweeps: SweepScenario[];
  /** Ids of mixes the reader ran that beat the pick (live only). */
  beatsPick: Set<string>;
  live: boolean;
  openBuilder: () => void;
  testVolume: (id: string) => void;
  unit: string;
  units: string;
  /** The analysis view: today only, so no option picker and no Today/option toggles. */
  todayOnly: boolean;
};

export const Ctx = createContext<PageCtx | null>(null);

export function usePage(): PageCtx {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("usePage needs a Ctx provider");
  return ctx;
}
