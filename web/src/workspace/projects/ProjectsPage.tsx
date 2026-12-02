// Projects: get the folder in, show what is in it, say what to fix, import
// (DESIGN.md workspace-process 4.1). Data loading and the import live here; the parts
// draw what they are given.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { EmptyState } from "../../decision/primitives";
import {
  ApiError,
  clientsApi,
  projectsApi,
  type Project,
  type ProjectIssue,
} from "../api";
import { CheckResults } from "./CheckResults";
import { FilePreview } from "./FilePreview";
import { FileTree } from "./FileTree";
import { FOLDER_INPUT_ID, FolderDrop } from "./FolderDrop";
import { routeDrop, type Picked } from "./folder";
import { ImportBar } from "./ImportBar";
import { ProjectHead } from "./ProjectHead";
import { ProjectList } from "./ProjectList";
import { ThreeInputs, foldThreeInputs } from "./ThreeInputs";
import { navigate } from "../routes";
import { importBar, type ImportPhase } from "./words";

export function ProjectsPage(props: { projectId: string | null }) {
  const cache = useQueryClient();
  const rows = useQuery({ queryKey: ["projects"], queryFn: projectsApi.list });
  const clients = useQuery({
    queryKey: ["clients"],
    queryFn: clientsApi.list,
    retry: false,
  });
  const openId = props.projectId ?? rows.data?.[0]?.id ?? null;
  const project = useQuery({
    queryKey: ["project", openId],
    queryFn: () => projectsApi.get(openId!),
    enabled: !!openId,
  });
  const [phase, setPhase] = useState<{
    id: string | null;
    phase: ImportPhase;
    failure: ProjectIssue[];
    before?: string;
  }>({ id: null, phase: "idle", failure: [] });
  const [error, setError] = useState("");
  const [sending, setSending] = useState<string[]>([]);
  const [previewing, setPreviewing] = useState("");

  const counts = Object.fromEntries(
    (clients.data ?? []).map((c) => [c.id, c.projects]),
  );
  /** A changed project: show it at once and refresh the list. */
  const show = (next: Project) => {
    cache.setQueryData(["project", next.id], next);
    void cache.invalidateQueries({ queryKey: ["projects"] });
  };
  const doImport = useMutation({
    mutationFn: (p: Project) => projectsApi.import(p.id),
    onMutate: (p) =>
      setPhase({
        id: p.id,
        phase: "importing",
        failure: [],
        before: p.imported?.label,
      }),
    onSuccess: (next, p) => {
      show(next);
      foldThreeInputs();
      setPhase({
        id: next.id,
        phase: "imported",
        failure: [],
        before: p.imported?.label,
      });
    },
    onError: (failure, p) => {
      const issues =
        failure instanceof ApiError ? (failure.issues as ProjectIssue[]) : [];
      setPhase({ id: p.id, phase: "failed", failure: issues });
      if (!issues.length) setError(failure.message);
    },
  });
  const replace = useMutation({
    mutationFn: (args: { id: string; path: string; file: Blob }) =>
      projectsApi.putFile(args.id, args.path, args.file),
    onSuccess: show,
    onError: (failure) => setError(failure.message),
  });

  const upload = useMutation({
    mutationFn: async (picked: Picked[]) => {
      const action = routeDrop(picked, project.data?.files ?? null);
      setSending(picked.map((p) => p.path));
      if (action.kind === "zip")
        return projectsApi.uploadZip(
          action.file,
          action.file.name.replace(/\.zip$/i, ""),
        );
      if (action.kind === "folder") return projectsApi.upload(action.files);
      if (action.kind === "file")
        return projectsApi.putFile(project.data!.id, action.path, action.file);
      return null;
    },
    onSuccess: (next) => {
      if (!next) return;
      show(next);
      if (next.id !== project.data?.id) navigate("projects", { id: next.id });
    },
    onError: (failure) => setError(failure.message),
    onSettled: () => setSending([]),
  });

  const open = project.data;
  const mine = phase.id === open?.id ? phase : null;
  const checking =
    open?.status === "checking" || project.isFetching || replace.isPending;

  return (
    <section className="ws-page ws-tw" aria-label="Projects">
      <div className="ws-ph">
        <div>
          <span className="ws-eyebrow">PROJECTS</span>
          <h1>Your data, in one folder.</h1>
          <p>
            A project is one process and its numbers. Drop the folder in, fix
            what the check finds, and import. Then ask your questions.
          </p>
        </div>
        <button
          type="button"
          className="ws-btn primary"
          onClick={() => document.getElementById(FOLDER_INPUT_ID)?.click()}
        >
          New project
        </button>
      </div>
      {(error || rows.error || project.error) && (
        <div className="ws-error" role="alert">
          {error || rows.error?.message || project.error?.message}
          <button type="button" onClick={() => setError("")}>
            Close
          </button>
        </div>
      )}
      {rows.data && !rows.data.length && (
        <div className="ws-pj-empty">
          <EmptyState
            title="No projects yet."
            body={<p>Drop a project folder or a zip below to start one.</p>}
          />
          <FolderDrop onPicked={(p) => upload.mutate(p)} sending={sending} />
        </div>
      )}
      <div className="ws-pj">
        {!!rows.data?.length && (
          <ProjectList rows={rows.data} openId={openId} counts={counts} />
        )}
        {open && (
          <div className="ws-pj-main">
            <ProjectHead project={open} />
            <ThreeInputs />
            <FolderDrop onPicked={(p) => upload.mutate(p)} sending={sending} />
            <FileTree
              files={open.files}
              issues={open.issues}
              checking={open.status === "checking"}
              onPreview={setPreviewing}
              onReplace={(path, file) =>
                replace.mutate({ id: open.id, path, file })
              }
            />
            <CheckResults
              issues={open.issues}
              checking={checking}
              onRecheck={() => void project.refetch()}
            />
            <ImportBar
              project={open}
              state={importBar(
                open,
                mine?.phase ?? "idle",
                mine?.failure,
                mine?.before,
              )}
              onImport={() => doImport.mutate(open)}
            />
          </div>
        )}
      </div>
      {open && previewing && (
        <FilePreview
          key={previewing}
          projectId={open.id}
          path={previewing}
          onClose={() => setPreviewing("")}
        />
      )}
    </section>
  );
}
