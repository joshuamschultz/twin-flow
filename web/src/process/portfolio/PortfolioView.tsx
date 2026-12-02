// The portfolio page: one client across many processes (process-report/DESIGN.md 6).
import { DownloadJson } from "../../decision/DownloadJson";
import {
  Card,
  EmptyState,
  Section,
  SectionLink,
} from "../../decision/primitives";
import { ShellContext } from "../../decision/viewState";
import { Cautions } from "../Cautions";
import { fmtDay } from "../forecast/dates";
import { TakeawayOf } from "../MoneySection";
import { ProcessShell, type SectionRef } from "../Shell";
import type { Portfolio, ProcessRowOk, RoleRow } from "../types";
import type { RowSource, WsPortfolio, WsProcessRow } from "./client";
import { fasterSlower, n1, plural, usd } from "../words";

const SECTIONS: SectionRef[] = [
  { id: "decision", label: "Decision" },
  { id: "changes", label: "Top changes" },
  { id: "processes", label: "Each process" },
  { id: "roles", label: "People's hours" },
  { id: "details", label: "Details" },
];

const COUNT = [
  "no",
  "one",
  "two",
  "three",
  "four",
  "five",
  "six",
  "seven",
  "eight",
  "nine",
  "ten",
];
const countWord = (n: number) => COUNT[n] ?? String(n);

/** Link targets the workspace passes. The offline file passes none and keeps the
 *  file's own `report_href` links. */
export type PortfolioLinks = {
  /** A process name: its project. */
  process?: (row: WsProcessRow) => string;
  /** "Open the run" on a change: that Improve run. */
  run?: (runId: string) => string;
  /** A role name: Run history filtered to the client. */
  role?: (roleId: string) => string;
  /** "Fix it" on a process that could not run: the project's check results. */
  fix?: (project: string) => string;
};

export type PortfolioViewProps = {
  model: Portfolio | WsPortfolio;
  /** "app" inside the workspace (no top row), "offline" in the file. */
  mode?: "app" | "offline";
  links?: PortfolioLinks;
  /** "Run again" on an out-of-date process and "Run it" on one never run. */
  onRunAgain?: (project: string) => void;
};

type Ok = ProcessRowOk & RowSource;
const okRows = (m: WsPortfolio) =>
  m.processes.filter((p): p is Ok => p.status === "ok");

function RunButton({
  project,
  words,
  onRunAgain,
}: {
  project?: string | null;
  words: string;
  onRunAgain?: (project: string) => void;
}) {
  if (!project || !onRunAgain) return null;
  return (
    <button
      type="button"
      className="tf-btn tfp-pf-act"
      onClick={() => onRunAgain(project)}
    >
      {words}
    </button>
  );
}

