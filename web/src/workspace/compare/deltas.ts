// Compare: each run's number against the compare-with run, in words (DESIGN.md
// workspace-process 4.4). Pure. The deltas are worked out here from `unit` and `better`.
import type { Compare } from "../api";
import { day } from "../projects/words";

type Metric = Compare["metrics"][number];
export type Tone = "g" | "l" | "n";

const round1 = (n: number) => Math.round(n * 10) / 10;
const plural = (n: number, one: string, many: string) =>
  `${n} ${n === 1 ? one : many}`;

/** The pill under a value: "1 more", "6 days later", "same". Null on the compare-with run. */
export function deltaPill(
  metric: Metric,
  run: string,
  base: string,
): { words: string; tone: Tone } | null {
  const v = metric.values[run];
  const b = metric.values[base];
  if (run === base || v == null || b == null) return null;
  const raw = v - b;
  const d = metric.unit === "dollars" ? Math.round(raw) : round1(raw);
  const points = round1(raw * 100);
  if (d === 0 && (metric.unit !== "share" || points === 0))
    return { words: "same", tone: "n" };
  const up = raw > 0;
  const good = metric.better === "lower" ? !up : up;
  const n = Math.abs(d);
  const words = {
    date: `${plural(n, "day", "days")} ${up ? "later" : "sooner"}`,
    days: `${plural(n, "day", "days")} ${up ? "more" : "less"}`,
    weeks: `${plural(n, "week", "weeks")} ${up ? "more" : "less"}`,
    dollars: `$${n.toLocaleString("en-US")} ${up ? "more" : "less"}`,
    share: `${plural(Math.abs(points), "point", "points")} ${up ? "more" : "less"}`,
    count: `${n} ${up ? "more" : "fewer"}`,
  }[metric.unit];
  return { words, tone: good ? "g" : "l" };
}

/** The value in a cell: the big number and the small words after it. */
export function cellValue(
  metric: Metric,
  run: string,
): { big: string; small: string } | null {
  const v = metric.values[run];
  if (v == null) return null;
  const big =
    metric.unit === "date" && metric.dates?.[run]
      ? day(metric.dates[run])
      : metric.unit === "dollars"
        ? `$${Math.round(v).toLocaleString("en-US")}`
        : metric.unit === "share"
          ? `${round1(v * 100)}%`
          : String(v);
  const small =
    metric.unit === "weeks"
      ? ["weeks", metric.who?.[run]].filter(Boolean).join(" · ")
      : metric.unit === "days"
        ? "days"
        : metric.of?.[run] !== undefined
          ? `of ${metric.of[run]}`
          : "";
  return { big, small };
}

export type BarTone = "base" | "good" | "bad" | "same";

/** One bar per run on a shared scale, and where the dashed compare-with line goes. */
export function barRows(
  metric: Metric,
  runs: Compare["runs"],
  base: string,
): {
  line: number;
  rows: {
    id: string;
    label: string;
    width: number;
    tone: BarTone;
    value: string;
  }[];
} {
  const top =
    Math.max(
      ...runs.map((r) => metric.of?.[r.id] ?? metric.values[r.id] ?? 0),
      1e-9,
    ) * (metric.unit === "date" ? 1.08 : 1);
  const pct = (n: number) => Math.round((n / top) * 1000) / 10;
  const b = metric.values[base];
  return {
    line: b == null ? 0 : pct(b),
    rows: runs.map((r) => {
      const v = metric.values[r.id];
      const pill = deltaPill(metric, r.id, base);
      const tone: BarTone =
        r.id === base
          ? "base"
          : !pill || pill.tone === "n"
            ? "same"
            : pill.tone === "g"
              ? "good"
              : "bad";
      return {
        id: r.id,
        label: r.label,
        width: v == null ? 0 : pct(v),
        tone,
        value: cellValue(metric, r.id)?.big ?? "Not in this run",
      };
    }),
  };
}

/** Runs named in any "before you compare" card. */
export const flaggedRuns = (compare: Compare) =>
  new Set(compare.mismatches.flatMap((m) => m.runs));
