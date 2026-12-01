// Pure: the forecast hero's state and its four figures (workspace-process/DESIGN.md 4.5.1).
// The headline and lede are the data's own sentences; these build the figure labels.
import { n1, plural } from "../words";
import { dayRange, fmtDay } from "./dates";
import type { Forecast, ForecastLane } from "./types";

export type HeroState = "normal" | "all_on_time" | "no_due_dates";

export type HeroFigure = {
  key: string;
  value: string;
  small?: string;
  label: string;
  foot: string;
  warn: boolean;
};

/** Half up, as the headline rounds it (API-NEEDS A.2). */
export const halfUp = (v: number) => Math.floor(v + 0.5);

export function heroState(f: Forecast): HeroState {
  if (f.on_time.with_due_date === 0) return "no_due_dates";
  if (f.late.likely === 0 && f.late.at_risk === 0) return "all_on_time";
  return "normal";
}

/** The role with the most weeks of work waiting. */
export function busiestLane(f: Forecast): ForecastLane | null {
  return (
    [...f.lanes].sort((a, b) => b.weeks_of_work - a.weeks_of_work)[0] ?? null
  );
}

/** "1 more than with no change", "2 fewer ...", "same as ...". */
function gap(delta: number, more = "more", fewer = "fewer"): string {
  const d = Math.round(delta);
  if (d === 0) return "same as with no change";
  return `${Math.abs(d)} ${d > 0 ? more : fewer} than with no change`;
}

function onTimeFigure(f: Forecast, units: string): HeroFigure {
  if (heroState(f) === "no_due_dates")
    return {
      key: "on_time",
      value: String(f.on_time.of),
      label: `open ${units}`,
      foot: "none has a due date",
      warn: false,
    };
  const c = f.on_time.count;
  const lo = halfUp(c.low);
  const hi = halfUp(c.high);
  const mean = halfUp(c.mean);
  return {
    key: "on_time",
    value: String(mean),
    small: `of ${f.on_time.with_due_date}`,
    label: "done on time",
    foot: f.vs_no_change
      ? gap(mean - f.vs_no_change.on_time_count)
      : lo === hi
        ? `likely ${lo}`
        : `likely ${lo} to ${hi}`,
    warn: false,
  };
}

function lateFigure(f: Forecast): HeroFigure {
  const l = f.late;
  return {
    key: "late",
    value: String(l.likely),
    small: "likely late",
    label: `and ${l.at_risk} more at risk`,
    foot: f.vs_no_change
      ? gap(l.likely - f.vs_no_change.likely_late)
      : l.worst_days > 0
        ? `worst: ${l.worst_days} ${plural(l.worst_days, "day")} late`
        : "none late",
    warn: l.likely > 0,
  };
}

function clearsFigure(f: Forecast): HeroFigure {
  const c = f.clears;
  const inside = c.inside_horizon && c.p50 !== null;
  let foot: string;
  if (!inside) foot = "look further ahead to see the date";
  else if (f.vs_no_change && c.working_days_p50 !== null) {
    const d = Math.round(c.working_days_p50 - f.vs_no_change.clears_days);
    foot =
      d === 0
        ? "same day as with no change"
        : `${Math.abs(d)} working ${plural(Math.abs(d), "day")} ${d > 0 ? "later" : "sooner"} than with no change`;
  } else
    foot = c.p90
      ? `to be safe, ${fmtDay(c.p90)}`
      : `to be safe, after ${fmtDay(f.horizon_end)}`;
  return {
    key: "clears",
    value: inside ? fmtDay(c.p50!) : `After ${fmtDay(f.horizon_end)}`,
    label: "today's backlog is gone",
    foot,
    warn: !inside,
  };
}

function laneFigure(lane: ForecastLane): HeroFigure {
  const out = lane.out[0];
  return {
    key: "lane",
    value: n1(lane.weeks_of_work),
    small: plural(Math.round(lane.weeks_of_work * 10) / 10, "week"),
    label: `of work waiting on the ${lane.label}`,
    foot:
      `${n1(lane.backlog_hours)} ${plural(lane.backlog_hours, "hour")}` +
      (out ? ` · out ${dayRange(out.from, out.to)}` : ""),
    warn: lane.status === "over",
  };
}

export function heroFigures(f: Forecast, units: string): HeroFigure[] {
  const figs = [onTimeFigure(f, units)];
  if (heroState(f) !== "no_due_dates") figs.push(lateFigure(f));
  figs.push(clearsFigure(f));
  const lane = busiestLane(f);
  if (lane) figs.push(laneFigure(lane));
  return figs;
}
