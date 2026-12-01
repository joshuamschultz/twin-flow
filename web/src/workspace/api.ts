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

async function readJson<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    const detail = payload?.detail;
    throw new Error(
      typeof detail === "string"
        ? detail
        : Array.isArray(detail)
          ? detail.map((item: { msg: string }) => item.msg).join("; ")
          : `Request failed (${response.status}). Please try again.`,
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
export interface ProjectFile {
  path: string;
  size: number;
  kind: ProjectFileKind;
}
export interface Project {
  id: string;
  name: string;
  created_at: string;
  updated_at: string;
  files: ProjectFile[];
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

  projects: () => request<Project[]>("/projects"),
  project: (id: string) => request<Project>(`/projects/${id}`),
  /** A new project from files; each `path` is relative, like "acme/data/labor.csv". */
  createProject: (files: { path: string; file: Blob }[], name = "") => {
    const form = new FormData();
    form.set("name", name);
    for (const { path, file } of files) {
      form.append("files", file, path.split("/").pop());
      form.append("paths", path);
    }
    return send<Project>("/projects", { method: "POST", body: form });
  },
  uploadProjectZip: (zip: Blob, name = "") => {
    const form = new FormData();
    form.set("name", name);
    form.set("archive", zip, "project.zip");
    return send<Project>("/projects", { method: "POST", body: form });
  },
  /** Replace or add one file. */
  putProjectFile: (id: string, path: string, content: Blob | string) =>
    send<Project>(`/projects/${id}/files/${filePath(path)}`, {
      method: "PUT",
      body: content,
    }),
  deleteProjectFile: (id: string, path: string) =>
    send<Project>(`/projects/${id}/files/${filePath(path)}`, {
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
