// The forecast view (workspace-process/DESIGN.md 4.5.1): when will it be done?
// Hero, cautions, then five question sections. The same component draws the workspace
// page and the offline file.
import { EmptyState } from "../../decision/primitives";
import { Cautions } from "../Cautions";
import type { ProcessViewLinks } from "../links";
import { ProcessShell, type SectionRef } from "../Shell";
import { RolesSection } from "./BacklogBars";
import { BacklogSection } from "./BurnDown";
import { OrdersSection } from "./FinishTimeline";
import { ForecastDetails } from "./ForecastDetails";
import { ForecastHero } from "./ForecastHero";
import type { ForecastResults } from "./types";
import { WhatIfSection } from "./WhatIfCards";

const SECTIONS: SectionRef[] = [
  { id: "forecast", label: "Forecast" },
  { id: "orders", label: "Orders" },
  { id: "backlog", label: "Backlog" },
  { id: "roles", label: "Who is loaded" },
  { id: "whatifs", label: "What-ifs" },
  { id: "details", label: "Details" },
];

export function ForecastView({
  model,
  mode = "offline",
  links,
}: {
  model: ForecastResults;
  mode?: "app" | "offline";
  links?: ProcessViewLinks;
}) {
  const a = model.about;
  const f = model.forecast;
  const sections = SECTIONS.map((s) =>
    s.id === "orders" ? { ...s, label: capitalFirst(a.process.units) } : s,
  );
  return (
    <ProcessShell
      view="forecast"
      sections={sections}
      topRow={mode !== "app"}
      crumb={
        <>
          <b>Forecast</b> · {a.client} · {a.title}
        </>
      }
      footer={
        <>
          twinflow process forecast · {a.title} · made {a.made_at} · twinflow{" "}
          {a.twinflow_version}
        </>
      }
    >
      {f ? (
        <>
          <ForecastHero model={model} links={links} />
          <Cautions cautions={model.cautions} eyebrow="Before you plan" />
          <div className="tf-wrap">
            <OrdersSection model={model} />
            <BacklogSection model={model} />
            <RolesSection model={model} />
            <WhatIfSection model={model} links={links} />
            <ForecastDetails model={model} />
          </div>
        </>
      ) : (
        <div className="tf-wrap" style={{ padding: "48px 0" }}>
          <EmptyState
            title="This run has no forecast."
            body={<p>{model.problems[0]?.words ?? model.warnings[0] ?? ""}</p>}
            fix={model.problems[0]?.fix}
          />
        </div>
      )}
    </ProcessShell>
  );
}

const capitalFirst = (t: string) => t.charAt(0).toUpperCase() + t.slice(1);
