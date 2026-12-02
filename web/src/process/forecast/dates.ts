// Pure date helpers for the forecast view: "Dec 9" words, positions on a shared date axis
// from as_of to the end of the look-ahead, and the axis ticks. Dates are "YYYY-MM-DD"
// calendar days; all math is in UTC days so no time zone moves a date.
import type { Stat } from "./types";

const MONTHS = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
];
const DAY = 86_400_000;

/** Whole days since 1970-01-01 for a "YYYY-MM-DD" (a longer ISO stamp is cut). */
export function dayNumber(date: string): number {
  const [y, m, d] = date.slice(0, 10).split("-").map(Number);
  return Math.round(Date.UTC(y, m - 1, d) / DAY);
}

function parts(date: string): { y: number; m: number; d: number } {
  const [y, m, d] = date.slice(0, 10).split("-").map(Number);
  return { y, m: m - 1, d };
}

function isoOf(day: number): string {
  return new Date(day * DAY).toISOString().slice(0, 10);
}

/** "Dec 9". */
export function fmtDay(date: string): string {
  const { m, d } = parts(date);
  return `${MONTHS[m]} ${d}`;
}

/** "Dec 1, 2026". */
export function fmtDayYear(date: string): string {
  return `${fmtDay(date)}, ${parts(date).y}`;
}

/** "Dec 8 to 12", "Dec 29 to Jan 2", or one day. */
export function dayRange(from: string, to: string): string {
  if (dayNumber(from) === dayNumber(to)) return fmtDay(from);
  const a = parts(from);
  const b = parts(to);
  return a.m === b.m && a.y === b.y
    ? `${fmtDay(from)} to ${b.d}`
    : `${fmtDay(from)} to ${fmtDay(to)}`;
}

/** Calendar days from a to b. */
export const daysBetween = (a: string, b: string) =>
  dayNumber(b) - dayNumber(a);

/** Where a date sits from start (0) to end (1), kept inside the axis. */
export function axisPos(date: string, start: string, end: string): number {
  const span = Math.max(1, daysBetween(start, end));
  return Math.max(0, Math.min(1, daysBetween(start, date) / span));
}

export type Tick = { date: string; label: string; pos: number };

/** "Today" at the start, then the 1st and 15th of each month up to the end. A long axis
 *  keeps only the 1st. A tick too close to "Today" is left out so the words never touch. */
export function axisTicks(start: string, end: string): Tick[] {
  const a = dayNumber(start);
  const b = dayNumber(end);
  const span = Math.max(1, b - a);
  const half = span <= 100;
  const out: Tick[] = [{ date: isoOf(a), label: "Today", pos: 0 }];
  const s = parts(start);
  for (let k = 0; ; k++) {
    const y = s.y + Math.floor((s.m + k) / 12);
    const m = (s.m + k) % 12;
    const days = half ? [1, 15] : [1];
    let past = false;
    for (const d of days) {
      const day = Math.round(Date.UTC(y, m, d) / DAY);
      if (day > b) {
        past = true;
        break;
      }
      const pos = (day - a) / span;
      if (day > a && pos >= 0.06)
        out.push({ date: isoOf(day), label: `${MONTHS[m]} ${d}`, pos });
    }
    if (past) break;
  }
  return out;
}

/** The first burn date where at least half of today's units are done. */
export function halfDoneBy(
  burn: { date: string; open: Stat }[],
): string | null {
  const n = burn[0]?.open.mean ?? 0;
  if (n <= 0) return null;
  const limit = n - Math.floor(n / 2);
  return burn.find((p) => p.open.mean <= limit)?.date ?? null;
}

/** "4 days late", "1 day late", or null when it is on time. */
export function workingDaysLate(days: number): string | null {
  const d = Math.round(days);
  if (d <= 0) return null;
  return `${d} ${d === 1 ? "day" : "days"} late`;
}
