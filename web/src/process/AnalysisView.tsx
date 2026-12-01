// The analysis view (workspace-process/DESIGN.md 4.5.2): where do time and money go?
// The approved report's sections for today only: no option picker, no Today/option
// toggles, no who-does-what matrix.
import { Card, Section, SectionLink } from "../decision/primitives";
import { Cautions } from "./Cautions";
import { Ctx, type PageCtx } from "./ctx";
import { DetailsSection } from "./DetailsSection";
import type { ProcessViewLinks } from "./links";
import { MoneySection } from "./MoneySection";
import { TodayFigures } from "./ProcessHero";
import { useOpenDetailsForPrint } from "./ProcessView";
import { today as todayOf } from "./select";
import { ProcessShell, type SectionRef } from "./Shell";
import { StepTableSection } from "./StepTable";
import type { ProcessResults, ScenarioOk, Takeaway } from "./types";
import { VolumeSection } from "./VolumeSection";
import { LoadBars } from "./WhoSection";
import { n1 } from "./words";

const SECTIONS: SectionRef[] = [
  { id: "answer", label: "Answer" },
  { id: "money", label: "Money" },
  { id: "steps", label: "Steps" },
  { id: "who", label: "Who is busy" },
  { id: "volume", label: "Getting busier" },
  { id: "details", label: "Guesses and method" },
];

type Pointer = Takeaway & { section?: string };

/** API-NEEDS A.1: `takeaways.analysis` for the hero side card. Not in the generated
 *  types yet, so it is read here, with today's own takeaways when it is missing. */
type AnalysisSide = {
  top_cost: Pointer;
  longest_wait: Pointer;
  busiest: Pointer;
};

export function whereItGoes(
  model: ProcessResults,
  t: ScenarioOk,
): { key: string; label: string; t: Pointer; section: string }[] {
  const side = (model.takeaways as unknown as { analysis?: AnalysisSide })
    .analysis;
  return [
    {
      key: "top_cost",
      label: "Where the money goes",
      t: side?.top_cost ?? t.takeaways.money,
      section: side?.top_cost.section ?? "money",
    },
    {
      key: "longest_wait",
      label: "Where it waits",
      t: side?.longest_wait ?? t.takeaways.steps,
      section: side?.longest_wait.section ?? "steps",
    },
    {
      key: "busiest",
      label: "Who is busiest",
      t: side?.busiest ?? t.takeaways.who,
      section: side?.busiest.section ?? "who",
    },
  ];
}

function AnalysisHero({ model, t }: { model: ProcessResults; t: ScenarioOk }) {
  return (
    <div className="tf-hero" id="answer" data-section="answer">
      <div className="tf-wrap tf-hero-grid tfp-hero-grid">
        <div>
          <div className="tf-eyebrow">Analysis · {model.about.title}</div>
          <h1>{model.verdict.headline}</h1>
          <p className="tf-lede">{model.verdict.sentence}</p>
          <TodayFigures t={t} />
          <div className="tf-hero-actions">
            <SectionLink to="money" className="tf-btn tf-primary">
              See where the money goes
            </SectionLink>
            <SectionLink to="steps" className="tf-btn">
              See each step
            </SectionLink>
            <SectionLink to="details" className="tf-btn">
              Check the guesses
            </SectionLink>
          </div>
        </div>
        <aside className="tfp-side" aria-label="Where it goes">
          <h3>Where it goes</h3>
          {whereItGoes(model, t).map((w) => (
            <div className="tfp-side-row" key={w.key} data-where={w.key}>
              <span className="tfp-k">{w.label}</span>
              <span className="tfp-why tfp-where">
                <b>{w.t.lead}</b>{" "}
                <SectionLink to={w.section}>See the detail</SectionLink>
              </span>
            </div>
          ))}
        </aside>
      </div>
    </div>
  );
}

export function AnalysisView({
  model,
  mode = "offline",
  links,
}: {
  model: ProcessResults;
  mode?: "app" | "offline";
  links?: ProcessViewLinks;
}) {
  useOpenDetailsForPrint();
  const today = todayOf(model);
  const all = model.scenarios.filter((s) => s.id === today.id);
  const ctx: PageCtx = {
    model,
    all,
    today,
    pick: null,
    sel: null,
    select: () => undefined,
    breakEven: [],
    sweeps: [],
    beatsPick: new Set(),
    live: false,
    openBuilder: () => undefined,
    testVolume: () => undefined,
    unit: model.about.process.unit,
    units: model.about.process.units,
    todayOnly: true,
  };
  const a = model.about;
  return (
    <Ctx.Provider value={ctx}>
      <ProcessShell
        view="analysis"
        sections={SECTIONS}
        topRow={mode !== "app"}
        crumb={
          <>
            <b>Analysis</b> · {a.client} · {a.title}{" "}
            <span className="tf-opt">
              · {n1(model.economics.jobs_per_month)} {a.process.units} a month
            </span>
          </>
        }
        footer={
          <>
            twinflow process analysis · {a.title} · made {a.made_at} · twinflow{" "}
            {a.twinflow_version}
          </>
        }
      >
        <AnalysisHero model={model} t={today} />
        <Cautions cautions={model.cautions} />
        <div className="tf-wrap">
          <MoneySection />
          <StepTableSection />
          <Section
            id="who"
            eyebrow="Who is busy"
            question="Who has the least time to spare?"
          >
            <LoadBars />
          </Section>
          <VolumeSection />
          <DetailsSection />
          <Card
            className="tfp-stack tfp-next"
            question="Want to know what to change? Ask the Improve question."
          >
            {links?.newRun && (
              <a
                className="tf-btn tf-primary"
                href={links.newRun({ request: "improve" })}
              >
                New run
              </a>
            )}
          </Card>
        </div>
      </ProcessShell>
    </Ctx.Provider>
  );
}
