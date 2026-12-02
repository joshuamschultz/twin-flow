// W2: the typed clients of API-NEEDS B, against a mocked fetch that serves the examples.
import { afterEach, describe, expect, it, vi } from "vitest";
import ws from "../../../docs/design/workspace-process/example.workspace.json";
import {
  ApiError,
  clientsApi,
  compare,
  projectsApi,
  runsApi,
  type Compare,
  type Project,
  type ProjectRow,
  type RunRow,
  type SetupModel,
} from "./api";

type Call = { url: string; method: string; body: unknown; headers: Headers };

function serve(
  body: unknown,
  init: { status?: number; headers?: Record<string, string> } = {},
) {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, request: RequestInit = {}) => {
      calls.push({
        url,
        method: request.method ?? "GET",
        body: request.body,
        headers: new Headers(request.headers),
      });
      return new Response(JSON.stringify(body), {
        status: init.status ?? 200,
        headers: { "Content-Type": "application/json", ...init.headers },
      });
    }),
  );
  return calls;
}
const json = (call: Call) => JSON.parse(String(call.body));

afterEach(() => vi.unstubAllGlobals());

describe("projectsApi (B.1)", () => {
  it("lists and gets projects as the example gives them", async () => {
    let calls = serve(ws.projects);
    const rows: ProjectRow[] = await projectsApi.list();
    expect(rows[0].label).toBe("Acme · Blanket orders");
    expect(calls[0].url).toBe("/api/workspace/projects");
    calls = serve(ws.project);
    const project: Project = await projectsApi.get("acme-blanket-orders");
    expect(project.issues[0].row).toBe(7);
    expect(project.files.map((f) => f.kind)).toContain("whatif");
    expect(calls[0].url).toBe("/api/workspace/projects/acme-blanket-orders");
  });

  it("uploads files with relative paths, or one zip", async () => {
    const calls = serve(ws.project);
    await projectsApi.upload(
      [
        { path: "acme/twin.yaml", file: new Blob(["a"]) },
        { path: "acme/data/labor.csv", file: new Blob(["b"]) },
      ],
      "Acme",
    );
    await projectsApi.uploadZip(new Blob(["PK"]), "Zipped");
    const form = calls[0].body as FormData;
    expect(calls[0].method).toBe("POST");
    expect(form.getAll("paths")).toEqual([
      "acme/twin.yaml",
      "acme/data/labor.csv",
    ]);
    expect(form.getAll("files")).toHaveLength(2);
    expect(calls[0].headers.has("Content-Type")).toBe(false);
    expect((calls[1].body as FormData).get("archive")).toBeInstanceOf(Blob);
  });

  it("puts, deletes, previews, imports and downloads by encoded path", async () => {
    const calls = serve(ws.project);
    await projectsApi.putFile("p1", "data/open jobs.csv", "id\n");
    await projectsApi.deleteFile("p1", "data/old.csv");
    await projectsApi.preview("p1", "data/labor.csv");
    await projectsApi.import("p1");
    expect(calls.map((c) => [c.method, c.url])).toEqual([
      ["PUT", "/api/workspace/projects/p1/files/data/open%20jobs.csv"],
      ["DELETE", "/api/workspace/projects/p1/files/data/old.csv"],
      ["GET", "/api/workspace/projects/p1/files/data/labor.csv?preview=20"],
      ["POST", "/api/workspace/projects/p1/import"],
    ]);
    expect(projectsApi.downloadUrl("p 1")).toBe(
      "/api/workspace/projects/p%201/download",
    );
  });

  it("an import with things to fix throws the issues (409)", async () => {
    serve(
      { detail: "Fix 2 things first.", issues: ws.project.issues },
      { status: 409 },
    );
    const error = await projectsApi.import("p1").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(409);
    expect((error as ApiError).issues).toHaveLength(3);
    expect((error as ApiError).message).toBe("Fix 2 things first.");
  });

  it("makes what-ifs and asks for conflicts", async () => {
    const calls = serve(ws.project.whatifs[0]);
    const made = await projectsApi.createWhatIf("p1", {
      label: "Two engineers",
      changes: [{ path: "lanes[engineer].people", value: 2 }],
      save: true,
    });
    expect(made.id).toBe("cfo-covered");
    await projectsApi.whatIfConflicts("p1", ["a", "b"]);
    expect(calls[1].url).toBe("/api/workspace/projects/p1/whatifs/conflicts");
    expect(json(calls[1])).toEqual({ whatifs: ["a", "b"] });
  });

  it("reads and writes the setup (B.6)", async () => {
    const calls = serve(ws.setup);
    const model: SetupModel = await projectsApi.setup.get("p1");
    expect(model.next_label).toBe(ws.setup.next_label);
    await projectsApi.setup.putDraft("p1", {
      changes: [{ path: "x", value: 3 }],
    });
    await projectsApi.setup.deleteDraft("p1");
    await projectsApi.setup.save("p1", { based_on: "c3", note: "n" });
    await projectsApi.setup.versions("p1");
    await projectsApi.setup.diff("p1", "c3", "c2");
    await projectsApi.setup.draftFrom("p1", "c2");
    expect(calls.map((c) => [c.method, c.url])).toEqual([
      ["GET", "/api/workspace/projects/p1/setup"],
      ["PUT", "/api/workspace/projects/p1/setup/draft"],
      ["DELETE", "/api/workspace/projects/p1/setup/draft"],
      ["POST", "/api/workspace/projects/p1/setup/save"],
      ["GET", "/api/workspace/projects/p1/setup/versions"],
      ["GET", "/api/workspace/projects/p1/setup/versions/c3/diff?against=c2"],
      ["POST", "/api/workspace/projects/p1/setup/draft/from/c2"],
    ]);
  });

  it("calls the live builder of one project", async () => {
    const calls = serve({ live: true, max_runs: 5, typical_seconds: 2 });
    await projectsApi.liveMeta("p1");
    await projectsApi.liveRun("p1", { label: "x" } as never);
    expect(calls.map((c) => [c.method, c.url])).toEqual([
      ["GET", "/api/workspace/projects/p1/live/meta"],
      ["POST", "/api/workspace/projects/p1/live"],
    ]);
  });
});

