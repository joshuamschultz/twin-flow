// The run panel's form state and what it sends (DESIGN.md workspace-process 4.2, API-NEEDS
// B.2). Pure functions: form → request body, run count, the run list, the time line.
import type { Project, Question, RunRequest } from "../api";

export type RunSettings = { runs: number; seed: number; horizon_days: number };

export type RunForm = {
  request: Question;
  /** `states[].id`; null is "a normal month". */
  state: string | null;
  /** Ticked what-if ids, in the order shown. "No change" always runs and is not here. */
  ticked: string[];
  /** Run the ticked changes together as one run (D-183a). */
  stack: boolean;
  settings: RunSettings;
};

export const MAX_RUNS = 200;
const FALLBACK = { runs: 30, seed: 7, horizon_days: 60, seconds_per_run: 1 };

export const suggested = (project: Project) => project.suggested ?? FALLBACK;

const newestState = (project: Project) =>
  (project.states.find((s) => s.newest) ?? project.states[0])?.id ?? null;

export function initialForm(project: Project): RunForm {
  const { runs, seed, horizon_days } = suggested(project);
  const canForecast = project.states.length > 0;
  return {
    request: canForecast ? "forecast" : "analysis",
    state: canForecast ? newestState(project) : null,
    ticked: [],
    stack: false,
    settings: { runs, seed, horizon_days },
  };
}

/** A forecast starts from the newest numbers; analysis and improve from a normal month. */
export function withRequest(
  form: RunForm,
  request: Question,
  project: Project,
): RunForm {
  if (request === form.request) return form;
  return {
    ...form,
    request,
    state: request === "forecast" ? newestState(project) : null,
  };
}

/** Stacking only means something with two or more changes. */
const stacked = (form: RunForm) => form.stack && form.ticked.length > 1;

export function requestBody(form: RunForm, requestKey: string): RunRequest {
  const { runs, seed, horizon_days } = form.settings;
  return {
    request: form.request,
    state: form.state,
    whatifs: [null, ...form.ticked],
    ...(stacked(form) ? { stack: true } : {}),
    settings:
      form.request === "forecast"
        ? { runs, seed, horizon_days }
        : { runs, seed },
    request_key: requestKey,
  };
}

export function runCount(form: RunForm): number {
  return stacked(form) ? 2 : 1 + form.ticked.length;
}

/** The runs that will start, by name, in order. A stacked run is the labels joined. */
export function runEntries(
  form: RunForm,
  labels: Record<string, string>,
): string[] {
  const named = form.ticked.map((id) => labels[id] ?? id);
  return stacked(form)
    ? ["No change", named.join(" + ")]
    : ["No change", ...named];
}

/** The runs go side by side, so the time is one run's time. */
export function aboutWords(form: RunForm, project: Project): string {
  const seconds = suggested(project).seconds_per_run * form.settings.runs;
  const time =
    seconds < 60
      ? `${Math.max(10, Math.round(seconds / 10) * 10)} seconds`
      : Math.round(seconds / 60) === 1
        ? "1 minute"
        : `${Math.round(seconds / 60)} minutes`;
  return `About ${time}. You can leave this page.`;
}

export function settingsLine(form: RunForm): string {
  const { runs, seed, horizon_days } = form.settings;
  return [
    `${runs} test runs`,
    form.request === "forecast" ? `${horizon_days} working days` : "",
    `seed ${seed}`,
  ]
    .filter(Boolean)
    .join(" · ");
}

/** Why Run is off, in plain words, or null when it can start. */
export function blockedReason(form: RunForm, project: Project): string | null {
  const { runs, seed } = form.settings;
  if (!project.imported) return "Import the project first.";
  if (form.request === "forecast" && form.state === null)
    return `A forecast needs open ${project.units}. Pick the numbers to start from.`;
  if (!Number.isInteger(runs) || runs < 1 || runs > MAX_RUNS)
    return `Pick from 1 to ${MAX_RUNS} test runs.`;
  if (!Number.isInteger(seed) || seed < 0)
    return "The seed must be a whole number from 0 up.";
  return null;
}

/** The stack order: swap a ticked change with the ticked one before (-1) or after (+1).
 *  Unticked rows keep their places; the ends stay put. */
export function moveTicked(
  order: string[],
  ticked: string[],
  id: string,
  by: -1 | 1,
): string[] {
  const slots = order.filter((w) => ticked.includes(w));
  const at = slots.indexOf(id);
  const to = at + by;
  if (at < 0 || to < 0 || to >= slots.length) return order;
  const a = order.indexOf(slots[at]);
  const b = order.indexOf(slots[to]);
  const next = [...order];
  [next[a], next[b]] = [next[b], next[a]];
  return next;
}
