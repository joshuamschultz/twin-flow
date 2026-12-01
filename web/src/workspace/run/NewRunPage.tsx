// New run: ask one question of one project (DESIGN.md workspace-process 4.2). Form state,
// submit and progress live here; the parts draw what they are given.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { EmptyState } from "../../decision/primitives";
import {
  ApiError,
  projectsApi,
  runsApi,
  type Project,
  type RunJob,
  type WhatIf,
} from "../api";
import { navigate, routeHref } from "../routes";
import {
  aboutWords,
  blockedReason,
  initialForm,
  moveTicked,
  requestBody,
  runEntries,
  settingsLine,
  suggested,
  withRequest,
  type RunForm,
} from "./newRun";
import { NumberEditor } from "./NumberEditor";
import { draftName, editsToChanges, issuesByPath } from "./numbers";
import { RequestPicker } from "./RequestPicker";
import { RunProgress } from "./RunProgress";
import { RunSettings } from "./RunSettings";
import { RunSummary } from "./RunSummary";
import { StackSwitch } from "./StackSwitch";
import { StatePicker } from "./StatePicker";
import { WhatIfPicker } from "./WhatIfPicker";

export function NewRunPage(props: { projectId: string | null }) {
  const rows = useQuery({ queryKey: ["projects"], queryFn: projectsApi.list });
  const openId =
    props.projectId ??
    rows.data?.find((r) => r.status === "imported")?.id ??
    rows.data?.[0]?.id ??
    null;
  const project = useQuery({
    queryKey: ["project", openId],
    queryFn: () => projectsApi.get(openId!),
    enabled: !!openId,
  });
  return (
    <section className="ws-page ws-tw" aria-label="New run">
      {(rows.error || project.error) && (
        <div className="ws-error" role="alert">
          {rows.error?.message || project.error?.message}
        </div>
      )}
      {rows.data && !rows.data.length && (
        <EmptyState
          title="No projects yet."
          body={
            <p>
              <a href={routeHref("projects")}>Add a project</a> first, then ask
              it a question.
            </p>
          }
        />
      )}
      {project.data && (
        <RunPanel
          key={project.data.id}
          project={project.data}
          projects={rows.data ?? []}
        />
      )}
    </section>
  );
}

