// The process page (process-report/DESIGN.md): hero, cautions and seven question
// sections. One selected option, kept in the URL under `with`, drives every section.
import { useCallback, useEffect, useMemo, useState } from "react";
import { useViewState } from "../decision/viewState";
import { Cautions } from "./Cautions";
import { Ctx, type PageCtx } from "./ctx";
import { DetailsSection } from "./DetailsSection";
import { ErrorsSection } from "./ErrorsSection";
import { fetchMeta } from "./live/api";
import {
  addMix,
  addSweep,
  emptyMixes,
  removeMix,
  type MixState,
} from "./live/mixes";
import { ScenarioBuilder } from "./live/ScenarioBuilder";
import { MoneySection } from "./MoneySection";
import { OptionsSection } from "./OptionsSection";
import { ProcessHero } from "./ProcessHero";
import {
  isOk,
  pick as pickOf,
  resolveSelected,
  today as todayOf,
} from "./select";
import { ProcessShell, type SectionRef } from "./Shell";
import { StepTableSection } from "./StepTable";
import type { LiveMeta, LiveRunRequest, ProcessResults } from "./types";
import { VolumeSection } from "./VolumeSection";
import { WhoSection } from "./WhoSection";
import { n1 } from "./words";

const SECTIONS: SectionRef[] = [
  { id: "decision", label: "Decision" },
  { id: "money", label: "Money" },
  { id: "options", label: "Time and cost" },
  { id: "steps", label: "Steps" },
  { id: "who", label: "Who does it" },
  { id: "errors", label: "Mistakes" },
  { id: "volume", label: "Getting busier" },
  { id: "details", label: "Guesses and method" },
];

/** Opens every <details> for print, as the standard asks (DESIGN.md 7). */
function useOpenDetailsForPrint() {
  useEffect(() => {
    const open = () =>
      document
        .querySelectorAll("details")
        .forEach((d) => d.setAttribute("open", ""));
    window.addEventListener("beforeprint", open);
    return () => window.removeEventListener("beforeprint", open);
  }, []);
}

export function ProcessView({
  model,
  probe = fetchMeta,
}: {
  model: ProcessResults;
  probe?: () => Promise<LiveMeta | null>;
}) {
  const [meta, setMeta] = useState<LiveMeta | null>(null);
  const [mixes, setMixes] = useState<MixState>(emptyMixes);
  const [open, setOpen] = useState(false);
  const [wanted, setWanted] = useViewState("with", "");
  useOpenDetailsForPrint();

  useEffect(() => {
    let live = true;
    probe().then((m) => {
      if (live) setMeta(m);
    });
    return () => {
      live = false;
    };
  }, [probe]);

  const all = useMemo(
    () => [...model.scenarios, ...mixes.mixes.map((m) => m.scenario)],
    [model.scenarios, mixes.mixes],
  );
  const today = todayOf(model);
  const pick = pickOf(model, all);
  const selId = resolveSelected(model, all, wanted || null);
  const sel = all.find((s) => s.id === selId);
  const select = useCallback((id: string) => setWanted(id), [setWanted]);
  const closeBuilder = useCallback(() => {
    setOpen(false);
    document.getElementById("tfp-open-builder")?.focus();
  }, []);

  const run = async (req: LiveRunRequest) => {
    setMixes((s) => ({ ...s, running: true, error: null }));
    const next = await addMix({ ...mixes, running: true }, req);
    setMixes(next);
    const added = next.mixes[next.mixes.length - 1];
    if (!next.error && added) setWanted(added.scenario.id);
  };
  const testVolume = async (id: string) => {
    setMixes((s) => ({ ...s, running: true }));
    setMixes(await addSweep(mixes, id));
  };

  const ctx: PageCtx = {
    model,
    all,
    today,
    pick,
    sel: isOk(sel) ? sel : null,
    select,
    breakEven: [...model.break_even, ...mixes.breakEven],
    sweeps: mixes.sweeps,
    beatsPick: new Set(
      mixes.mixes.filter((m) => m.beatsPick).map((m) => m.scenario.id),
    ),
    live: meta !== null,
    openBuilder: () => setOpen(true),
    testVolume,
    unit: model.about.process.unit,
    units: model.about.process.units,
  };
  const options = all.filter(isOk).filter((s) => s.kind !== "today");
  const failedCount = model.scenarios.filter(
    (s) => s.status === "failed",
  ).length;
  const e = model.economics;

  return (
    <Ctx.Provider value={ctx}>
      <ProcessShell
        view="process"
        sections={SECTIONS}
        builderOpen={open && meta !== null}
        crumb={
          <>
            <b>Process twin</b> · {model.about.client} · {model.about.title}{" "}
            <span className="tf-opt">
              · {n1(e.jobs_per_month)} {model.about.process.units} a month
            </span>
          </>
        }
        actions={
          meta && (
            <>
              <span className="tfp-live">Live</span>
              <button
                id="tfp-open-builder"
                type="button"
                className="tf-btn tf-primary"
                aria-expanded={open}
                onClick={() => (open ? closeBuilder() : setOpen(true))}
              >
                {open ? "Close builder" : "Try your own mix"}
              </button>
            </>
          )
        }
        barEnd={
          options.length > 0 && (
            <label className="tfp-picker">
              <span className="tfp-lbl">Compare today with</span>
              <select
                value={ctx.sel?.id ?? ""}
                onChange={(ev) => select(ev.target.value)}
                aria-label="Compare today with"
              >
                {options.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.label}
                    {s.tags.includes("pick")
                      ? " (pick)"
                      : s.kind === "custom"
                        ? " (yours)"
                        : ""}
                  </option>
                ))}
              </select>
            </label>
          )
        }
        footer={
          <>
            twinflow process twin · {model.about.title} · made{" "}
            {model.about.made_at} · twinflow {model.about.twinflow_version}
          </>
        }
        aside={
          meta &&
          open && (
            <ScenarioBuilder
              meta={meta}
              state={mixes}
              onRun={run}
              onRemove={(id) => setMixes((s) => removeMix(s, id))}
              onClose={closeBuilder}
            />
          )
        }
      >
        <ProcessHero />
        {(model.about.status === "incomplete" || failedCount > 0) && (
          <div className="tfp-problems" role="status">
            <div className="tf-wrap">
              {failedCount > 0
                ? `${failedCount} ${failedCount === 1 ? "option" : "options"} could not run. `
                : "This run did not finish. "}
              <a href="#details">See Details.</a>
            </div>
          </div>
        )}
        <Cautions cautions={model.cautions} />
        <div className="tf-wrap">
          <MoneySection />
          <OptionsSection />
          <StepTableSection />
          <WhoSection />
          <ErrorsSection />
          <VolumeSection />
          <DetailsSection />
        </div>
      </ProcessShell>
    </Ctx.Provider>
  );
}
