import { readFileSync } from "node:fs";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  addMix,
  addSweep,
  changedFrom,
  emptyMixes,
  MAX_MIXES,
  removeMix,
} from "../../src/process/live/mixes";

const RUN = JSON.parse(
  readFileSync(
    new URL(
      "../../../docs/design/process-report/example.live-run.json",
      import.meta.url,
    ),
    "utf8",
  ),
);
const reply = (status: number, body: unknown) =>
  vi.fn(async () => new Response(JSON.stringify(body), { status }));

afterEach(() => vi.unstubAllGlobals());

describe("live mixes", () => {
  it("a run adds the mix, its break-even rows and keeps the request", async () => {
    vi.stubGlobal("fetch", reply(200, RUN.response));
    const s = await addMix(emptyMixes(), RUN.request);
    expect(s.mixes.map((m) => m.scenario.id)).toEqual(["custom-1"]);
    expect(s.breakEven.every((b) => b.scenario === "custom-1")).toBe(true);
    expect(s.mixes[0].twinYaml).toContain("my-mix-1");
    expect(s.error).toBeNull();
  });
  it("a 422 keeps state and returns the first issue", async () => {
    vi.stubGlobal(
      "fetch",
      reply(422, {
        issues: [
          { path: "x", words: "No." },
          { path: "y", words: "Later." },
        ],
      }),
    );
    const before = emptyMixes();
    const s = await addMix(before, RUN.request);
    expect(s.mixes).toEqual([]);
    expect(s.error).toEqual({ path: "x", words: "No." });
  });
  it("a network error keeps state and says network", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new Error("down");
      }),
    );
    const s = await addMix(emptyMixes(), RUN.request);
    expect(s.error).toBe("network");
  });
  it("keeps at most five mixes", async () => {
    vi.stubGlobal("fetch", reply(200, RUN.response));
    let s = emptyMixes();
    s.mixes = Array.from({ length: MAX_MIXES }, (_, i) => ({
      ...s.mixes[0],
      scenario: { ...RUN.response.scenario, id: `c${i}` },
    })) as never;
    s = await addMix(s, RUN.request);
    expect(s.mixes.length).toBe(MAX_MIXES);
    expect(s.error).not.toBeNull();
  });
  it("a volume test adds the sweep under the mix id; remove drops everything", async () => {
    vi.stubGlobal("fetch", reply(200, RUN.response));
    let s = await addMix(emptyMixes(), RUN.request);
    const sweep = { scenario: "custom-9", points: [], breaks: [] };
    vi.stubGlobal(
      "fetch",
      reply(200, { ...RUN.response, volume_sweep: sweep }),
    );
    s = await addSweep(s, "custom-1");
    expect(s.sweeps.map((x) => x.scenario)).toEqual(["custom-1"]);
    s = removeMix(s, "custom-1");
    expect(s.mixes.length + s.breakEven.length + s.sweeps.length).toBe(0);
  });
  it("changedFrom sends only the steps that differ from the start option", () => {
    expect(changedFrom({ a: "x", b: "y" }, { a: "x", b: "z" })).toEqual({
      b: "z",
    });
  });
});
