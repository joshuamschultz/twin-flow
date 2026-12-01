// W6: the number editor's words and values. Edits become a what-if in process words.
import { describe, expect, it } from "vitest";
import ws from "../../../../docs/design/workspace-process/example.workspace.json";
import type { KeyNumber } from "../api";
import {
  draftName,
  editsToChanges,
  formatValue,
  issuesByPath,
  matchRow,
  parseTry,
} from "./numbers";

const rows = (ws.project.key_numbers as { rows: unknown[] }[]).flatMap(
  (g) => g.rows,
) as KeyNumber[];
const row = (path: string) => rows.find((r) => r.path === path)!;
const engineers = row("lanes[engineer].people");
const fpy = row("steps[quote].fpy");
const touch = row("steps[quote].touch");
const rate = row("lanes[engineer].rate");

describe("formatValue", () => {
  it("shows shares, dollars, ranges and counts as the mock does", () => {
    expect(formatValue(fpy, 0.85)).toBe("85%");
    expect(formatValue(rate, 75)).toBe("$75");
    expect(formatValue(touch, [45, 70, 120])).toBe("45 / 70 / 120");
    expect(formatValue(engineers, 3)).toBe("3");
  });
});

describe("parseTry", () => {
  it("empty is the same value", () => {
    expect(parseTry(engineers, "")).toBeNull();
    expect(parseTry(engineers, "  ")).toBeNull();
  });

  it("reads numbers by unit", () => {
    expect(parseTry(engineers, "2")).toEqual({ value: 2 });
    expect(parseTry(fpy, "92%")).toEqual({ value: 0.92 });
    expect(parseTry(fpy, "92")).toEqual({ value: 0.92 });
    expect(parseTry(fpy, "0.92")).toEqual({ value: 0.92 });
    expect(parseTry(rate, "$80")).toEqual({ value: 80 });
    expect(parseTry(touch, "40 / 60 / 100")).toEqual({ value: [40, 60, 100] });
  });

  it("says what is wrong, next to the field", () => {
    expect(parseTry(fpy, "120%")).toEqual({
      error: "Right the first time must be between 0% and 100%.",
    });
    expect(parseTry(engineers, "-1")).toEqual({
      error: "People cannot be below 0.",
    });
    expect(parseTry(engineers, "two")).toEqual({
      error: "People needs a number, like 3.",
    });
    expect(parseTry(touch, "60 / 40 / 100")).toEqual({
      error:
        "Give low / likely / high, each one at least the one before, like 45 / 70 / 120.",
    });
    expect(
      parseTry({ ...engineers, min: 1, max: 9 } as KeyNumber, "12"),
    ).toEqual({ error: "People must be between 1 and 9." });
  });
});

describe("editsToChanges", () => {
  it("turns good, changed edits into {path, value}", () => {
    const edits = {
      "lanes[engineer].people": "2",
      "steps[quote].fpy": "92%",
      "lanes[cfo].people": "1",
      "lanes[engineer].rate": "",
      "steps[quote].touch": "bad",
    };
    expect(editsToChanges(rows, edits)).toEqual([
      { path: "lanes[engineer].people", value: 2 },
      { path: "steps[quote].fpy", value: 0.92 },
    ]);
  });

  it("names the change from what changed", () => {
    expect(
      draftName(rows, {
        "lanes[engineer].people": "2",
        "steps[quote].fpy": "92",
      }),
    ).toBe("Engineers 2, Add design and shipping, quote 92%");
  });
});

describe("422 words and search", () => {
  it("puts each issue by its field", () => {
    expect(
      issuesByPath([
        { path: "steps[quote].fpy", words: "Too high." },
        { words: "Something else." },
      ]),
    ).toEqual({ "steps[quote].fpy": "Too high.", "": "Something else." });
  });

  it("finds rows by name or what they are", () => {
    expect(matchRow(fpy, "first")).toBe(true);
    expect(matchRow(fpy, "QUOTE")).toBe(true);
    expect(matchRow(fpy, "engineer")).toBe(false);
  });
});
