// The sticky "Your run" card: question, setup, start, the runs that will start, Run.
import type { Project, ProjectState } from "../api";
import { day } from "../projects/words";
import { QUESTIONS } from "./RequestPicker";
import type { RunForm } from "./newRun";
import { dayYear } from "./words";

export function RunSummary(props: {
  project: Project;
  form: RunForm;
  entries: string[];
  stackedCount: number;
  about: string;
  blocked: string | null;
  sending: boolean;
  onRun: () => void;
}) {
  const { project, form, entries } = props;
  const question = QUESTIONS.find((q) => q.id === form.request)!;
  const start: ProjectState | undefined = project.states.find(
    (s) => s.id === form.state,
  );
  const n = entries.length;
  return (
    <div className="ws-box">
      <h3>Your run</h3>
      <div className="ws-sum-row">
        <span className="ws-k">Question</span>
        <span className="ws-v">
          {question.title}
          <small>{question.id[0].toUpperCase() + question.id.slice(1)}</small>
        </span>
      </div>
      <div className="ws-sum-row">
        <span className="ws-k">Setup</span>
        <span className="ws-v">
          {project.imported?.label ?? "Not imported"}
          <small>
            {project.imported
              ? `Imported ${day(project.imported.at)}. Stays the same.`
              : "Import the project first."}
          </small>
        </span>
      </div>
      <div className="ws-sum-row">
        <span className="ws-k">Start from</span>
        <span className="ws-v">
          {start ? dayYear(start.as_of) : "A normal month"}
          <small>{start ? start.words : "No open work loaded."}</small>
        </span>
      </div>
      <div className="ws-sum-row">
        <span className="ws-k">
          {n === 1 ? "1 run will start" : `${n} runs will start`}
        </span>
        <ul>
          {entries.map((e, i) => (
            <li key={i}>
              {i === 1 && props.stackedCount > 1
                ? `${props.stackedCount} changes together: ${e}`
                : e}
            </li>
          ))}
        </ul>
      </div>
      <button
        type="button"
        className="ws-btn primary big"
        disabled={!!props.blocked || props.sending}
        onClick={props.onRun}
      >
        {n === 1 ? "Run 1 run" : `Run ${n} runs`}
      </button>
      <p className="ws-hint ws-center" role="status">
        {props.blocked ?? props.about}
      </p>
    </div>
  );
}
