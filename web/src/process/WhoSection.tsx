// Who does it: the step by option table and how busy each role is (DESIGN.md 4.6).
import { useState } from "react";
import { Card, EmptyState, Section } from "../decision/primitives";
import { usePage } from "./ctx";
import { OptionTags } from "./Marks";
import { TakeawayOf } from "./MoneySection";
import { isOk, movedSteps, visibleOptions } from "./select";
import type { Kind } from "./types";
import { KIND_LABEL, n1, pct, usd } from "./words";
import { KindChip, WhoChip } from "./WhoChip";

const LEGEND: Kind[] = [
  "staff",
  "part_time",
  "outsourced",
  "overseas",
  "agent",
  "system",
  "machine",
];

function WhoMatrix() {
  const { model, all, today: t, sel, pick } = usePage();
  const [wide, setWide] = useState(false);
  const rows = model.steps.filter((m) => !m.external);
  const options = all.filter(isOk).filter((s) => s.kind !== "today");
  const movers = options
    .filter((s) => movedSteps(t, s).length > 0)
    .map((s) => s.id);
  const shown = wide
    ? options
    : visibleOptions(options, [pick?.id, sel?.id, ...movers], 6);
  const cols = [t, ...shown];
  return (
    <div className="tf-card">
      <div
        className="tfp-tbl-wrap"
        tabIndex={0}
        role="region"
        aria-label="Who does each step"
      >
        <table className="tfp-table tfp-matrix" data-testid="who-matrix">
          <thead>
            <tr>
              <th scope="col">Step</th>
              {cols.map((sc) => (
                <th
                  scope="col"
                  key={sc.id}
                  className={"tfp-col" + (sc.id === sel?.id ? " tfp-sel" : "")}
                >
                  {sc.kind === "today" ? "Today" : sc.label}
                  {sc.kind !== "today" && <OptionTags s={sc} />}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((m) => {
              const o = t.steps.find((x) => x.step === m.id);
              return (
                <tr key={m.id}>
                  <td title={m.name}>{m.label}</td>
                  {cols.map((sc) => {
                    const r = sc.steps.find((x) => x.step === m.id);
                    const selCls = sc.id === sel?.id ? " tfp-sel" : "";
                    if (!r || !o) return <td key={sc.id} className={selCls} />;
                    if (sc.id === t.id)
                      return (
                        <td key={sc.id} className={selCls}>
                          <WhoChip
                            resource={r.who.resource}
                            kind={r.who.kind}
                          />
                        </td>
                      );
                    if (!r.present)
                      return (
                        <td key={sc.id} className={"tfp-chg" + selCls}>
                          Removed
                        </td>
                      );
                    if (r.who.resource === o.who.resource)
                      return (
                        <td key={sc.id} className={"tfp-same" + selCls}>
                          same
                        </td>
                      );
                    return (
                      <td key={sc.id} className={"tfp-chg" + selCls}>
                        <WhoChip resource={r.who.resource} kind={r.who.kind} />
                      </td>
                    );
                  })}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {options.length > shown.length || wide ? (
        <button
          type="button"
          className="tfp-linkbtn"
          onClick={() => setWide((v) => !v)}
        >
          {wide ? "Show fewer options" : `Show all ${options.length} options`}
        </button>
      ) : null}
      <div className="tf-legend" style={{ marginTop: 14 }}>
        {LEGEND.map((k) => (
          <KindChip key={k} kind={k} />
        ))}
      </div>
    </div>
  );
}

export function LoadBars() {
  const { today: t, sel } = usePage();
  const s = sel ?? t;
  return (
    <Card
      className="tfp-stack"
      question="How busy is each role?"
      sub={
        s.id === t.id
          ? "Share of the time they have for this work. The line marks 90%, where work starts to pile up."
          : `Share of the time they have for this work. Grey is today. Blue is ${s.label}. The line marks 90%, where work starts to pile up.`
      }
    >
      <div className="tfp-loads" data-testid="load-bars">
        {s.resources.map((r) => {
          const o = t.resources.find((x) => x.id === r.id);
          const full = r.busy != null && r.busy >= 0.9;
          const two = s.id !== t.id;
          const who = `${KIND_LABEL[r.kind]}${r.people ? ` · ${r.people} ${r.people === 1 ? "person" : "people"}` : ""}`;
          if (r.busy == null)
            return (
              <div className="tfp-load" key={r.id}>
                <div className="tfp-nm">
                  {r.label}
                  <small>{who}</small>
                </div>
                <div className="tfp-w" style={{ gridColumn: 2 }}>
                  {n1(r.hours_per_month)} hours of work a month. No limit set.
                </div>
                <div className="tfp-v">{usd(r.cost_per_month)} a month</div>
              </div>
            );
          const before = o?.busy ?? 0;
          const change =
            o && Math.abs(o.hours_per_month - r.hours_per_month) >= 0.1
              ? `, ${o.hours_per_month > r.hours_per_month ? "down" : "up"} from ${n1(o.hours_per_month)}`
              : "";
          return (
            <div className="tfp-load" key={r.id} data-resource={r.id}>
              <div className="tfp-nm">
                {r.label}
                <small>{who}</small>
              </div>
              <div
                className="tfp-bars"
                role="img"
                aria-label={`${r.label}: ${pct(before)} busy today, ${pct(r.busy)} with ${s.label}.`}
              >
                {two && (
                  <div className="tfp-bar">
                    <i style={{ width: `${Math.min(100, before * 100)}%` }} />
                  </div>
                )}
                <div className={"tfp-bar tfp-sel" + (full ? " tfp-full" : "")}>
                  <i style={{ width: `${Math.min(100, r.busy * 100)}%` }} />
                </div>
              </div>
              <div className="tfp-v">
                {two && (
                  <s>
                    {pct(before)} <span aria-hidden="true">→</span>
                  </s>
                )}{" "}
                {pct(r.busy)}
              </div>
              <div className="tfp-w">
                {n1(r.hours_per_month)} of their{" "}
                {n1(r.hours_free_per_month ?? 0)} hours a month for this work
                {two ? change : ""}. {usd(r.cost_per_month)} a month.
                {full && (
                  <>
                    {" "}
                    <b>Full.</b> Work will wait in line.
                  </>
                )}
              </div>
            </div>
          );
        })}
      </div>
      <TakeawayOf t={s.takeaways.who} />
    </Card>
  );
}

export function WhoSection() {
  const { model, sel } = usePage();
  const outside = model.steps.filter((m) => m.external).length;
  return (
    <Section
      id="who"
      eyebrow="Who does the work"
      question="Who does each step in each option?"
      hint={`One row per step your business does. "same" means the same as today.${outside ? ` The ${outside} ${outside === 1 ? "step" : "steps"} done by an outside party are left out.` : ""}`}
    >
      {sel ? (
        <>
          <WhoMatrix />
          <LoadBars />
        </>
      ) : (
        <>
          <EmptyState
            title="Only today is in this file."
            body={<p>Add an option to see who would do each step.</p>}
            fix="twinflow process init"
          />
        </>
      )}
    </Section>
  );
}
