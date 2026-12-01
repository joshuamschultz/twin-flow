// Earlier setups: number, date, note, runs; see what changed; start from one (4.6).
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { projectsApi, type SetupVersion } from "../api";
import { day } from "../projects/words";
import { ChangeRows } from "./ChangeList";
import { plural } from "./model";

/** The changes in `version`, against `against` or the setup before it. Read-only. */
export function VersionDiff(props: {
  projectId: string;
  version: string;
  against?: string;
  id?: string;
}) {
  const diff = useQuery({
    queryKey: ["setup-diff", props.projectId, props.version, props.against],
    queryFn: () =>
      projectsApi.setup.diff(
        props.projectId,
        props.version,
        props.against ?? "",
      ),
  });
  return (
    <div className="ws-se-diff" id={props.id} aria-live="polite">
      {diff.isPending && <p className="ws-hint">Loading the changes</p>}
      {diff.error && <p className="ws-loss">{diff.error.message}</p>}
      {diff.data && <ChangeRows changes={diff.data} />}
    </div>
  );
}

export function SetupVersions(props: {
  projectId: string;
  versions: SetupVersion[];
  busy: boolean;
  onStartFrom: (version: SetupVersion) => void;
}) {
  const [open, setOpen] = useState<string | null>(null);
  // Newest first, whatever order the service sends.
  const rows = [...props.versions].sort((a, b) =>
    b.saved_at.localeCompare(a.saved_at),
  );
  return (
    <section className="ws-box" aria-labelledby="se-versions-title">
      <h3 id="se-versions-title">Earlier setups</h3>
      <ul className="ws-vers">
        {rows.map((v) => {
          const diffId = `se-diff-${v.version}`;
          const first = v === rows[rows.length - 1];
          return (
            <li key={v.version} className="ws-ver">
              <div>
                <b>{v.label}</b>
                {v.current && <span className="ws-tag inuse">In use</span>}
                <small>
                  {[day(v.saved_at), v.note, plural(v.runs, "run")]
                    .filter(Boolean)
                    .join(" · ")}
                </small>
              </div>
              {!v.current && (
                <div className="acts">
                  {!first && (
                    <button
                      type="button"
                      className="ws-linkbtn"
                      aria-expanded={open === v.version}
                      aria-controls={diffId}
                      aria-label={`See what changed in ${v.label}`}
                      onClick={() =>
                        setOpen(open === v.version ? null : v.version)
                      }
                    >
                      See what changed
                    </button>
                  )}
                  <button
                    type="button"
                    className="ws-linkbtn"
                    disabled={props.busy}
                    aria-label={`Start from ${v.label}`}
                    onClick={() => props.onStartFrom(v)}
                  >
                    Start from this one
                  </button>
                </div>
              )}
              {open === v.version && (
                <VersionDiff
                  projectId={props.projectId}
                  version={v.version}
                  id={diffId}
                />
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
