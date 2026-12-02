// "How did we get these dates?" (DESIGN.md 4.5.1): what went into the run and how the
// forecast works, with the numbers as JSON.
import { useMemo } from "react";
import { Card, Section } from "../../decision/primitives";
import { capital } from "../words";
import { fmtDay } from "./dates";
import type { ForecastResults } from "./types";

function Download({ model }: { model: unknown }) {
  const href = useMemo(
    () =>
      `data:application/json;charset=utf-8,${encodeURIComponent(JSON.stringify(model, null, 1))}`,
    [model],
  );
  return (
    <a className="tf-btn" href={href} download="process-results.json">
      Download the numbers (JSON)
    </a>
  );
}

export function ForecastDetails({ model }: { model: ForecastResults }) {
  const a = model.about;
  const i = model.inputs;
  const s = i?.state ?? null;
  const facts: [string, string | number][] = [
    ["Setup", i?.config.label ?? "Not in this run"],
    ["Numbers from", s ? fmtDay(s.as_of) : "A normal month"],
    ["What-if", i?.whatif?.label ?? "None"],
    ["Test runs", i?.settings.runs ?? a.runs],
    ["Looks ahead", `${i?.settings.horizon_days ?? a.horizon_days} days`],
    ["Seed", i?.settings.seed ?? a.seed],
    [
      `Open ${a.process.units}`,
      s?.open_jobs ?? model.forecast?.jobs.length ?? 0,
    ],
    ["People out", s ? s.out.length + s.down.length : 0],
  ];
  return (
    <Section
      id="details"
      eyebrow="Details"
      question="How did we get these dates?"
      actions={<Download model={model} />}
    >
      <div className="tfp-grid-b">
        <Card question="What went into this run">
          <div className="tfp-fc-facts" data-testid="run-facts">
            {facts.map(([k, v]) => (
              <div key={k}>
                <div className="tfp-k">{capital(k)}</div>
                <div className="tfp-v">{v}</div>
              </div>
            ))}
          </div>
          {[...model.problems.map((p) => p.words), ...model.warnings].map(
            (w, n) => (
              <p className="tfp-note" key={n}>
                {w}
              </p>
            ),
          )}
        </Card>
        <Card question="How the forecast works">
          <ul className="tfp-method" style={{ marginTop: 10 }}>
            {a.method.map((x, n) => (
              <li key={n}>{x}</li>
            ))}
          </ul>
        </Card>
      </div>
    </Section>
  );
}
