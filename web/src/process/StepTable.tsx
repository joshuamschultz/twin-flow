// Steps: the full step table (process-report/DESIGN.md 4.5).
import { Fragment } from "react";
import { Section } from "../decision/primitives";
import { useViewState } from "../decision/viewState";
import { usePage } from "./ctx";
import { ShowSwitch, TakeawayOf, useShown } from "./MoneySection";
import { stepMeta } from "./select";
import type { StepRow } from "./types";
import { chainWords, MINUS, n1, pct, usd } from "./words";
import { WhoChip } from "./WhoChip";

type Key =
  | "cost_total"
  | "touch_hours"
  | "queue_days"
  | "wait_days"
  | "share_of_lead"
  | "on_longest_chain"
  | "escaped_per_100";

const SORT_KEYS: Key[] = [
  "cost_total",
  "touch_hours",
  "queue_days",
  "wait_days",
  "share_of_lead",
  "on_longest_chain",
  "escaped_per_100",
];

function Delta({
  v,
  o,
  eps,
  f,
}: {
  v: number;
  o: number | undefined;
  eps: number;
  f: (x: number) => string;
}) {
  if (o === undefined || Math.abs(v - o) < eps) return null;
  const d = v - o;
  return (
    <span className={"tfp-d" + (d > 0 ? " tfp-worse" : "")}>
      {d > 0 ? "+" : MINUS}
      {f(Math.abs(d))}
    </span>
  );
}

