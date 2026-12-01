// Mistakes: room for mistakes per helper step, and wrong units that get through (DESIGN.md 4.7).
import { Card, EmptyState, Section, Segmented } from "../decision/primitives";
import { useViewState } from "../decision/viewState";
import { usePage } from "./ctx";
import { DeltaPill, TakeawayOf } from "./MoneySection";
import { byId, helperScenarioIds, isOk, stepMeta } from "./select";
import { dollars, moreFewer, n1 } from "./words";
import { WhoChip } from "./WhoChip";

export function ErrorsSection() {
  const {
    model,
    all,
    today: t,
    sel,
    breakEven,
    live,
    openBuilder,
    unit,
    units,
  } = usePage();
  const ids = helperScenarioIds(breakEven, all);
  const [wanted, setBe] = useViewState("be", "");
  const head = (actions?: React.ReactNode, body?: React.ReactNode) => (
    <Section
      id="errors"
      eyebrow="Mistakes"
      question="How many mistakes can a new helper make before it stops paying?"
      hint="A helper is an AI agent, an outside firm or an overseas team. We raised its mistake rate until the step cost the same as today."
      actions={actions}
    >
      {body}
    </Section>
  );
  if (!ids.length || !sel)
    return head(
      undefined,
      live ? (
        <div className="tf-empty" role="note">
          <b>
            No option here uses an AI agent, an outside firm or an overseas
            team.
          </b>
          <div>
            <button type="button" className="tf-btn" onClick={openBuilder}>
              Try one in the builder
            </button>
          </div>
        </div>
      ) : (
        <EmptyState
          title="No option here uses an AI agent, an outside firm or an overseas team."
          fix="twinflow process try --set quote=agent:order_agent"
        />
      ),
    );
  const current = ids.includes(wanted)
    ? wanted
    : ids.includes(sel.id)
      ? sel.id
      : ids[0];
  const s = byId(all, current);
  if (!isOk(s)) return null;
  const top = 0.6;
  const rows = breakEven
    .filter((b) => b.scenario === current)
    .sort((a, b) => room(a) - room(b));
  const escRows = s.steps
    .filter((r) => r.escaped_per_100 > 0.05)
    .sort((a, b) => b.escaped_per_100 - a.escaped_per_100);
  const maxE = Math.max(0.1, ...escRows.map((r) => r.escaped_per_100));
  const de = s.vs_today?.escaped_per_100.mean ?? 0;
  return head(
    <Segmented
      label="Option with a helper"
      options={ids.map((id) => ({
        value: id,
        label: byId(all, id)?.label ?? id,
      }))}
      value={current}
      onChange={setBe}
    />,
    <>
      {!ids.includes(sel.id) && (
        <p className="tfp-note-lead">
          {sel.label} keeps your own people on every step, so there is nothing
          to test for it. Showing {s.label}.
        </p>
      )}
      <div className="tfp-grid-a">
        <Card
          question="How much room does each step have?"
          sub="Blue: the step still costs less than today. Orange: it costs more. The dark mark is the mistake rate now."
        >
          <div className="tfp-be-axis" aria-hidden="true">
            <span />
            <div>
              <span>0%</span>
              <span>20%</span>
              <span>40%</span>
              <span>60% wrong</span>
            </div>
          </div>
          <div data-testid="break-even">
            {rows.map((b) => {
              const be =
                b.status === "always_pays"
                  ? top
                  : b.status === "never_pays"
                    ? 0
                    : (b.break_even ?? 0);
              const span = b.tested_up_to || top;
              const at = (x: number) => `${Math.min(100, (x / span) * 100)}%`;
              const first = b.words.split(". ")[0].replace(/\.$/, "");
              return (
                <div className="tfp-be-row" key={`${b.step}-${b.resource}`}>
                  <div className="tfp-nm">
                    {stepMeta(model, b.step).label}
                    <br />
                    <WhoChip resource={b.resource} kind={b.kind} />
                  </div>
                  <div className="tfp-be-track" role="img" aria-label={b.words}>
                    {be > 0 && (
                      <i className="tfp-ok" style={{ width: at(be) }} />
                    )}
                    <i
                      className="tfp-now"
                      style={{ left: at(b.error_rate_now) }}
                    />
                    <span
                      className="tfp-lab"
                      style={{ left: at(b.error_rate_now) }}
                    >
                      now {n1(b.error_rate_now * 100)}%
                    </span>
                    {b.break_even != null &&
                      Math.abs(b.break_even - b.error_rate_now) > 0.04 && (
                        <span className="tfp-lab" style={{ left: at(be) }}>
                          {Math.floor(be * 100 + 1e-9)}%
                        </span>
                      )}
                  </div>
                  <div className="tfp-words">
                    <b>{first}.</b>{" "}
                    {b.saves_per_job_now >= 0
                      ? `Saves ${dollars(b.saves_per_job_now)} per ${unit} now.`
                      : `Costs ${dollars(b.saves_per_job_now)} more per ${unit} now.`}
                  </div>
                </div>
              );
            })}
          </div>
          <TakeawayOf t={s.takeaways.errors_room} />
        </Card>
        <Card
          question={`How many wrong ${units} reach the customer?`}
          sub={`Out of 100 ${units}, with ${s.label}.`}
        >
          <div className="tfp-big-pair">
            <s>
              {Math.round(t.summary.escaped_per_100.mean)}{" "}
              <span aria-hidden="true">→</span>
              <span className="tf-sr"> to </span>
            </s>
            <span className="tfp-a">
              {Math.round(s.summary.escaped_per_100.mean)}
            </span>
            <span>in 100 {units}</span>
            <DeltaPill value={de} same={0.5} format={moreFewer} />
          </div>
          {escRows.map((r) => (
            <div className="tfp-esc-row" key={r.step}>
              <span>{stepMeta(model, r.step).label}</span>
              <div className="tfp-track" aria-hidden="true">
                <i style={{ width: `${(r.escaped_per_100 / maxE) * 100}%` }} />
              </div>
              <span className="tfp-val">{n1(r.escaped_per_100)}</span>
            </div>
          ))}
          <TakeawayOf t={s.takeaways.errors_through} />
        </Card>
      </div>
    </>,
  );
}

function room(b: {
  status: string;
  break_even: number | null;
  error_rate_now: number;
}) {
  if (b.status === "never_pays") return -1;
  if (b.status === "always_pays") return 10;
  return (b.break_even ?? 0) - b.error_rate_now;
}
