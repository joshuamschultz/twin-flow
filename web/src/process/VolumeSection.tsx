// Getting busier: cost and speed by volume, and who runs out of time first (DESIGN.md 4.8).
import { ChartFrame } from "../decision/ChartFrame";
import { Card, EmptyState, Section } from "../decision/primitives";
import { usePage } from "./ctx";
import { niceDomain } from "./layout";
import { TakeawayOf } from "./MoneySection";
import { byId, isOk, sweepFor } from "./select";
import type { SweepPoint, SweepScenario } from "./types";
import { capital, n1, pct, usd } from "./words";

type Metric = "cost_per_job" | "lead_days_p50";

function VolumeChart({
  metric,
  base,
  other,
  otherLabel,
}: {
  metric: Metric;
  base: SweepScenario;
  other: SweepScenario | null;
  otherLabel: string;
}) {
  const { model, unit, units } = usePage();
  const money = metric === "cost_per_job";
  const fmt = (v: number) => (money ? usd(v) : `${n1(v)} d`);
  const goal = model.economics.target_jobs_per_month;
  const now = model.economics.jobs_per_month;
  const lines = [
    { s: base, label: "Today", color: "var(--tf-today)", strong: false },
  ];
  if (other)
    lines.push({
      s: other,
      label: otherLabel,
      color: "var(--tf-pick)",
      strong: true,
    });
  const label = `${money ? `Cost per ${unit}` : "Days from start to finish"} from ${n1(base.points[0].jobs_per_month)} to ${n1(base.points[base.points.length - 1].jobs_per_month)} ${units} a month, today${other ? ` and ${otherLabel}` : ""}.`;
  const table = () => (
    <table className="tf-table">
      <thead>
        <tr>
          <th scope="col">{capital(units)} a month</th>
          {lines.map((l) => (
            <th scope="col" key={l.label}>
              {l.label}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {base.points.map((p, i) => (
          <tr key={p.x}>
            <td>{n1(p.jobs_per_month)}</td>
            {lines.map((l) => (
              <td key={l.label}>
                {l.s.points[i] ? fmt(l.s.points[i][metric]) : ""}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
  return (
    <ChartFrame label={label} table={table}>
      {(w) => {
        const H = 230;
        const m = { l: 52, r: w < 420 ? 84 : 118, t: 16, b: 36 };
        const pts = lines.flatMap((l) => l.s.points);
        const xs = base.points.map((p) => p.jobs_per_month);
        const vals = pts.map((p) => p[metric]);
        const dy = niceDomain(
          Math.min(...vals) * (money ? 0.85 : 0.9),
          Math.max(...vals),
          4,
        );
        const x0 = Math.min(...xs);
        const x1 = Math.max(...xs);
        const X = (v: number) =>
          m.l + ((v - x0) / (x1 - x0 || 1)) * (w - m.l - m.r);
        const Y = (v: number) =>
          H - m.b - ((v - dy.lo) / (dy.hi - dy.lo)) * (H - m.t - m.b);
        const last = (s: SweepScenario) => s.points[s.points.length - 1];
        const close = other
          ? Math.abs(Y(last(base)[metric]) - Y(last(other)[metric])) < 28
          : false;
        const up = other ? last(base)[metric] >= last(other)[metric] : true;
        const marks: [number, string][] = [[now, "today"]];
        if (goal && goal >= x0 && goal <= x1 && goal !== now)
          marks.push([goal, "your goal"]);
        const path = (ps: SweepPoint[]) =>
          ps
            .map(
              (p, i) =>
                `${i ? "L" : "M"}${X(p.jobs_per_month)} ${Y(p[metric])}`,
            )
            .join(" ");
        return (
          <svg width={w} height={H} aria-hidden="true">
            {dy.ticks.map((v) => (
              <g key={v}>
                <line
                  x1={m.l}
                  x2={w - m.r}
                  y1={Y(v)}
                  y2={Y(v)}
                  stroke="var(--tf-grid)"
                />
                <text
                  className="tf-m"
                  x={m.l - 8}
                  y={Y(v) + 4}
                  textAnchor="end"
                >
                  {money ? usd(v) : `${n1(v)} d`}
                </text>
              </g>
            ))}
            {marks.map(([v, l]) => (
              <g key={l}>
                <line
                  x1={X(v)}
                  x2={X(v)}
                  y1={m.t}
                  y2={H - m.b}
                  stroke="var(--tf-axis)"
                  strokeDasharray="3 3"
                />
                <text x={X(v) + 4} y={m.t + 8}>
                  {l}
                </text>
              </g>
            ))}
            {xs.map((v) => (
              <text
                key={v}
                className="tf-m"
                x={X(v)}
                y={H - m.b + 16}
                textAnchor="middle"
              >
                {n1(v)}
              </text>
            ))}
            <text x={(m.l + w - m.r) / 2} y={H - 2} textAnchor="middle">
              {units} a month
            </text>
            {lines.map((l, k) => {
              const end = last(l.s);
              const dy2 = close ? ((k === 0) === up ? -14 : 16) : 0;
              const name =
                l.label.length > 17 ? l.label.slice(0, 16) + "…" : l.label;
              return (
                <g
                  key={l.label}
                  className={
                    k === 1 && l.s.scenario.startsWith("custom")
                      ? "tfp-new"
                      : undefined
                  }
                >
                  <path
                    d={path(l.s.points)}
                    fill="none"
                    stroke={l.color}
                    strokeWidth={l.strong ? 2.5 : 2}
                  />
                  {l.s.points.map((p) => (
                    <circle
                      key={p.x}
                      cx={X(p.jobs_per_month)}
                      cy={Y(p[metric])}
                      r={3}
                      fill="var(--ba-surface)"
                      stroke={l.color}
                      strokeWidth={2}
                    />
                  ))}
                  <text
                    x={X(end.jobs_per_month) + 8}
                    y={Y(end[metric]) + dy2}
                    className={l.strong ? "tf-strong" : undefined}
                  >
                    {name}
                  </text>
                  <text
                    className="tf-m"
                    x={X(end.jobs_per_month) + 8}
                    y={Y(end[metric]) + dy2 + 13}
                  >
                    {fmt(end[metric])}
                  </text>
                </g>
              );
            })}
          </svg>
        );
      }}
    </ChartFrame>
  );
}

function BusyStrip({ sweep, label }: { sweep: SweepScenario; label: string }) {
  const { model, all, units } = usePage();
  const limit = model.volume_sweep?.busy_limit ?? 0.9;
  const goal = model.economics.target_jobs_per_month;
  const shown = byId(all, sweep.scenario);
  const roles = (isOk(shown) ? shown.resources : [])
    .filter((r) => r.busy != null)
    .filter((r) => sweep.points.some((p) => p.busy[r.id] !== undefined));
  const cols = sweep.points.length;
  const style = { ["--tfp-cols" as string]: cols };
  return (
    <div
      data-testid="busy-strip"
      role="table"
      aria-label={`How full each role is at each volume, with ${label}.`}
    >
      <div className="tfp-busy tfp-head" style={style} role="row">
        <span
          className="tfp-nm"
          role="columnheader"
          style={{ fontWeight: 400, color: "var(--tf-meta)", fontSize: 12.5 }}
        >
          {capital(units)} a month
        </span>
        {sweep.points.map((p) => (
          <div className="tfp-c" key={p.x} role="columnheader">
            <b>{n1(p.jobs_per_month)}</b>
            {p.x === 1
              ? "today"
              : goal && Math.abs(p.jobs_per_month - goal) < 1e-6
                ? "your goal"
                : " "}
          </div>
        ))}
      </div>
      {roles.map((r) => (
        <div className="tfp-busy" style={style} key={r.id} role="row">
          <span className="tfp-nm" role="rowheader">
            {r.label}
          </span>
          {sweep.points.map((p) => {
            const b = p.busy[r.id] ?? 0;
            const cls =
              b >= limit
                ? " tfp-full"
                : b >= 0.6
                  ? " tfp-b3"
                  : b >= 0.3
                    ? " tfp-b2"
                    : "";
            return (
              <div className={"tfp-c" + cls} key={p.x} role="cell">
                {b >= limit ? "Full" : pct(b)}
              </div>
            );
          })}
        </div>
      ))}
    </div>
  );
}

export function VolumeSection() {
  const {
    model,
    all,
    sel,
    pick,
    sweeps,
    live,
    testVolume,
    unit,
    units,
    todayOnly,
  } = usePage();
  const e = model.economics;
  const hint = `We ran ${todayOnly ? "today's way of working" : "each option"} from half of today's ${units} to three times as many. You do ${n1(e.jobs_per_month)} a month now${e.target_jobs_per_month ? ` and want ${n1(e.target_jobs_per_month)}` : ""}.`;
  const section = (body: React.ReactNode) => (
    <Section
      id="volume"
      eyebrow="Getting busier"
      question="What happens when you get busier?"
      hint={hint}
    >
      {body}
    </Section>
  );
  if (!model.volume_sweep)
    return section(
      <EmptyState
        title="This run did not test other volumes."
        fix="twinflow process sweep"
      />,
    );
  if (!sel && !todayOnly)
    return section(
      <EmptyState
        title="Only today is in this file."
        body={<p>Add an option to test it at other volumes.</p>}
        fix="twinflow process init"
      />,
    );
  const base = sweepFor(model, sweeps, "today");
  if (!base)
    return section(
      <EmptyState
        title="This run did not test today at other volumes."
        fix="twinflow process sweep"
      />,
    );
  const own = sel ? sweepFor(model, sweeps, sel.id) : undefined;
  const fallback = pick ? sweepFor(model, sweeps, pick.id) : undefined;
  const sw = sel ? (own ?? fallback ?? null) : null;
  const shown = sw ? byId(all, sw.scenario) : undefined;
  const shownLabel = shown?.label ?? "Today";
  const strip = sw ?? base;
  const stripScenario = byId(all, strip.scenario);
  return section(
    <>
      {sel && !own && (
        <p className="tfp-note-lead">
          {sel.kind === "custom"
            ? "Your mix was a quick run. It has not been tested at other volumes yet."
            : `${sel.label} was not tested at other volumes.`}
          {shown ? ` Showing ${shown.label}.` : ""}
          {sel.kind === "custom" && live && (
            <>
              {" "}
              <button
                type="button"
                className="tfp-linkbtn"
                onClick={() => testVolume(sel.id)}
              >
                Test my mix at every volume
              </button>
            </>
          )}
        </p>
      )}
      <div className="tfp-grid2">
        <Card
          question={`Does one ${unit} cost more or less?`}
          sub={`Cost per ${unit}, by ${units} a month.`}
        >
          <VolumeChart
            metric="cost_per_job"
            base={base}
            other={sw}
            otherLabel={shownLabel}
          />
        </Card>
        <Card
          question="Does it get slower?"
          sub={`Working days from start to finish, for a normal ${unit}.`}
        >
          <VolumeChart
            metric="lead_days_p50"
            base={base}
            other={sw}
            otherLabel={shownLabel}
          />
        </Card>
      </div>
      <Card
        className="tfp-stack"
        question="Who runs out of time first?"
        sub={`How full each role is at each volume, with ${stripScenario?.label ?? "today"}. At 90% and up, work piles up.`}
      >
        <BusyStrip sweep={strip} label={stripScenario?.label ?? "today"} />
        <TakeawayOf
          t={isOk(stripScenario) ? stripScenario.takeaways.volume : undefined}
        />
      </Card>
    </>,
  );
}
