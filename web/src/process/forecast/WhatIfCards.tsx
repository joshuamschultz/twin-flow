// "What if something changes?" (DESIGN.md 4.5.1). One card per saved what-if: its
// result against this run when it has run on the same numbers, else "Run it".
import { Section } from "../../decision/primitives";
import type { ProcessViewLinks } from "../links";
import { plural } from "../words";
import type { ForecastResults, ForecastWhatIf } from "./types";

type Pill = { tone: "g" | "l" | "n"; words: string };

/** The gap to this run in words. More on time and clearing sooner are better. */
export function whatIfPills(w: ForecastWhatIf): Pill[] {
  const v = w.vs_this;
  if (!v) return [];
  const d = Math.round(v.on_time_count);
  const c = Math.round(v.clears_days);
  return [
    d === 0
      ? { tone: "n", words: "same on time" }
      : {
          tone: d > 0 ? "g" : "l",
          words: `${Math.abs(d)} ${d > 0 ? "more" : "fewer"} on time`,
        },
    c === 0
      ? { tone: "n", words: "clears the same day" }
      : {
          tone: c > 0 ? "l" : "g",
          words: `clears ${Math.abs(c)} ${plural(Math.abs(c), "day")} ${c > 0 ? "later" : "sooner"}`,
        },
  ];
}

const TONE: Record<ForecastWhatIf["tone"], string> = {
  good: " tfp-good",
  bad: " tfp-bad",
  same: "",
  none: " tfp-none",
};

function WhatIfCard({
  w,
  of,
  links,
}: {
  w: ForecastWhatIf;
  of: number;
  links?: ProcessViewLinks;
}) {
  const ran = w.run_id !== null && w.on_time_count !== null;
  const tone = ran ? TONE[w.tone] : TONE.none;
  return (
    <div className={"tf-card tfp-wi-card" + tone} data-whatif={w.whatif}>
      <span className="tfp-kind">What-if</span>
      <h3>{w.label}</h3>
      <p>{w.does}</p>
      {ran ? (
        <>
          <div className="tfp-wi-big">
            {w.on_time_count}
            <small>of {of} on time</small>
          </div>
          <div className="tfp-wi-pills">
            {whatIfPills(w).map((p) => (
              <span className={`tf-pill tf-${p.tone}`} key={p.words}>
                {p.words}
              </span>
            ))}
          </div>
          <p>{w.sentence}</p>
          {(links?.run || links?.compare) && (
            <div className="tfp-wi-acts">
              {links.run && (
                <a className="tf-btn" href={links.run(w.run_id!)}>
                  Open
                </a>
              )}
              {links.compare && (
                <a className="tf-btn" href={links.compare(w.run_id!)}>
                  Compare
                </a>
              )}
            </div>
          )}
        </>
      ) : (
        <>
          <p>{w.sentence}</p>
          {links?.newRun && (
            <div className="tfp-wi-acts">
              <a
                className="tf-btn"
                href={links.newRun({ request: "forecast", whatif: w.whatif })}
              >
                Run it
              </a>
            </div>
          )}
        </>
      )}
    </div>
  );
}

export function WhatIfSection({
  model,
  links,
}: {
  model: ForecastResults;
  links?: ProcessViewLinks;
}) {
  const f = model.forecast!;
  return (
    <Section
      id="whatifs"
      eyebrow="What-ifs"
      question="What if something changes?"
      hint="Each card is the same forecast with one change. The numbers are against this run."
      actions={
        links?.newRun && (
          <a className="tf-btn" href={links.newRun({ request: "forecast" })}>
            Try another change
          </a>
        )
      }
    >
      {f.what_ifs.length === 0 ? (
        <p className="tfp-note">This project has no saved what-ifs yet.</p>
      ) : (
        <div className="tfp-wi" data-testid="what-ifs">
          {f.what_ifs.map((w) => (
            <WhatIfCard
              key={w.whatif}
              w={w}
              of={f.on_time.with_due_date || f.on_time.of}
              links={links}
            />
          ))}
        </div>
      )}
    </Section>
  );
}
