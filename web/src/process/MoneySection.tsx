// Money: where one unit's cost goes (process-report/DESIGN.md 4.3).
import { useState } from "react";
import { Card, Section, Segmented, Takeaway } from "../decision/primitives";
import { useViewState } from "../decision/viewState";
import { usePage } from "./ctx";
import { resourceLabel, stepMeta } from "./select";
import type { BucketMeta, CostByBucket, ScenarioOk, StepRow } from "./types";
import { signedDollars, tone, usd } from "./words";

export function TakeawayOf({
  t,
}: {
  t?: { lead: string; body: string; tone: "info" | "warn" } | null;
}) {
  if (!t) return null;
  return (
    <Takeaway tone={t.tone}>
      <b>{t.lead}</b> {t.body}
    </Takeaway>
  );
}

export function DeltaPill({
  value,
  same = 1,
  format = signedDollars,
}: {
  value: number;
  same?: number;
  format?: (v: number) => string;
}) {
  const t = tone(value, same);
  return (
    <span className={`tf-pill tf-${t}`}>
      {t === "n" ? "same" : format(value)}
    </span>
  );
}

function Stack({
  cost,
  buckets,
  scale,
}: {
  cost: CostByBucket;
  buckets: BucketMeta[];
  scale: number;
}) {
  return (
    <>
      {buckets
        .filter((b) => cost[b.id] > 0.5)
        .map((b) => (
          <span
            key={b.id}
            className={`tfp-b-${b.id}`}
            style={{ width: `${(cost[b.id] / scale) * 100}%` }}
            title={`${b.label}: ${usd(cost[b.id])}`}
          />
        ))}
    </>
  );
}

/** Which option the Money and Steps sections draw: today or the selected one. */
export function useShown(): [
  ScenarioOk,
  ScenarioOk,
  "today" | "sel",
  (v: string) => void,
] {
  const { today: t, sel } = usePage();
  const [show, setShow] = useViewState("show", "sel");
  const s = sel ?? t;
  const which = show === "today" || !sel ? "today" : "sel";
  return [which === "sel" ? s : t, which === "sel" ? t : s, which, setShow];
}

export function ShowSwitch() {
  const { sel } = usePage();
  const [, , which, setShow] = useShown();
  if (!sel) return null;
  return (
    <Segmented
      label="Show"
      options={[
        { value: "today", label: "Today" },
        { value: "sel", label: sel.label },
      ]}
      value={which}
      onChange={setShow}
    />
  );
}

function CostBars() {
  const { model, sel, unit } = usePage();
  const [a, b, which] = useShown();
  const [order, setOrder] = useViewState("order", "cost");
  const [all, setAll] = useState(false);
  const pairs = a.steps
    .map((r) => ({ r, o: b.steps.find((x) => x.step === r.step) as StepRow }))
    .filter((x) => x.r.cost_total > 0.5 || (x.o && x.o.cost_total > 0.5));
  if (order === "cost")
    pairs.sort(
      (x, y) =>
        Math.max(y.r.cost_total, y.o?.cost_total ?? 0) -
        Math.max(x.r.cost_total, x.o?.cost_total ?? 0),
    );
  const max =
    Math.max(
      1,
      ...pairs.map((x) => Math.max(x.r.cost_total, x.o?.cost_total ?? 0)),
    ) * 1.04;
  const free = a.steps.length - pairs.length;
  const shown = pairs.length > 14 && !all ? pairs.slice(0, 12) : pairs;
  const compare = sel && a.id !== b.id;
  const other = which === "sel" ? "today" : (sel?.label ?? "today");
  return (
    <Card className="tfp-cost-card">
      <div className="tfp-card-head">
        <div>
          <h3>Which steps cost the most?</h3>
          <p className="tf-sub">
            Dollars per {unit}.{compare ? ` The grey mark is ${other}.` : ""}
          </p>
        </div>
        <Segmented
          label="Order"
          options={[
            { value: "cost", label: "Biggest first" },
            { value: "flow", label: "In step order" },
          ]}
          value={order === "flow" ? "flow" : "cost"}
          onChange={setOrder}
        />
      </div>
      <div className="tf-legend">
        {model.buckets.map((k) => (
          <span key={k.id} title={k.words}>
            <i className={`tfp-b-${k.id}`} />
            {k.label}
          </span>
        ))}
      </div>
      <div data-testid="cost-bars">
        {shown.map(({ r, o }) => {
          const meta = stepMeta(model, r.step);
          const d = compare ? r.cost_total - (o?.cost_total ?? 0) : 0;
          return (
            <div
              className={"tfp-cb-row" + (r.present ? "" : " tfp-removed")}
              key={r.step}
              data-step={r.step}
            >
              <div className="tfp-nm" title={meta.name}>
                {meta.label}
                <small>
                  {r.present ? resourceLabel(model, r.who.resource) : "removed"}
                </small>
              </div>
              <div className="tfp-track">
                <div className="tfp-stackbar" style={{ width: "100%" }}>
                  <Stack cost={r.cost} buckets={model.buckets} scale={max} />
                </div>
                {compare && o && (
                  <i
                    className="tfp-tick"
                    style={{ left: `${(o.cost_total / max) * 100}%` }}
                    title={`${other}: ${usd(o.cost_total)}`}
                  />
                )}
              </div>
              <div className="tfp-val">{usd(r.cost_total)}</div>
              <div className="tfp-dl">
                {Math.abs(d) >= 1 && <DeltaPill value={d} />}
              </div>
            </div>
          );
        })}
      </div>
      {pairs.length > 14 && (
        <button
          type="button"
          className="tfp-linkbtn"
          onClick={() => setAll((v) => !v)}
        >
          {all ? "Show fewer steps" : `Show ${pairs.length - 12} smaller steps`}
        </button>
      )}
      {free > 0 && (
        <div className="tfp-fold">
          {free} {free === 1 ? "step costs" : "steps cost"} you nothing. The
          customer, the maker or the carrier does them. They still take time:
          see <a href="#steps">Steps</a>.
        </div>
      )}
      <TakeawayOf t={a.takeaways.money} />
    </Card>
  );
}

