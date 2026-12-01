// W5, W17: the run panel's form state → the POST /projects/{id}/runs body (API-NEEDS B.2).
import { describe, expect, it } from "vitest";
import ws from "../../../../docs/design/workspace-process/example.workspace.json";
import type { Project } from "../api";
import {
  aboutWords,
  blockedReason,
  initialForm,
  moveTicked,
  requestBody,
  runCount,
  runEntries,
  settingsLine,
  withRequest,
  type RunForm,
} from "./newRun";

const project = {
  ...ws.project,
  unit: "order",
  units: "orders",
  imported: { ...ws.project.imported, label: "Setup 3" },
  suggested: { runs: 30, seed: 7, horizon_days: 60, seconds_per_run: 1.3 },
} as unknown as Project;
const labels = Object.fromEntries(project.whatifs.map((w) => [w.id, w.label]));
const form = (extra: Partial<RunForm> = {}): RunForm => ({
  ...initialForm(project),
  ...extra,
});

describe("initialForm", () => {
  it("asks for a forecast from the newest numbers with no change ticked", () => {
    const f = initialForm(project);
    expect(f.request).toBe("forecast");
    expect(f.state).toBe("s-2026-12-01");
    expect(f.ticked).toEqual([]);
    expect(f.stack).toBe(false);
    expect(f.settings).toEqual({ runs: 30, seed: 7, horizon_days: 60 });
  });

  it("starts analysis and improve from a normal month", () => {
    expect(withRequest(form(), "analysis", project).state).toBeNull();
    expect(withRequest(form(), "improve", project).state).toBeNull();
    const analysis = withRequest(form(), "analysis", project);
    const back = withRequest(analysis, "forecast", project);
    expect(back.state).toBe("s-2026-12-01");
  });

  it("asks for an analysis when there is no open work to forecast", () => {
    const empty = { ...project, states: [] } as Project;
    expect(initialForm(empty).request).toBe("analysis");
    expect(initialForm(empty).state).toBeNull();
  });
});

describe("requestBody", () => {
  it("1 tick: no change and the one change", () => {
    const body = requestBody(form({ ticked: ["cfo-covered"] }), "k1");
    expect(body).toEqual({
      request: "forecast",
      state: "s-2026-12-01",
      whatifs: [null, "cfo-covered"],
      settings: { runs: 30, seed: 7, horizon_days: 60 },
      request_key: "k1",
    });
  });

  it("no tick is one run with no change; 2 and 3 ticks keep the order shown", () => {
    expect(requestBody(form(), "k").whatifs).toEqual([null]);
    expect(
      requestBody(form({ ticked: ["cfo-covered", "maker-slow"] }), "k").whatifs,
    ).toEqual([null, "cfo-covered", "maker-slow"]);
    expect(
      requestBody(
        form({ ticked: ["two-engineers", "cfo-covered", "maker-slow"] }),
        "k",
      ).whatifs,
    ).toEqual([null, "two-engineers", "cfo-covered", "maker-slow"]);
  });

  it("leaves the look-ahead out unless it is a forecast", () => {
    const body = requestBody(withRequest(form(), "analysis", project), "k");
    expect(body.state).toBeNull();
    expect(body.settings).toEqual({ runs: 30, seed: 7 });
  });

  it("stack on: sends stack, and no change runs next to one stacked run", () => {
    const f = form({ ticked: ["two-engineers", "cfo-covered"], stack: true });
    expect(requestBody(f, "k")).toMatchObject({
      whatifs: [null, "two-engineers", "cfo-covered"],
      stack: true,
    });
    expect(runCount(f)).toBe(2);
    expect(runEntries(f, labels)).toEqual([
      "No change",
      "Two engineers, not three + The bookkeeper covers the CFO",
    ]);
  });

  it("stack on with one or no tick is the same as off", () => {
    const one = form({ ticked: ["cfo-covered"], stack: true });
    expect(requestBody(one, "k").stack).toBeUndefined();
    expect(runCount(one)).toBe(2);
  });
});

describe("run count and words", () => {
  it("counts one run per tick plus no change", () => {
    expect(runCount(form())).toBe(1);
    expect(runCount(form({ ticked: ["a", "b"] }))).toBe(3);
    expect(runEntries(form({ ticked: ["cfo-covered"] }), labels)).toEqual([
      "No change",
      "The bookkeeper covers the CFO",
    ]);
  });

  it("says about how long, runs going side by side", () => {
    expect(aboutWords(form({ ticked: ["a", "b"] }), project)).toBe(
      "About 40 seconds. You can leave this page.",
    );
    expect(
      aboutWords(
        form({ settings: { runs: 200, seed: 7, horizon_days: 60 } }),
        project,
      ),
    ).toBe("About 4 minutes. You can leave this page.");
    expect(
      aboutWords(
        form({ settings: { runs: 2, seed: 7, horizon_days: 60 } }),
        project,
      ),
    ).toBe("About 10 seconds. You can leave this page.");
  });

  it("puts the settings on one line", () => {
    expect(settingsLine(form())).toBe(
      "30 test runs · 60 working days · seed 7",
    );
    expect(settingsLine(withRequest(form(), "analysis", project))).toBe(
      "30 test runs · seed 7",
    );
  });
});

describe("blockedReason", () => {
  it("blocks a forecast with no numbers to start from", () => {
    expect(blockedReason(form({ state: null }), project)).toBe(
      "A forecast needs open orders. Pick the numbers to start from.",
    );
    expect(blockedReason(form(), project)).toBeNull();
    expect(
      blockedReason(withRequest(form(), "analysis", project), project),
    ).toBeNull();
  });

  it("blocks a project that is not imported, and bad settings", () => {
    expect(
      blockedReason(form(), { ...project, imported: null } as Project),
    ).toBe("Import the project first.");
    expect(
      blockedReason(
        form({ settings: { runs: 0, seed: 7, horizon_days: 60 } }),
        project,
      ),
    ).toBe("Pick from 1 to 200 test runs.");
    expect(
      blockedReason(
        form({ settings: { runs: 30, seed: -1, horizon_days: 60 } }),
        project,
      ),
    ).toBe("The seed must be a whole number from 0 up.");
  });
});

describe("moveTicked (stack order)", () => {
  it("swaps a ticked change with the next ticked one; unticked rows stay put", () => {
    const order = ["a", "b", "c", "d"];
    expect(moveTicked(order, ["a", "c"], "c", -1)).toEqual([
      "c",
      "b",
      "a",
      "d",
    ]);
    expect(moveTicked(order, ["a", "c"], "a", 1)).toEqual(["c", "b", "a", "d"]);
    expect(moveTicked(order, ["a", "c"], "a", -1)).toEqual(order);
    expect(moveTicked(order, ["a", "c"], "c", 1)).toEqual(order);
  });
});
