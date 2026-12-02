// One entry for every process view (D-181, T-308): the workspace run page and the
// offline HTML draw the same component, picked by `result.request` (missing = improve).
import type { ComponentType } from "react";
import { ShellContext } from "../decision/viewState";
import { AnalysisView } from "./AnalysisView";
import { ForecastView } from "./forecast/ForecastView";
import type { ForecastResults } from "./forecast/types";
import type { LiveClient } from "./live/api";
import type { ProcessViewLinks, Question } from "./links";
import { ProcessView } from "./ProcessView";
import type { ProcessResults } from "./types";

export type { ProcessViewLinks, Question } from "./links";
export type { LiveClient } from "./live/api";

export type ProcessViewMode = "app" | "offline";

export type ProcessViewProps = {
  /** process-results.json of the run. */
  result: ProcessResults | ForecastResults;
  /** "app" inside the workspace (its run header holds crumb and actions), "offline" in the file. */
  mode: ProcessViewMode;
  /** The live builder's calls (Improve only). Default: static when opened from disk. */
  live?: LiveClient;
  /** Link targets. Without them, buttons that need one are left out. */
  links?: ProcessViewLinks;
  /** Lets the host open the Improve builder ("Run again with a change"). */
  builderOpen?: boolean;
  onBuilderOpenChange?: (open: boolean) => void;
};

/** The question a result answers. Old files without `request` are Improve. */
export function questionOf(result: { request?: string | null }): Question {
  const r = result.request;
  return r === "forecast" || r === "analysis" ? r : "improve";
}

const shellOf = (mode: ProcessViewMode) =>
  mode === "app" ? "workspace" : "offline";

function ForecastEntry({ result, mode, links }: ProcessViewProps) {
  return (
    <ShellContext.Provider value={shellOf(mode)}>
      <ForecastView
        model={result as ForecastResults}
        mode={mode}
        links={links}
      />
    </ShellContext.Provider>
  );
}

function AnalysisEntry({ result, mode, links }: ProcessViewProps) {
  return (
    <ShellContext.Provider value={shellOf(mode)}>
      <AnalysisView
        model={result as ProcessResults}
        mode={mode}
        links={links}
      />
    </ShellContext.Provider>
  );
}

function ImproveEntry({
  result,
  mode,
  live,
  builderOpen,
  onBuilderOpenChange,
}: ProcessViewProps) {
  return (
    <ShellContext.Provider value={shellOf(mode)}>
      <ProcessView
        model={result as ProcessResults}
        mode={mode}
        order={mode === "app" ? "workspace" : "report"}
        live={live}
        builderOpen={builderOpen}
        onBuilderOpenChange={onBuilderOpenChange}
      />
    </ShellContext.Provider>
  );
}

export const processViews: Record<Question, ComponentType<ProcessViewProps>> = {
  forecast: ForecastEntry,
  analysis: AnalysisEntry,
  improve: ImproveEntry,
};

/** Draws the view for the result's question. */
export function ProcessResultView(props: ProcessViewProps) {
  const View = processViews[questionOf(props.result)];
  return <View {...props} />;
}
