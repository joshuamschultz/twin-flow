import { readFileSync } from "node:fs";
import { afterEach, describe, expect, it, vi } from "vitest";
import { offlineLiveClient } from "../../src/process/live/api";
import { addMix, emptyMixes } from "../../src/process/live/mixes";
import { workspaceLiveClient } from "../../src/process/live/workspace";

const read = (name: string) =>
  JSON.parse(
    readFileSync(
      new URL(`../../../docs/design/process-report/${name}`, import.meta.url),
      "utf8",
    ),
  );
const META = read("example.live-meta.json");
const RUN = read("example.live-run.json");

type Call = { url: string; method: string; body: unknown; auth: string | null };

/** A fetch that answers from a list of [method, path-suffix, status, body] in order. */
function fakeFetch(answers: [string, string, number, unknown][]) {
  const calls: Call[] = [];
  const queue = [...answers];
  const fn = vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const headers = new Headers(init?.headers);
    calls.push({
      url,
      method,
      body: init?.body ? JSON.parse(String(init.body)) : undefined,
      auth: headers.get("Authorization"),
    });
    const next = queue.shift();
    if (!next) throw new Error(`no answer for ${method} ${url}`);
    expect([method, url.endsWith(next[1])]).toEqual([next[0], true]);
    return new Response(JSON.stringify(next[3]), { status: next[2] });
  });
  vi.stubGlobal("fetch", fn);
  return calls;
}

afterEach(() => vi.unstubAllGlobals());

describe("offline live client", () => {
  it("has no meta, so the page stays static", async () => {
    expect(await offlineLiveClient.meta()).toBeNull();
    expect(await offlineLiveClient.run(RUN.request)).toEqual({
      ok: false,
      issue: null,
    });
  });
});

describe("workspace live client (T-291)", () => {
  it("reads meta from the project's live route", async () => {
    const calls = fakeFetch([
      ["GET", "/api/workspace/projects/acme%20one/live/meta", 200, META],
    ]);
    const client = workspaceLiveClient("acme one", {
      headers: () => ({ Authorization: "Bearer t" }),
    });
    expect(await client.meta()).toEqual(META);
    expect(calls[0].auth).toBe("Bearer t");
  });

  it("meta that is not live, an error status or a network error is null", async () => {
    fakeFetch([["GET", "/live/meta", 200, { live: false }]]);
    expect(await workspaceLiveClient("p").meta()).toBeNull();
    fakeFetch([["GET", "/live/meta", 404, { detail: "no" }]]);
    expect(await workspaceLiveClient("p").meta()).toBeNull();
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new TypeError("offline");
      }),
    );
    expect(await workspaceLiveClient("p").meta()).toBeNull();
  });

  it("posts the mix, polls the job until done, returns the live response", async () => {
    const calls = fakeFetch([
      [
        "POST",
        "/api/workspace/projects/p/live",
        202,
        { id: "j1", status: "queued" },
      ],
      ["GET", "/api/workspace/jobs/j1", 200, { id: "j1", status: "running" }],
      [
        "GET",
        "/api/workspace/jobs/j1",
        200,
        { id: "j1", status: "completed", result: RUN.response },
      ],
    ]);
    const out = await workspaceLiveClient("p", { pollMs: 0 }).run(RUN.request);
    expect(out).toEqual({ ok: true, response: RUN.response });
    expect(calls[0].body).toEqual(RUN.request);
  });

  it("a job that failed returns its error as the issue", async () => {
    fakeFetch([
      ["POST", "/live", 200, { id: "j2", status: "running" }],
      [
        "GET",
        "/jobs/j2",
        200,
        { id: "j2", status: "failed", error: "The run stopped." },
      ],
    ]);
    const out = await workspaceLiveClient("p", { pollMs: 0 }).run(RUN.request);
    expect(out).toEqual({
      ok: false,
      issue: { path: "run", words: "The run stopped." },
    });
  });

  it("a 4xx with issues returns the first issue", async () => {
    fakeFetch([
      [
        "POST",
        "/live",
        422,
        {
          issues: [
            { path: "assign.x", words: "No such step." },
            { path: "y", words: "Later." },
          ],
        },
      ],
    ]);
    const out = await workspaceLiveClient("p").run(RUN.request);
    expect(out).toEqual({
      ok: false,
      issue: { path: "assign.x", words: "No such step." },
    });
  });

  it("a 500 or a network error is issue null", async () => {
    fakeFetch([["POST", "/live", 500, {}]]);
    expect(await workspaceLiveClient("p").run(RUN.request)).toEqual({
      ok: false,
      issue: null,
    });
  });

  it("mixes run through the client they are given", async () => {
    const run = vi.fn(async () => ({
      ok: true as const,
      response: RUN.response,
    }));
    const s = await addMix(emptyMixes(), RUN.request, run);
    expect(run).toHaveBeenCalledWith(RUN.request);
    expect(s.mixes.map((m) => m.scenario.id)).toEqual(["custom-1"]);
  });
});
