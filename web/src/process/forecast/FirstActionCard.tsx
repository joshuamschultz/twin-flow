// "Do this first" (DESIGN.md 4.5.1): the one action, what it buys, the units it helps.
import type { ProcessViewLinks } from "../links";
import { capital } from "../words";
import { halfUp } from "./hero";
import type { ForecastResults } from "./types";

export function FirstActionCard({
  model,
  links,
}: {
  model: ForecastResults;
  links?: ProcessViewLinks;
}) {
  const f = model.forecast!;
  const { unit, units } = model.about.process;
  const a = f.first_action;
  if (!a)
    return (
      <aside className="tfp-side tfp-fc-do" aria-label="Do this first">
        <h3>Do this first</h3>
        <p className="tfp-fc-do-body">
          <b>Nothing to do.</b> Every open {unit} has room.
        </p>
      </aside>
    );
  const w = a.whatif
    ? f.what_ifs.find((x) => x.whatif === a.whatif)
    : undefined;
  const now = halfUp(f.on_time.count.mean);
  const runHref = w?.run_id && links?.run ? links.run(w.run_id) : null;
  return (
    <aside className="tfp-side tfp-fc-do" aria-label="Do this first">
      <div className="tfp-fc-do-main">
        <h3>Do this first</h3>
        <p className="tfp-fc-do-body">
          <b>{a.title}</b>
          {a.body}
        </p>
      </div>
      <div className="tfp-fc-do-rows">
        {w && w.on_time_count !== null && (
          <div className="tfp-side-row">
            <span className="tfp-k">If you do</span>
            <span className="tfp-v">
              <s>
                {now} <span aria-hidden="true">→</span>
                <span className="tf-sr"> to </span>
              </s>{" "}
              {w.on_time_count} of {f.on_time.with_due_date} on time
            </span>
            <span className="tfp-why">From the what-if "{w.label}".</span>
          </div>
        )}
        {a.jobs.length > 0 && (
          <div className="tfp-side-row">
            <span className="tfp-k">
              {capital(a.jobs.length === 1 ? unit : units)} it helps
            </span>
            <span className="tfp-v">{a.jobs.join(", ")}</span>
          </div>
        )}
        {runHref && (
          <div className="tfp-side-row tfp-fc-do-btn">
            <a className="tf-btn" href={runHref}>
              Open that run
            </a>
          </div>
        )}
      </div>
    </aside>
  );
}
