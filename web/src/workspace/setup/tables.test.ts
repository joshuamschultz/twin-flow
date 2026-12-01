/// <reference types="vite/client" />
import { describe, expect, it } from "vitest";
import tables from "../../../../src/twinflow/process/tables.py?raw";
import resources from "../../../../src/twinflow/process/resources.py?raw";
import { ADDABLE_TABLES, fileName, templateHref } from "./tables";

describe("the blank templates match the tables the service reads", () => {
  it.each(ADDABLE_TABLES.filter((t) => t.table !== "resources"))(
    "$label columns are columns of $table",
    ({ columns }) => {
      for (const column of columns)
        expect(tables).toContain(`_col("${column}"`);
    },
  );

  it("helper list columns are resource fields", () => {
    const helper = ADDABLE_TABLES.find((t) => t.table === "resources")!;
    expect(tables).toContain(`_col("resource_id"`);
    for (const column of helper.columns.slice(2))
      expect(resources).toMatch(new RegExp(`\\n    ${column}: `));
  });

  it("a template is the header row as CSV", () => {
    const href = templateHref(ADDABLE_TABLES[3]);
    expect(decodeURIComponent(href.split(",").slice(1).join(","))).toBe(
      "who,who_kind,from,to,reason\n",
    );
    expect(fileName("data/labor.csv")).toBe("labor.csv");
  });
});
