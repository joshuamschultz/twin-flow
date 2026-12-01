// Placeholder (W1). The history builder replaces this file (BUILD-PLAN W8).
import type { HistoryFilters } from "../routes";

export function HistoryPage(props: { filters: HistoryFilters }) {
  return (
    <section
      className="ws-page"
      aria-label="Run history"
      data-filters={JSON.stringify(props.filters)}
    >
      <h1>Run history</h1>
    </section>
  );
}
