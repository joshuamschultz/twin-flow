import { afterEach, describe, expect, it, vi } from "vitest";
import { compareRoute, navigate, readRoute, routeHref } from "./routes";

describe("routeHref (DESIGN.md URL table)", () => {
  it("writes each TWIN page with its params", () => {
    expect(routeHref("projects")).toBe("?page=projects");
    expect(routeHref("projects", { id: "acme-blanket-orders" })).toBe(
      "?page=projects&id=acme-blanket-orders",
    );
    expect(routeHref("new-run", { project: "p 1" })).toBe(
      "?page=new-run&project=p%201",
    );
    expect(routeHref("history", { request: "forecast", as_of: "none" })).toBe(
      "?page=history&request=forecast&as_of=none",
    );
    expect(routeHref("compare", { ids: ["a", "b", "c"], base: "a" })).toBe(
      "?page=compare&ids=a,b,c&base=a",
    );
    expect(routeHref("run-result", { id: "r-0117" })).toBe(
      "?page=run-result&id=r-0117",
    );
    expect(routeHref("setup", { project: "p1", view: "file" })).toBe(
      "?page=setup&project=p1&view=file",
    );
    expect(routeHref("client", { id: "acme" })).toBe("?page=client&id=acme");
  });

  it("leaves out empty params", () => {
    expect(routeHref("compare", { ids: [], base: undefined })).toBe(
      "?page=compare",
    );
  });
});

describe("readRoute", () => {
  it("reads the page and its params, default page library", () => {
    expect(readRoute("")).toEqual({ page: "library", params: {} });
    expect(readRoute("?page=compare&ids=a,b&base=b")).toEqual({
      page: "compare",
      params: { ids: "a,b", base: "b" },
    });
  });

  it("splits compare ids and keeps the base only when it is one of them", () => {
    expect(compareRoute({ ids: "a,b,c", base: "b" })).toEqual({
      ids: ["a", "b", "c"],
      base: "b",
    });
    expect(compareRoute({ ids: "a,b", base: "z" })).toEqual({
      ids: ["a", "b"],
      base: null,
    });
    expect(compareRoute({})).toEqual({ ids: [], base: null });
  });
});

describe("navigate", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("pushes the URL and tells the app", () => {
    const pushed: string[] = [];
    const events: string[] = [];
    vi.stubGlobal("history", {
      pushState: (_s: unknown, _t: string, url: string) => pushed.push(url),
      replaceState: () => undefined,
    });
    vi.stubGlobal("window", {
      dispatchEvent: (event: Event) => events.push(event.type),
      scrollTo: () => undefined,
    });
    navigate("compare", { ids: ["a", "b"], base: "a" });
    expect(pushed).toEqual(["?page=compare&ids=a,b&base=a"]);
    expect(events).toEqual(["tf-route"]);
  });
});
