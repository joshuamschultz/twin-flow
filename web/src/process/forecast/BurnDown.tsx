// "When is today's backlog gone?" (DESIGN.md 4.5.1). A step line of today's units still
// open, with the range across test runs, and dashed drops at the likely and safe dates.
// SVG drawn for the width of its container.
import { ChartFrame } from "../../decision/ChartFrame";
import { Card, Section } from "../../decision/primitives";
import { niceDomain } from "../layout";
import { TakeawayOf } from "../MoneySection";
import { capital, n1, plural } from "../words";
import { axisPos, axisTicks, fmtDay, halfDoneBy } from "./dates";
import type { Forecast, ForecastResults } from "./types";

const H = 250;

/** Whole-unit ticks: a small count splits in three equal steps that end on it (0, 3,
 *  6, 9), a large one uses round steps. */
export function countAxis(n: number): { hi: number; ticks: number[] } {
  if (n <= 15) {
    const step = Math.max(1, Math.ceil(n / 3));
    return { hi: step * 3, ticks: [0, step, step * 2, step * 3] };
  }
  return niceDomain(0, n, 3);
}

function BurnChart({ f, width }: { f: Forecast; width: number }) {
  const padL = 34;
  const padR = width < 520 ? 52 : 70;
  const padT = 26;
  const padB = 26;
  const n = f.burn[0]?.open.mean ?? 0;
  const y0 = countAxis(n);
  const x = (d: string) =>
    padL + axisPos(d, f.as_of, f.horizon_end) * (width - padL - padR);
  const y = (v: number) => padT + (1 - v / y0.hi) * (H - padT - padB);
  const pts = f.burn;
  const endX = x(f.horizon_end);
  const nextX = (i: number) => (i + 1 < pts.length ? x(pts[i + 1].date) : endX);
  let line = `M${x(pts[0].date)},${y(pts[0].open.mean)}`;
  pts.forEach((_, i) => {
    line += `H${nextX(i)}`;
    if (i + 1 < pts.length) line += `V${y(pts[i + 1].open.mean)}`;
  });
  const drops = f.clears.inside_horizon
    ? [
        { date: f.clears.p50, word: "Likely gone", strong: true },
        { date: f.clears.p90, word: "Safe", strong: false },
      ].filter((d): d is { date: string; word: string; strong: boolean } =>
        Boolean(d.date),
      )
    : [];
  const ticks = axisTicks(f.as_of, f.horizon_end);
  return (
    <svg width={width} height={H} aria-hidden="true">
      {y0.ticks.map((t) => (
        <g key={t}>
          <line
            x1={padL}
            x2={endX}
            y1={y(t)}
            y2={y(t)}
            stroke="var(--tf-grid)"
          />
          <text x={padL - 8} y={y(t) + 4} textAnchor="end">
            {t}
          </text>
        </g>
      ))}
      {pts.map((p, i) => (
        <rect
          key={p.date}
          x={x(p.date)}
          width={Math.max(0, nextX(i) - x(p.date))}
          y={y(p.open.high)}
          height={Math.max(0, y(p.open.low) - y(p.open.high))}
          fill="var(--ba-tint-strong)"
        />
      ))}
      <path d={line} fill="none" stroke="var(--tf-gain-fill)" strokeWidth={2} />
      <circle
        cx={x(pts[0].date)}
        cy={y(pts[0].open.mean)}
        r={3.5}
        fill="var(--tf-gain-fill)"
      />
      <text
        className="tfp-strong"
        x={x(pts[0].date)}
        y={y(pts[0].open.mean) - 10}
      >
        {n1(n)} open today
      </text>
      {drops.map((d, i) => {
        const dx = x(d.date);
        const ly = padT + 70 + i * 44;
        const anchor = d.strong ? "end" : "start";
        const tx = d.strong ? dx - 6 : dx + 4;
        return (
          <g key={d.word}>
            <line
              x1={dx}
              x2={dx}
              y1={ly + 6}
              y2={y(0)}
              stroke={d.strong ? "var(--ba-headline)" : "var(--tf-axis)"}
              strokeDasharray="3 3"
            />
            <text
              className={d.strong ? "tfp-strong" : undefined}
              x={tx}
              y={ly - 12}
              textAnchor={anchor}
            >
              {d.word}
            </text>
            <text x={tx} y={ly + 2} textAnchor={anchor}>
              {fmtDay(d.date)}
            </text>
          </g>
        );
      })}
      {ticks.map((t, i) => (
        <text
          key={t.date}
          x={padL + t.pos * (width - padL - padR)}
          y={H - 6}
          textAnchor={i === 0 ? "start" : t.pos > 0.94 ? "end" : "middle"}
        >
          {t.label}
        </text>
      ))}
    </svg>
  );
}

