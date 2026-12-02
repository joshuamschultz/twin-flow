import { workspaceLiveClient } from "../process/live/workspace";
import type {
  LiveMeta,
  LiveRunRequest,
  LiveRunResponse,
  Portfolio,
  Takeaway,
} from "../process/types";

export interface GraphNode {
  id: string;
  kind: string;
  label: string;
  capacity?: number;
  skill?: string;
}
export interface Scenario {
  id: string;
  name: string;
  digest: string;
  parent_id: string | null;
  project_id?: string | null;
  created_at: string;
  capsule: {
    model: Record<string, unknown>;
    snapshot: Record<string, unknown>;
    assumptions: unknown;
    [key: string]: unknown;
  };
  summary: {
    nodes: GraphNode[];
    edges: { source: string; target: string; label: string }[];
    orders: number;
    processes: number;
    stocks: number;
  };
  validity: string;
}
export interface Band {
  mean: number;
  lo: number;
  hi: number;
  p50: number;
  n: number;
}
export interface Experiment {
  id: string;
  scenario_id: string;
  project_id?: string | null;
  domain?: string | null;
  request?: string | null;
  status: string;
  reps: number;
  seed: number;
  created_at: string;
  error: string | null;
  result: {
    domain?: string;
    per_replication?: Record<string, unknown>[];
    metrics: Record<string, number>;
    intervals: {
      completion_by_order: Record<string, Band>;
      completion_distributions?: Record<
        string,
        {
          quantiles: Record<string, number> | null;
          observed_count: number;
          censored_count: number;
          estimability: string;
        }
      >;
      on_time_pct: Band;
    };
    outcomes: {
      replication: number;
      outcome: string;
      termination_reason: string;
    }[];
    interpretation: string;
    [key: string]: unknown;
  } | null;
}
export interface Draft {
  id: string;
  name: string;
  status: string;
  questions: { id: string; question: string }[];
  facts: Record<string, unknown>;
  next_step: string;
}
export interface Example {
  id: string;
  name: string;
  domain?: string;
}

let serviceToken = "";
export function setServiceToken(value: string) {
  serviceToken = value;
}

function authHeaders(): Record<string, string> {
  return serviceToken ? { Authorization: `Bearer ${serviceToken}` } : {};
}

/** The live builder's client for one project, with the service token on every call. */
export const liveClient = (projectId: string) =>
  workspaceLiveClient(projectId, { headers: authHeaders });

async function request<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetch(`/api/workspace${path}`, {
    method: body === undefined ? "GET" : "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  });
  return readJson<T>(response);
}

async function send<T>(path: string, init: RequestInit): Promise<T> {
  const headers = new Headers(init.headers);
  for (const [name, value] of Object.entries(authHeaders()))
    headers.set(name, value);
  return readJson<T>(
    await fetch(`/api/workspace${path}`, { ...init, headers }),
  );
}

/** A project file path with each segment encoded, slashes kept. */
const filePath = (path: string) =>
  path.split("/").map(encodeURIComponent).join("/");

/** A failed call. `issues` holds the server's plain-word problems (409 import, 422 what-if). */
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly issues: unknown[] = [],
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function readJson<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    const detail = payload?.detail;
    const issues = Array.isArray(payload?.issues)
      ? payload.issues
      : Array.isArray(detail?.issues)
        ? detail.issues
        : [];
    throw new ApiError(
      typeof detail === "string"
        ? detail
        : typeof detail?.message === "string"
          ? detail.message
          : Array.isArray(detail)
            ? detail.map((item: { msg: string }) => item.msg).join("; ")
            : issues[0]?.words
              ? String(issues[0].words)
              : `Request failed (${response.status}). Please try again.`,
      response.status,
      issues,
    );
  }
  return response.json() as Promise<T>;
}

export interface ActionProposal {
  id: string;
  proposal: {
    digest: string;
    action_json: string;
    result_id: string;
    expected_operational_revision: string;
  };
  created_at: string;
  mode: string;
}
/** What a file is in the project folder layout (D-181). */
export type ProjectFileKind =
  "config" | "state" | "table" | "whatif" | "canvas" | "capsule" | "other";
