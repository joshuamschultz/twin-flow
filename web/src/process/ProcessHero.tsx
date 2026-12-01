// The hero (process-report/DESIGN.md 4.1). It never changes with the selected option: it
// is always the verdict from the file.
import type { ReactNode } from "react";
import { ChartFrame } from "../decision/ChartFrame";
import { ConfidenceBadge } from "../decision/hero";
import { EmptyState, SectionLink } from "../decision/primitives";
import { usePage } from "./ctx";
import { movedSteps } from "./select";
import type { Kind, ScenarioOk } from "./types";
import { dollars, heroMonths, n1, plural, signedDollars, usd } from "./words";

function Figure(props: {
  value: ReactNode;
  small?: string;
  label: string;
  foot: ReactNode;
  warn?: boolean;
}) {
  return (
    <div className="tfp-fig">
      <div className={"tfp-v" + (props.warn ? " tfp-warn" : "")}>
        {props.value}
        {props.small && <small>{props.small}</small>}
      </div>
      <div className="tfp-k">{props.label}</div>
      <div className="tfp-ft">{props.foot}</div>
    </div>
  );
}

const Arrow = () => (
  <>
    {" "}
    <span aria-hidden="true">→</span>
    <span className="tf-sr"> to </span>{" "}
  </>
);

function PickFigures({ p }: { p: ScenarioOk }) {
  const { today: t, unit, units } = usePage();
  const v = p.vs_today!;
  const dc = v.cost_per_job.mean;
  const dd = v.lead_days_p50.mean;
  const de = v.escaped_per_100.mean;
  const months = p.payback?.months ?? null;
  const sameCost = Math.round(dc) === 0;
  const sameDays = Math.abs(dd) < 0.05;
  const sameErr = Math.abs(de) < 0.5;
  return (
    <div className="tfp-figs" data-testid="hero-figures">
      <Figure
        value={sameCost ? "Same" : dollars(dc)}
        small={sameCost ? undefined : dc < 0 ? "less" : "more"}
        warn={dc > 0.5}
        label={`per ${unit}`}
        foot={
          <>
            {usd(t.summary.cost_per_job.mean)}
            <Arrow />
            {usd(p.summary.cost_per_job.mean)}
          </>
        }
      />
      <Figure
        value={sameDays ? "Same" : n1(Math.abs(dd))}
        small={
          sameDays
            ? undefined
            : `${plural(Math.round(Math.abs(dd) * 10) / 10, "day")} ${dd < 0 ? "faster" : "slower"}`
        }
        warn={dd > 0.05}
        label="start to finish"
        foot={
          <>
            {n1(t.summary.lead_days.p50)}
            <Arrow />
            {n1(p.summary.lead_days.p50)} working days
          </>
        }
      />
      {months === 0 ? (
        <Figure
          value="Right away"
          label="to pay back"
          foot="nothing to set up"
        />
      ) : (
        <Figure
          value={months === null ? "Never" : heroMonths(months)}
          small={
            months === null ? undefined : plural(heroMonths(months), "month")
          }
          warn={months === null}
          label="to pay back"
          foot={`${usd(p.build_cost)} to set up`}
        />
      )}
      <Figure
        value={sameErr ? "Same" : Math.round(Math.abs(de))}
        small={sameErr ? undefined : de > 0 ? "more" : "fewer"}
        warn={de >= 0.5}
        label={`wrong ${units} reach the customer`}
        foot={
          sameErr ? (
            `${Math.round(t.summary.escaped_per_100.mean)} in 100, as today`
          ) : (
            <>
              {Math.round(t.summary.escaped_per_100.mean)}
              <Arrow />
              {Math.round(p.summary.escaped_per_100.mean)} in 100
            </>
          )
        }
      />
    </div>
  );
}

