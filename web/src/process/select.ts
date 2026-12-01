// Pure selectors over the process model (process-report/DESIGN.md 2.1).
import type {
  BreakEven,
  ProcessResults,
  Scenario,
  ScenarioOk,
  StepMeta,
  SweepScenario,
} from "./types";

export const isOk = (s: Scenario | undefined): s is ScenarioOk =>
  s !== undefined && s.status === "ok";

/** Today is always first in the file, and always ok. */
export function today(model: ProcessResults): ScenarioOk {
  const t = model.scenarios.find((s) => s.kind === "today");
  if (!isOk(t)) throw new Error("The model has no today scenario.");
  return t;
}

export function byId(
  all: Scenario[],
  id: string | null | undefined,
): Scenario | undefined {
  return id ? all.find((s) => s.id === id) : undefined;
}

export function pick(
  model: ProcessResults,
  all: Scenario[] = model.scenarios,
): ScenarioOk | null {
  const p = byId(all, model.verdict.scenario);
  return isOk(p) ? p : null;
}

/** Every ok option but today, most money a month first. */
export function rankByMoney(all: Scenario[]): ScenarioOk[] {
  return all
    .filter(isOk)
    .filter((s) => s.kind !== "today")
    .sort(
      (a, b) =>
        (b.summary.margin_per_month ?? 0) - (a.summary.margin_per_month ?? 0),
    );
}

/** The option the page starts on: the pick, else the best money option, else null. */
export function defaultSelected(model: ProcessResults): string | null {
  const p = pick(model);
  if (p) return p.id;
  return rankByMoney(model.scenarios)[0]?.id ?? null;
}

/** The selected id from the URL when it names an ok option that is not today. */
export function resolveSelected(
  model: ProcessResults,
  all: Scenario[],
  wanted: string | null,
): string | null {
  const s = byId(all, wanted);
  if (isOk(s) && s.kind !== "today") return s.id;
  return defaultSelected(model);
}

export function stepMeta(model: ProcessResults, id: string): StepMeta {
  return (
    model.steps.find((s) => s.id === id) ?? {
      id,
      label: id,
      name: id,
      phase: "",
      work: "mixed",
      external: false,
    }
  );
}

export function resourceLabel(model: ProcessResults, id: string): string {
  return model.resources.find((r) => r.id === id)?.label ?? id;
}

/** Steps an option hands to someone other than today's doer. */
export function movedSteps(t: ScenarioOk, s: ScenarioOk) {
  return s.steps.filter((r) => {
    const o = t.steps.find((x) => x.step === r.step);
    return r.present && o && o.who.resource !== r.who.resource;
  });
}

/** Options that have break-even rows, in file order. */
export function helperScenarioIds(
  rows: BreakEven[],
  all: Scenario[],
): string[] {
  const ids = new Set(rows.map((b) => b.scenario));
  return all.filter((s) => ids.has(s.id)).map((s) => s.id);
}

export function sweepFor(
  model: ProcessResults,
  extra: SweepScenario[],
  id: string,
): SweepScenario | undefined {
  return [...(model.volume_sweep?.scenarios ?? []), ...extra].find(
    (x) => x.scenario === id,
  );
}

/** At most `limit` options for a fold: the named ones first, then file order. */
export function visibleOptions<T extends { id: string }>(
  options: T[],
  keep: (string | null | undefined)[],
  limit: number,
): T[] {
  if (options.length <= limit) return options;
  const want = new Set(keep.filter(Boolean) as string[]);
  const first = options.filter((o) => want.has(o.id));
  const rest = options.filter((o) => !want.has(o.id));
  const shown = new Set([...first, ...rest].slice(0, limit).map((o) => o.id));
  return options.filter((o) => shown.has(o.id));
}
