// One run (DESIGN.md workspace-process 4.5, BUILD-PLAN W10): the run header, then the view
// for the run's question from the shared registry (`processViews`, by `result.request`).
// Runs of other domains keep their domain view. A run that is still going shows its
// progress and is polled until it is done.
import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import "../process/process.css";
import { EmptyState, Section } from "../decision/primitives";
import { workspaceLiveClient } from "../process/live/workspace";
import {
  ProcessResultView,
  questionOf,
  type ProcessViewLinks,
  type ProcessViewProps,
} from "../process/views";
import { ApiError, runsApi, type RunJob } from "./api";
import { domainView } from "./domains";
import type { ExperimentResult } from "./domains/types";
import { RunHeader, isRunActive } from "./RunHeader";
import { routeHref } from "./routes";

const POLL_MS = 1500;

function RunProgressBand({ job }: { job: RunJob }) {
  const progress = job.progress;
  return (
    <div className="ws-tw ws-run-progress" role="status" aria-live="polite">
      <p>{job.sentence}</p>
      {progress && progress.of > 0 && (
        <div
          className="ws-run-bar"
          role="progressbar"
          aria-label="Test runs done"
          aria-valuemin={0}
          aria-valuemax={progress.of}
          aria-valuenow={progress.done}
        >
          <i style={{ width: `${(progress.done / progress.of) * 100}%` }} />
        </div>
      )}
    </div>
  );
}

function RunProblem({ job }: { job: RunJob }) {
  const problem = job.problem;
  return (
    <div className="ws-tw">
      <div className="ws-error" role="alert">
        <b>{problem?.words ?? job.sentence}</b>
        {problem?.fix && <p>{problem.fix}</p>}
      </div>
    </div>
  );
}

function OtherDomain({ job }: { job: RunJob }) {
  const result = job.result as ExperimentResult;
  const { Results } = domainView(result.domain ?? job.domain);
  return (
    <div className="tf-root ws-tw">
      <Section id="outcomes" eyebrow="Outcomes" question={job.sentence}>
        <Results result={result} reps={job.runs} />
      </Section>
    </div>
  );
}

function ProcessRun(props: {
  job: RunJob;
  result: ProcessViewProps["result"];
  builderOpen: boolean;
  onBuilderOpenChange: (open: boolean) => void;
}) {
  const { job, result } = props;
  const question = questionOf(result);
  const project = job.project;
  const live = useMemo(
    () =>
      question === "improve" && project
        ? workspaceLiveClient(project)
        : undefined,
    [question, project],
  );
  const links: ProcessViewLinks = {
    run: (id) => routeHref("run-result", { id }),
    compare: (id) => routeHref("compare", { ids: [job.id, id], base: job.id }),
    newRun: ({ request, whatif }) =>
      routeHref("new-run", { project: project ?? undefined, request, whatif }),
  };
  return (
    <ProcessResultView
      result={result}
      mode="app"
      live={live}
      links={links}
      builderOpen={props.builderOpen}
      onBuilderOpenChange={props.onBuilderOpenChange}
    />
  );
}

export function RunResultPage(props: { runId: string }) {
  const [builderOpen, setBuilderOpen] = useState(false);
  const run = useQuery({
    queryKey: ["run", props.runId],
    queryFn: () => runsApi.get(props.runId),
    enabled: !!props.runId,
    retry: (count, error) =>
      !(error instanceof ApiError && error.status === 404) && count < 2,
    refetchInterval: (query) =>
      query.state.data && isRunActive(query.state.data.status)
        ? POLL_MS
        : false,
  });
  const job = run.data;
  const isProcess = job?.domain === "process";
  const result = job?.result ?? null;
  const question = isProcess
    ? questionOf((result ?? { request: job?.request }) as { request?: string })
    : null;
  const improveHere = isProcess && question === "improve" && !!job?.project;
  return (
    <section
      className="ws-page ws-run"
      aria-label="One run"
      data-run={props.runId}
    >
      {run.isError && (
        <div className="tf-root ws-tw">
          <EmptyState
            title="This run could not be opened."
            body={<p>{(run.error as Error).message}</p>}
          />
        </div>
      )}
      {run.isPending && props.runId && (
        <p className="ws-tw ws-run-loading" role="status">
          Opening the run…
        </p>
      )}
      {job && (
        <>
          <div className="ws-tw">
            <RunHeader
              job={job}
              question={question}
              onRunAgain={
                improveHere && result
                  ? () => setBuilderOpen((open) => !open)
                  : undefined
              }
            />
          </div>
          {isRunActive(job.status) && <RunProgressBand job={job} />}
          {!isRunActive(job.status) && !result && <RunProblem job={job} />}
          {result && isProcess && (
            <ProcessRun
              job={job}
              result={result as ProcessViewProps["result"]}
              builderOpen={builderOpen}
              onBuilderOpenChange={setBuilderOpen}
            />
          )}
          {result && !isProcess && <OtherDomain job={job} />}
        </>
      )}
    </section>
  );
}
