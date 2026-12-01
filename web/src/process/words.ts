// Pure word and number helpers for the process pages (process-report/DESIGN.md 2.2).
// Sentences that state a result come from the JSON. These build labels and pills only.
import { MINUS, num, usd } from "../decision/format";
import type { Kind } from "./types";

export { MINUS };
export type Tone = "g" | "l" | "n";

export const plural = (n: number, word: string, many = word + "s") =>
  Math.abs(n) === 1 ? word : many;

/** One decimal, no trailing zero: 4.2, 59, 0.5. */
export function n1(value: number): string {
  const r = Math.round(value * 10) / 10 + 0;
  return (
    (r < 0 ? MINUS : "") +
    Math.abs(r).toLocaleString("en-US", { maximumFractionDigits: 1 })
  );
}

/** Whole percent: 0.27 -> "27%". */
export const pct = (share: number) => `${Math.round(share * 100)}%`;

/** Dollars with no sign: the word around it says which way. */
export const dollars = (value: number) => usd(Math.abs(value));

/** A signed delta for small pills next to a number: −$88, +$3, $0. */
export function signedDollars(value: number): string {
  const r = Math.round(value);
  if (r === 0) return "$0";
  return (r < 0 ? MINUS : "+") + usd(Math.abs(r));
}

export function signedN1(value: number): string {
  const r = Math.round(value * 10) / 10;
  if (r === 0) return "0";
  return (r < 0 ? MINUS : "+") + n1(Math.abs(r));
}

/** Option minus today, in words. Less is good. */
export function lessMore(delta: number): string {
  if (Math.round(delta) === 0) return "same cost";
  return `${dollars(delta)} ${delta < 0 ? "less" : "more"}`;
}

/** Working days, option minus today. Fewer is good. Under half a day reads "same speed". */
export function fasterSlower(delta: number): string {
  if (Math.abs(delta) < 0.5) return "same speed";
  const d = Math.abs(delta);
  return `${n1(d)} ${plural(Math.round(d * 10) / 10, "day")} ${delta < 0 ? "faster" : "slower"}`;
}

/** Wrong units per 100 that reach the customer, option minus today. */
export function moreFewer(delta: number): string {
  if (Math.abs(delta) < 0.5) return "same mistakes";
  return `${Math.round(Math.abs(delta))} ${delta > 0 ? "more" : "fewer"} wrong in 100`;
}

/** Pill tone for a delta where lower is better. */
export function tone(delta: number, same = 0.5): Tone {
  if (Math.abs(delta) < same) return "n";
  return delta < 0 ? "g" : "l";
}

export function paybackWords(months: number | null): string | null {
  if (months === null) return "never pays back";
  if (months <= 0) return null;
  return `pays back in ${n1(months)} mo`;
}

export function chainWords(share: number): string {
  if (share >= 0.99) return "Always";
  if (share <= 0.01) return "Never";
  return `About ${Math.round(share * 10)} in 10`;
}

export const capital = (text: string) =>
  text.charAt(0).toUpperCase() + text.slice(1);

export const KIND_LABEL: Record<Kind, string> = {
  staff: "Your staff",
  part_time: "Part-time",
  outsourced: "Outside firm",
  overseas: "Overseas team",
  agent: "AI agent",
  system: "Software",
  machine: "Machine",
  outside: "Not yours",
};

/** Hero payback: whole months, half up. */
export const heroMonths = (months: number) => Math.floor(months + 0.5);

export { num, usd };