function BucketSplit() {
  const { model, today: t, sel, unit } = usePage();
  const s = sel ?? t;
  const maxTot = Math.max(
    t.summary.cost_per_job.mean,
    s.summary.cost_per_job.mean,
    1,
  );
  const two = s.id !== t.id;
  const bar = (x: ScenarioOk) => (
    <div
      className="tfp-split-bar"
      style={{ width: `${(x.summary.cost_per_job.mean / maxTot) * 100}%` }}
    >
      {model.buckets
        .filter((k) => x.cost_by_bucket[k.id] > 0.5)
        .map((k) => (
          <span
            key={k.id}
            className={`tfp-b-${k.id}`}
            style={{ flex: x.cost_by_bucket[k.id] }}
            title={`${k.label}: ${usd(x.cost_by_bucket[k.id])}`}
          />
        ))}
    </div>
  );
  const kinds = model.buckets.filter(
    (k) => t.cost_by_bucket[k.id] > 0.5 || s.cost_by_bucket[k.id] > 0.5,
  );
  const e = model.economics;
  const total = s.summary.cost_per_job.mean - t.summary.cost_per_job.mean;
  return (
    <Card
      question="What kind of cost is it?"
      sub={`One ${unit}, split by kind of cost.`}
    >
      <div className="tfp-split-lab">
        <span>Today</span>
        <b>{usd(t.summary.cost_per_job.mean)}</b>
      </div>
      {bar(t)}
      {two && (
        <>
          <div className="tfp-split-lab">
            <span>{s.label}</span>
            <b>{usd(s.summary.cost_per_job.mean)}</b>
          </div>
          {bar(s)}
        </>
      )}
      <table className="tfp-bk">
        <thead>
          <tr>
            <th scope="col">Kind of cost</th>
            <th scope="col">Today</th>
            {two && <th scope="col">New</th>}
            {two && (
              <th scope="col">
                <span className="tf-sr">Change</span>
              </th>
            )}
          </tr>
        </thead>
        <tbody>
          {kinds.map((k) => (
            <tr key={k.id}>
              <td title={k.words}>
                <i className={`tfp-sw tfp-b-${k.id}`} aria-hidden="true" />
                {k.label}
              </td>
              <td className="tfp-val tfp-t">{usd(t.cost_by_bucket[k.id])}</td>
              {two && (
                <td className="tfp-val">{usd(s.cost_by_bucket[k.id])}</td>
              )}
              {two && (
                <td>
                  <DeltaPill
                    value={s.cost_by_bucket[k.id] - t.cost_by_bucket[k.id]}
                  />
                </td>
              )}
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr>
            <td>One {unit}</td>
            <td className="tfp-val tfp-t">
              {usd(t.summary.cost_per_job.mean)}
            </td>
            {two && (
              <td className="tfp-val">{usd(s.summary.cost_per_job.mean)}</td>
            )}
            {two && (
              <td>
                <DeltaPill value={total} />
              </td>
            )}
          </tr>
        </tfoot>
      </table>
      {e.job_value != null &&
        e.contribution_per_job != null &&
        t.summary.margin_per_job != null && (
          <p className="tfp-note">
            You keep {usd(e.contribution_per_job)} from each {usd(e.job_value)}{" "}
            {unit} after materials. After these costs:{" "}
            {usd(t.summary.margin_per_job)} today
            {two && s.summary.margin_per_job != null
              ? `, ${usd(s.summary.margin_per_job)} with this change.`
              : "."}
          </p>
        )}
    </Card>
  );
}

export function MoneySection() {
  const { unit, model } = usePage();
  const quotes = model.economics.win_rate != null;
  return (
    <Section
      id="money"
      eyebrow="Where the money goes"
      question={`What does one ${unit} cost, step by step?`}
      hint={
        quotes
          ? `People time, fees and mistakes for one ${unit} you win. It includes the work on quotes you lose.`
          : `People time, fees and mistakes for one ${unit}.`
      }
      actions={<ShowSwitch />}
    >
      <div className="tfp-grid-a">
        <CostBars />
        <BucketSplit />
      </div>
    </Section>
  );
}
