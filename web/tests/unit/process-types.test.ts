import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import {
  PROCESS_TYPES,
  processTypesText,
} from "../../scripts/types-lib.mjs";

describe("process types", () => {
  it("src/process/types.ts is fresh against the process schemas (run `npm run gen:types`)", async () => {
    expect(readFileSync(PROCESS_TYPES, "utf8")).toBe(await processTypesText());
  });
});
