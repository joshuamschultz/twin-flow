// W7: the RunProgress card's words, from the polled jobs of one run group.
import { describe, expect, it } from "vitest";
import type { RunJob } from "../api";
import { etaWords, progressCard } from "./progress";

const job = (id: string, extra: Partial<RunJob>): RunJob =>
  ({
    id,
    status: "queued",
    whatif: null,
    request: "forecast",
    progress: { done: 0, of: 30, eta_seconds: null },
    problem: null,
    ...extra,
  }) as RunJob;

describe("progressCard", () => {
  it("names the run going now, its bar, and a row per run", () => {
    const card = progressCard([
      job("a", { status: "done" }),
      job("b", {
        status: "running",
        whatif: { id: "cfo", label: "The bookkeeper covers the CFO" },
        progress: { done: 18, of: 30, eta_seconds: 14 },
      }),
      job("c", { whatif: { id: "x", label: "Two engineers" } }),
    ]);
    expect(card.title).toBe("Running 2 of 3");
    expect(card.current).toEqual({
      label: "The bookkeeper covers the CFO",
      percent: 60,
      line: "18 of 30 test runs · about 15 seconds left",
    });
    expect(card.rows.map((r) => [r.label, r.state])).toEqual([
      ["No change", "done"],
      ["The bookkeeper covers the CFO", "running"],
      ["Two engineers", "waiting"],
    ]);
    expect(card.finished).toBe(false);
  });

  it("when all are done, offers the no-change result and compare", () => {
    const card = progressCard([
      job("a", { status: "done" }),
      job("b", { status: "done" }),
    ]);
    expect(card.title).toBe("All 2 runs done");
    expect(card.finished).toBe(true);
    expect(card.open).toEqual({ id: "a", words: "Open the forecast" });
    expect(card.compare).toEqual({ ids: ["a", "b"], words: "Compare all 2" });
  });

  it("a failed run shows its first problem; compare needs two done", () => {
    const card = progressCard([
      job("a", { status: "done", request: "analysis" }),
      job("b", {
        status: "failed",
        problem: {
          words: "Row 7 names a step that is not there.",
          fix: "Fix it.",
        },
      }),
    ]);
    expect(card.title).toBe("1 of 2 runs done");
    expect(card.rows[1]).toMatchObject({
      state: "failed",
      words: "Row 7 names a step that is not there.",
      fix: "Fix it.",
    });
    expect(card.open?.words).toBe("Open the analysis");
    expect(card.compare).toBeNull();
  });

  it("says waiting before anything starts", () => {
    expect(progressCard([job("a", {})]).title).toBe("Waiting to start");
  });
});

describe("etaWords", () => {
  it("rounds the time left", () => {
    expect(etaWords(null)).toBe("");
    expect(etaWords(3)).toBe("about 5 seconds left");
    expect(etaWords(14)).toBe("about 15 seconds left");
    expect(etaWords(130)).toBe("about 2 minutes left");
    expect(etaWords(70)).toBe("about 1 minute left");
  });
});
