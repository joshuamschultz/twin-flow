// Workspace routing: `?page=<page>&...` (DESIGN.md workspace-process, URL table).
// Any page can link to another with `navigate("compare", { ids, base })` or build an href
// with `routeHref(...)`. WorkspaceApp listens for the "tf-route" event and the back button.

/** Run history filters, kept in the URL (BUILD-PLAN W8). */
export type HistoryFilters = {
  project?: string;
  request?: string;
  as_of?: string;
  whatif?: string;
  status?: string;
  domain?: string;
};

/** The params of each TWIN page. Other pages take `{ [name]: string }`. */
export type RouteParams = {
  projects: { id?: string };
  "new-run": { project?: string };
  history: HistoryFilters;
  compare: { ids?: string[]; base?: string };
  "run-result": { id: string };
  setup: { project: string; view?: "form" | "file" };
  client: { id: string };
};

export type TwinPage = keyof RouteParams;

/** The TWIN pages, in nav order first, then the pages reached by links. */
export const TWIN_PAGES: TwinPage[] = [
  "projects",
  "new-run",
  "history",
  "compare",
  "run-result",
  "setup",
  "client",
];

type AnyParams = Record<string, string | string[] | undefined>;

export const ROUTE_EVENT = "tf-route";

export function routeHref<P extends TwinPage>(
  page: P,
  params?: RouteParams[P],
): string;
export function routeHref(page: string, params?: AnyParams): string;
export function routeHref(page: string, params: object = {}): string {
  let href = `?page=${encodeURIComponent(page)}`;
  for (const [name, value] of Object.entries(params as AnyParams)) {
    if (value === undefined || value === "") continue;
    if (Array.isArray(value)) {
      if (!value.length) continue;
      href += `&${name}=${value.map(encodeURIComponent).join(",")}`;
    } else href += `&${name}=${encodeURIComponent(value)}`;
  }
  return href;
}

/** Go to a page. Pushes the URL so the back button works. */
export function navigate<P extends TwinPage>(
  page: P,
  params?: RouteParams[P],
  options?: { replace?: boolean },
): void;
export function navigate(
  page: string,
  params?: AnyParams,
  options?: { replace?: boolean },
): void;
export function navigate(
  page: string,
  params: object = {},
  options: { replace?: boolean } = {},
): void {
  const href = routeHref(page, params as AnyParams);
  if (options.replace) history.replaceState(null, "", href);
  else history.pushState(null, "", href);
  window.scrollTo({ top: 0 });
  window.dispatchEvent(new Event(ROUTE_EVENT));
}

export type Route = { page: string; params: Record<string, string> };

export function readRoute(search: string): Route {
  const query = new URLSearchParams(search);
  const params: Record<string, string> = {};
  for (const [name, value] of query) if (name !== "page") params[name] = value;
  return { page: query.get("page") || "library", params };
}

/** `ids=a,b,c&base=a` → the runs to compare and the one to compare with. */
export function compareRoute(params: Record<string, string>): {
  ids: string[];
  base: string | null;
} {
  const ids = (params.ids ?? "").split(",").filter(Boolean);
  const base = params.base && ids.includes(params.base) ? params.base : null;
  return { ids, base };
}
