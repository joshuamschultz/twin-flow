// Placeholder (W1). The run-panel builder replaces this file (BUILD-PLAN W5..W7).
export function NewRunPage(props: { projectId: string | null }) {
  return (
    <section
      className="ws-page"
      aria-label="New run"
      data-project={props.projectId ?? ""}
    >
      <h1>New run</h1>
    </section>
  );
}
