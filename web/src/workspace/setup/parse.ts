// Setup editor numbers (DESIGN.md workspace-process 4.6): what the reader types → the number
// the setup keeps, and back. Percent fields take "85%" or "0.85"; money fields take "$34" or
// "34". The unit comes from the server's `Field.unit`; nothing here knows a field. Pure.

export type Parsed = { ok: true; value: number } | { ok: false; words: string };

const isShare = (unit: string) => unit === "share";
const isMoney = (unit: string) => unit.startsWith("dollars");

/** Units that need no word after the box: the label or the sign already says it. */
const SILENT = new Set(["share", "people", "count", "choice"]);

const NUMBER = /^-?(\d+(\.\d*)?|\.\d+)$/;

/** "85%" → 0.85 for a share, "$34" → 34 for money, "40" → 40 for the rest. */
export function parseValue(text: string, unit: string): Parsed {
  let body = text.trim().replace(/\s+/g, "");
  if (isShare(unit)) {
    const percent = body.endsWith("%");
    if (percent) body = body.slice(0, -1);
    if (!NUMBER.test(body))
      return { ok: false, words: "Type a share, like 85% or 0.85." };
    const value = Number(body);
    return { ok: true, value: percent ? round(value / 100) : value };
  }
  if (isMoney(unit)) {
    body = body.replace(/^\$/, "").replace(/,/g, "");
    if (!NUMBER.test(body))
      return { ok: false, words: "Type an amount, like $34 or 34." };
    return { ok: true, value: Number(body) };
  }
  if (!NUMBER.test(body))
    return { ok: false, words: "Type a number, like 40." };
  return { ok: true, value: Number(body) };
}

/** Float noise off: 0.065 stays 0.065, not 0.065000000001. */
const round = (value: number) => Math.round(value * 1e9) / 1e9;

const plain = (value: number, digits = 4) =>
  String(Number(value.toFixed(digits)));

/** The text a field shows for a value. Text the server already wrote is kept. */
export function showValue(value: unknown, unit: string): string {
  if (value === null || value === undefined) return "";
  if (typeof value !== "number") return String(value);
  if (isShare(unit)) return `${plain(value * 100, 2)}%`;
  if (isMoney(unit)) {
    const cents = !Number.isInteger(value);
    return `$${value.toLocaleString("en-US", {
      minimumFractionDigits: cents ? 2 : 0,
      maximumFractionDigits: 2,
    })}`;
  }
  return plain(value);
}

/** The small word after the box: "hours", "running hours"; none for shares and money. */
export function unitSuffix(unit: string): string {
  return SILENT.has(unit) || isMoney(unit) ? "" : unit;
}
