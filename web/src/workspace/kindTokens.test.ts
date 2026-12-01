// DESIGN.md (workspace-process) 5: the five file-kind tokens colour the small square in a
// kind tag. The square is a graphic, so it needs 3:1 against the surface it sits on, in
// both themes (WCAG 1.4.11). The tag always carries its word as well.
import { describe, expect, it } from "vitest";
import tokens from "../decision/tokens.json";
import { contrast } from "../../tests/unit/contrast";

const KINDS = [
  "--tf-f-config",
  "--tf-f-canvas",
  "--tf-f-state",
  "--tf-f-table",
  "--tf-f-whatif",
];

describe("file-kind tokens", () => {
  for (const theme of ["light", "dark"] as const) {
    const t = tokens[theme] as Record<string, string>;
    it(`${theme}: every kind token is set`, () => {
      for (const name of KINDS)
        expect(t[name], name).toMatch(/^#[0-9a-f]{6}$/i);
    });
    it(`${theme}: every kind square is at least 3:1 on the card surface`, () => {
      for (const name of KINDS)
        expect(
          contrast(t[name], t["--ba-surface"]),
          `${name} ${t[name]} on ${t["--ba-surface"]}`,
        ).toBeGreaterThanOrEqual(3);
    });
  }
});
