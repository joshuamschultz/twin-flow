import { describe, expect, it } from "vitest";
import ws from "../../../../docs/design/workspace-process/example.workspace.json";
import type { Field, Issue } from "../api";
import {
  cardState,
  fieldState,
  fileRows,
  firstParseLine,
  normalizeSetup,
  saveState,
  usedBy,
} from "./model";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
const EXAMPLE = (ws as any).setup;

const field = (extra: Partial<Field> = {}): Field => ({
  path: "lanes[setter].people",
  label: "People",
  value: 3,
  unit: "people",
  ...extra,
});

describe("fieldState: how a field looks", () => {
  it.each([
    [{}, "plain"],
    [{ was: 2 }, "changed"],
    [{ problem: "Too many." }, "problem"],
    [{ was: 2, problem: "Too many." }, "problem"],
    [{ locked: true }, "locked"],
    [{ locked: true, was: 2 }, "locked"],
  ] as const)("%j is %s", (extra, state) => {
    expect(fieldState(field(extra))).toBe(state);
  });

  it("a card with a problem is broken, a card with a change is touched", () => {
    expect(cardState([field(), field({ was: 2 })])).toBe("touched");
    expect(cardState([field({ was: 2 }), field({ problem: "x" })])).toBe(
      "broken",
    );
    expect(cardState([field()])).toBe("");
    // a table replace changes a locked field: the card still shows the change
    expect(cardState([field({ locked: true, was: 1 })])).toBe("touched");
  });
});

describe("usedBy", () => {
  it("says what the card does", () => {
    expect(usedBy("3 steps")).toBe("Does 3 steps");
    expect(usedBy("Does 1 step")).toBe("Does 1 step");
  });
});

describe("normalizeSetup: the example and the service give one shape", () => {
  const model = normalizeSetup(EXAMPLE);

  it("turns plain choice words into choices", () => {
    const review = model.groups[2].items[0].fields.find(
      (f) => f.path === "resources[order_agent].review",
    )!;
    expect(review.choices?.[1]).toEqual({
      id: "A person approves each one",
      label: "A person approves each one",
    });
  });

  it("gives a choice field with no choices the roles to pick from", () => {
    const lane = model.groups[2].items[0].fields.find(
      (f) => f.path === "resources[order_agent].review_lane",
    )!;
    expect(lane.choices?.map((c) => c.label)).toEqual([
      "Coiler setters",
      "Furnace operator",
      "Order desk",
    ]);
  });

  it("gives each group the kinds it can add", () => {
    expect(model.groups.map((g) => g.can_add)).toEqual([
      ["staff"],
      ["machine"],
      ["agent", "outsourced", "overseas", "system"],
    ]);
  });

  it("reads the step share as a number and gives each step who it can use", () => {
    expect(model.steps[0].fpy).toBe(0.96);
    expect(model.steps[0].can_use.map((c) => c.label)).toContain("Order agent");
  });

  it("turns the example's marked lines into files with marks", () => {
    expect(model.files[0].path).toBe("twin.yaml");
    const lines = model.files[0].text.split("\n");
    expect(lines[5]).toContain("people: 3");
    expect(lines).toHaveLength(17);
    expect(model.files[0].marks).toContainEqual({
      line: 5,
      sign: "-",
      text: "  setter:           {kind: staff, rate: 34, people: 2, hours_per_week: 40, available: 1.0, assumed: true}",
    });
    expect(model.files[0].marks).toContainEqual({ line: 6, sign: "+" });
    expect(model.files[0].marks).toContainEqual({ line: 7, sign: "!" });
  });

  it("keeps a service model as it is", () => {
    const service = { ...model, has_draft: true, parse_ok: false };
    expect(normalizeSetup(service)).toEqual(service);
  });
});

describe("fileRows: marks → the rows of the marked view", () => {
  const issue = (line: number, level: Issue["level"] = "problem"): Issue => ({
    level,
    group: "Furnace operator",
    file: "twin.yaml",
    line,
    path: "",
    words: "The share of the week must be between 0% and 100%.",
    fix: "",
  });

  it("puts removed lines after the line they follow, with no number", () => {
    const rows = fileRows("a\nb\nc", [{ line: 1, sign: "-", text: "old" }], []);
    expect(rows).toEqual([
      { no: 1, sign: " ", kind: "", text: "a" },
      { no: null, sign: "−", kind: "del", text: "old" },
      { no: 2, sign: " ", kind: "", text: "b" },
      { no: 3, sign: " ", kind: "", text: "c" },
    ]);
  });

  it("marks new and changed lines +, and lines to fix ! (the fix wins)", () => {
    const rows = fileRows(
      "a\nb\nc",
      [
        { line: 2, sign: "+" },
        { line: 3, sign: "!" },
      ],
      [issue(3)],
    );
    expect(rows.map((r) => [r.no, r.sign, r.kind])).toEqual([
      [1, " ", ""],
      [2, "+", "add"],
      [3, "!", "err"],
    ]);
  });

  it("the service's ! means a line to fix; + is a change (contract: +/- change, ! fix)", () => {
    const rows = fileRows(
      "a\nb\nc",
      [
        { line: 1, sign: "-", text: "a0" },
        { line: 2, sign: "+" },
        { line: 3, sign: "!" },
      ],
      [issue(2, "warning")],
    );
    expect(rows.map((r) => [r.no, r.sign, r.kind, r.text])).toEqual([
      [1, " ", "", "a"],
      [null, "−", "del", "a0"],
      [2, "+", "add", "b"],
      [3, "!", "err", "c"],
    ]);
  });

  it("a removed line before the first line goes on top", () => {
    const rows = fileRows("a", [{ line: 0, sign: "-", text: "gone" }], []);
    expect(rows[0].kind).toBe("del");
  });
});

describe("saveState: can the draft be saved, and what the button says", () => {
  const base = normalizeSetup(EXAMPLE);
  it("blocks while there are things to fix", () => {
    expect(saveState({ ...base, has_draft: true })).toEqual({
      can: false,
      words: "Fix 1 thing to save. Setup 3 and its 5 runs stay as they are.",
    });
  });
  it("blocks with nothing changed", () => {
    expect(
      saveState({ ...base, has_draft: false, diff: [], issues: [] }),
    ).toEqual({ can: false, words: "Change something first." });
  });
  it("saves when the draft is clean", () => {
    const clean = { ...base, has_draft: true, issues: [] };
    expect(saveState(clean)).toEqual({
      can: true,
      words: "Setup 3 and its 5 runs stay as they are.",
    });
  });
});

describe("firstParseLine", () => {
  it("names the first line the form cannot read", () => {
    const model = normalizeSetup({
      ...EXAMPLE,
      parse_ok: false,
      issues: [
        { ...EXAMPLE.issues[1] },
        { ...EXAMPLE.issues[0], group: "Files", line: 12 },
      ],
    });
    expect(firstParseLine(model)).toBe(12);
  });
});