export interface ProjectRecordFile {
  path: string;
  size: number;
  kind: ProjectFileKind;
}
/** The raw project record of the first T-305 routes (`workspaceApi.project*`). */
export interface ProjectRecord {
  id: string;
  name: string;
  created_at: string;
  updated_at: string;
  files: ProjectRecordFile[];
}
/** Run history filters (T-307); every one is optional. */
export interface JobFilters {
  project?: string;
  scenario?: string;
  domain?: string;
  request?: string;
  status?: string;
  since?: string;
  limit?: number;
  cursor?: string;
}
export interface JobPage {
  jobs: Experiment[];
  nextCursor: string | null;
}
export interface CandidateComparison {
  candidate_id: string;
  comparable: boolean;
  mismatches: string[];
  compared: Record<string, unknown> | null;
  delta: Record<string, number>;
}
export interface CompareMany {
  baseline_id: string;
  candidates: CandidateComparison[];
  interpretation: string;
}

export const workspaceApi = {
  proposals: () => request<ActionProposal[]>("/proposals"),
  propose: (job_id: string, action: Record<string, unknown>) =>
    request<ActionProposal>("/proposals", { job_id, action }),
  approve: (id: string, reviewed_digest: string, reviewer: string) =>
    request<{ approval_id: string }>(`/proposals/${id}/approve`, {
      reviewed_digest,
      reviewer,
    }),
  deliver: (
    id: string,
    approval_id: string,
    current_revision: string,
    request_key: string,
  ) =>
    request<Record<string, unknown>>(`/proposals/${id}/dry-run`, {
      approval_id,
      current_revision,
      request_key,
    }),

  contracts: () =>
    request<{
      event_example: unknown[];
      scheduling_example: Record<string, unknown>;
      snapshot_example: { known_at: string };
    }>("/tool-contracts"),
  ingest: (records: unknown[]) =>
    request<Record<string, unknown>>("/data/events", { records }),
  snapshot: (known_at: string) =>
    request<Record<string, unknown>>("/data/snapshots", {
      known_at,
      freshness_rules: [],
    }),
  schedule: (scheduleRequest: Record<string, unknown>, backend: string) =>
    request<Record<string, unknown>>("/schedules", {
      request: scheduleRequest,
      backend,
      time_limit: 10,
    }),
  answerDraft: (id: string, answers: { id: string; answer: string }[]) =>
    request<Draft>(`/drafts/${id}/answers`, { answers }),

  scenarios: () => request<Scenario[]>("/scenarios"),
  examples: () => request<Example[]>("/examples"),
  load: (example_id: string) =>
    request<Scenario>("/examples/load", { example_id }),
  import: (name: string, content: string) =>
    request<Scenario>("/scenarios", { name, content }),
  branch: (id: string, name: string, content: string) =>
    request<Scenario>(`/scenarios/${id}/branch`, { name, content }),
  jobs: () => request<Experiment[]>("/jobs"),
  evaluate: (id: string, reps: number) =>
    request<Experiment>(`/scenarios/${id}/evaluate`, {
      reps,
      seed: 42,
      request_key: crypto.randomUUID(),
    }),
  cancel: (id: string) => request<Experiment>(`/jobs/${id}/cancel`, {}),
  drafts: () => request<Draft[]>("/drafts"),
  draft: (name: string, facts: Record<string, string>) =>
    request<Draft>("/drafts", { name, facts }),
  compare: (baseline_id: string, candidate_id: string) =>
    request<{ delta: Record<string, number>; interpretation: string }>(
      "/compare",
      { baseline_id, candidate_id },
    ),
  /** One baseline against several runs; each candidate reports its own mismatches. */
  compareMany: (baseline: string, candidates: string[]) =>
    request<CompareMany>("/compare", { baseline, candidates }),
  /** Filtered run history, newest first, one page at a time. */
  jobHistory: async (filters: JobFilters = {}): Promise<JobPage> => {
    const query = new URLSearchParams();
    for (const [name, value] of Object.entries(filters))
      if (value !== undefined && value !== "") query.set(name, String(value));
    const text = query.toString();
    const response = await fetch(
      `/api/workspace/jobs${text ? `?${text}` : ""}`,
      { headers: authHeaders() },
    );
    const jobs = await readJson<Experiment[]>(response);
    return { jobs, nextCursor: response.headers.get("X-Next-Cursor") };
  },

  projects: () => request<ProjectRecord[]>("/projects"),
  project: (id: string) => request<ProjectRecord>(`/projects/${id}`),
  /** A new project from files; each `path` is relative, like "acme/data/labor.csv". */
  createProject: (files: { path: string; file: Blob }[], name = "") => {
    const form = new FormData();
    form.set("name", name);
    for (const { path, file } of files) {
      form.append("files", file, path.split("/").pop());
      form.append("paths", path);
    }
    return send<ProjectRecord>("/projects", { method: "POST", body: form });
  },
  uploadProjectZip: (zip: Blob, name = "") => {
    const form = new FormData();
    form.set("name", name);
    form.set("archive", zip, "project.zip");
    return send<ProjectRecord>("/projects", { method: "POST", body: form });
  },
  /** Replace or add one file. */
  putProjectFile: (id: string, path: string, content: Blob | string) =>
    send<ProjectRecord>(`/projects/${id}/files/${filePath(path)}`, {
      method: "PUT",
      body: content,
    }),
  deleteProjectFile: (id: string, path: string) =>
    send<ProjectRecord>(`/projects/${id}/files/${filePath(path)}`, {
      method: "DELETE",
    }),
  /** Import the project's .twin.yaml (or the named one) as a scenario. */
  importProject: (id: string, options: { file?: string; name?: string } = {}) =>
    request<Scenario>(`/projects/${id}/import`, options),
};