function RunPanel(props: {
  project: Project;
  projects: { id: string; label: string }[];
}) {
  const { project } = props;
  const cache = useQueryClient();
  const [form, setForm] = useState<RunForm>(() => initialForm(project));
  const [started, setStarted] = useState<RunJob[] | null>(null);
  // The number editor's unsaved edit: typed text by path, its name, ticked or not.
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [name, setName] = useState<string | null>(null);
  const [draftTicked, setDraftTicked] = useState(true);
  const [serverErrors, setServerErrors] = useState<Record<string, string>>({});
  // The order the changes are shown, and stacked, in.
  const [order, setOrder] = useState(() => project.whatifs.map((w) => w.id));
  const shown = [
    ...order.flatMap((id) => project.whatifs.filter((w) => w.id === id)),
    ...project.whatifs.filter((w) => !order.includes(w.id)),
  ];
  const conflicts = useQuery({
    queryKey: ["conflicts", project.id, form.ticked],
    queryFn: () => projectsApi.whatIfConflicts(project.id, form.ticked),
    enabled: form.stack && form.ticked.length > 1,
    retry: false,
  });
  const rows = project.key_numbers.flatMap((g) => g.rows);
  const changes = editsToChanges(rows, edits);
  const label = name ?? draftName(rows, edits);
  const draft = changes.length
    ? {
        label: label || "A change to try",
        count: changes.length,
        ticked: draftTicked,
      }
    : null;
  const DRAFT = "__draft__";
  const withDraft: RunForm = draft?.ticked
    ? { ...form, ticked: [...form.ticked, DRAFT] }
    : form;
  const labels: Record<string, string> = {
    ...Object.fromEntries(project.whatifs.map((w) => [w.id, w.label])),
    [DRAFT]: draft?.label ?? "",
  };
  const entries = runEntries(withDraft, labels);
  const blocked = blockedReason(withDraft, project);

  const failed = (error: Error) =>
    setServerErrors(
      error instanceof ApiError && error.issues.length
        ? issuesByPath(error.issues as { path?: string; words?: string }[])
        : { "": error.message },
    );
  const makeWhatIf = (save: boolean) =>
    projectsApi.createWhatIf(project.id, {
      label: draft!.label,
      changes,
      save,
    });
  const save = useMutation({
    mutationFn: () => makeWhatIf(true),
    onMutate: () => setServerErrors({}),
    onSuccess: (made: WhatIf) => {
      cache.setQueryData<Project>(["project", project.id], {
        ...project,
        whatifs: [...project.whatifs.filter((w) => w.id !== made.id), made],
      });
      void cache.invalidateQueries({ queryKey: ["project", project.id] });
      setOrder([
        ...shown.map((w) => w.id).filter((w) => w !== made.id),
        made.id,
      ]);
      setForm({ ...form, ticked: [...form.ticked, made.id] });
      setEdits({});
      setName(null);
      setDraftTicked(true);
    },
    onError: failed,
  });
  const submit = useMutation({
    mutationFn: async () => {
      // An unsaved edit still runs: it goes up unsaved and runs under its id.
      const ticked = draft?.ticked
        ? [...form.ticked, (await makeWhatIf(false)).id]
        : form.ticked;
      return runsApi.submit(
        project.id,
        requestBody({ ...form, ticked }, crypto.randomUUID()),
      );
    },
    onMutate: () => setServerErrors({}),
    onSuccess: (group) => setStarted(group.jobs),
    onError: (error) => {
      if (error instanceof ApiError && error.issues.length) failed(error);
    },
  });

  const toggle = (id: string) => {
    const on = new Set(form.ticked);
    if (on.has(id)) on.delete(id);
    else on.add(id);
    setForm({
      ...form,
      ticked: shown.map((w) => w.id).filter((w) => on.has(w)),
    });
  };
  const move = (id: string, by: -1 | 1) => {
    const next = moveTicked(
      shown.map((w) => w.id),
      form.ticked,
      id,
      by,
    );
    setOrder(next);
    setForm({ ...form, ticked: next.filter((w) => form.ticked.includes(w)) });
  };

  return (
    <>
      <div className="ws-ph">
        <div>
          <span className="ws-eyebrow">NEW RUN · {project.label}</span>
          <h1>What do you want to know?</h1>
          <p>
            Pick a question, pick the numbers to start from, and pick the
            changes to try. Your setup is never edited.
          </p>
        </div>
        {props.projects.length > 1 && (
          <label className="ws-ctl">
            Project
            <select
              className="ws-in"
              value={project.id}
              onChange={(e) => navigate("new-run", { project: e.target.value })}
            >
              {props.projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.label}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
      {!project.imported && (
        <div className="ws-error" role="note">
          Import the project first.{" "}
          <a href={routeHref("projects", { id: project.id })}>
            Open it in Projects
          </a>
        </div>
      )}
      <div className="ws-rp">
        <div className="ws-rp-form">
          <RequestPicker
            value={form.request}
            unit={project.unit}
            units={project.units}
            canForecast={project.states.length > 0}
            onChange={(q) => setForm(withRequest(form, q, project))}
          />
          <StatePicker
            states={project.states}
            value={form.state}
            request={form.request}
            units={project.units}
            onChange={(state) => setForm({ ...form, state })}
          />
          <WhatIfPicker
            whatifs={shown}
            ticked={form.ticked}
            draft={draft}
            onToggle={toggle}
            onToggleDraft={() => setDraftTicked(!draftTicked)}
            mover={
              form.stack
                ? (id) =>
                    form.ticked.includes(id) && (
                      <>
                        <button
                          type="button"
                          className="ws-move"
                          aria-label={`Move ${labels[id]} up`}
                          onClick={(e) => {
                            e.preventDefault();
                            move(id, -1);
                          }}
                        >
                          ↑
                        </button>
                        <button
                          type="button"
                          className="ws-move"
                          aria-label={`Move ${labels[id]} down`}
                          onClick={(e) => {
                            e.preventDefault();
                            move(id, 1);
                          }}
                        >
                          ↓
                        </button>
                      </>
                    )
                : undefined
            }
          >
            <StackSwitch
              on={form.stack}
              count={withDraft.ticked.length}
              conflicts={conflicts.data?.conflicts ?? []}
              onChange={(stack) => setForm({ ...form, stack })}
            />
            <NumberEditor
              groups={project.key_numbers}
              edits={edits}
              serverErrors={serverErrors}
              name={label}
              canSave={changes.length > 0}
              saving={save.isPending}
              open={!project.whatifs.length}
              onEdit={(path, text) => {
                setEdits({ ...edits, [path]: text });
                const { [path]: _gone, ...rest } = serverErrors;
                setServerErrors(rest);
              }}
              onName={setName}
              onSave={() => save.mutate()}
            />
          </WhatIfPicker>
          <RunSettings
            value={form.settings}
            request={form.request}
            line={settingsLine(form)}
            suggestedDays={suggested(project).horizon_days}
            onChange={(settings) => setForm({ ...form, settings })}
          />
        </div>
        <aside className="ws-rp-side" aria-label="Your run">
          {started ? (
            <RunProgress started={started} />
          ) : (
            <RunSummary
              project={project}
              form={form}
              entries={entries}
              stackedCount={withDraft.stack ? withDraft.ticked.length : 0}
              about={aboutWords(form, project)}
              blocked={blocked}
              sending={submit.isPending}
              onRun={() => submit.mutate()}
            />
          )}
          {submit.error &&
            !(
              submit.error instanceof ApiError && submit.error.issues.length
            ) && (
              <div className="ws-error" role="alert">
                {submit.error.message}
              </div>
            )}
        </aside>
      </div>
    </>
  );
}
