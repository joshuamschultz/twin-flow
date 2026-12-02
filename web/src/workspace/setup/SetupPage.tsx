// Setup editor: change how the work runs, on a draft copy (DESIGN.md workspace-process 4.6,
// D-189..D-191). Form and file are two views of one server-side draft. Saving makes the
// next setup number; runs already made keep the setup they used.
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useState } from "react";
import {
  ApiError,
  projectsApi,
  type Change,
  type Field,
  type Issue,
  type SetupModel,
  type SetupVersion,
} from "../api";
import { navigate, routeHref } from "../routes";
import { ChangeList, SetupCheck } from "./ChangeList";
import { draftCount, firstParseLine, normalizeSetup, plural } from "./model";
import { fieldId } from "./NumberField";
import { AddItem, FieldInput, ResourceCard } from "./ResourceCard";
import { SAVE_ID, SaveSetup } from "./SaveSetup";
import { SetupFile } from "./SetupFile";
import { SetupTables } from "./SetupTables";
import { SetupVersions, VersionDiff } from "./SetupVersions";
import { StepRows } from "./StepRows";
import { useDraft } from "./useDraft";

type View = "form" | "file";
type Saved = { label: string; before: string; runs: number };

const STEP_NOTE = "To add, remove or reorder steps, edit the process map.";

/** The form edits of a draft, to send again on top of a newer setup. */
function draftChanges(model: SetupModel): { path: string; value: unknown }[] {
  const fields: Field[] = [
    ...model.groups.flatMap((g) => g.items.flatMap((i) => i.fields)),
    ...model.settings,
  ];
  return [
    ...fields
      .filter((f) => f.was !== undefined && !f.locked)
      .map((f) => ({ path: f.path, value: f.value })),
    ...model.steps
      .filter((s) => s.who_was)
      .map((s) => ({
        path: `steps[${s.id}].who`,
        value: s.can_use.find((c) => c.label === s.who)?.id ?? s.who,
      })),
  ];
}

function focusSection(id: string) {
  const target = document.getElementById(id);
  target?.scrollIntoView({ block: "start" });
  target?.focus({ preventScroll: true });
}

