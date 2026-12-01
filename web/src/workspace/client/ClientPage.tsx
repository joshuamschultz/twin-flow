// Placeholder (W1). The portfolio builder replaces this file (BUILD-PLAN W22).
export function ClientPage(props: { clientId: string }) {
  return (
    <section
      className="ws-page"
      aria-label="Client portfolio"
      data-client={props.clientId}
    >
      <h1>Client portfolio</h1>
    </section>
  );
}
