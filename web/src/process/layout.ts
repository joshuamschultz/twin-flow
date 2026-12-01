// Pure layout helpers for the hand-drawn SVG charts.

/** Moves label y positions apart by at least `gap`, inside [top, bottom], keeping order. */
export function spreadLabels(
  ys: number[],
  gap: number,
  top: number,
  bottom: number,
): number[] {
  const order = ys
    .map((y, i) => ({ y, i }))
    .sort((a, b) => a.y - b.y || a.i - b.i);
  const out = order.map((o) => Math.max(top, Math.min(bottom, o.y)));
  for (let k = 1; k < out.length; k++)
    out[k] = Math.max(out[k], out[k - 1] + gap);
  let limit = bottom;
  for (let k = out.length - 1; k >= 0; k--) {
    out[k] = Math.min(out[k], limit);
    limit = out[k] - gap;
  }
  // When the labels do not fit, the backward pass can push the first ones above top.
  // Spread them evenly from top in that case: they still never overlap.
  if (out.length && out[0] < top) {
    const step =
      out.length > 1 ? Math.max(gap, (bottom - top) / (out.length - 1)) : 0;
    for (let k = 0; k < out.length; k++) out[k] = top + k * step;
  }
  const result = new Array<number>(ys.length);
  order.forEach((o, k) => (result[o.i] = out[k]));
  return result;
}

/** A round domain and its ticks: about `count` steps of 1, 2, 2.5 or 5 times a power of 10. */
export function niceDomain(
  lo: number,
  hi: number,
  count = 4,
): { lo: number; hi: number; ticks: number[] } {
  if (!(hi > lo)) hi = lo + 1;
  const raw = (hi - lo) / count;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step =
    [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? 10 * mag;
  const a = Math.floor(lo / step) * step;
  const b = Math.ceil(hi / step) * step;
  const ticks: number[] = [];
  for (let v = a; v <= b + step / 1e6; v += step)
    ticks.push(Math.round(v * 1e6) / 1e6);
  return { lo: a, hi: b, ticks };
}