export function SetupPage(props: { projectId: string; view: View }) {
  const { projectId, view } = props;
  const cache = useQueryClient();
  const key = ["setup", projectId];
  const setup = useQuery({
    queryKey: key,
    queryFn: async () => normalizeSetup(await projectsApi.setup.get(projectId)),
    enabled: !!projectId,
  });
  const versions = useQuery({
    queryKey: ["setup-versions", projectId],
    queryFn: () => projectsApi.setup.versions(projectId),
    enabled: !!projectId,
  });
  const [error, setError] = useState("");
  const [saved, setSaved] = useState<Saved | null>(null);
  const [conflict, setConflict] = useState<string | null>(null);
  const [seeNewer, setSeeNewer] = useState(false);
  const [note, setNote] = useState("");
  const [edited, setEdited] = useState(() => new Set<string>());
  const [file, setFile] = useState<string | null>(null);
  const [line, setLine] = useState<number | null>(null);
  const [saving, setSaving] = useState(false);
  const [sending, setSending] = useState<string | null>(null);

  const show = useCallback(
    (raw: unknown) =>
      cache.setQueryData(["setup", projectId], normalizeSetup(raw as object)),
    [cache, projectId],
  );
  const draft = useDraft(projectId, show, setError);

  const model = setup.data;
  const activeFile = file ?? model?.files[0]?.path ?? "twin.yaml";

  const setView = (next: View) => {
    void draft.flush();
    navigate("setup", { project: projectId, view: next }, { replace: true });
  };
  const onEdit = (path: string, value: unknown) => {
    setSaved(null);
    setEdited((old) => new Set(old).add(path));
    draft.edit(path, value);
  };
  const onDone = () => void draft.flush();
  const undo = (change: Change) => {
    draft.forget(change.path);
    void draft.flush();
    setEdited((old) => {
      const next = new Set(old);
      next.delete(change.path);
      return next;
    });
    void draft.send({ undo: [change.path] });
  };
  const replaceDraft = (call: () => Promise<SetupModel>) => {
    setSaved(null);
    setConflict(null);
    setEdited(new Set());
    return draft.run(call);
  };
  const startFrom = (v: SetupVersion) =>
    void replaceDraft(() => projectsApi.setup.draftFrom(projectId, v.version));
  const drop = () =>
    void replaceDraft(() => projectsApi.setup.deleteDraft(projectId));
  const keep = (current: SetupModel) => {
    const changes = draftChanges(current);
    void replaceDraft(async () => {
      await projectsApi.setup.deleteDraft(projectId);
      return projectsApi.setup.putDraft(projectId, { changes });
    }).then(() => void versions.refetch());
  };

  const save = async () => {
    setSaving(true);
    setError("");
    setConflict(null);
    try {
      await draft.flush();
      const current = cache.getQueryData<SetupModel>(key)!;
      const project = await projectsApi.setup.save(projectId, {
        based_on: current.based_on.version,
        ...(note.trim() ? { note: note.trim() } : {}),
      });
      setSaved({
        label: project.imported?.label ?? current.next_label,
        before: current.based_on.label,
        runs: current.based_on.runs,
      });
      setNote("");
      setEdited(new Set());
      cache.setQueryData(["project", projectId], project);
      void cache.invalidateQueries({ queryKey: ["projects"] });
      await Promise.all([setup.refetch(), versions.refetch()]);
    } catch (failure) {
      const known = failure instanceof ApiError;
      if (known && failure.status === 409 && !failure.issues.length) {
        setConflict(failure.message);
        setSeeNewer(false);
        void versions.refetch();
      } else {
        setError((failure as Error).message);
        if (known) void setup.refetch();
      }
    } finally {
      setSaving(false);
    }
  };

  const putTable = async (path: string, upload: File) => {
    setSending(path);
    setError("");
    try {
      const project = await projectsApi.putFile(projectId, path, upload);
      cache.setQueryData(["project", projectId], project);
      setSaved(null);
      await setup.refetch();
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setSending(null);
    }
  };

  const jump = (issue: Issue) => {
    if (view === "form" && model?.parse_ok) {
      const change = model.diff.find(
        (c) => c.file === issue.file && c.line === issue.line,
      );
      const box =
        document.getElementById(fieldId(issue.path)) ??
        (change && document.getElementById(fieldId(change.path)));
      if (box) {
        box.scrollIntoView({ block: "center" });
        box.focus();
        return;
      }
    }
    setFile(issue.file);
    setLine(issue.line);
    if (view !== "file") setView("file");
  };

  if (!projectId)
    return (
      <section className="ws-page ws-tw" aria-label="Setup editor">
        <p className="ws-hint">Open a project first, then Edit the setup.</p>
      </section>
    );

  const newest =
    versions.data?.find((v) => v.current) ??
    [...(versions.data ?? [])].sort((a, b) =>
      b.saved_at.localeCompare(a.saved_at),
    )[0];
  const lockedWords = model
    ? `Fix line ${firstParseLine(model)} first. The form cannot read the file.`
    : "";
  const total = model?.steps_total ?? model?.steps.length ?? 0;

  return (
    <section
      className="ws-page ws-tw ws-se-page"
      aria-label="Setup editor"
      data-project={projectId}
      data-view={view}
    >
      <div className="ws-ph">
        <div>
          <a
            className="ws-back"
            href={routeHref("projects", { id: projectId })}
            onClick={(e) => {
              e.preventDefault();
              navigate("projects", { id: projectId });
            }}
          >
            ← {model?.project.label ?? "Back to the project"}
          </a>
          <p className="ws-eyebrow ws-se-eyebrow">
            Setup{model ? ` · ${model.project.label}` : ""}
          </p>
          <h1>Change how the work runs.</h1>
          {model && (
            <p>
              You are editing a copy of {model.based_on.label}. Saving makes{" "}
              <b>{model.next_label}</b>. Runs you already made keep the setup
              they used.
            </p>
          )}
        </div>
      </div>

      {saved && (
        <div className="ws-se-saved" role="status">
          <p>
            <b>Saved as {saved.label}.</b>
            {saved.runs > 0 &&
              ` Your ${plural(saved.runs, "earlier run")} still ${saved.runs === 1 ? "uses" : "use"} ${saved.before}.`}
          </p>
          <div className="ws-btns">
            <button
              type="button"
              className="ws-btn primary"
              onClick={() => navigate("new-run", { project: projectId })}
            >
              Run the last forecast again on {saved.label}
            </button>
            <button
              type="button"
              className="ws-btn"
              onClick={() => navigate("projects", { id: projectId })}
            >
              Back to the project
            </button>
          </div>
        </div>
      )}
      {conflict && model && (
        <div className="ws-se-conflict" role="alert">
          <p>{conflict}</p>
          <div className="ws-btns">
            {newest && newest.version !== model.based_on.version && (
              <button
                type="button"
                className="ws-btn sm"
                aria-expanded={seeNewer}
                aria-controls="se-newer-diff"
                onClick={() => setSeeNewer(!seeNewer)}
              >
                See what changed
              </button>
            )}
            <button
              type="button"
              className="ws-btn sm primary"
              onClick={() => keep(model)}
            >
              Keep my changes
            </button>
            <button type="button" className="ws-btn sm" onClick={drop}>
              Drop my changes
            </button>
          </div>
          {seeNewer && newest && (
            <VersionDiff
              id="se-newer-diff"
              projectId={projectId}
              version={newest.version}
              against={model.based_on.version}
            />
          )}
        </div>
      )}
      {(error || setup.error) && (
        <div className="ws-error" role="alert">
          {error || setup.error?.message}
          <button type="button" onClick={() => setError("")}>
            Close
          </button>
        </div>
      )}
      {setup.isPending && <p className="ws-hint">Loading the setup</p>}

      {model && (
        <>
          <div className="ws-se-bar">
            {view === "form" ? (
              <nav className="ws-se-links" aria-label="Parts of the setup">
                {[
                  ...model.groups.map((g) => [`se-${g.id}`, g.label]),
                  ["se-steps", "Steps"],
                  ["se-tables", "Tables"],
                ].map(([id, label]) => (
                  <button
                    key={id}
                    type="button"
                    disabled={!model.parse_ok}
                    onClick={() => focusSection(id)}
                  >
                    {label}
                  </button>
                ))}
              </nav>
            ) : (
              <FileTabs
                files={model.files.map((f) => f.path)}
                active={activeFile}
                onPick={(path) => {
                  void draft.flush();
                  setFile(path);
                  setLine(null);
                }}
              />
            )}
            <div
              className="tf-seg ws-se-switch"
              role="group"
              aria-label="Form or file"
            >
              <button
                type="button"
                aria-pressed={view === "form"}
                disabled={!model.parse_ok}
                aria-describedby={model.parse_ok ? undefined : "se-locked"}
                onClick={() => setView("form")}
              >
                Form
              </button>
              <button
                type="button"
                aria-pressed={view === "file"}
                onClick={() => setView("file")}
              >
                Edit the file
              </button>
            </div>
          </div>
          {!model.parse_ok && (
            <p className="ws-se-locked" id="se-locked" role="alert">
              {lockedWords}
            </p>
          )}

          <div className="ws-se">
            <div className="ws-se-main">
              {view === "file" ? (
                <SetupFile
                  key={activeFile}
                  model={model}
                  path={activeFile}
                  line={line}
                  onText={(path, text) => {
                    setSaved(null);
                    void draft.send({ files: { [path]: text } });
                  }}
                  onDone={onDone}
                />
              ) : !model.parse_ok ? (
                <p className="ws-hint">
                  The form shows again once the file can be read.{" "}
                  <button
                    type="button"
                    className="ws-linkbtn"
                    onClick={() => setView("file")}
                  >
                    Edit the file
                  </button>
                </p>
              ) : (
                <FormView
                  model={model}
                  total={total}
                  edited={edited}
                  onEdit={onEdit}
                  onDone={onDone}
                  onAdd={(item) => void draft.send({ add: [item] })}
                  sending={sending}
                  onPutTable={(path, upload) => void putTable(path, upload)}
                />
              )}
            </div>
            <aside className="ws-se-side" aria-label="Your draft">
              <ChangeList
                nextLabel={model.next_label}
                basedOn={model.based_on.label}
                changes={model.diff}
                onUndo={undo}
              />
              <SetupCheck issues={model.issues} onJump={jump} />
              <SaveSetup
                model={model}
                note={note}
                saving={saving || draft.busy}
                onNote={setNote}
                onSave={() => void save()}
                onDrop={drop}
              />
              <SetupVersions
                projectId={projectId}
                versions={versions.data ?? []}
                busy={draft.busy}
                onStartFrom={startFrom}
              />
            </aside>
          </div>
          <a
            className="ws-se-bottom"
            href={`#${SAVE_ID}`}
            onClick={(e) => {
              e.preventDefault();
              focusSection(SAVE_ID);
              document
                .querySelector<HTMLButtonElement>(".ws-se-savebtn")
                ?.focus();
            }}
          >
            {draftCount(model)} · Save as {model.next_label}
          </a>
        </>
      )}
    </section>
  );
}

