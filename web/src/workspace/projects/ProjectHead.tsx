// The open project's head: name, the setup in use, status, Edit the setup (4.1, item 3).
import type { Project } from "../api";
import { navigate } from "../routes";
import { headLine, rowPill } from "./words";

export function ProjectHead({ project }: { project: Project }) {
  const pill = rowPill(project, true);
  return (
    <section className="ws-box ws-pj-head" aria-labelledby="ws-project-title">
      <div>
        <h2 id="ws-project-title">{project.label}</h2>
        <p className="ws-sub">{headLine(project)}</p>
      </div>
      <div className="ws-rowx">
        <span className={`ws-st ${pill.tone}`}>{pill.word}</span>
        <button
          type="button"
          className="ws-btn sm"
          disabled={!project.imported}
          title={project.imported ? undefined : "Import the folder first."}
          onClick={() => navigate("setup", { project: project.id })}
        >
          Edit the setup
        </button>
      </div>
    </section>
  );
}