describe("runsApi (B.2, B.3, B.5)", () => {
  it("submits runs for a project", async () => {
    const calls = serve({ group: "g1", jobs: ws.runs.slice(0, 2) });
    const made = await runsApi.submit("p1", {
      request: "forecast",
      state: "s-2026-12-01",
      whatifs: [null, "cfo-covered"],
      settings: { runs: 30, seed: 7 },
      request_key: "k1",
    });
    expect(made.jobs).toHaveLength(2);
    expect(calls[0].url).toBe("/api/workspace/projects/p1/runs");
    expect(json(calls[0]).whatifs).toEqual([null, "cfo-covered"]);
  });

  it("lists runs with filters and a cursor, newest first", async () => {
    const calls = serve(ws.runs, { headers: { "X-Next-Cursor": "r-0100" } });
    const page = await runsApi.list({
      project: "p1",
      request: "forecast",
      as_of: "none",
      status: "",
      before: "r-0120",
      limit: 50,
    });
    const rows: RunRow[] = page.rows;
    expect(rows[0].id).toBe("r-0117");
    expect(page.next).toBe("r-0100");
    expect(calls[0].url).toBe(
      "/api/workspace/jobs?project=p1&request=forecast&as_of=none&before=r-0120&limit=50",
    );
  });

  it("reads facets, one job, cancels and exports", async () => {
    const calls = serve({ projects: [], as_of: [null], whatifs: [] });
    await runsApi.facets("p1");
    await runsApi.get("r 1");
    await runsApi.cancel("r1");
    expect(calls.map((c) => [c.method, c.url])).toEqual([
      ["GET", "/api/workspace/jobs/facets?project=p1"],
      ["GET", "/api/workspace/jobs/r%201"],
      ["POST", "/api/workspace/jobs/r1/cancel"],
    ]);
    expect(runsApi.exportUrl("r1")).toBe("/api/workspace/jobs/r1/export");
  });
});