function FileTabs(props: {
  files: string[];
  active: string;
  onPick: (path: string) => void;
}) {
  const move = (step: number) => {
    const at = props.files.indexOf(props.active);
    const next =
      props.files[(at + step + props.files.length) % props.files.length];
    props.onPick(next);
    document.getElementById(`se-tab-${next}`)?.focus();
  };
  return (
    <div className="ws-se-tabs" role="tablist" aria-label="Setup files">
      {props.files.map((path) => (
        <button
          key={path}
          id={`se-tab-${path}`}
          type="button"
          role="tab"
          aria-selected={path === props.active}
          tabIndex={path === props.active ? 0 : -1}
          onClick={() => props.onPick(path)}
          onKeyDown={(e) => {
            if (e.key === "ArrowRight") move(1);
            if (e.key === "ArrowLeft") move(-1);
          }}
        >
          {path}
        </button>
      ))}
    </div>
  );
}

function FormView(props: {
  model: SetupModel;
  total: number;
  edited: Set<string>;
  onEdit: (path: string, value: unknown) => void;
  onDone: () => void;
  onAdd: (item: { kind: string; id: string; label: string }) => void;
  sending: string | null;
  onPutTable: (path: string, file: File) => void;
}) {
  const { model } = props;
  const fieldProps = {
    edited: props.edited,
    onEdit: props.onEdit,
    onDone: props.onDone,
  };
  return (
    <>
      {model.groups.map((group) => (
        <section
          key={group.id}
          className="ws-se-group"
          aria-labelledby={`se-${group.id}`}
        >
          <div className="ws-grp">
            <h2 id={`se-${group.id}`} tabIndex={-1}>
              {group.label} · {group.items.length}
            </h2>
            <AddItem group={group} onAdd={props.onAdd} />
          </div>
          {group.items.map((item) => (
            <ResourceCard key={item.id} item={item} {...fieldProps} />
          ))}
        </section>
      ))}
      <section className="ws-se-group" aria-labelledby="se-steps">
        <div className="ws-grp">
          <h2 id="se-steps" tabIndex={-1}>
            Steps · {props.total}
          </h2>
          <span className="ws-hint">{STEP_NOTE}</span>
        </div>
        <StepRows
          steps={model.steps}
          total={props.total}
          onEdit={props.onEdit}
          onDone={props.onDone}
        />
      </section>
      <SetupTables
        tables={model.tables}
        nextLabel={model.next_label}
        busy={props.sending}
        onPut={props.onPutTable}
      />
      {model.settings.length > 0 && (
        <details className="ws-se-more">
          <summary>More: run settings</summary>
          <div className="ws-flds">
            {model.settings.map((field) => (
              <FieldInput key={field.path} field={field} {...fieldProps} />
            ))}
          </div>
        </details>
      )}
    </>
  );
}
