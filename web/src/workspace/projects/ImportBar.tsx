// One sentence and two buttons (4.1, ImportBar). The state table lives in words.ts.
import { projectsApi, type Project } from "../api";
import { navigate } from "../routes";
import type { ImportBarState } from "./words";

export function ImportBar(props: {
  project: Project;
  state: ImportBarState;
  onImport: () => void;
}) {
  const { state, project } = props;
  return (
    <section className="ws-actionbar" aria-label="Import">
      <div aria-live="polite">
        <b>{state.sentence}</b>
        <div className="ws-hint">{state.hint}</div>
      </div>
      <div className="ws-btns">
        <a
          className="ws-btn"
          href={projectsApi.downloadUrl(project.id)}
          download
        >
          Download the folder
        </a>
        {state.newRun ? (
          <button
            type="button"
            className="ws-btn primary"
            onClick={() => navigate("new-run", { project: project.id })}
          >
            New run
          </button>
        ) : (
          <button
            type="button"
            className="ws-btn primary"
            disabled={!state.canImport}
            onClick={props.onImport}
          >
            Import
          </button>
        )}
      </div>
    </section>
  );
}
