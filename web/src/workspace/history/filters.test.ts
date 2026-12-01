// W8: Run history filters live in the URL; the pick bar and row words.
import { describe, expect, it } from "vitest";
import ws from "../../../../docs/design/workspace-process/example.workspace.json";
import type { RunRow } from "../api";
import { routeHref, readRoute } from "../routes";
import {
  canPick,
  countWords,
  filtersFromParams,
  fromLine,
  needsPolling,
  pickBar,
  setFilter,
  togglePick,
} from "./filters";

const rows = ws.runs as unknown as RunRow[];

describe("filters ↔ query string", () => {
  it("reads only the five filters, and leaves empty ones out", () => {
    const route = readRoute(
      "?page=history&project=acme&request=forecast&as_of=none&whatif=&status=done&x=1",
    );
    expect(filtersFromParams(route.params)).toEqual({
      project: "acme",
      request: "forecast",
      as_of: "none",
      status: "done",
    });
  });

  it("round-trips through the URL", () => {
    const filters = { request: "forecast", whatif: "cfo-covered" };
    const href = routeHref("history", filters);
    expect(href).toBe("?page=history&request=forecast&whatif=cfo-covered");
    expect(filtersFromParams(readRoute(href).params)).toEqual(filters);
  });

  it("setting a filter to Any removes it", () => {
    expect(setFilter({ request: "forecast" }, "request", "")).toEqual({});
    expect(setFilter({}, "as_of", "2026-12-01")).toEqual({
      as_of: "2026-12-01",
    });
  });
});

describe("pick bar", () => {
  it("one run is not enough; two to six compare; past six is too many", () => {
    expect(pickBar(1)).toEqual({
      title: "1 run picked",
      button: "Compare 1 run",
      can: false,
      hint: "Pick one more.",
    });
    expect(pickBar(3)).toEqual({
      title: "3 runs picked",
      button: "Compare 3 runs",
      can: true,
      hint: "",
    });
    expect(pickBar(7)).toMatchObject({
      can: false,
      hint: "Compare shows up to 6 runs.",
    });
  });

  it("ticks only finished runs, in the order ticked", () => {
    expect(canPick(rows[0])).toBe(false); // running
    expect(canPick(rows[6])).toBe(false); // failed
    expect(canPick(rows[3])).toBe(true);
    expect(togglePick(["a"], "b")).toEqual(["a", "b"]);
    expect(togglePick(["a", "b"], "a")).toEqual(["b"]);
  });
});

describe("row words", () => {
  it("says where the run started and with which change", () => {
    expect(fromLine(rows[0])).toBe(
      "From Dec 1 · Two engineers, quotes right 92%",
    );
    expect(fromLine(rows[1])).toBe("A normal month · No change");
  });

  it("counts runs and polls while any runs", () => {
    expect(countWords(9)).toBe("9 runs");
    expect(countWords(1)).toBe("1 run");
    expect(needsPolling(rows)).toBe(true);
    expect(needsPolling(rows.slice(1))).toBe(false);
  });
});