function BurnTable({ f }: { f: Forecast }) {
  return (
    <table className="tf-table">
      <thead>
        <tr>
          <th scope="col">Date</th>
          <th scope="col">Still open, likely</th>
          <th scope="col">Range across test runs</th>
        </tr>
      </thead>
      <tbody>
        {f.burn.map((p) => (
          <tr key={p.date}>
            <td>{fmtDay(p.date)}</td>
            <td>{n1(p.open.mean)}</td>
            <td>
              {n1(p.open.low)} to {n1(p.open.high)}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function PlanDates({
  f,
  unit,
  units,
}: {
  f: Forecast;
  unit: string;
  units: string;
}) {
  const c = f.clears;
  const inside = c.inside_horizon && c.p50 !== null;
  const half = halfDoneBy(f.burn);
  const after = `After ${fmtDay(f.horizon_end)}`;
  const days = (d: number | null) =>
    d === null ? null : `in ${d} working ${plural(d, "day")}`;
  const rows: [string, string, string | null][] = [
    [
      `Last open ${unit} done, likely`,
      inside ? fmtDay(c.p50!) : after,
      inside ? days(c.working_days_p50) : "look further ahead",
    ],
    [
      "To be safe",
      inside && c.p90 ? fmtDay(c.p90) : after,
      inside && c.p90 ? days(c.working_days_p90) : null,
    ],
    ["Half of them done by", half ? fmtDay(half) : after, null],
    [
      "Waiting on other people today",
      String(f.waiting_outside.jobs),
      plural(f.waiting_outside.jobs, unit, units),
    ],
  ];
  return (
    <Card question="The dates to plan on">
      <div className="tfp-kv" data-testid="plan-dates">
        {rows.map(([k, v, small]) => (
          <div key={k}>
            <div className="tfp-k">{k}</div>
            <div className="tfp-v">
              {v}
              {small && <small>{small}</small>}
            </div>
          </div>
        ))}
      </div>
    </Card>
  );
}

export function BacklogSection({ model }: { model: ForecastResults }) {
  const f = model.forecast!;
  const { unit, units } = model.about.process;
  const n = f.burn[0]?.open.mean ?? 0;
  return (
    <Section
      id="backlog"
      eyebrow="The backlog"
      question="When is today's backlog gone?"
      hint={`How many of today's ${n1(n)} ${units} are still open, week by week.`}
    >
      <div className="tfp-grid-a">
        <Card
          question={`How fast do the open ${units} clear?`}
          sub="The line is the likely count. The band is the range across test runs."
        >
          <ChartFrame
            className="tfp-burn"
            label={`${f.takeaways.clears.lead} ${f.takeaways.clears.body}`}
            table={() => <BurnTable f={f} />}
          >
            {(width) => <BurnChart f={f} width={width} />}
          </ChartFrame>
          <p className="tfp-note">
            {capital(units)} that come in after today still take people's time,
            but they are not counted in this line.
          </p>
          <TakeawayOf t={f.takeaways.clears} />
        </Card>
        <PlanDates f={f} unit={unit} units={units} />
      </div>
    </Section>
  );
}
