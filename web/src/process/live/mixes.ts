// The reader's own mixes, kept in this tab only (DESIGN.md 5). Pure state, no React, so
// the unit tests drive it with a mocked fetch.
import type {
  BreakEven,
  LiveIssue,
  LiveRunRequest,
  ScenarioOk,
  SweepScenario,
} from "../types";
import { runMix, type LiveClient } from "./api";

export const MAX_MIXES = 5;

export type Mix = {
  scenario: ScenarioOk;
  request: LiveRunRequest;
  beatsPick: boolean;
  twinYaml: string;
  seconds: number;
};

export type MixState = {
  mixes: Mix[];
  breakEven: BreakEven[];
  sweeps: SweepScenario[];
  running: boolean;
  /** The last run's failure: an issue from the server, or "network" for anything else. */
  error: LiveIssue | "network" | null;
};

export const emptyMixes = (): MixState => ({
  mixes: [],
  breakEven: [],
  sweeps: [],
  running: false,
  error: null,
});

/** Runs a mix and returns the next state. A failure keeps every old result. */
export async function addMix(
  state: MixState,
  request: LiveRunRequest,
  run: LiveClient["run"] = runMix,
): Promise<MixState> {
  if (state.mixes.length >= MAX_MIXES)
    return {
      ...state,
      error: {
        path: "mixes",
        words: `You can keep ${MAX_MIXES} mixes. Remove one first.`,
      },
    };
  const out = await run(request);
  if (!out.ok)
    return { ...state, running: false, error: out.issue ?? "network" };
  const r = out.response;
  const id = r.scenario.id;
  return {
    mixes: [
      ...state.mixes.filter((m) => m.scenario.id !== id),
      {
        scenario: r.scenario,
        request,
        beatsPick: r.beats_pick,
        twinYaml: r.twin_yaml,
        seconds: r.seconds,
      },
    ],
    breakEven: [
      ...state.breakEven.filter((b) => b.scenario !== id),
      ...(r.break_even ?? []),
    ],
    sweeps: [
      ...state.sweeps.filter((s) => s.scenario !== id),
      ...(r.volume_sweep ? [r.volume_sweep] : []),
    ],
    running: false,
    error: null,
  };
}

/** Asks for the volume test of a mix that already ran. The server returns the same mix
 *  with its sweep; the mix keeps its place. */
export async function addSweep(
  state: MixState,
  id: string,
  run: LiveClient["run"] = runMix,
): Promise<MixState> {
  const mix = state.mixes.find((m) => m.scenario.id === id);
  if (!mix) return state;
  const out = await run({ ...mix.request, include: ["volume_sweep"] });
  if (!out.ok)
    return { ...state, running: false, error: out.issue ?? "network" };
  const sweep = out.response.volume_sweep;
  if (!sweep) return { ...state, running: false };
  return {
    ...state,
    sweeps: [
      ...state.sweeps.filter((s) => s.scenario !== id),
      { ...sweep, scenario: id },
    ],
    running: false,
    error: null,
  };
}

export function removeMix(state: MixState, id: string): MixState {
  return {
    ...state,
    mixes: state.mixes.filter((m) => m.scenario.id !== id),
    breakEven: state.breakEven.filter((b) => b.scenario !== id),
    sweeps: state.sweeps.filter((s) => s.scenario !== id),
  };
}

/** The steps whose doer differs from the start option: what the request sends. */
export function changedFrom(
  base: Record<string, string>,
  assign: Record<string, string>,
): Record<string, string> {
  return Object.fromEntries(
    Object.entries(assign).filter(([step, who]) => base[step] !== who),
  );
}
