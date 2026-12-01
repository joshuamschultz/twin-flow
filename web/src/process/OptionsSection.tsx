// Time and cost: every option at once (process-report/DESIGN.md 4.4).
import { useRef, useState, type KeyboardEvent } from "react";
import { ChartFrame } from "../decision/ChartFrame";
import { Card, EmptyState, Section } from "../decision/primitives";
import { usePage } from "./ctx";
import { niceDomain, spreadLabels } from "./layout";
import { markKind, Mark, OptionTags, optionName, type MarkKind } from "./Marks";
import { TakeawayOf } from "./MoneySection";
import { isOk, rankByMoney } from "./select";
import type { ScenarioOk } from "./types";
import {
  fasterSlower,
  lessMore,
  moreFewer,
  n1,
  paybackWords,
  tone,
  usd,
} from "./words";

const COLOR: Record<MarkKind, string> = {
  today: "var(--tf-today)",
  pick: "var(--tf-pick)",
  ok: "var(--ba-headline)",
  no: "var(--tf-loss)",
  yours: "var(--tf-yours)",
};

function MarkShape({
  kind,
  cx,
  cy,
}: {
  kind: MarkKind;
  cx: number;
  cy: number;
}) {
  const c = COLOR[kind];
  if (kind === "today")
    return (
      <circle
        cx={cx}
        cy={cy}
        r={6}
        fill="var(--ba-surface)"
        stroke={c}
        strokeWidth={3}
      />
    );
  if (kind === "yours")
    return (
      <rect
        x={cx - 6}
        y={cy - 6}
        width={12}
        height={12}
        rx={2}
        fill="var(--ba-surface)"
        stroke={c}
        strokeWidth={3}
      />
    );
  if (kind === "no")
    return (
      <circle
        cx={cx}
        cy={cy}
        r={6.5}
        fill="var(--ba-surface)"
        stroke={c}
        strokeWidth={2}
        strokeDasharray="3 2"
      />
    );
  return (
    <circle
      cx={cx}
      cy={cy}
      r={7}
      fill={c}
      stroke="var(--ba-surface)"
      strokeWidth={2}
    />
  );
}