function Hero({ model }: { model: WsPortfolio }) {
  const T = model.totals;
  const good = okRows(model);
  const top = model.changes.slice(0, T.top_n);
  const n = top.length;
  const pay =
    T.gain_per_month_top > 0 ? T.build_cost_top / T.gain_per_month_top : null;
  const fig = (v: string, small: string, k: string, ft: string) => (
    <div className="tfp-fig" key={k}>
      <div className="tfp-v">
        {v}
        {small && <small>{small}</small>}
      </div>
      <div className="tfp-k">{k}</div>
      <div className="tfp-ft">{ft}</div>
    </div>
  );
  return (
    <div className="tf-hero" id="decision" data-section="decision">
      <div className="tf-wrap tf-hero-grid tfp-hero-grid">
        <div>
          <div className="tf-eyebrow">
            Recommendation · all processes · {model.about.client}
          </div>
          <h1>{model.headline}</h1>
          <p className="tf-lede">
            {n > 0 && (
              <>
                Together they save about{" "}
                <b>{usd(T.gain_per_month_top)} a month</b>.{" "}
              </>
            )}
            Your {good.length} {plural(good.length, "process", "processes")}{" "}
            cost <b>{usd(T.cost_per_month)} a month</b> to run today, in people
            time, fees and mistakes.
          </p>
          <div className="tfp-figs tfp-tight" data-testid="hero-figures">
            {n > 0 &&
              fig(
                usd(T.gain_per_month_top),
                "less",
                `a month, from ${countWord(n)} ${plural(n, "change")}`,
                `${usd(T.cost_per_month)} → ${usd(T.cost_per_month - T.gain_per_month_top)}`,
              )}
            {n > 0 &&
              fig(
                usd(Math.round((T.gain_per_month_top * 12) / 1000) * 1000),
                "",
                "a year, if months stay like this",
                "rounded to $1,000",
              )}
            {n > 0 &&
              pay !== null &&
              fig(
                n1(pay),
                plural(Math.round(pay * 10) / 10, "month"),
                "to pay back",
                `${usd(T.build_cost_top)} to set up ${n === 1 ? "it" : n === 2 ? "both" : `all ${countWord(n)}`}`,
              )}
            {n === 0 &&
              fig(
                usd(T.cost_per_month),
                "",
                "a month to run today",
                "people, fees and mistakes",
              )}
            {fig(
              Math.round(T.hours_per_month).toLocaleString("en-US"),
              "hours",
              "of people time a month today",
              `across ${model.roles.length} ${plural(model.roles.length, "role")}`,
            )}
          </div>
          {n > 0 && T.gain_per_month_all > T.gain_per_month_top && (
            <p className="tfp-year">
              Every change on every page adds up to {usd(T.gain_per_month_all)}{" "}
              a month. The first {countWord(n)} {n === 1 ? "is" : "are"}{" "}
              {Math.round((T.gain_per_month_top / T.gain_per_month_all) * 100)}%
              of it.
            </p>
          )}
          {good.length === 1 && good[0].report_href && (
            <p className="tfp-year">
              There is one process here.{" "}
              <a href={good[0].report_href}>Open its page</a> for the full
              detail.
            </p>
          )}
          <div className="tf-hero-actions">
            <SectionLink to="changes" className="tf-btn tf-primary">
              See the changes
            </SectionLink>
            <SectionLink to="processes" className="tf-btn">
              See each process
            </SectionLink>
            <SectionLink to="roles" className="tf-btn">
              See people's hours
            </SectionLink>
          </div>
        </div>
        {n > 0 && (
          <aside
            className="tfp-side"
            aria-label={`The ${countWord(n)} ${plural(n, "change")}`}
          >
            <h3>
              The {countWord(n)} {plural(n, "change")}
            </h3>
            {top.map((c) => (
              <div className="tfp-side-row" key={c.rank}>
                <span className="tfp-k">
                  <b style={{ color: "var(--tf-hero-ink)", fontWeight: 500 }}>
                    {c.rank}. {c.label}
                  </b>
                  <br />
                  {c.process_label}
                </span>
                <span className="tfp-v">
                  {usd(c.gain_per_month)} <s>a month</s>
                </span>
                <span className="tfp-why">
                  {c.payback_months != null
                    ? `Pays back in ${n1(c.payback_months)} months. `
                    : ""}
                  {capitalFirst(fasterSlower(c.lead_days_delta))}.
                </span>
              </div>
            ))}
          </aside>
        )}
      </div>
    </div>
  );
}

const capitalFirst = (t: string) => t.charAt(0).toUpperCase() + t.slice(1);

