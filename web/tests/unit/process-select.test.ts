import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { spreadLabels, niceDomain } from "../../src/process/layout";
import {
  defaultSelected,
  helperScenarioIds,
  movedSteps,
  pick,
  rankByMoney,
  resolveSelected,
  today,
  visibleOptions,
} from "../../src/process/select";
import type { ProcessResults } from "../../src/process/types";

const EXAMPLE = new URL(
  "../../../docs/design/process-report/example.process-results.json",
  import.meta.url,
);
const model = (): ProcessResults =>
  JSON.parse(readFileSync(EXAMPLE, "utf8")) as ProcessResults;

describe("process selectors", () => {
  it("finds today and the pick", () => {
    const m = model();
    expect(today(m).id).toBe("today");
    expect(pick(m)?.id).toBe("L1");
    expect(defaultSelected(m)).toBe("L1");
  });
  it("ranks options by money a month, without today", () => {
    const ids = rankByMoney(model().scenarios).map((s) => s.id);
    expect(ids).not.toContain("today");
    expect(ids.length).toBe(4);
  });
  it("an unknown or today id in the URL falls back to the pick", () => {
    const m = model();
    expect(resolveSelected(m, m.scenarios, "nope")).toBe("L1");
    expect(resolveSelected(m, m.scenarios, "today")).toBe("L1");
    expect(resolveSelected(m, m.scenarios, "overseas-paperwork")).toBe(
      "overseas-paperwork",
    );
  });
  it("with no pick the best money option is selected", () => {
    const m = model();
    m.verdict.scenario = null;
    expect(defaultSelected(m)).toBe(rankByMoney(m.scenarios)[0].id);
  });
  it("lists moved steps and helper options", () => {
    const m = model();
    const t = today(m);
    expect(movedSteps(t, t)).toEqual([]);
    expect(helperScenarioIds(m.break_even, m.scenarios)).not.toContain("L1");
  });
  it("folds keep the named options", () => {
    const opts = Array.from({ length: 10 }, (_, i) => ({ id: `o${i}` }));
    const shown = visibleOptions(opts, ["o9", "o7"], 4).map((o) => o.id);
    expect(shown).toEqual(["o0", "o1", "o7", "o9"]);
  });
});

describe("layout", () => {
  for (const n of [2, 5, 8, 15]) {
    it(`spreadLabels never overlaps ${n} labels`, () => {
      const ys = Array.from({ length: n }, (_, i) => 100 + (i % 3));
      const out = spreadLabels(ys, 30, 20, 20 + 30 * n);
      const sorted = [...out].sort((a, b) => a - b);
      for (let i = 1; i < sorted.length; i++)
        expect(sorted[i] - sorted[i - 1]).toBeGreaterThanOrEqual(30 - 1e-9);
    });
  }
  it("niceDomain covers the range with round ticks", () => {
    const d = niceDomain(512, 683, 4);
    expect(d.lo).toBeLessThanOrEqual(512);
    expect(d.hi).toBeGreaterThanOrEqual(683);
    expect(d.ticks.every((t) => t % 50 === 0)).toBe(true);
  });
});
