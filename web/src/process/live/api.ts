// The two live calls of `twinflow process serve` (DATA-CONTRACT.md section 2). Plain fetch.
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
    if (res.status >= 400 && res.status < 500) {
      const body = (await res.json().catch(() => null)) as {
        issues?: LiveIssue[];
      } | null;
      return { ok: false, issue: body?.issues?.[0] ?? null };
    }
    return { ok: false, issue: null };
  } catch {
    return { ok: false, issue: null };
  }
}
