// W9: compare pills in words. Value minus the compare-with value, worded by unit and
// by which way is better (API-NEEDS B.4).
import { describe, expect, it } from "vitest";
import ws from "../../../../docs/design/workspace-process/example.workspace.json";
import type { Compare } from "../api";
import { barRows, cellValue, deltaPill, flaggedRuns } from "./deltas";

const c = ws.compare as unknown as Compare;
const metric = (id: string) => c.metrics.find((m) => m.id === id)!;
const pill = (id: string, run: string, base = "r-0112") =>
  deltaPill(metric(id), run, base);
type M = Compare["metrics"][number];
const m = (extra: Partial<M>): M =>
  ({ id: "x", label: "X", better: "lower", chart: false, ...extra }) as M;

describe("deltaPill: the word table", () => {
  it("counts: more and fewer, better by direction", () => {
    expect(pill("on_time_count", "r-0113")).toEqual({
      words: "1 more",
      tone: "g",
    });
    expect(pill("on_time_count", "r-0114")).toEqual({
      words: "2 fewer",
      tone: "l",
    });
    expect(pill("likely_late", "r-0113")).toEqual({
      words: "1 fewer",
      tone: "g",
    });
    expect(pill("likely_late", "r-0114")).toEqual({
      words: "2 more",
      tone: "l",
    });
  });

  it("same is grey", () => {
    expect(pill("on_time_count", "r-0109")).toEqual({
      words: "same",
      tone: "n",
    });
    expect(pill("clears_days", "r-0113")).toEqual({ words: "same", tone: "n" });
  });

  it("dates: days sooner or later, one day singular", () => {
    expect(pill("clears_days", "r-0114")).toEqual({
      words: "6 days later",
      tone: "l",
    });
    expect(pill("clears_days", "r-0109")).toEqual({
      words: "3 days sooner",
      tone: "g",
    });
    expect(pill("clears_days_p90", "r-0113")).toEqual({
      words: "1 day sooner",
      tone: "g",
    });
  });

  it("weeks: less and more, rounded to one place", () => {
    expect(pill("busiest_weeks", "r-0113")).toEqual({
      words: "1.2 weeks less",
      tone: "g",
    });
    expect(pill("busiest_weeks", "r-0109")).toEqual({
      words: "0.8 weeks less",
      tone: "g",
    });
    const one = m({ unit: "weeks", values: { a: 2, b: 3 } });
    expect(deltaPill(one, "b", "a")).toEqual({
      words: "1 week more",
      tone: "l",
    });
  });

  it("dollars, days and shares", () => {
    const cost = m({ unit: "dollars", values: { a: 650, b: 540.4 } });
    expect(deltaPill(cost, "b", "a")).toEqual({
      words: "$110 less",
      tone: "g",
    });
    const days = m({ unit: "days", values: { a: 59, b: 60 } });
    expect(deltaPill(days, "b", "a")).toEqual({
      words: "1 day more",
      tone: "l",
    });
    const share = m({
      unit: "share",
      better: "lower",
      values: { a: 0.05, b: 0.12 },
    });
    expect(deltaPill(share, "b", "a")).toEqual({
      words: "7 points more",
      tone: "l",
    });
    const month = m({
      unit: "count",
      better: "higher",
      values: { a: 3, b: 4 },
    });
    expect(deltaPill(month, "b", "a")).toEqual({ words: "1 more", tone: "g" });
  });

  it("no pill on the compare-with run, or when a value is missing", () => {
    expect(pill("on_time_count", "r-0112")).toBeNull();
    expect(pill("cost_per_job", "r-0113")).toBeNull();
  });

  it("a different compare-with run changes every pill", () => {
    expect(pill("on_time_count", "r-0112", "r-0113")).toEqual({
      words: "1 fewer",
      tone: "l",
    });
  });
});

describe("cellValue", () => {
  it("shows the value with its unit words", () => {
    expect(cellValue(metric("on_time_count"), "r-0113")).toEqual({
      big: "8",
      small: "of 9",
    });
    expect(cellValue(metric("clears_days"), "r-0114")).toEqual({
      big: "Feb 17",
      small: "",
    });
    expect(cellValue(metric("busiest_weeks"), "r-0113")).toEqual({
      big: "1.2",
      small: "weeks · Engineers",
    });
    expect(cellValue(metric("cost_per_job"), "r-0113")).toBeNull();
    expect(cellValue(m({ unit: "dollars", values: { a: 650 } }), "a")).toEqual({
      big: "$650",
      small: "",
    });
    expect(cellValue(m({ unit: "share", values: { a: 0.05 } }), "a")).toEqual({
      big: "5%",
      small: "",
    });
  });
});

describe("barRows and flags", () => {
  it("puts every run on one scale, with the compare-with line", () => {
    const bars = barRows(metric("likely_late"), c.runs, "r-0112");
    expect(bars.line).toBe(50);
    expect(bars.rows.map((r) => [r.width, r.tone])).toEqual([
      [50, "base"],
      [25, "good"],
      [100, "bad"],
      [25, "good"],
    ]);
    const on = barRows(metric("on_time_count"), c.runs, "r-0112");
    expect(on.rows.map((r) => r.tone)).toEqual(["base", "good", "bad", "same"]);
    expect(barRows(metric("clears_days"), c.runs, "r-0112").rows[2].value).toBe(
      "Feb 17",
    );
  });

  it("flags every run named in a mismatch", () => {
    expect(flaggedRuns(c)).toEqual(new Set(["r-0109"]));
  });
});
