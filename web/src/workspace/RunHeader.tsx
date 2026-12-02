// The header of one run (DESIGN.md workspace-process 4.5, mock: top of forecast.html):
// back link, the question tag, fact chips that name the run's three inputs, its status,
// and the actions. Facts come from `result.inputs` (API-NEEDS A.1); a result without
// them (older files, other domains) falls back to the job row.
import { fmtDayYear } from "../process/forecast/dates";
import { runsApi, type RunJob } from "./api";
import { KindTag } from "./KindTag";
import { routeHref } from "./routes";

type Inputs = {
  project?: { id: string; label: string };
  config?: { label?: string };
  state?: null | { as_of: string };
  whatif?: null | { label: string };
  settings?: { runs?: number };
};

export type Fact = { id: string; words: string; strong: string };

const ACTIVE = new Set(["queued", "running"]);
/** True while the job has not finished. */
export const isRunActive = (status: string) => ACTIVE.has(status);

const STATUS_WORDS: Record<string, [string, "ok" | "risk" | "late"]> = {
  queued: ["Waiting to start", "risk"],
  running: ["Running", "risk"],
  failed: ["Could not run", "late"],
  interrupted: ["Could not run", "late"],
  cancelled: ["Stopped", "late"],
  canceled: ["Stopped", "late"],
};

function inputsOf(job: RunJob): Inputs | null {
  const result = job.result as { inputs?: Inputs } | null;
  return result?.inputs ?? null;
}

/** The fact chips, in the order of the mock. */
export function runFacts(job: RunJob): Fact[] {
  const inputs = inputsOf(job);
  const facts: Fact[] = [];
  const project = inputs?.project?.label ?? job.project_label;
  if (project) facts.push({ id: "project", words: project, strong: project });
  const setup = inputs?.config?.label;
  if (setup) facts.push({ id: "setup", words: setup, strong: setup });
  const asOf =
    inputs && "state" in inputs
      ? (inputs.state?.as_of ?? null)
      : job.state_as_of;
  if (job.domain === "process" || inputs) {
    if (asOf) {
      const day = fmtDayYear(asOf);
      facts.push({ id: "state", words: `From ${day}`, strong: day });
    } else
      facts.push({
        id: "state",
        words: "A normal month",
        strong: "A normal month",
      });
    const whatif =
      inputs && "whatif" in inputs
        ? (inputs.whatif?.label ?? null)
        : (job.whatif?.label ?? null);
    facts.push({
      id: "whatif",
      words: `What-if ${whatif ?? "none"}`,
      strong: whatif ?? "none",
    });
  }
  const runs = inputs?.settings?.runs ?? job.runs;
  if (runs)
    facts.push({ id: "runs", words: `${runs} test runs`, strong: `${runs}` });
  return facts;
}

function FactChip({ fact }: { fact: Fact }) {
  const at = fact.words.indexOf(fact.strong);
  if (at < 0) return <span className="ws-fact">{fact.words}</span>;
  return (
    <span className="ws-fact" data-fact={fact.id}>
      {fact.words.slice(0, at)}
      <b>{fact.strong}</b>
      {fact.words.slice(at + fact.strong.length)}
    </span>
  );
}

export function RunHeader(props: {
  job: RunJob;
  question: string | null;
  /** Improve in the workspace: opens the builder. Else the link goes to New run. */
  onRunAgain?: () => void;
}) {
  const { job, question } = props;
  const status = STATUS_WORDS[job.status];
  const project = job.project ?? undefined;
  const history = routeHref("history", project ? { project } : {});
  const done = !isRunActive(job.status) && !!job.result;
  return (
    <div className="ws-runhead">
      <div>
        <a className="ws-runhead-back" href={routeHref("history")}>
          ← Run history
        </a>
        <div className="ws-runhead-facts">
          {question && <KindTag kind={question} />}
          {runFacts(job).map((fact) => (
            <FactChip key={fact.id} fact={fact} />
          ))}
          {status && (
            <span className={`tf-status tf-${status[1]}`}>{status[0]}</span>
          )}
        </div>
      </div>
      <div className="ws-runhead-acts">
        {props.onRunAgain ? (
          <button
            type="button"
            className="tf-btn tf-primary"
            onClick={props.onRunAgain}
          >
            Run again with a change
          </button>
        ) : (
          project && (
            <a
              className="tf-btn tf-primary"
              href={routeHref("new-run", { project })}
            >
              Run again with a change
            </a>
          )
        )}
        <a className="tf-btn" href={history}>
          Compare with…
        </a>
        {done && (
          <a className="tf-btn" href={runsApi.exportUrl(job.id)} download>
            Export HTML
          </a>
        )}
      </div>
    </div>
  );
}
