import { afterEach, describe, expect, it, vi } from "vitest";
import { workspaceApi } from "../../src/workspace/api";

type Call = { url: string; init: RequestInit };

function stubFetch(body: unknown, headers: Record<string, string> = {}) {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init: RequestInit = {}) => {
      calls.push({ url, init });
      return new Response(JSON.stringify(body), {
        status: 200,
        headers: { "Content-Type": "application/json", ...headers },
      });
    }),
  );
  return calls;
}

afterEach(() => vi.unstubAllGlobals());

describe("project endpoints (T-305)", () => {
  it("uploads files with their relative paths as one multipart form", async () => {
    const calls = stubFetch({ id: "p1", files: [] });
    await workspaceApi.createProject(
      [
        { path: "acme/twin.yaml", file: new Blob(["canvas: process.json"]) },
        { path: "acme/data/labor.csv", file: new Blob(["id\nA\n"]) },
      ],
      "Acme",
    );
    const { url, init } = calls[0];
    expect(url).toBe("/api/workspace/projects");
    expect(init.method).toBe("POST");
    const form = init.body as FormData;
    expect(form.getAll("paths")).toEqual([
      "acme/twin.yaml",
      "acme/data/labor.csv",
    ]);
    expect(form.getAll("files")).toHaveLength(2);
    expect(form.get("name")).toBe("Acme");
    // The browser sets the multipart boundary; the client must not.
    expect(new Headers(init.headers).has("Content-Type")).toBe(false);
  });

  it("uploads a zip as the archive field", async () => {
    const calls = stubFetch({ id: "p1", files: [] });
    await workspaceApi.uploadProjectZip(new Blob(["PK"]), "Zipped");
    const form = calls[0].init.body as FormData;
    expect(form.get("archive")).toBeInstanceOf(Blob);
    expect(form.get("name")).toBe("Zipped");
  });

  it("puts, deletes, and imports by project id and encoded path", async () => {
    const calls = stubFetch({ id: "p1", files: [] });
    await workspaceApi.putProjectFile("p1", "data/open jobs.csv", "id\n");
    await workspaceApi.deleteProjectFile("p1", "data/old.csv");
    await workspaceApi.importProject("p1", { file: "plant.twin.yaml" });
    await workspaceApi.projects();
    await workspaceApi.project("p1");
    expect(calls.map((c) => [c.init.method ?? "GET", c.url])).toEqual([
      ["PUT", "/api/workspace/projects/p1/files/data/open%20jobs.csv"],
      ["DELETE", "/api/workspace/projects/p1/files/data/old.csv"],
      ["POST", "/api/workspace/projects/p1/import"],
      ["GET", "/api/workspace/projects"],
      ["GET", "/api/workspace/projects/p1"],
    ]);
    expect(calls[0].init.body).toBe("id\n");
    expect(JSON.parse(String(calls[2].init.body))).toEqual({
      file: "plant.twin.yaml",
    });
  });
});

describe("run history and compare (T-307)", () => {
  it("sends filters as query parameters and reads the next cursor", async () => {
    const calls = stubFetch([{ id: "j1" }], { "X-Next-Cursor": "41" });
    const page = await workspaceApi.jobHistory({
      project: "p1",
      request: "forecast",
      limit: 50,
      cursor: "90",
    });
    expect(calls[0].url).toBe(
      "/api/workspace/jobs?project=p1&request=forecast&limit=50&cursor=90",
    );
    expect(page).toEqual({ jobs: [{ id: "j1" }], nextCursor: "41" });
  });

  it("returns a null cursor on the last page", async () => {
    stubFetch([]);
    expect((await workspaceApi.jobHistory()).nextCursor).toBeNull();
  });

  it("compares one baseline with many candidates", async () => {
    const calls = stubFetch({ baseline_id: "a", candidates: [] });
    await workspaceApi.compareMany("a", ["b", "c"]);
    expect(calls[0].url).toBe("/api/workspace/compare");
    expect(JSON.parse(String(calls[0].init.body))).toEqual({
      baseline: "a",
      candidates: ["b", "c"],
    });
  });
});
