// Placeholder (W1). The compare builder replaces this file (BUILD-PLAN W9).
export function ComparePage(props: { ids: string[]; base: string | null }) {
  return (
    <section
      className="ws-page"
      aria-label="Compare"
      data-ids={props.ids.join(",")}
      data-base={props.base ?? ""}
    >
      <h1>Compare</h1>
    </section>
  );
}
