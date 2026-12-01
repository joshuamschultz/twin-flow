// After Run: the runs of one group on the job path, polled until each one ends. Leaving
// the page loses nothing; Run history shows the same runs.
import { useMutation, useQuery } from "@tanstack/react-query";
import { runsApi, type RunJob } from "../api";
import { navigate, routeHref } from "../routes";
import { progressCard } from "./progress";

const ST: Record<string, [string, string]> = {
  running: ["run", "Running"],
  waiting: ["none", "Waiting"],
  stopped: ["none", "Stopped"],
  failed: ["late", "Did not finish"],
};

export function RunProgress(props: { started: RunJob[] }) {
  const ids = props.started.map((j) => j.id);
  const jobs = useQuery({
    queryKey: ["run-group", ids],
    queryFn: () => Promise.all(ids.map((id) => runsApi.get(id))),
    initialData: props.started,
    refetchInterval: (query) =>
      query.state.data && progressCard(query.state.data).finished
        ? false
        : 1000,
  });
  const card = progressCard(jobs.data);
  const stop = useMutation({
    mutationFn: () =>
      Promise.all(
        card.rows
          .filter((r) => r.state === "running" || r.state === "waiting")
          .map((r) => runsApi.cancel(r.id)),
      ),
    onSettled: () => void jobs.refetch(),
  });
  return (
    <div className="ws-box" aria-live="polite">
      <h3>{card.title}</h3>
      {card.current && (
        <>
          <div
            className="ws-prog"
            role="progressbar"
            aria-valuenow={card.current.percent}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-label={card.current.label}
          >
            <i style={{ width: `${card.current.percent}%` }} />
          </div>
          <p className="ws-hint">{card.current.line}</p>
        </>
      )}
      <div style={{ marginTop: 8 }}>
        {card.rows.map((row) => (
          <div
            key={row.id}
            className={"ws-q-row" + (row.state === "failed" ? " fail" : "")}
          >
            <span>{row.label}</span>
            {row.state === "done" ? (
              <a href={routeHref("run-result", { id: row.id })}>Open</a>
            ) : (
              <span className={`ws-st ${ST[row.state][0]}`}>
                {ST[row.state][1]}
              </span>
            )}
            {row.state === "failed" && row.words && (
              <details className="ws-why">
                <summary>Why</summary>
                <p>{row.words}</p>
                {row.fix && <p>{row.fix}</p>}
              </details>
            )}
          </div>
        ))}
      </div>
      <div className="ws-q-btns">
        {!card.finished && (
          <button
            type="button"
            className="ws-btn"
            disabled={stop.isPending}
            onClick={() => stop.mutate()}
          >
            Stop the rest
          </button>
        )}
        {card.open && (
          <button
            type="button"
            className="ws-btn primary"
            onClick={() => navigate("run-result", { id: card.open!.id })}
          >
            {card.open.words}
          </button>
        )}
        {card.compare && (
          <button
            type="button"
            className="ws-btn"
            onClick={() =>
              navigate("compare", {
                ids: card.compare!.ids,
                base: card.compare!.ids[0],
              })
            }
          >
            {card.compare.words}
          </button>
        )}
      </div>
    </div>
  );
}
