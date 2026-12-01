// Projects (DESIGN.md workspace-process 4.1). Filled in W3.
export function ProjectsPage(props: { projectId: string | null }) {
  return (
    <section
      className="ws-page"
      aria-label="Projects"
      data-project={props.projectId ?? ""}
    >
      <h1>Your data, in one folder.</h1>
    </section>
  );
}
