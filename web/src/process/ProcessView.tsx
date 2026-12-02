// The process page (process-report/DESIGN.md): hero, cautions and seven question
// sections. One selected option, kept in the URL under `with`, drives every section.
import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { useViewState } from "../decision/viewState";
import { Cautions } from "./Cautions";
import { Ctx, type PageCtx } from "./ctx";
import { DetailsSection } from "./DetailsSection";
import { ErrorsSection } from "./ErrorsSection";
import { serveLiveClient, type LiveClient } from "./live/api";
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

/** The offline report's order (process-report/DESIGN.md). */
const REPORT_ORDER: SectionRef[] = [
  { id: "decision", label: "Decision" },
  { id: "money", label: "Money" },
  { id: "options", label: "Time and cost" },
  { id: "steps", label: "Steps" },
  { id: "who", label: "Who does it" },
  { id: "errors", label: "Mistakes" },
  { id: "volume", label: "Getting busier" },
  { id: "details", label: "Guesses and method" },
];

/** In the workspace the reader came to choose, so "Time and cost" is second (4.5.3). */
const WORKSPACE_ORDER: SectionRef[] = [
  REPORT_ORDER[0],
  REPORT_ORDER[2],
  REPORT_ORDER[1],
  ...REPORT_ORDER.slice(3),
];

export type ImproveOrder = "report" | "workspace";

/** Opens every <details> for print, as the standard asks (DESIGN.md 7). */
export function useOpenDetailsForPrint() {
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
  live = serveLiveClient,
  order = "report",
  todayOnly = false,
  mode = "offline",
  builderOpen,
  onBuilderOpenChange,
}: {
  model: ProcessResults;
  /** The live builder's calls. The host passes them; the default is static from disk. */
  live?: LiveClient;
  order?: ImproveOrder;
  /** Today only: no option picker and no Today/option toggles. */
  todayOnly?: boolean;
  /** "app" leaves out the top row: the workspace run header holds those parts. */
  mode?: "app" | "offline";
  /** Lets the host open the builder (the workspace "Run again with a change"). */
  builderOpen?: boolean;
  onBuilderOpenChange?: (open: boolean) => void;
}) {
  const [meta, setMeta] = useState<LiveMeta | null>(null);
  const [mixes, setMixes] = useState<MixState>(emptyMixes);
  const [ownOpen, setOwnOpen] = useState(false);
  const open = builderOpen ?? ownOpen;
  const setOpen = useCallback(
    (v: boolean) => {
      setOwnOpen(v);
      onBuilderOpenChange?.(v);
    },
    [onBuilderOpenChange],
  );
  const [wanted, setWanted] = useViewState("with", "");
  useOpenDetailsForPrint();

  useEffect(() => {
    let alive = true;
    live.meta().then((m) => {
      if (alive) setMeta(m);
    });
    return () => {
      alive = false;
    };
  }, [live]);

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
  }, [setOpen]);

  const run = async (req: LiveRunRequest) => {
    setMixes((s) => ({ ...s, running: true, error: null }));
    const next = await addMix({ ...mixes, running: true }, req, live.run);
    setMixes(next);
    const added = next.mixes[next.mixes.length - 1];
    if (!next.error && added) setWanted(added.scenario.id);
  };
  const testVolume = async (id: string) => {
    setMixes((s) => ({ ...s, running: true }));
    setMixes(await addSweep(mixes, id, live.run));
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
    todayOnly,
  };
  const options = all.filter(isOk).filter((s) => s.kind !== "today");
  const failedCount = model.scenarios.filter(
    (s) => s.status === "failed",
  ).length;
  const e = model.economics;
  const builderButton = meta && (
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
  );
  const picker = !todayOnly && options.length > 0 && (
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
  );
  const app = mode === "app";
  const sections = order === "workspace" ? WORKSPACE_ORDER : REPORT_ORDER;
  const body: Record<string, ReactNode> = {
    money: <MoneySection key="money" />,
    options: <OptionsSection key="options" />,
    steps: <StepTableSection key="steps" />,
    who: <WhoSection key="who" />,
    errors: <ErrorsSection key="errors" />,
    volume: <VolumeSection key="volume" />,
    details: <DetailsSection key="details" />,
  };

  return (
    <Ctx.Provider value={ctx}>
      <ProcessShell
        view="process"
        sections={sections}
        builderOpen={open && meta !== null}
        crumb={
          <>
            <b>Process twin</b> · {model.about.client} · {model.about.title}{" "}
            <span className="tf-opt">
              · {n1(e.jobs_per_month)} {model.about.process.units} a month
            </span>
          </>
        }
        topRow={!app}
        actions={builderButton}
        barEnd={
          (picker || (app && builderButton)) && (
            <>
              {picker}
              {app && builderButton}
            </>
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
          {sections.slice(1).map((sec) => body[sec.id])}
        </div>
      </ProcessShell>
    </Ctx.Provider>
  );
}
