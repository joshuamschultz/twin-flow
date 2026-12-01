// Placeholder (W1). The setup-editor builder replaces this file (BUILD-PLAN W18..W21).
export function SetupPage(props: { projectId: string; view: "form" | "file" }) {
  return (
    <section
      className="ws-page"
      aria-label="Setup editor"
      data-project={props.projectId}
      data-view={props.view}
    >
      <h1>Setup editor</h1>
    </section>
  );
}