export function StepTableSection() {
  const { model, today: t, unit, units } = usePage();
  const [a, , which] = useShown();
  const [sortRaw, setSort] = useViewState("sort", "share_of_lead");
  const [orderRaw, setOrder] = useViewState("dir", "desc");
  const key: Key | "flow" =
    sortRaw === "flow"
      ? "flow"
      : (SORT_KEYS.find((k) => k === sortRaw) ?? "share_of_lead");
  const dir = orderRaw === "asc" ? 1 : -1;
  const showDelta = which === "sel" && a.id !== t.id;
  const rows = a.steps.map((r) => ({
    r,
    o: t.steps.find((x) => x.step === r.step),
    m: stepMeta(model, r.step),
  }));
  if (key !== "flow") rows.sort((x, y) => (x.r[key] - y.r[key]) * dir);
  const sortBy = (k: Key | "flow") => {
    if (k === key && k !== "flow") setOrder(dir < 0 ? "asc" : "desc");
    else {
      setSort(k);
      setOrder("desc");
    }
  };
  const sum = (k: keyof StepRow) =>
    a.steps.reduce((x, r) => x + (r[k] as number), 0);
  const cols: [Key, string][] = [
    ["cost_total", `Cost per ${unit}`],
    ["touch_hours", "Hands-on hours"],
    ["queue_days", "Days in line"],
    ["wait_days", "Days waiting on others"],
    ["share_of_lead", "Share of all the time"],
    ["on_longest_chain", "On the longest chain"],
    ["escaped_per_100", `Mistakes per 100 ${units}`],
  ];
  const row = ({ r, o, m }: (typeof rows)[number]) => (
    <tr
      key={r.step}
      className={(m.external ? "tfp-ext" : "") + (r.present ? "" : " tfp-gone")}
      data-step={r.step}
    >
      <td title={m.name}>{m.label}</td>
      <td className="tfp-l">
        {r.present ? (
          <WhoChip resource={r.who.resource} kind={r.who.kind} />
        ) : (
          "Removed"
        )}
      </td>
      <td className={r.cost_total < 0.5 ? "tfp-zero" : ""}>
        <span className="tf-num">{usd(r.cost_total)}</span>
        {showDelta && (
          <Delta v={r.cost_total} o={o?.cost_total} eps={1} f={(x) => usd(x)} />
        )}
      </td>
      <td className={r.touch_hours < 0.05 ? "tfp-zero" : ""}>
        <span className="tf-num">{n1(r.touch_hours)}</span>
        {showDelta && (
          <Delta v={r.touch_hours} o={o?.touch_hours} eps={0.1} f={n1} />
        )}
      </td>
      <td className={r.queue_days < 0.05 ? "tfp-zero" : ""}>
        <span className="tf-num">{n1(r.queue_days)}</span>
        {showDelta && (
          <Delta v={r.queue_days} o={o?.queue_days} eps={0.1} f={n1} />
        )}
      </td>
      <td className={r.wait_days < 0.05 ? "tfp-zero" : ""}>
        <span className="tf-num">{n1(r.wait_days)}</span>
        {showDelta && (
          <Delta v={r.wait_days} o={o?.wait_days} eps={0.1} f={n1} />
        )}
      </td>
      <td>
        <span className="tfp-sharebar" aria-hidden="true">
          <i
            className={r.share_of_lead >= 0.1 ? "tfp-big" : ""}
            style={{ width: `${Math.min(100, r.share_of_lead * 400)}%` }}
          />
        </span>
        <span className="tf-num">{pct(r.share_of_lead)}</span>
      </td>
      <td className="tfp-l">{chainWords(r.on_longest_chain)}</td>
      <td className={r.mistakes_per_100 < 0.05 ? "tfp-zero" : ""}>
        <span className="tf-num">
          {r.mistakes_per_100 < 0.05
            ? "none"
            : `${n1(r.mistakes_per_100)} made, ${n1(r.escaped_per_100)} through`}
        </span>
        {showDelta && (
          <Delta
            v={r.escaped_per_100}
            o={o?.escaped_per_100}
            eps={0.1}
            f={n1}
          />
        )}
      </td>
    </tr>
  );
  const flight = a.summary.jobs_in_flight;
  return (
    <Section
      id="steps"
      eyebrow="Step by step"
      question="Which steps take the most time and money?"
      hint="Click a column to sort. Small numbers under a value show the change from today."
      actions={<ShowSwitch />}
    >
      <div className="tf-card">
        <div
          className="tfp-tbl-wrap"
          tabIndex={0}
          role="region"
          aria-label="Step table"
        >
          <table className="tfp-table" data-testid="step-table">
            <thead>
              <tr>
                <th
                  scope="col"
                  aria-sort={key === "flow" ? "ascending" : undefined}
                >
                  <button type="button" onClick={() => sortBy("flow")}>
                    Step{key === "flow" ? " ↓" : ""}
                  </button>
                </th>
                <th scope="col" className="tfp-l">
                  Who
                </th>
                {cols.map(([k, label]) => (
                  <th
                    scope="col"
                    key={k}
                    aria-sort={
                      key === k
                        ? dir < 0
                          ? "descending"
                          : "ascending"
                        : undefined
                    }
                  >
                    <button type="button" onClick={() => sortBy(k)}>
                      {label}
                      {key === k ? (dir < 0 ? " ↓" : " ↑") : ""}
                    </button>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {key === "flow"
                ? model.phases.map((p) => (
                    <Fragment key={p.id}>
                      <tr className="tfp-phase">
                        <td colSpan={9}>{p.name}</td>
                      </tr>
                      {rows.filter((x) => x.m.phase === p.id).map(row)}
                    </Fragment>
                  ))
                : rows.map(row)}
            </tbody>
            <tfoot>
              <tr>
                <td>One {unit}</td>
                <td />
                <td className="tf-num">{usd(a.summary.cost_per_job.mean)}</td>
                <td className="tf-num">{n1(sum("touch_hours"))}</td>
                <td className="tf-num">{n1(sum("queue_days"))}</td>
                <td className="tf-num">{n1(sum("wait_days"))}</td>
                <td className="tf-num">{n1(a.summary.lead_days.mean)} days</td>
                <td />
                <td className="tf-num">
                  {n1(sum("mistakes_per_100"))} made,{" "}
                  {n1(a.summary.escaped_per_100.mean)} through
                </td>
              </tr>
            </tfoot>
          </table>
        </div>
        <TakeawayOf t={a.takeaways.steps} />
        <p className="tfp-note">
          Days in line: the work is ready, but the person is busy. Days waiting
          on others: a customer, a vendor or shipping. The longest chain is the
          string of steps that sets the finish date.
        </p>
        <p className="tfp-note">
          About {n1(flight)} {units} are in progress at any one time
          {showDelta && Math.abs(flight - t.summary.jobs_in_flight) >= 0.05
            ? `, ${flight < t.summary.jobs_in_flight ? "down" : "up"} from ${n1(t.summary.jobs_in_flight)}.`
            : "."}
        </p>
      </div>
    </Section>
  );
}
