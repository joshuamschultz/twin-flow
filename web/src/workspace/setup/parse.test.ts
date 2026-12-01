import { describe, expect, it } from "vitest";
import { parseValue, showValue, unitSuffix } from "./parse";

describe("parseValue: what the reader types → the number the setup keeps", () => {
  it.each([
    ["85%", "share", 0.85],
    ["0.85", "share", 0.85],
    [" 120 % ", "share", 1.2],
    ["6.5%", "share", 0.065],
    ["$34", "dollars", 34],
    ["34", "dollars", 34],
    ["$1,200.50", "dollars", 1200.5],
    ["$0.25", "dollars", 0.25],
    ["40", "hours", 40],
    ["3", "people", 3],
    ["0.5", "minutes", 0.5],
    ["90", "running hours", 90],
  ])("%s as %s is %s", (text, unit, value) => {
    expect(parseValue(text, unit)).toEqual({ ok: true, value });
  });

  it.each([
    ["", "share", "Type a share, like 85% or 0.85."],
    ["lots", "dollars", "Type an amount, like $34 or 34."],
    ["4o", "hours", "Type a number, like 40."],
    ["85%", "hours", "Type a number, like 40."],
    ["$34", "share", "Type a share, like 85% or 0.85."],
  ])("%s as %s is refused", (text, unit, words) => {
    expect(parseValue(text, unit)).toEqual({ ok: false, words });
  });
});

describe("showValue: the number → what the field shows", () => {
  it.each([
    [0.85, "share", "85%"],
    [1.2, "share", "120%"],
    [0.065, "share", "6.5%"],
    ["100%", "share", "100%"],
    [34, "dollars", "$34"],
    [0.25, "dollars", "$0.25"],
    [1200.5, "dollars", "$1,200.50"],
    ["$34", "dollars", "$34"],
    [40, "hours", "40"],
    [0.25, "hours", "0.25"],
    [null, "hours", ""],
  ])("%s as %s shows %s", (value, unit, text) => {
    expect(showValue(value, unit)).toBe(text);
  });

  it("round trips through parse", () => {
    for (const [v, unit] of [
      [0.85, "share"],
      [34, "dollars"],
      [0.25, "dollars"],
      [12, "minutes"],
    ] as const)
      expect(parseValue(showValue(v, unit), unit)).toEqual({
        ok: true,
        value: v,
      });
  });
});

describe("unitSuffix: the small word after the box", () => {
  it.each([
    ["hours", "hours"],
    ["running hours", "running hours"],
    ["hours a week", "hours a week"],
    ["share", ""],
    ["dollars", ""],
    ["people", ""],
    ["count", ""],
    ["choice", ""],
  ])("%s → %s", (unit, word) => {
    expect(unitSuffix(unit)).toBe(word);
  });
});