export function TodayFigures({ t }: { t: ScenarioOk }) {
  const { unit, units } = usePage();
  const s = t.summary;
  return (
    <div className="tfp-figs" data-testid="hero-figures">
      <Figure
        value={usd(s.cost_per_job.mean)}
        label={`per ${unit}`}
        foot="people, fees and mistakes"
      />
      <Figure
        value={n1(s.lead_days.p50)}
        small="days"
        label="start to finish"
        foot={`a slow ${unit}: ${n1(s.lead_days.p90)} days`}
      />
      <Figure
        value={Math.round(s.escaped_per_100.mean)}
        small="in 100"
        label={`wrong ${units} reach the customer`}
        foot="today"
      />
      <Figure
        value={n1(s.touch_hours_per_job)}
        small="hours"
        label={`hands-on per ${unit}`}
        foot="your own people"
      />
    </div>
  );
}

/** One dot per test run: the option's cost per unit minus today's. Left of zero is cheaper. */
function CostDots({ p }: { p: ScenarioOk }) {
  const { unit } = usePage();
  const v = p.vs_today!;
  const gaps = v.sure.gaps;
  const right = gaps.filter((g) => g > 0).length;
  const caption =
    right === 0
      ? `Each dot is one test run. All ${gaps.length} dots are left of zero, so the change was cheaper every time.`
      : `Each dot is one test run. ${right} of ${gaps.length} dots are right of zero. In those runs today was cheaper.`;
  const table = () => (
    <table className="tf-table">
      <thead>
        <tr>
          <th scope="col">Test run</th>
          <th scope="col">Cost per {unit} vs today</th>
        </tr>
      </thead>
      <tbody>
        {gaps.map((g, i) => (
          <tr key={i}>
            <td>Run {i + 1}</td>
            <td>{signedDollars(g)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
  return (
    <>
      <ChartFrame label={caption} table={table}>
        {(width) => {
          const H = 56;
          const lo = Math.min(...gaps, v.cost_per_job.low, 0);
          const hi = Math.max(...gaps, v.cost_per_job.high, 0);
          const span = hi - lo || 1;
          const padL = 8;
          const padR = 64;
          const x = (d: number) =>
            padL + ((d - lo) / span) * (width - padL - padR);
          return (
            <svg width={width} height={H} aria-hidden="true">
              <rect
                x={x(v.cost_per_job.low)}
                y={8}
                width={Math.max(
                  1,
                  x(v.cost_per_job.high) - x(v.cost_per_job.low),
                )}
                height={22}
                fill="rgba(156,194,255,.18)"
                rx={2}
              />
              <line x1={x(0)} x2={x(0)} y1={2} y2={36} stroke="#8fa6c4" />
              <text x={x(0)} y={50} textAnchor="end">
                $0, same as today
              </text>
              {gaps.map((d, i) => (
                <circle
                  key={i}
                  cx={x(d)}
                  cy={12 + ((i * 7) % 15)}
                  r={3.2}
                  fill="#9cc2ff"
                  fillOpacity={0.85}
                />
              ))}
              <line
                x1={x(v.cost_per_job.mean)}
                x2={x(v.cost_per_job.mean)}
                y1={4}
                y2={34}
                stroke="#fff"
                strokeWidth={2}
              />
              <text
                className="tf-m"
                x={x(v.cost_per_job.mean)}
                y={50}
                textAnchor="middle"
                style={{ fill: "#fff" }}
              >
                average {signedDollars(v.cost_per_job.mean)}
              </text>
              <text x={padL} y={50}>
                ← cheaper
              </text>
            </svg>
          );
        }}
      </ChartFrame>
      <div className="tfp-dots-cap">{caption}</div>
    </>
  );
}

function rangeWords(low: number, high: number, unit: string): string {
  if (high < 0)
    return `The saving is likely between ${dollars(high)} and ${dollars(low)} per ${unit}.`;
  if (low > 0)
    return `It likely costs between ${dollars(low)} and ${dollars(high)} more per ${unit}.`;
  return `It is likely between ${dollars(low)} less and ${dollars(high)} more per ${unit}.`;
}

function ledeFor(p: ScenarioOk, unit: string, units: string): ReactNode {
  const v = p.vs_today!;
  const dc = v.cost_per_job.mean;
  const dd = v.lead_days_p50.mean;
  const cost =
    Math.round(dc) === 0
      ? "about the same"
      : `${dollars(dc)} ${dc < 0 ? "less" : "more"}`;
  const days =
    Math.abs(dd) < 0.05
      ? null
      : `${n1(Math.abs(dd))} ${plural(Math.round(Math.abs(dd) * 10) / 10, "day")} ${dd < 0 ? "sooner" : "later"}`;
  return (
    <>
      Each {unit} costs <b>{cost}</b>
      {days ? (
        <>
          {" "}
          and is done <b>{days}</b> than today.
        </>
      ) : (
        " and takes about as long as today."
      )}{" "}
      It was cheaper in{" "}
      <b>
        {v.sure.wins} of {v.sure.runs}
      </b>{" "}
      test runs on the same {units}.
    </>
  );
}

const HELPER_WORDS: Partial<Record<Kind, [string, string]>> = {
  agent: ["an AI agent", "AI agents"],
  outsourced: ["an outside firm", "outside firms"],
  overseas: ["an overseas team", "an overseas team"],
  system: ["software", "software"],
  machine: ["a machine", "machines"],
  staff: ["other staff", "other staff"],
  part_time: ["part-time help", "part-time help"],
};

function ChangeCard({ p }: { p: ScenarioOk }) {
  const { today: t, unit } = usePage();
  const moved = movedSteps(t, p);
  const byKind = new Map<Kind, number>();
  for (const r of moved)
    byKind.set(r.who.kind, (byKind.get(r.who.kind) ?? 0) + 1);
  const where = [...byKind.entries()]
    .map(
      ([k, n]) =>
        `${n} ${plural(n, "step")} to ${(HELPER_WORDS[k] ?? ["someone new", "someone new"])[n === 1 ? 0 : 1]}`,
    )
    .join(", ");
  return (
    <aside className="tfp-side" aria-label="What you change">
      <h3>What you change</h3>
      {p.does.length > 0 && (
        <ol>
          {p.does.slice(0, 4).map((d, i) => (
            <li key={i}>{d}</li>
          ))}
        </ol>
      )}
      <div className="tfp-side-row">
        <span className="tfp-k">Cost to set up</span>
        <span className="tfp-v">
          {usd(p.build_cost)} <s>once</s>
        </span>
      </div>
      <div className="tfp-side-row">
        <span className="tfp-k">Cost to keep running</span>
        <span className="tfp-v">
          {usd(p.run_cost_month)} <s>a month</s>
        </span>
      </div>
      <div className="tfp-side-row">
        <span className="tfp-k">Hands-on time per {unit}</span>
        <span className="tfp-v">
          <s>
            {n1(t.summary.touch_hours_per_job)}
            <Arrow />
          </s>
          {n1(p.summary.touch_hours_per_job)} h
        </span>
      </div>
      <div className="tfp-side-row">
        <span className="tfp-k">Who does the work</span>
        <span className="tfp-v tfp-words">
          {moved.length === 0
            ? "Same people"
            : `${moved.length} ${plural(moved.length, "step")} ${moved.length === 1 ? "moves" : "move"}`}
        </span>
        <span className="tfp-why">
          {moved.length === 0
            ? "No step moves to a new person, firm or tool."
            : `${where.charAt(0).toUpperCase()}${where.slice(1)}.`}
        </span>
      </div>
      {p.owner && (
        <div className="tfp-side-row">
          <span className="tfp-k">Who owns it</span>
          <span className="tfp-v tfp-words">
            {p.owner}
            {p.start_week != null ? `, from week ${p.start_week}` : ""}
          </span>
        </div>
      )}
    </aside>
  );
}

function YoursNote({ p }: { p: ScenarioOk }) {
  const { all, beatsPick, unit } = usePage();
  const mine = all.find(
    (s): s is ScenarioOk => s.status === "ok" && beatsPick.has(s.id),
  );
  if (!mine) return null;
  const more = p.summary.cost_per_job.mean - mine.summary.cost_per_job.mean;
  return (
    <div className="tfp-hero-note" data-testid="yours-note">
      <b>Your mix "{mine.label}" beats this pick.</b>{" "}
      {more >= 1
        ? `It saves ${dollars(more)} more per ${unit} and still passes both checks.`
        : "It makes more money a month and still passes both checks."}{" "}
      It is a quick run of {mine.vs_today?.sure.runs ?? 0}.{" "}
      <SectionLink to="options">See it next to the others</SectionLink>
    </div>
  );
}

function Actions() {
  return (
    <div className="tf-hero-actions">
      <SectionLink to="money" className="tf-btn tf-primary">
        See where the money goes
      </SectionLink>
      <SectionLink to="options" className="tf-btn">
        Compare every option
      </SectionLink>
      <SectionLink to="details" className="tf-btn">
        Check the guesses
      </SectionLink>
    </div>
  );
}

function yearLine(
  p: ScenarioOk,
  jobs: number,
  target: number | null,
  units: string,
) {
  const year = p.vs_today!.margin_per_year;
  if (year <= 0) return null;
  const atTarget =
    target && target !== jobs
      ? Math.round((year * target) / jobs / 100) * 100
      : null;
  return (
    <p className="tfp-year">
      That is about <b>{usd(year)} a year</b> at {n1(jobs)} {units} a month
      {atTarget
        ? `, and about ${usd(atTarget)} a year at the ${n1(target!)} you want.`
        : "."}
    </p>
  );
}

export function ProcessHero() {
  const { model, today: t, pick: p, all, unit, units } = usePage();
  const verdict = model.verdict;
  const kind = verdict.kind;
  const eyebrow = `Recommendation · ${model.about.title}`;
  let left: ReactNode;
  let side: ReactNode = null;
  if (kind === "incomplete") {
    const first = model.problems[0];
    left = (
      <>
        <h1>{verdict.headline}</h1>
        <EmptyState
          title={first?.words ?? verdict.sentence}
          body={<p>{verdict.sentence}</p>}
          fix={first?.fix}
        />
      </>
    );
  } else if ((kind === "switch" || kind === "switch_maybe") && p?.vs_today) {
    left = (
      <>
        <h1>{verdict.headline}</h1>
        <p className="tf-lede">{ledeFor(p, unit, units)}</p>
        <PickFigures p={p} />
        <div className="tf-sure">
          <ConfidenceBadge
            level={p.vs_today.sure.level}
            words={p.vs_today.sure.words}
            detail={rangeWords(
              p.vs_today.cost_per_job.low,
              p.vs_today.cost_per_job.high,
              unit,
            )}
          />
          <div style={{ marginTop: 8 }}>
            <CostDots p={p} />
          </div>
        </div>
        {yearLine(
          p,
          model.economics.jobs_per_month,
          model.economics.target_jobs_per_month,
          units,
        )}
        <YoursNote p={p} />
        <Actions />
      </>
    );
    side = <ChangeCard p={p} />;
  } else if (kind === "keep_today") {
    const tried = all.filter(
      (s) => s.kind !== "today" && s.kind !== "custom",
    ).length;
    left = (
      <>
        <h1>{verdict.headline}</h1>
        <p className="tf-lede">
          We tried {tried} {plural(tried, "option")}. {verdict.why}
        </p>
        <TodayFigures t={t} />
        <Actions />
      </>
    );
    side = (
      <aside className="tfp-side" aria-label="Why not the others">
        <h3>Why not the others</h3>
        {verdict.not_picked.map((n) => (
          <div className="tfp-side-row" key={n.scenario}>
            <span className="tfp-k" style={{ color: "var(--tf-hero-ink)" }}>
              {n.label}
            </span>
            <span className="tfp-why">{n.reason}</span>
          </div>
        ))}
      </aside>
    );
  } else {
    left = (
      <>
        <h1>{verdict.headline}</h1>
        <p className="tf-lede">{verdict.sentence}</p>
        <TodayFigures t={t} />
        <Actions />
      </>
    );
    side = (
      <aside className="tfp-side" aria-label="Next: add a change to test">
        <h3>Next: add a change to test</h3>
        <div className="tfp-side-row">
          <span className="tfp-why">
            Add an option to your twin file, then make this report again.
          </span>
          <code>twinflow process init</code>
        </div>
      </aside>
    );
  }
  return (
    <div className="tf-hero" id="decision" data-section="decision">
      <div className="tf-wrap tf-hero-grid tfp-hero-grid">
        <div>
          <div className="tf-eyebrow">{eyebrow}</div>
          {left}
        </div>
        {side}
      </div>
    </div>
  );
}
