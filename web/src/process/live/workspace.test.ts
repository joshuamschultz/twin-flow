// The workspace live client (T-291) talks to the service routes `GET .../live/meta` and
// `POST .../live` (never the old `/live/run`), polls the job, and sends the service token.
import { afterEach, describe, expect, it, vi } from "vitest";
import { workspaceLiveClient } from "./workspace";

type Call = { url: string; method: string; headers: Record<string, string> };

function stub(replies: Record<string, unknown[]>) {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", async (url: string, init: RequestInit = {}) => {
    calls.push({
      url,
      method: init.method ?? "GET",
      headers: (init.headers ?? {}) as Record<string, string>,
    });
    const body = replies[url]?.shift();
    return new Response(JSON.stringify(body ?? null), {
      status: body === undefined ? 404 : 200,
    });
  });
  return calls;
}

afterEach(() => vi.unstubAllGlobals());

describe("workspaceLiveClient", () => {
  const base = "/api/workspace/projects/acme%201/live";

  it("reads meta from the project's live/meta route", async () => {
    const calls = stub({ [`${base}/meta`]: [{ live: true }] });
    const client = workspaceLiveClient("acme 1", {
      headers: () => ({ "X-Twinflow-Token": "t" }),
    });
    expect(await client.meta()).toEqual({ live: true });
    expect(calls[0]).toMatchObject({ url: `${base}/meta`, method: "GET" });
    expect(calls[0].headers["X-Twinflow-Token"]).toBe("t");
  });

  it("posts the run to live (not live/run) and polls the job until done", async () => {
    const calls = stub({
      [base]: [{ id: "j1", status: "queued" }],
      "/api/workspace/jobs/j1": [
        { id: "j1", status: "running" },
        { id: "j1", status: "completed", result: { verdict: "ok" } },
      ],
    });
    const client = workspaceLiveClient("acme 1", { pollMs: 1 });
    const outcome = await client.run({} as never);
    expect(outcome).toEqual({ ok: true, response: { verdict: "ok" } });
    expect(calls.map((c) => `${c.method} ${c.url}`)).toEqual([
      `POST ${base}`,
      "GET /api/workspace/jobs/j1",
      "GET /api/workspace/jobs/j1",
    ]);
    expect(calls.some((c) => c.url.endsWith("/live/run"))).toBe(false);
  });
});

describe("the run page's live client", () => {
  it("sends the workspace service token", async () => {
    const { liveClient, setServiceToken } = await import("../../workspace/api");
    const calls = stub({
      "/api/workspace/projects/p/live/meta": [{ live: true }],
    });
    setServiceToken("secret");
    try {
      await liveClient("p").meta();
    } finally {
      setServiceToken("");
    }
    expect(calls[0].headers.Authorization).toBe("Bearer secret");
  });
});
