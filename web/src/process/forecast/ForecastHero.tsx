// The forecast hero (workspace-process/DESIGN.md 4.5.1): when will it be done, four
// figures, the line against the last load, and "Do this first".
import { SectionLink } from "../../decision/primitives";
import type { ProcessViewLinks } from "../links";
import { fmtDayYear } from "./dates";
import { FirstActionCard } from "./FirstActionCard";
import { heroFigures } from "./hero";
import type { ForecastResults } from "./types";

export function ForecastHero({
  model,
  links,
}: {
  model: ForecastResults;
  links?: ProcessViewLinks;
}) {
  const f = model.forecast!;
  const units = model.about.process.units;
  const figs = heroFigures(f, units);
  const against = f.vs_no_change?.words ?? f.previous?.words ?? null;
  return (
    <div className="tf-hero" id="forecast" data-section="forecast">
      <div className="tf-wrap tfp-fc-hero">
        <div>
          <div className="tf-eyebrow">
            Forecast · {model.about.title} · as of {fmtDayYear(f.as_of)}
          </div>
          <h1>{f.headline}</h1>
          <p className="tf-lede">{f.sentence}</p>
          <div
            className={"tfp-figs" + (figs.length === 3 ? " tfp-figs-3" : "")}
            data-testid="hero-figures"
          >
            {figs.map((x) => (
              <div className="tfp-fig" key={x.key} data-figure={x.key}>
                <div className={"tfp-v" + (x.warn ? " tfp-warn" : "")}>
                  {x.value}
                  {x.small && <small>{x.small}</small>}
                </div>
                <div className="tfp-k">{x.label}</div>
                <div className="tfp-ft">{x.foot}</div>
              </div>
            ))}
          </div>
          {against && <p className="tfp-year">{against}</p>}
          <div className="tf-hero-actions">
            <SectionLink to="orders" className="tf-btn tf-primary">
              See the late {units}
            </SectionLink>
            <SectionLink to="roles" className="tf-btn">
              See who is loaded
            </SectionLink>
            <SectionLink to="whatifs" className="tf-btn">
              Try a what-if
            </SectionLink>
          </div>
        </div>
        <FirstActionCard model={model} links={links} />
      </div>
    </div>
  );
}
