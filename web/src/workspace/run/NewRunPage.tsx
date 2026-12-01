// New run: ask one question of one project (DESIGN.md workspace-process 4.2). Form state,
// submit and progress live here; the parts draw what they are given.
import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { EmptyState } from "../../decision/primitives";
import { projectsApi, runsApi, type Project, type RunJob } from "../api";
import { navigate, routeHref } from "../routes";
import {
  aboutWords,
  blockedReason,
  initialForm,
  requestBody,
  runEntries,
  settingsLine,
  suggested,
  withRequest,
  type RunForm,
} from "./newRun";
import { RequestPicker } from "./RequestPicker";
import { RunSettings } from "./RunSettings";
import { RunSummary } from "./RunSummary";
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
  const [form, setForm] = useState<RunForm>(() => initialForm(project));
  const [started, setStarted] = useState<RunJob[] | null>(null);
  const labels = Object.fromEntries(
    project.whatifs.map((w) => [w.id, w.label]),
  );
  const entries = runEntries(form, labels);
  const blocked = blockedReason(form, project);

  const submit = useMutation({
    mutationFn: () =>
      runsApi.submit(project.id, requestBody(form, crypto.randomUUID())),
    onSuccess: (group) => setStarted(group.jobs),
  });

  const toggle = (id: string) => {
    const on = new Set(form.ticked);
    if (on.has(id)) on.delete(id);
    else on.add(id);
    const order = project.whatifs.map((w) => w.id);
    setForm({ ...form, ticked: order.filter((w) => on.has(w)) });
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
              onChange={(e) =>
                navigate("new-run", { project: e.target.value })
              }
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
            whatifs={project.whatifs}
            ticked={form.ticked}
            draft={null}
            onToggle={toggle}
            onToggleDraft={() => undefined}
          />
          <RunSettings
            value={form.settings}
            request={form.request}
            line={settingsLine(form)}
            suggestedDays={suggested(project).horizon_days}
            onChange={(settings) => setForm({ ...form, settings })}
          />
        </div>
        <aside className="ws-rp-side" aria-label="Your run">
          <RunSummary
            project={project}
            form={form}
            entries={entries}
            stackedCount={form.stack ? form.ticked.length : 0}
            about={aboutWords(form, project)}
            blocked={blocked}
            sending={submit.isPending}
            onRun={() => submit.mutate()}
          />
          {submit.error && (
            <div className="ws-error" role="alert">
              {submit.error.message}
            </div>
          )}
          {started && (
            <p className="ws-hint" role="status">
              {started.length} runs started.
            </p>
          )}
        </aside>
      </div>
    </>
  );
}