function ChangeRank({
  model,
  links,
}: {
  model: WsPortfolio;
  links?: PortfolioLinks;
}) {
  const max = Math.max(1, ...model.changes.map((c) => c.gain_per_month));
  return (
    <Section
      id="changes"
      eyebrow="Top changes"
      question="Which changes are worth the most money?"
      hint="The best change from each process, biggest saving first. Open a process to see why it won and what else was tried."
    >
      {model.changes.length === 0 ? (
        <EmptyState
          title="No change beats today in any process."
          body={<p>Each process page says why.</p>}
        />
      ) : (
        <Card>
          <div data-testid="change-rank">
            {model.changes.slice(0, 10).map((c) => {
              const e = c.escaped_per_100_delta;
              const d = c.cost_per_job_delta;
              return (
                <div
                  className="tfp-pf-row"
                  key={c.rank}
                  data-process={c.process}
                >
                  <span className="tfp-rk">{c.rank}</span>
                  <div className="tfp-nm">
                    <b>{c.label}</b>
                    <span>{c.process_label}</span>
                  </div>
                  <div className="tfp-track" aria-hidden="true">
                    <i
                      style={{ width: `${(c.gain_per_month / max) * 100}%` }}
                    />
                  </div>
                  <div className="tfp-val" style={{ fontSize: 14 }}>
                    {usd(c.gain_per_month)}
                    <span style={{ color: "var(--tf-meta)", fontSize: 11.5 }}>
                      {" "}
                      a month
                    </span>
                  </div>
                  <div className="tfp-pills">
                    <span
                      className={`tf-pill tf-${Math.round(d) === 0 ? "n" : d < 0 ? "g" : "l"}`}
                    >
                      {Math.round(d) === 0
                        ? `same cost per ${c.unit}`
                        : `${usd(Math.abs(d))} ${d < 0 ? "less" : "more"} per ${c.unit}`}
                    </span>
                    <span
                      className={`tf-pill tf-${Math.abs(c.lead_days_delta) < 0.05 ? "n" : c.lead_days_delta < 0 ? "g" : "l"}`}
                    >
                      {Math.abs(c.lead_days_delta) < 0.05
                        ? "same speed"
                        : fasterSlower(c.lead_days_delta)}
                    </span>
                    <span
                      className={`tf-pill tf-${e > 0.05 ? "l" : e < -0.05 ? "g" : "n"}`}
                    >
                      {Math.abs(e) <= 0.05
                        ? "same mistakes"
                        : `${n1(Math.abs(e))} ${e > 0 ? "more" : "fewer"} wrong in 100`}
                    </span>
                    {c.payback_months != null && c.payback_months > 0 && (
                      <span className="tf-pill tf-n">
                        pays back in {n1(c.payback_months)} mo
                      </span>
                    )}
                    <span>
                      {usd(c.build_cost)} to set up
                      {c.run_id && links?.run ? (
                        <>
                          {" "}
                          · <a href={links.run(c.run_id)}>Open the run</a>
                        </>
                      ) : (
                        c.report_href && (
                          <>
                            {" "}
                            · <a href={c.report_href}>Open the process page</a>
                          </>
                        )
                      )}
                      {c.stale && (
                        <>
                          {" "}
                          · <span className="tfp-stale">Out of date</span>
                        </>
                      )}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
          <TakeawayOf t={model.takeaways.changes} />
        </Card>
      )}
    </Section>
  );
}

function ProcessCostBars({
  model,
  links,
  onRunAgain,
}: {
  model: WsPortfolio;
  links?: PortfolioLinks;
  onRunAgain?: (project: string) => void;
}) {
  const good = okRows(model).sort(
    (a, b) => b.cost_per_month - a.cost_per_month,
  );
  const failed = model.processes.filter((p) => p.status === "failed");
  const notRun = model.processes.filter((p) => p.status === "not_run");
  const href = (p: WsProcessRow) =>
    links?.process ? links.process(p) : (p.report_href ?? null);
  const max = Math.max(1, ...good.map((p) => p.cost_per_month)) * 1.02;
  const kinds = model.buckets.filter((b) =>
    good.some((p) => p.cost_by_bucket[b.id] > 0),
  );
  return (
    <Section
      id="processes"
      eyebrow="Each process"
      question="What does each process cost a month?"
      hint="People time, fees and mistakes. Click a process to open its own page."
    >
      <Card>
        <div className="tf-legend">
          {kinds.map((b) => (
            <span key={b.id} title={b.words}>
              <i className={`tfp-b-${b.id}`} />
              {b.label}
            </span>
          ))}
        </div>
        <div data-testid="process-costs">
          {good.map((p) => (
            <div className="tfp-pr-row" key={p.id} data-process={p.id}>
              <div className="tfp-nm">
                {href(p) ? <a href={href(p)!}>{p.label}</a> : <b>{p.label}</b>}
                <small>
                  {p.jobs_per_month.toLocaleString("en-US")} a month ·{" "}
                  {usd(p.cost_per_job)} per {p.unit} · {n1(p.lead_days_p50)}{" "}
                  days
                </small>
                {p.stale ? (
                  <small className="tfp-stale">Out of date. {p.stale}</small>
                ) : (
                  p.setup_label &&
                  p.run_at && (
                    <small>
                      {p.setup_label} · run {fmtDay(p.run_at)}
                    </small>
                  )
                )}
              </div>
              <div className="tfp-track">
                <div
                  className="tfp-stackbar"
                  style={{ width: `${(p.cost_per_month / max) * 100}%` }}
                >
                  {model.buckets
                    .filter((b) => p.cost_by_bucket[b.id] > 0)
                    .map((b) => (
                      <span
                        key={b.id}
                        className={`tfp-b-${b.id}`}
                        style={{ flex: p.cost_by_bucket[b.id] }}
                        title={`${b.label}: ${usd(p.cost_by_bucket[b.id])}`}
                      />
                    ))}
                </div>
              </div>
              <div className="tfp-val">
                {usd(p.cost_per_month)}
                {p.stale && (
                  <RunButton
                    project={p.project}
                    words="Run again"
                    onRunAgain={onRunAgain}
                  />
                )}
              </div>
            </div>
          ))}
          {notRun.map((p) => (
            <div
              className="tfp-pr-row tfp-notrun"
              key={p.id}
              data-process={p.id}
            >
              <div className="tfp-nm">
                {href(p) ? <a href={href(p)!}>{p.label}</a> : <b>{p.label}</b>}
                <small>Not run yet</small>
              </div>
              <div />
              <div className="tfp-val">
                <RunButton
                  project={p.project}
                  words="Run it"
                  onRunAgain={onRunAgain}
                />
              </div>
            </div>
          ))}
          {failed.map((p) => (
            <div
              className="tfp-pr-row tfp-failed"
              key={p.id}
              data-process={p.id}
            >
              <div className="tfp-nm">
                <b>{p.label}</b>
                <small>Could not run</small>
              </div>
              <div className="tfp-fail">
                {p.status === "failed" ? p.problem : ""}
              </div>
              <div className="tfp-val tfp-t">
                not counted
                {p.project && links?.fix && (
                  <a className="tf-btn tfp-pf-act" href={links.fix(p.project)}>
                    Fix it
                  </a>
                )}
              </div>
            </div>
          ))}
        </div>
        <TakeawayOf t={model.takeaways.processes} />
      </Card>
    </Section>
  );
}

function RoleHours({
  model,
  links,
}: {
  model: WsPortfolio;
  links?: PortfolioLinks;
}) {
  const good = okRows(model);
  const named = good.length > 6 ? good.slice(0, 5) : good;
  const colour = new Map(named.map((p, i) => [p.id, `tfp-p${i + 1}`]));
  const label = new Map(model.processes.map((p) => [p.id, p.label]));
  const rows = [...model.roles].sort((a, b) => b.busy - a.busy);
  const parts = (r: RoleRow) => {
    const out: { key: string; cls: string; hours: number; name: string }[] = [];
    let other = 0;
    for (const b of r.by_process) {
      const cls = colour.get(b.process);
      if (cls)
        out.push({
          key: b.process,
          cls,
          hours: b.hours,
          name: label.get(b.process) ?? b.process,
        });
      else other += b.hours;
    }
    if (other > 0)
      out.push({ key: "other", cls: "tfp-p6", hours: other, name: "Other" });
    return out;
  };
  return (
    <Section
      id="roles"
      eyebrow="People's hours"
      question="Where do each role's hours go?"
      hint="Hours a month on these processes, out of the hours each role has for them. The line marks 90%, where work starts to pile up."
    >
      <Card>
        <div className="tf-legend">
          {named.map((p) => (
            <span key={p.id}>
              <i className={colour.get(p.id)} />
              {p.label}
            </span>
          ))}
          {good.length > named.length && (
            <span>
              <i className="tfp-p6" />
              Other
            </span>
          )}
        </div>
        <div data-testid="role-hours">
          {rows.map((r) => (
            <div className="tfp-pr-row" key={r.id} data-role={r.id}>
              <div className="tfp-nm">
                {links?.role ? (
                  <a href={links.role(r.id)}>{r.label}</a>
                ) : (
                  <b>{r.label}</b>
                )}
                <small>
                  {r.people} {r.people === 1 ? "person" : "people"} ·{" "}
                  {usd(r.cost_per_month)} a month
                </small>
              </div>
              <div
                className="tfp-rolebar-wrap"
                role="img"
                aria-label={`${r.label}: ${Math.round(r.hours_per_month)} of ${Math.round(r.hours_free_per_month)} hours a month, ${Math.round(r.busy * 100)}% busy.`}
              >
                <div
                  className="tfp-rolebar"
                  style={{ width: `${Math.min(100, r.busy * 100)}%` }}
                >
                  {parts(r).map((b) => (
                    <span
                      key={b.key}
                      className={b.cls}
                      style={{ flex: b.hours }}
                      title={`${b.name}: ${n1(b.hours)} hours`}
                    />
                  ))}
                </div>
                <i className="tfp-lim" />
              </div>
              <div className="tfp-val">
                {Math.round(r.hours_per_month)}
                <span style={{ color: "var(--tf-meta)" }}>
                  {" "}
                  / {Math.round(r.hours_free_per_month)} h
                </span>
                <br />
                <span className={`tf-pill tf-${r.busy >= 0.85 ? "l" : "n"}`}>
                  {r.busy >= 0.9 ? "Full" : `${Math.round(r.busy * 100)}% busy`}
                </span>
              </div>
            </div>
          ))}
        </div>
        <TakeawayOf t={model.takeaways.roles} />
      </Card>
    </Section>
  );
}

function Details({ model }: { model: WsPortfolio }) {
  const a = model.about;
  const name = (id: string) =>
    model.processes.find((p) => p.id === id)?.label ?? id;
  return (
    <Section
      id="details"
      eyebrow="Details"
      question="What is in these numbers, and what is not?"
    >
      <div className="tfp-grid-b">
        <Card question="How we added it up">
          <ul className="tfp-method" style={{ marginTop: 10 }}>
            {a.method.map((x, i) => (
              <li key={i}>{x}</li>
            ))}
          </ul>
          <p className="tfp-note">
            Made {a.made_at}. {a.processes_run} of {a.processes_found} processes
            ran.
          </p>
          <div style={{ marginTop: 10 }}>
            <DownloadJson model={model} name="portfolio.json" />
          </div>
        </Card>
        <Card question="What could not run">
          <div data-testid="problem-list">
            {model.problems.length === 0 ? (
              <p className="tfp-note">Every process ran.</p>
            ) : (
              model.problems.map((p, i) => (
                <p key={i} style={{ marginTop: 10, fontSize: 14 }}>
                  <b style={{ color: "var(--ba-headline)" }}>
                    {name(p.process)}.
                  </b>{" "}
                  {p.words}
                </p>
              ))
            )}
            {model.warnings.map((w, i) => (
              <p key={`w${i}`} className="tfp-note">
                {w}
              </p>
            ))}
          </div>
        </Card>
      </div>
    </Section>
  );
}

function RefreshBar({ refresh }: { refresh: { done: number; of: number } }) {
  return (
    <div className="tfp-problems tfp-refresh" role="status">
      <div className="tf-wrap">
        Running {refresh.done} of {refresh.of}.{" "}
        <span
          className="tfp-refresh-bar"
          role="progressbar"
          aria-label="Runs done"
          aria-valuemin={0}
          aria-valuemax={refresh.of}
          aria-valuenow={refresh.done}
        >
          <i
            style={{
              width: `${(refresh.done / Math.max(1, refresh.of)) * 100}%`,
            }}
          />
        </span>{" "}
        The page refreshes when they finish.
      </div>
    </div>
  );
}

export function PortfolioView({
  model: input,
  mode = "offline",
  links,
  onRunAgain,
}: PortfolioViewProps) {
  return (
    <ShellContext.Provider value={mode === "app" ? "workspace" : "offline"}>
      <PortfolioPage
        model={input as WsPortfolio}
        mode={mode}
        links={links}
        onRunAgain={onRunAgain}
      />
    </ShellContext.Provider>
  );
}

function PortfolioPage({
  model,
  mode,
  links,
  onRunAgain,
}: Omit<PortfolioViewProps, "model"> & { model: WsPortfolio }) {
  const a = model.about;
  if (a.processes_found === 0)
    return (
      <main className="tf-root tf-wrap" style={{ padding: "48px 32px" }}>
        <EmptyState
          title="No process maps found in this folder."
          fix="twinflow process new"
        />
      </main>
    );
  const missing = a.processes_found - a.processes_run;
  return (
    <ProcessShell
      view="portfolio"
      sections={SECTIONS}
      topRow={mode !== "app"}
      crumb={
        <>
          <b>Process portfolio</b> · {a.client}{" "}
          <span className="tf-opt">
            · {a.processes_found}{" "}
            {plural(a.processes_found, "process", "processes")}
          </span>
        </>
      }
      footer={
        <>
          twinflow process portfolio · {a.client} · made {a.made_at}
        </>
      }
    >
      <Hero model={model} />
      {model.refresh && <RefreshBar refresh={model.refresh} />}
      {missing > 0 && (
        <div className="tfp-problems" role="status">
          <div className="tf-wrap">
            {missing} of {a.processes_found} processes could not run and{" "}
            {missing === 1 ? "is" : "are"} not in the totals.{" "}
            <a href="#details">See Details</a>
          </div>
        </div>
      )}
      <Cautions cautions={model.cautions} />
      <div className="tf-wrap">
        <ChangeRank model={model} links={links} />
        <ProcessCostBars model={model} links={links} onRunAgain={onRunAgain} />
        <RoleHours model={model} links={links} />
        <Details model={model} />
      </div>
    </ProcessShell>
  );
}
