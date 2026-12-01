// W4: where a dropped or picked set of files goes (DESIGN.md workspace-process 4.1, FolderDrop).
import { describe, expect, it } from "vitest";
import type { ProjectFile } from "../api";
import { placeFile, routeDrop } from "./folder";

const tree = [
  "twin.yaml",
  "process.json",
  "state.yaml",
  "data/open-jobs.xlsx",
  "data/labor.csv",
  "whatifs/cfo-covered.yaml",
].map((path) => ({ path }) as ProjectFile);
const blob = (name: string) => ({ name }) as File;
const one = (path: string) => [{ path, file: blob(path.split("/").pop()!) }];

describe("placeFile", () => {
  it.each([
    ["labor.csv", "data/labor.csv"], // same name: replace
    ["twin.yaml", "twin.yaml"],
    ["cfo-covered.yaml", "whatifs/cfo-covered.yaml"],
    ["late-orders.csv", "data/late-orders.csv"], // new table
    ["calendar.xlsx", "data/calendar.xlsx"],
    ["people.json", "data/people.json"],
    ["rush.yaml", "whatifs/rush.yaml"], // new what-if
    ["process-defaults.yaml", "process-defaults.yaml"], // a setup file stays on top
    ["plant.twin.yaml", "plant.twin.yaml"],
    ["notes.txt", "notes.txt"],
  ])("%s → %s", (name, path) => {
    expect(placeFile(name, tree).path).toBe(path);
  });

  it("says whether the file is new", () => {
    expect(placeFile("labor.csv", tree).replaces).toBe(true);
    expect(placeFile("late-orders.csv", tree).replaces).toBe(false);
  });
});

describe("routeDrop", () => {
  it("one zip makes a project from the archive", () => {
    expect(routeDrop(one("acme.zip"), tree).kind).toBe("zip");
    expect(routeDrop(one("acme.zip"), null).kind).toBe("zip");
  });
  it("a folder (paths with a slash) makes a project", () => {
    const files = [
      { path: "acme/twin.yaml", file: blob("twin.yaml") },
      { path: "acme/data/labor.csv", file: blob("labor.csv") },
    ];
    expect(routeDrop(files, tree)).toEqual({ kind: "folder", files });
  });
  it("one loose file goes into the open project", () => {
    expect(routeDrop(one("labor.csv"), tree)).toMatchObject({
      kind: "file",
      path: "data/labor.csv",
      replaces: true,
    });
  });
  it("one loose file with no open project starts one", () => {
    expect(routeDrop(one("twin.yaml"), null).kind).toBe("folder");
  });
  it("several loose files make a project", () => {
    expect(
      routeDrop([...one("twin.yaml"), ...one("process.json")], tree).kind,
    ).toBe("folder");
  });
  it("nothing is nothing", () => {
    expect(routeDrop([], tree).kind).toBe("none");
  });
});
