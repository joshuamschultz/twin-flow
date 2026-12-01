// The live builder in the workspace (T-291): no separate server. Meta comes from the
// project, and a run is a workspace job that is polled until it is done. The finished
// run is a normal run in Run history.
import type {
  LiveIssue,
  LiveMeta,
  LiveRunRequest,
  LiveRunResponse,
} from "../types";
import { firstIssue, type LiveClient, type RunOutcome } from "./api";

type Job = {
  id: string;
  status: string;
  result?: unknown;
  error?: string | null;
};

const DONE = new Set(["done", "completed", "succeeded"]);
const FAILED = new Set(["failed", "error", "canceled", "interrupted"]);

export type WorkspaceLiveOptions = {
  /** Extra headers on every call, for example the service token. */
  headers?: () => Record<string, string>;
  /** Wait between job polls, in ms. */
  pollMs?: number;
  /** Give up on a job after this many ms. */
  timeoutMs?: number;
};

const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));

function failedIssue(job: Job): LiveIssue | null {
  return job.error ? { path: "run", words: job.error } : null;
}

export function workspaceLiveClient(
  projectId: string,
  opts: WorkspaceLiveOptions = {},
): LiveClient {
  const base = `/api/workspace/projects/${encodeURIComponent(projectId)}/live`;
  const pollMs = opts.pollMs ?? 700;
  const timeoutMs = opts.timeoutMs ?? 10 * 60_000;
  const headers = (json: boolean): Record<string, string> => ({
    Accept: "application/json",
    ...(json ? { "Content-Type": "application/json" } : {}),
    ...(opts.headers?.() ?? {}),
  });

  async function meta(): Promise<LiveMeta | null> {
    try {
      const res = await fetch(`${base}/meta`, { headers: headers(false) });
      if (!res.ok) return null;
      const m = (await res.json()) as LiveMeta | null;
      return m && m.live === true ? m : null;
    } catch {
      return null;
    }
  }

  async function finish(job: Job): Promise<RunOutcome> {
    const started = Date.now();
    let current = job;
    for (;;) {
      if (DONE.has(current.status))
        return { ok: true, response: current.result as LiveRunResponse };
      if (FAILED.has(current.status))
        return { ok: false, issue: failedIssue(current) };
      if (Date.now() - started > timeoutMs) return { ok: false, issue: null };
      await wait(pollMs);
      const res = await fetch(
        `/api/workspace/jobs/${encodeURIComponent(current.id)}`,
        { headers: headers(false) },
      );
      if (!res.ok) return { ok: false, issue: null };
      current = (await res.json()) as Job;
    }
  }

  async function run(request: LiveRunRequest): Promise<RunOutcome> {
    try {
      const res = await fetch(base, {
        method: "POST",
        headers: headers(true),
        body: JSON.stringify(request),
      });
      if (res.status >= 400 && res.status < 500)
        return { ok: false, issue: await firstIssue(res) };
      if (!res.ok) return { ok: false, issue: null };
      return await finish((await res.json()) as Job);
    } catch {
      return { ok: false, issue: null };
    }
  }

  return { meta, run };
}
