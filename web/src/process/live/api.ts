// The live builder's two calls, behind a client the host passes in (T-291). The
// workspace passes `workspaceLiveClient` (live/workspace.ts); the offline file uses
// `serveLiveClient`, which is static (null meta) when opened from disk and talks to
// `twinflow process serve` (DATA-CONTRACT.md section 2) when served. Plain fetch.
import type {
  LiveIssue,
  LiveMeta,
  LiveRunRequest,
  LiveRunResponse,
} from "../types";

/** Asks the server for the builder settings. Any failure or `live: false` means static
 *  mode, so this returns null and never throws. A file opened from disk has no server. */
export async function fetchMeta(timeoutMs = 2500): Promise<LiveMeta | null> {
  if (
    typeof window === "undefined" ||
    !/^https?:$/.test(window.location.protocol)
  )
    return null;
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const res = await fetch("/api/process/meta", {
      signal: ctrl.signal,
      headers: { Accept: "application/json" },
    });
    if (!res.ok) return null;
    const meta = (await res.json()) as LiveMeta;
    return meta && meta.live === true ? meta : null;
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
  }
}

export type RunOutcome =
  | { ok: true; response: LiveRunResponse }
  | { ok: false; issue: LiveIssue | null };

/** Runs one mix. A 4xx with issues returns the first issue. Anything else that fails
 *  returns `issue: null`, which the page shows as "The run did not finish." */
export async function runMix(request: LiveRunRequest): Promise<RunOutcome> {
  try {
    const res = await fetch("/api/process/run", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify(request),
    });
    if (res.ok)
      return { ok: true, response: (await res.json()) as LiveRunResponse };
    if (res.status >= 400 && res.status < 500)
      return { ok: false, issue: await firstIssue(res) };
    return { ok: false, issue: null };
  } catch {
    return { ok: false, issue: null };
  }
}

/** What the live builder needs from its host. `meta` null means static mode. */
export type LiveClient = {
  meta(): Promise<LiveMeta | null>;
  run(request: LiveRunRequest): Promise<RunOutcome>;
};

/** No live builder at all. */
export const offlineLiveClient: LiveClient = {
  meta: async () => null,
  run: async () => ({ ok: false, issue: null }),
};

/** The offline file's default: null meta from disk, `twinflow process serve` when served. */
export const serveLiveClient: LiveClient = {
  meta: () => fetchMeta(),
  run: runMix,
};

/** The first issue of a 4xx answer, else null. */
export async function firstIssue(res: Response): Promise<LiveIssue | null> {
  const body = (await res.json().catch(() => null)) as {
    issues?: LiveIssue[];
  } | null;
  return body?.issues?.[0] ?? null;
}