describe("the service's words, normalized to API-NEEDS B", () => {
  const job = (extra: object) => ({
    id: "j1",
    status: "completed",
    reps: 30,
    seed: 7,
    progress: null,
    ...extra,
  });

  it("maps completed and canceled to done and cancelled in every reply", async () => {
    serve([
      job({}),
      job({ id: "j2", status: "canceled" }),
      job({ id: "j3", status: "cancel_requested" }),
      job({ id: "j4", status: "interrupted" }),
    ]);
    const { rows } = await runsApi.list();
    expect(rows.map((r) => r.status)).toEqual([
      "done",
      "cancelled",
      "cancelled",
      "failed",
    ]);
    serve({ group: "g", jobs: [job({ status: "queued" })] });
    const made = await runsApi.submit("p1", {
      request: "analysis",
      state: null,
      whatifs: [null],
      settings: { runs: 30, seed: 7 },
      request_key: "k",
    });
    expect(made.jobs[0].status).toBe("queued");
    serve(job({ status: "canceled" }));
    expect((await runsApi.get("j1")).status).toBe("cancelled");
    expect((await runsApi.cancel("j1")).status).toBe("cancelled");
    serve({
      ...ws.compare,
      runs: [{ ...ws.compare.runs[0], status: "completed" }],
    });
    expect((await compare({ ids: ["a", "b"] })).runs[0].status).toBe("done");
  });

  it("gives progress as a share in a row and as done/of in one job", async () => {
    const detail = { done: 12, of: 30, eta_seconds: 9 };
    serve([job({ status: "running", progress: 0.4 })]);
    expect((await runsApi.list()).rows[0].progress).toBe(0.4);
    serve([job({ status: "running", progress: detail })]);
    expect((await runsApi.list()).rows[0].progress).toBe(0.4);
    serve(job({ status: "running", progress: 0.4, reps: 30 }));
    expect((await runsApi.get("j1")).progress).toEqual({
      done: 12,
      of: 30,
      eta_seconds: null,
    });
    serve({ group: "g", jobs: [job({ status: "running", progress: detail })] });
    const made = await runsApi.submit("p1", {
      request: "analysis",
      state: null,
      whatifs: [null],
      settings: { runs: 30, seed: 7 },
      request_key: "k",
    });
    expect(made.jobs[0].progress).toEqual(detail);
  });

  it("fills runs from reps and sends status filters in the service's words", async () => {
    const calls = serve([job({})]);
    const { rows } = await runsApi.list({ status: "done" });
    expect(rows[0].runs).toBe(30);
    await runsApi.list({ status: "cancelled" });
    expect(calls.map((c) => c.url)).toEqual([
      "/api/workspace/jobs?status=completed",
      "/api/workspace/jobs?status=canceled",
    ]);
  });

  it("a run group too big for the job limit throws the plain sentence (409)", async () => {
    serve(
      { detail: "Too many runs are waiting. Start fewer at once." },
      { status: 409 },
    );
    const error = await runsApi
      .submit("p1", {
        request: "analysis",
        state: null,
        whatifs: [null],
        settings: { runs: 30, seed: 7 },
        request_key: "k",
      })
      .catch((e: unknown) => e);
    expect((error as ApiError).status).toBe(409);
    expect((error as ApiError).message).toBe(
      "Too many runs are waiting. Start fewer at once.",
    );
  });
});

describe("compare (B.4)", () => {
  it("posts N ids and a baseline", async () => {
    const calls = serve(ws.compare);
    const result: Compare = await compare({
      ids: ws.compare.runs.map((r) => r.id),
      baseline: ws.compare.baseline,
    });
    expect(result.metrics).toHaveLength(6);
    expect(calls[0].url).toBe("/api/workspace/compare");
    expect(json(calls[0]).baseline).toBe(ws.compare.baseline);
  });
});

describe("clientsApi (B.7)", () => {
  it("lists clients, reads a portfolio, refreshes", async () => {
    const calls = serve([{ id: "acme", label: "Acme", projects: 7 }]);
    const clients = await clientsApi.list();
    expect(clients[0].projects).toBe(7);
    await clientsApi.portfolio("acme");
    await clientsApi.refresh("acme", "stale");
    expect(calls.map((c) => [c.method, c.url])).toEqual([
      ["GET", "/api/workspace/clients"],
      ["GET", "/api/workspace/clients/acme/portfolio"],
      ["POST", "/api/workspace/clients/acme/refresh"],
    ]);
    expect(json(calls[2])).toEqual({ only: "stale" });
    expect(clientsApi.exportUrl("acme")).toBe(
      "/api/workspace/clients/acme/portfolio/export",
    );
  });
});
