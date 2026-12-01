// The project list, grouped by client (DESIGN.md workspace-process 4.1, item 2).
import type { MouseEvent } from "react";
import type { ProjectRow } from "../api";
import { navigate, routeHref } from "../routes";
import { groupByClient, rowFacts, rowPill } from "./words";

const follow = (go: () => void) => (event: MouseEvent<HTMLAnchorElement>) => {
  if (event.metaKey || event.ctrlKey || event.shiftKey) return;
  event.preventDefault();
  go();
};

export function ProjectList(props: {
  rows: ProjectRow[];
  openId: string | null;
  /** projects per client id, from GET /clients */
  counts: Record<string, number>;
}) {
  return (
    <section className="ws-pj-list" aria-label="Project list">
      {groupByClient(props.rows).map((group) => {
        const total = group.client
          ? (props.counts[group.client.id] ?? group.rows.length)
          : group.rows.length;
        return (
          <div className="ws-pj-group" key={group.client?.id ?? ""}>
            <div className="ws-client-head">
              <span>
                {group.label} · {total} {total === 1 ? "process" : "processes"}
              </span>
              <span>{group.rows.length} shown</span>
            </div>
            {group.rows.map((row) => {
              const pill = rowPill(row);
              return (
                <a
                  key={row.id}
                  className="ws-pj-item"
                  href={routeHref("projects", { id: row.id })}
                  aria-current={row.id === props.openId ? "page" : undefined}
                  onClick={follow(() => navigate("projects", { id: row.id }))}
                >
                  <b>{row.label}</b>
                  <span className="ws-rowx">
                    <span className={`ws-st ${pill.tone}`}>{pill.word}</span>
                    <span className="ws-tag">{row.process_type}</span>
                  </span>
                  <small>{rowFacts(row)}</small>
                </a>
              );
            })}
            {group.client && total > 1 && (
              <a
                className="ws-client-link"
                href={routeHref("client", { id: group.client.id })}
                onClick={follow(() =>
                  navigate("client", { id: group.client!.id }),
                )}
              >
                See all of {group.label} together{" "}
                <span aria-hidden="true">→</span>
              </a>
            )}
          </div>
        );
      })}
    </section>
  );
}
