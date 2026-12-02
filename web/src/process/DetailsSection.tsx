// Guesses and method, always last (DESIGN.md 4.9).
import { useMemo } from "react";
import { Card, Section, Segmented } from "../decision/primitives";
import { useViewState } from "../decision/viewState";
import { usePage } from "./ctx";
import { TakeawayOf } from "./MoneySection";
import type { AssumptionRow } from "./types";
import { capital } from "./words";

const SOURCE: Record<AssumptionRow["source"], string> = {
  canvas: "From the process map",
  default: "twinflow default",
  "twin.yaml": "Set in your twin file",
};

const GROUPS: AssumptionRow["group"][] = [
  "Money",
  "People",
  "Other ways to do the work",
  "Changes",
  "Step times",
];

function AssumptionTable() {
  const { model } = usePage();
  const [guess] = useViewState("guess", "1");
  const A = model.assumptions;
  const rows = A.rows.filter((r) => guess !== "1" || r.assumed);
  const groups = GROUPS.filter((g) => rows.some((r) => r.group === g));
  return (
    <>
      <div className="tf-card">
        <div className="tfp-guess-meter">
          <b>
            {A.assumed} of {A.total}
          </b>
          <span>numbers are guesses</span>
          <div className="tfp-m" aria-hidden="true">
            <i
              style={{ width: `${(A.assumed / Math.max(1, A.total)) * 100}%` }}
            />
          </div>
        </div>
        <div data-testid="assumptions">
          {groups.map((g) => {
            const list = rows.filter((r) => r.group === g);
            return (
              <details className="tfp-as-d" key={g} open={g !== "Step times"}>
                <summary>
                  {g} <span>{list.length}</span>
                </summary>
                {list.map((r, i) => (
                  <div className="tfp-as-row" key={i}>
                    <span className="tfp-nm">{r.name}</span>
                    <span>
                      {r.value}
                      {r.note && (
                        <>
                          <br />
                          <span className="tfp-src">{r.note}</span>
                        </>
                      )}
                    </span>
                    <span className="tfp-src">{SOURCE[r.source]}</span>
                    <span>
                      {r.assumed ? (
                        <span className="tf-tag tfp-guess">Guess</span>
                      ) : (
                        <span className="tf-tag">Known</span>
                      )}
                    </span>
                  </div>
                ))}
              </details>
            );
          })}
        </div>
        <TakeawayOf t={model.takeaways.assumptions} />
      </div>
    </>
  );
}

function GuessSwitch() {
  const [guess, setGuess] = useViewState("guess", "1");
  return (
    <Segmented
      label="Which numbers"
      options={[
        { value: "1", label: "Guesses only" },
        { value: "0", label: "Every number" },
      ]}
      value={guess === "1" ? "1" : "0"}
      onChange={setGuess}
    />
  );
}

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

export function DetailsSection() {
  const { model, units } = usePage();
  const ab = model.about;
  return (
    <Section
      id="details"
      eyebrow="Guesses and method"
      question="Which numbers are guesses?"
      hint="A guess is a number nobody has measured yet. Replace the ones that matter and run again."
      actions={<GuessSwitch />}
    >
      <AssumptionTable />
      <div className="tf-s-head" style={{ marginTop: 28 }}>
        <div>
          <div className="tf-eyebrow">Method</div>
          <h3 style={{ fontSize: 20, marginTop: 6 }}>
            How did we get these numbers?
          </h3>
        </div>
        <Download model={model} />
      </div>
      <div className="tfp-grid-b">
        <div className="tf-card">
          <ul className="tfp-method">
            {ab.method.map((x, i) => (
              <li key={i}>{x}</li>
            ))}
          </ul>
        </div>
        <div className="tfp-facts" data-testid="run-facts">
          {(
            [
              ["Test runs", ab.runs],
              ["Days in each run", ab.horizon_days],
              [`${capital(units)} counted`, ab.jobs_counted],
              ["Process map dated", ab.canvas_date],
            ] as [string, string | number][]
          ).map(([k, v]) => (
            <div className="tfp-fact" key={k}>
              <div className="tfp-k">{k}</div>
              <div
                className="tfp-v"
                style={typeof v === "string" ? { fontSize: 14 } : undefined}
              >
                {v}
              </div>
            </div>
          ))}
        </div>
      </div>
      {(model.problems.length > 0 || model.warnings.length > 0) && (
        <Card
          className="tfp-stack"
          question="Problems"
          sub={
            model.problems.length
              ? `${model.problems.length} ${model.problems.length === 1 ? "thing" : "things"} could not run. They are left out of the charts.`
              : "Nothing failed. Some things to know:"
          }
        >
          <ul className="tfp-method" data-testid="problem-list">
            {model.problems.map((p, i) => (
              <li key={`p${i}`}>
                {p.words}
                {p.fix && (
                  <>
                    {" "}
                    <code>{p.fix}</code>
                  </>
                )}
              </li>
            ))}
            {model.warnings.map((w, i) => (
              <li key={`w${i}`}>{w}</li>
            ))}
          </ul>
        </Card>
      )}
    </Section>
  );
}