function TradeoffChart({ options }: { options: ScenarioOk[] }) {
  const { today: t, sel, select, unit, model, pick } = usePage();
  const refs = useRef<Record<string, SVGGElement | null>>({});
  const [hover, setHover] = useState<string | null>(null);
  const many = options.length > 8;
  const named = new Set(
    [
      t.id,
      pick?.id,
      sel?.id,
      ...options
        .filter(
          (o) => o.tags.includes("cheapest") || o.tags.includes("fastest"),
        )
        .map((o) => o.id),
    ].filter(Boolean) as string[],
  );
  const byCost = [...options].sort(
    (a, b) => a.summary.cost_per_job.mean - b.summary.cost_per_job.mean,
  );
  const label =
    model.takeaways.options.lead + " " + model.takeaways.options.body;
  const table = () => (
    <table className="tf-table">
      <thead>
        <tr>
          <th scope="col">Option</th>
          <th scope="col">Cost per {unit}</th>
          <th scope="col">Days, normal {unit}</th>
          <th scope="col">Days, slow {unit}</th>
        </tr>
      </thead>
      <tbody>
        {options.map((o) => (
          <tr key={o.id}>
            <td>{o.label}</td>
            <td>{usd(o.summary.cost_per_job.mean)}</td>
            <td>{n1(o.summary.lead_days.p50)}</td>
            <td>{n1(o.summary.lead_days.p90)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
  const move = (e: KeyboardEvent, id: string) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      select(id);
      return;
    }
    const at = byCost.findIndex((o) => o.id === id);
    const next =
      e.key === "ArrowDown" || e.key === "ArrowLeft"
        ? at - 1
        : e.key === "ArrowUp" || e.key === "ArrowRight"
          ? at + 1
          : null;
    if (next === null) return;
    e.preventDefault();
    const o = byCost[(next + byCost.length) % byCost.length];
    refs.current[o.id]?.focus();
  };
  return (
    <ChartFrame label={label} table={table} interactive>
      {(w) => {
        const labelled = options.filter(
          (o) => !many || named.has(o.id) || o.id === hover,
        );
        const m = { l: 54, r: w < 560 ? 130 : 178, t: 26, b: 40 };
        const H = Math.max(340, m.t + m.b + labelled.length * 32 + 10);
        const xs = options.flatMap((s) => [
          s.summary.lead_days.p50,
          s.summary.lead_days.p90,
        ]);
        const ys = options.map((s) => s.summary.cost_per_job.mean);
        const dx = niceDomain(Math.min(...xs) - 1, Math.max(...xs), 5);
        const dy = niceDomain(
          Math.min(...ys) * 0.95,
          Math.max(...ys) * 1.03,
          4,
        );
        const X = (v: number) =>
          m.l + ((v - dx.lo) / (dx.hi - dx.lo)) * (w - m.l - m.r);
        const Y = (v: number) =>
          H - m.b - ((v - dy.lo) / (dy.hi - dy.lo)) * (H - m.t - m.b);
        const tx = X(t.summary.lead_days.p50);
        const ty = Y(t.summary.cost_per_job.mean);
        const ly = spreadLabels(
          labelled.map((o) => Y(o.summary.cost_per_job.mean)),
          32,
          m.t + 6,
          H - m.b - 8,
        );
        const labelY = new Map(labelled.map((o, i) => [o.id, ly[i]]));
        const lx = w - m.r + 14;
        const maxChars = w < 560 ? 16 : 25;
        return (
          <svg width={w} height={H}>
            <rect
              x={m.l}
              y={ty}
              width={Math.max(0, tx - m.l)}
              height={Math.max(0, H - m.b - ty)}
              fill="var(--ba-tint)"
            />
            {dy.ticks.map((v) => (
              <g key={`y${v}`}>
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
                  {usd(v)}
                </text>
              </g>
            ))}
            {dx.ticks.map((v) => (
              <text
                key={`x${v}`}
                className="tf-m"
                x={X(v)}
                y={H - m.b + 16}
                textAnchor="middle"
              >
                {n1(v)}
              </text>
            ))}
            <line
              x1={tx}
              x2={tx}
              y1={m.t}
              y2={H - m.b}
              stroke="var(--tf-axis)"
              strokeDasharray="3 3"
            />
            <line
              x1={m.l}
              x2={w - m.r}
              y1={ty}
              y2={ty}
              stroke="var(--tf-axis)"
              strokeDasharray="3 3"
            />
            <text
              x={m.l + 6}
              y={Math.min(H - m.b - 6, ty + 16)}
              className="tf-strong"
              style={{ fill: "var(--tf-gain)" }}
            >
              Cheaper and faster
            </text>
            <text x={w - m.r - 6} y={m.t + 10} textAnchor="end">
              Costs more and slower
            </text>
            <text x={(m.l + w - m.r) / 2} y={H - 4} textAnchor="middle">
              Working days, start to finish → slower
            </text>
            <text x={12} y={m.t - 10}>
              Cost per {unit}
            </text>
            {options.map((o) => {
              const k = markKind(o);
              const cx = X(o.summary.lead_days.p50);
              const cy = Y(o.summary.cost_per_job.mean);
              const px = X(o.summary.lead_days.p90);
              const isSel = o.id === sel?.id;
              const c = COLOR[k];
              const yLab = labelY.get(o.id);
              const name = optionName(o, model.economics.jobs_per_month);
              const tags = o.tags.includes("pick")
                ? " Pick."
                : o.kind === "custom"
                  ? " Yours."
                  : !o.qualifies.ok
                    ? " Fails a check."
                    : "";
              const aria = `${name}: ${usd(o.summary.cost_per_job.mean)} per ${unit}, ${n1(o.summary.lead_days.p50)} days.${tags}`;
              const interactive = o.kind !== "today";
              return (
                <g
                  key={o.id}
                  ref={(el) => {
                    refs.current[o.id] = el;
                  }}
                  className={
                    "tfp-mark" + (o.kind === "custom" ? " tfp-new" : "")
                  }
                  data-option={o.id}
                  role={interactive ? "button" : "img"}
                  tabIndex={interactive ? 0 : -1}
                  aria-label={aria}
                  aria-pressed={interactive ? isSel : undefined}
                  onClick={interactive ? () => select(o.id) : undefined}
                  onKeyDown={(e) => move(e, o.id)}
                  onMouseEnter={() => setHover(o.id)}
                  onMouseLeave={() => setHover(null)}
                  onFocus={() => setHover(o.id)}
                  onBlur={() => setHover(null)}
                  style={{ cursor: interactive ? "pointer" : "default" }}
                >
                  <title>{aria}</title>
                  <line
                    x1={cx}
                    x2={px}
                    y1={cy}
                    y2={cy}
                    stroke={c}
                    strokeOpacity={0.5}
                    strokeWidth={1.5}
                  />
                  <line
                    x1={px}
                    x2={px}
                    y1={cy - 4}
                    y2={cy + 4}
                    stroke={c}
                    strokeOpacity={0.5}
                    strokeWidth={1.5}
                  />
                  <circle
                    className="tfp-ring"
                    cx={cx}
                    cy={cy}
                    r={12}
                    fill="transparent"
                    stroke="var(--ba-accent)"
                    strokeOpacity={isSel ? 0.5 : 0}
                  />
                  <MarkShape kind={k} cx={cx} cy={cy} />
                  {yLab !== undefined && (
                    <>
                      <path
                        d={`M${px + 3} ${cy} L${lx - 12} ${cy} L${lx - 4} ${yLab - 2}`}
                        fill="none"
                        stroke="var(--tf-axis)"
                        strokeDasharray="1 3"
                      />
                      <text
                        x={lx}
                        y={yLab - 3}
                        className={
                          k === "pick" || isSel ? "tf-strong" : undefined
                        }
                      >
                        {name.length > maxChars
                          ? name.slice(0, maxChars - 1) + "…"
                          : name}
                      </text>
                      <text className="tf-m" x={lx} y={yLab + 10}>
                        {usd(o.summary.cost_per_job.mean)} ·{" "}
                        {n1(o.summary.lead_days.p50)} d
                      </text>
                    </>
                  )}
                </g>
              );
            })}
          </svg>
        );
      }}
    </ChartFrame>
  );
}

function OptionList() {
  const { model, all, today: t, sel, select, unit } = usePage();
  const [more, setMore] = useState(false);
  const ranked = rankByMoney(all);
  const failed = all.filter((s) => s.status === "failed");
  const reason = (id: string) =>
    model.verdict.not_picked.find((x) => x.scenario === id)?.reason ?? "";
  const keep = ranked.slice(0, 6);
  if (sel && !keep.some((s) => s.id === sel.id)) keep[keep.length - 1] = sel;
  const rows =
    more || ranked.length <= 6
      ? ranked
      : ranked.filter((s) => keep.includes(s));
  const jpm = model.economics.jobs_per_month;
  return (
    <Card
      question="How does each option compare to today?"
      sub={`Best money first. Today: ${usd(t.summary.cost_per_job.mean)} per ${unit}, ${n1(t.summary.lead_days.p50)} days, ${Math.round(t.summary.escaped_per_100.mean)} wrong in 100.`}
    >
      <div data-testid="option-list">
        {rows.map((s) => {
          const v = s.vs_today!;
          const otherVolume = Math.abs(s.volume_x - 1) > 1e-9;
          const pay = otherVolume ? null : paybackWords(s.payback?.months ?? 0);
          const why = s.tags.includes("pick")
            ? model.verdict.why
            : s.kind === "custom"
              ? `Your quick run of ${v.sure.runs}. ${otherVolume ? `Run at ${n1(s.volume_x * jpm)} a month. Today is ${n1(jpm)}. ` : ""}${s.qualifies.ok ? "Passes both checks." : (s.qualifies.reasons[0] ?? "")}`
              : `Not picked. ${reason(s.id) || s.qualifies.reasons[0] || ""}`;
          return (
            <button
              type="button"
              key={s.id}
              className={"tfp-opt" + (s.kind === "custom" ? " tfp-new" : "")}
              aria-pressed={s.id === sel?.id}
              data-option={s.id}
              onClick={() => select(s.id)}
            >
              <Mark kind={markKind(s)} />
              <span className="tfp-nm">
                {optionName(s, jpm)}
                <OptionTags s={s} />
              </span>
              <span className="tfp-pills">
                <span className={`tf-pill tf-${tone(v.cost_per_job.mean)}`}>
                  {lessMore(v.cost_per_job.mean)}
                  {otherVolume ? ` per ${unit}` : ""}
                </span>
                <span className={`tf-pill tf-${tone(v.lead_days_p50.mean)}`}>
                  {fasterSlower(v.lead_days_p50.mean)}
                </span>
                <span className={`tf-pill tf-${tone(v.escaped_per_100.mean)}`}>
                  {moreFewer(v.escaped_per_100.mean)}
                </span>
                {pay && <span className="tf-pill tf-n">{pay}</span>}
              </span>
              <span className={"tfp-why" + (s.qualifies.ok ? "" : " tfp-no")}>
                {why}
              </span>
            </button>
          );
        })}
        {failed.map((s) => (
          <div className="tfp-opt tfp-failed" key={s.id} data-option={s.id}>
            <Mark kind="no" />
            <span className="tfp-nm">{s.label}</span>
            <span className="tfp-why tfp-no">
              Could not run. {s.status === "failed" ? s.problem : ""}
            </span>
          </div>
        ))}
      </div>
      {ranked.length > 6 && (
        <button
          type="button"
          className="tfp-linkbtn"
          onClick={() => setMore((v) => !v)}
        >
          {more
            ? "Show fewer options"
            : `Show ${ranked.length - 6} more options`}
        </button>
      )}
      <p className="tfp-note">
        <b>How we pick.</b> {model.verdict.rule}
      </p>
    </Card>
  );
}

export function OptionsSection() {
  const { all, model, units } = usePage();
  const options = all.filter(isOk);
  const hasCustom = options.some((o) => o.kind === "custom");
  return (
    <Section
      id="options"
      eyebrow="Time and cost"
      question="Which option is cheaper, and which is faster?"
      hint={`Every option faced the same ${units}. Down is cheaper. Left is faster. Click one to compare it with today everywhere on this page.`}
    >
      {options.length < 2 ? (
        <EmptyState
          title="There is no option to compare yet."
          body={
            <p>Add a change to your twin file and make this report again.</p>
          }
          fix="twinflow process init"
        />
      ) : (
        <div className="tfp-grid-b">
          <Card
            question="Where does each option land?"
            sub={`Cost per ${model.about.process.unit} and working days from start to finish. The thin line reaches a slow ${model.about.process.unit}: 9 in 10 finish sooner.`}
          >
            <TradeoffChart options={options} />
            <div className="tf-legend" style={{ marginTop: 10 }}>
              {(
                [
                  ["today", "Today"],
                  ["pick", "Pick"],
                  ["ok", "Passes both checks"],
                  ["no", "Fails a check"],
                  ...(hasCustom ? [["yours", "Yours"]] : []),
                ] as [MarkKind, string][]
              ).map(([k, l]) => (
                <span key={k} className="tfp-legend-mk">
                  <Mark kind={k} />
                  {l}
                </span>
              ))}
            </div>
            <TakeawayOf t={model.takeaways.options} />
          </Card>
          <OptionList />
        </div>
      )}
    </Section>
  );
}
