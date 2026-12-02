/** Pure maths of the zoomable time axis (no DOM). A view is {from, to} in unix ms; limits {min, max} is the range it may show. */

/** Keep a view inside the limits and at least `minSpan` wide (and no wider than the limits). */
export function clampView(v, lim, minSpan = 1) {
  const full = Math.max(lim.max - lim.min, 1);
  const span = Math.min(Math.max(v.to - v.from, Math.min(minSpan, full)), full);
  const from = Math.min(Math.max(v.from, lim.min), lim.max - span);
  return {from, to: from + span};
}

/** Zoom by `factor` (<1 in, >1 out) keeping the time under `frac` (0 = left edge .. 1 = right edge of the plot) where it is. */
export function zoomView(v, lim, frac, factor, minSpan = 1) {
  const span = v.to - v.from, anchor = v.from + frac * span, next = span * factor;
  return clampView({from: anchor - frac * next, to: anchor - frac * next + next}, lim, minSpan);
}

/** Move the view by `dt` ms (positive = later). */
export function panView(v, lim, dt, minSpan = 1) { return clampView({from: v.from + dt, to: v.to + dt}, lim, minSpan); }

/** True when the view's right edge is within `tol` ms of the newest time (the chart is following live data). */
export const atRightEdge = (v, lim, tol) => lim.max - v.to <= tol;

export const sameView = (a, b) => !!a && !!b && a.from === b.from && a.to === b.to;