export function download(
  name: string,
  content: string,
  type = "application/json",
) {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** One row of a decision list (DATA-CONTRACT.md 7). */
export interface DecisionRow {
  id: string;
  project: string;
  when: string;
  sentence: string;
  level: string;
}

const DECISION = "/api/v1/decision";

/** The decision views API. `kind` is the view ("race"), `plural` its list ("races"). */
export const decisionApi = {
  list: async (plural: string) =>
    readJson<DecisionRow[]>(
      await fetch(`${DECISION}/${plural}`, { headers: authHeaders() }),
    ),
  view: async <T>(kind: string, id: string, params = "") =>
    readJson<T>(
      await fetch(`${DECISION}/${kind}/${encodeURIComponent(id)}${params}`, {
        headers: authHeaders(),
      }),
    ),
  /** The offline HTML file, as the CLI writes it. */
  exportHtml: async (kind: string, id: string) => {
    const response = await fetch(
      `${DECISION}/${kind}/${encodeURIComponent(id)}/export`,
      { headers: authHeaders() },
    );
    if (!response.ok) await readJson(response);
    return response.text();
  },
};

// ---------------------------------------------------------------------------------------
// TF-007 workspace process screens: types and clients of API-NEEDS.md section B.
// Base /api/workspace. Every sentence a screen shows comes from these payloads.
// ---------------------------------------------------------------------------------------

export type Question = "forecast" | "analysis" | "improve";
export type SetupKind = string; // resource kind: "staff", "machine", "agent", ...

/** B.7: the client a project belongs to (the canvas `client` field). */
export interface ClientRef {
  id: string;
  label: string;
}

/** B.1 `GET /projects`. */
export interface ProjectRow {
  id: string;
  label: string;
  process_type: string;
  status: "empty" | "checking" | "needs_fixes" | "ready" | "imported";
  problems: number;
  warnings: number;
  files: number;
  state_as_of: string | null;
  runs: number;
  last_run: string | null;
  client?: ClientRef | null;
}

export interface ProjectFile {
  path: string;
  kind: "config" | "canvas" | "state" | "table" | "whatif" | "other";
  table?: "open_jobs" | "labor" | "resources" | "calendar_exceptions";
  status: "ok" | "warn" | "problem";
  facts: string;
  changed: boolean;
  size: number;
}

export interface ProjectIssue {
  level: "problem" | "warning";
  file: string;
  row?: number;
  column?: string;
  path?: string;
  words: string;
  fix: string;
  peek?: {
    columns: string[];
    rows: { row: number; cells: string[] }[];
    bad_column: string;
  };
}

export interface ProjectState {
  id: string;
  as_of: string;
  open_jobs: number;
  words: string;
  newest?: boolean;
}

export interface WhatIf {
  id: string;
  label: string;
  does: string;
  kind:
    "quality" | "downtime" | "labor" | "timing" | "volume" | "rush" | "mixed";
  file: string | null;
}

export interface KeyNumber {
  path: string;
  label: string;
  what: string;
  value: number | [number, number, number];
  unit: "people" | "hours" | "dollars" | "share" | "minutes" | "days";
  min?: number;
  max?: number;
  guess?: boolean;
  key: boolean;
}

/** B.1 `GET /projects/{id}`. Note: `files` here is the list; the row's count is `ProjectRow.files`. */
export interface Project extends Omit<ProjectRow, "files"> {
  unit: string;
  units: string;
  imported: null | {
    config_version: string;
    label: string;
    at: string;
    scenario_id: string;
  };
  changed_since_import: number;
  /** The label the next import makes when the setup changed ("Setup 4"); from the server. */
  next_setup: string;
  files: ProjectFile[];
  issues: ProjectIssue[];
  states: ProjectState[];
  whatifs: WhatIf[];
  key_numbers: { group: string; rows: KeyNumber[] }[];
  suggested: {
    runs: number;
    seed: number;
    horizon_days: number;
    seconds_per_run: number;
  };
}

/** B.1 `GET /projects/{id}/files/{path}?preview=20`. */
export interface FilePreview {
  kind: string;
  text?: string;
  columns?: string[];
  rows?: unknown[][];
  total_rows?: number;
}

/** B.2 `POST /projects/{id}/whatifs`. */
export interface WhatIfDraft {
  label: string;
  changes: { path: string; value: unknown }[];
  save: boolean;
}

export interface WhatIfConflict {
  path: string;
  label: string;
  words: string;
  winner: string;
}

/** B.2 `POST /projects/{id}/runs`. */
export interface RunRequest {
  request: Question;
  state: string | null;
  whatifs: (string | null)[];
  stack?: boolean;
  config_version?: string;
  settings: { runs: number; seed: number; horizon_days?: number };
  request_key: string;
}

export type RunWhatIf = {
  id: string;
  label: string;
  parts?: { id: string; label: string }[];
};

/** B.3 one row of Run history. */
export interface RunRow {
  id: string;
  group: string | null;
  project: string | null;
  project_label: string | null;
  domain: string;
  request: Question | null;
  state_as_of: string | null;
  whatif: RunWhatIf | null;
  config_version: string | null;
  status: "queued" | "running" | "done" | "failed" | "cancelled";
  progress: number | null;
  created_at: string;
  finished_at: string | null;
  sentence: string;
  level: string | null;
  problem: null | {
    words: string;
    fix: string;
    file?: string;
    row?: number;
    column?: string;
  };
  runs: number;
  seed: number;
}

/** B.2 a run group; each job in the one-job shape (`progress` is `{done, of, eta_seconds}`). */
export interface RunGroup {
  group: string;
  jobs: RunJob[];
}

/** B.3 filters. `as_of=none` is "a normal month", `whatif=none` is no change. */
export interface RunFilters {
  project?: string;
  request?: string;
  as_of?: string;
  whatif?: string;
  status?: string;
  domain?: string;
  limit?: number;
  before?: string;
}

export interface RunFacets {
  projects: { id: string; label: string }[];
  as_of: (string | null)[];
  whatifs: { id: string; label: string }[];
}

/** B.2 / B.5 `GET /jobs/{id}`: the job, its progress, and the results contract. */
export interface RunJob<R = unknown> extends Omit<RunRow, "progress"> {
  progress: { done: number; of: number; eta_seconds: number | null } | null;
  result: R | null;
}

/** B.4 `POST /compare`. */
export interface Compare {
  baseline: string;
  unit: string;
  units: string;
  runs: {
    id: string;
    label: string;
    request: string;
    state_as_of: string | null;
    whatif: string | null;
    config_version: string;
    runs: number;
    seed: number;
    status: string;
  }[];
  headline: string;
  sentence: string;
  mismatches: {
    id:
      "project" | "state" | "config" | "request" | "runs" | "seed" | "horizon";
    tone: "block" | "warn" | "info";
    runs: string[];
    title: string;
    words: string;
    fix: string | null;
    rerun: null | { run: string; body: object };
  }[];
  metrics: {
    id: string;
    label: string;
    unit: "count" | "dollars" | "days" | "date" | "weeks" | "share";
    better: "higher" | "lower";
    chart: boolean;
    values: Record<string, number | null>;
    dates?: Record<string, string>;
    of?: Record<string, number>;
    who?: Record<string, string>;
    low?: Record<string, number>;
    high?: Record<string, number>;
    missing?: string;
    question?: string;
    takeaway?: string;
  }[];
  jobs:
    | null
    | { id: string; label: string; status: Record<string, string | null> }[];
  jobs_same: number;
  jobs_takeaway: Takeaway | null;
}

/** B.6 setup editor. */
export interface Field {
  path: string;
  label: string;
  value: number | string | [number, number, number];
  unit: string;
  was?: unknown;
  guess?: boolean;
  locked?: boolean;
  problem?: string;
  min?: number;
  max?: number;
  choices?: { id: string; label: string }[];
}
export interface Change {
  path: string;
  group: string;
  words: string;
  file: string;
  line: number;
  problem?: boolean;
}
export interface Issue {
  level: "problem" | "warning";
  group: string;
  file: string;
  line: number;
  path: string;
  words: string;
  fix: string;
}
export interface SetupVersion {
  version: string;
  label: string;
  saved_at: string;
  note: string;
  runs: number;
  current?: boolean;
}
export interface SetupModel {
  project: { id: string; label: string; unit: string };
  based_on: SetupVersion;
  next_label: string;
  has_draft: boolean;
  parse_ok: boolean;
  groups: {
    id: "roles" | "machines" | "helpers";
    label: string;
    can_add: SetupKind[];
    items: {
      id: string;
      label: string;
      kind: SetupKind;
      used_by: string;
      source?: string;
      fields: Field[];
    }[];
  }[];
  steps: {
    id: string;
    label: string;
    who: string;
    who_kind: SetupKind;
    who_was?: string;
    can_use: { id: string; label: string; kind: SetupKind; warn?: string }[];
    locked?: string;
    with?: string;
    batch?: number;
    touch: [number, number, number];
    wait_days: number;
    fpy: number;
    problems?: Record<string, string>;
  }[];
  /** All the steps, when `steps` holds only the first ones (the design example). */
  steps_total?: number;
  settings: Field[];
  tables: {
    path: string;
    table: string;
    feeds: "setup" | "state";
    facts: string;
  }[];
  diff: Change[];
  issues: Issue[];
  files: {
    path: string;
    text: string;
    marks: { line: number; sign: "+" | "-" | "!"; text?: string }[];
  }[];
}
export interface SetupDraftEdit {
  changes?: { path: string; value: unknown }[];
  files?: Record<string, string>;
  add?: { kind: SetupKind; id: string; label: string }[];
  remove?: string[];
  undo?: string[];
}

/** B.7 clients and the served portfolio (all additions optional). */
export interface ClientRow {
  id: string;
  label: string;
  projects: number;
}
export type WorkspacePortfolio = Portfolio & {
  client?: {
    id: string;
    label: string;
    projects: number;
    ran: number;
    failed: number;
    stale: number;
    missing: number;
    made_from: string;
  };
  refresh?: null | { done: number; of: number };
};

const enc = encodeURIComponent;
const sendJson = <T>(method: string, path: string, body?: unknown) =>
  send<T>(path, {
    method,
    ...(body === undefined
      ? {}
      : {
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }),
  });
const query = (params: object) => {
  const search = new URLSearchParams();
  for (const [name, value] of Object.entries(params))
    if (value !== undefined && value !== null && value !== "")
      search.set(name, String(value));
  const text = search.toString();
  return text ? `?${text}` : "";
};
const filesForm = (files: { path: string; file: Blob }[], name: string) => {
  const form = new FormData();
  form.set("name", name);
  for (const { path, file } of files) {
    form.append("files", file, path.split("/").pop());
    form.append("paths", path);
  }
  return form;
};

export const projectsApi = {
  list: () => sendJson<ProjectRow[]>("GET", "/projects"),
  get: (id: string) => sendJson<Project>("GET", `/projects/${enc(id)}`),
  /** A new project from files; each `path` is relative, like "acme/data/labor.csv". */
  upload: (files: { path: string; file: Blob }[], name = "") =>
    send<Project>("/projects", {
      method: "POST",
      body: filesForm(files, name),
    }),
  uploadZip: (zip: Blob, name = "") => {
    const form = new FormData();
    form.set("name", name);
    form.set("archive", zip, "project.zip");
    return send<Project>("/projects", { method: "POST", body: form });
  },
  /** Replace or add one file. */
  putFile: (id: string, path: string, content: Blob | string) =>
    send<Project>(`/projects/${enc(id)}/files/${filePath(path)}`, {
      method: "PUT",
      body: content,
    }),
  deleteFile: (id: string, path: string) =>
    sendJson<Project>("DELETE", `/projects/${enc(id)}/files/${filePath(path)}`),
  preview: (id: string, path: string, rows = 20) =>
    sendJson<FilePreview>(
      "GET",
      `/projects/${enc(id)}/files/${filePath(path)}?preview=${rows}`,
    ),
  /** 409 with `issues` while things to fix remain (thrown as ApiError). */
  import: (id: string) =>
    sendJson<Project>("POST", `/projects/${enc(id)}/import`),
  downloadUrl: (id: string) => `/api/workspace/projects/${enc(id)}/download`,
  /** 422 with `issues: [{path, words}]` on a bad value (thrown as ApiError). */
  createWhatIf: (id: string, body: WhatIfDraft) =>
    sendJson<WhatIf>("POST", `/projects/${enc(id)}/whatifs`, body),
  whatIfConflicts: (id: string, whatifs: string[]) =>
    sendJson<{ conflicts: WhatIfConflict[] }>(
      "POST",
      `/projects/${enc(id)}/whatifs/conflicts`,
      { whatifs },
    ),
  setup: {
    get: (id: string) =>
      sendJson<SetupModel>("GET", `/projects/${enc(id)}/setup`),
    putDraft: (id: string, edit: SetupDraftEdit) =>
      sendJson<SetupModel>("PUT", `/projects/${enc(id)}/setup/draft`, edit),
    deleteDraft: (id: string) =>
      sendJson<SetupModel>("DELETE", `/projects/${enc(id)}/setup/draft`),
    save: (id: string, body: { based_on: string; note?: string }) =>
      sendJson<Project>("POST", `/projects/${enc(id)}/setup/save`, body),
    versions: (id: string) =>
      sendJson<SetupVersion[]>("GET", `/projects/${enc(id)}/setup/versions`),
    diff: (id: string, version: string, against: string) =>
      sendJson<Change[]>(
        "GET",
        `/projects/${enc(id)}/setup/versions/${enc(version)}/diff${query({ against })}`,
      ),
    draftFrom: (id: string, version: string) =>
      sendJson<SetupModel>(
        "POST",
        `/projects/${enc(id)}/setup/draft/from/${enc(version)}`,
      ),
  },
  /** The live builder of one project (T-291): the two calls of `process serve`, per project. */
  liveMeta: (id: string) =>
    sendJson<LiveMeta>("GET", `/projects/${enc(id)}/live/meta`),
  liveRun: (id: string, body: LiveRunRequest) =>
    sendJson<LiveRunResponse>("POST", `/projects/${enc(id)}/live`, body),
};

// The service's job words differ from API-NEEDS B in a few places. The screens see the
// API-NEEDS shape only; these functions are the one place that knows the difference.
const STATUS: Record<string, RunRow["status"]> = {
  completed: "done",
  canceled: "cancelled",
  cancel_requested: "cancelled",
  interrupted: "failed",
};
/** API-NEEDS words → the service's, for the `status` filter. */
const STATUS_FILTER: Record<string, string> = {
  done: "completed",
  cancelled: "canceled",
};
type Progress = { done: number; of: number; eta_seconds: number | null };
type RawJob = Record<string, unknown> & {
  status?: string;
  progress?: unknown;
  reps?: number;
  runs?: number;
};

export const runStatus = (status: string | undefined): RunRow["status"] =>
  STATUS[status ?? ""] ?? (status as RunRow["status"]);

function asProgress(value: unknown): Progress | null {
  if (!value || typeof value !== "object") return null;
  const p = value as Partial<Progress>;
  if (typeof p.done !== "number" || typeof p.of !== "number") return null;
  return { done: p.done, of: p.of, eta_seconds: p.eta_seconds ?? null };
}

/** A list row: `progress` is the share done, 0 to 1. */
export function normalizeRow(raw: RawJob): RunRow {
  const detail = asProgress(raw.progress);
  const progress =
    typeof raw.progress === "number"
      ? raw.progress
      : detail && detail.of
        ? Math.round((detail.done / detail.of) * 1000) / 1000
        : null;
  return {
    ...(raw as unknown as RunRow),
    status: runStatus(raw.status),
    progress,
    runs: raw.runs ?? raw.reps ?? 0,
  };
}

/** One job (`GET /jobs/{id}`, the submit reply): `progress` is `{done, of, eta_seconds}`. */
export function normalizeJob<R = unknown>(raw: RawJob): RunJob<R> {
  const runs = raw.runs ?? raw.reps ?? 0;
  const progress =
    asProgress(raw.progress) ??
    (typeof raw.progress === "number" && runs
      ? { done: Math.round(raw.progress * runs), of: runs, eta_seconds: null }
      : null);
  return {
    ...(raw as unknown as RunJob<R>),
    status: runStatus(raw.status),
    progress,
    runs,
  };
}

export const runsApi = {
  /** One run per what-if entry, same seed. 422 for a forecast with no state; 409 with a
   *  plain sentence when the group is larger than the job limit. */
  submit: async (projectId: string, body: RunRequest): Promise<RunGroup> => {
    const reply = await sendJson<{ group: string; jobs: RawJob[] }>(
      "POST",
      `/projects/${enc(projectId)}/runs`,
      body,
    );
    return {
      group: reply.group,
      jobs: (reply.jobs ?? []).map((j) => normalizeJob(j)),
    };
  },
  /** Newest first. `next` (the X-Next-Cursor header) goes in `before` for the next page. */
  list: async (
    filters: RunFilters = {},
  ): Promise<{ rows: RunRow[]; next: string | null }> => {
    const sent = filters.status
      ? { ...filters, status: STATUS_FILTER[filters.status] ?? filters.status }
      : filters;
    const response = await fetch(`/api/workspace/jobs${query(sent)}`, {
      headers: authHeaders(),
    });
    const rows = await readJson<RawJob[]>(response);
    return {
      rows: rows.map(normalizeRow),
      next: response.headers.get("X-Next-Cursor"),
    };
  },
  facets: (project?: string) =>
    sendJson<RunFacets>("GET", `/jobs/facets${query({ project })}`),
  get: async <R = unknown>(id: string) =>
    normalizeJob<R>(await sendJson<RawJob>("GET", `/jobs/${enc(id)}`)),
  cancel: async (id: string) =>
    normalizeRow(await sendJson<RawJob>("POST", `/jobs/${enc(id)}/cancel`)),
  exportUrl: (id: string) => `/api/workspace/jobs/${enc(id)}/export`,
};

/** N-way compare: 2 to 6 runs against one of them. */
export const compare = async (body: { ids: string[]; baseline?: string }) => {
  const reply = await sendJson<Compare>("POST", "/compare", body);
  return {
    ...reply,
    runs: reply.runs.map((r) => ({ ...r, status: runStatus(r.status) })),
  };
};

export const clientsApi = {
  list: () => sendJson<ClientRow[]>("GET", "/clients"),
  portfolio: (id: string) =>
    sendJson<WorkspacePortfolio>("GET", `/clients/${enc(id)}/portfolio`),
  refresh: async (
    id: string,
    only?: "stale" | "missing" | "all",
  ): Promise<RunGroup> => {
    const reply = await sendJson<{ group: string; jobs: RawJob[] }>(
      "POST",
      `/clients/${enc(id)}/refresh`,
      only ? { only } : {},
    );
    return {
      group: reply.group,
      jobs: (reply.jobs ?? []).map((j) => normalizeJob(j)),
    };
  },
  exportUrl: (id: string) =>
    `/api/workspace/clients/${enc(id)}/portfolio/export`,
};
