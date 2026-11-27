export const fmt = (v, d = 2) => v == null ? '–' : Number(v).toLocaleString(undefined, {minimumFractionDigits: d, maximumFractionDigits: d});
export const fmtPx = v => { if (v == null) return '–'; const d = v >= 100 ? 2 : v >= 1 ? 4 : 6; return Number(v).toLocaleString(undefined, {minimumFractionDigits: d, maximumFractionDigits: d}); };
export const fmtQty = v => v == null ? '–' : Number(v).toLocaleString(undefined, {maximumFractionDigits: v >= 100 ? 2 : v >= 1 ? 4 : 6});

/** Axis label: date + time for spans over 30 hours, seconds only for spans under an hour. */
export function fmtTime(ts, span) {
  const d = new Date(ts), hm = {hour: '2-digit', minute: '2-digit'};
  if (span > 36e5 * 30) return d.toLocaleDateString([], {month: 'short', day: 'numeric'}) + ' ' + d.toLocaleTimeString([], hm);
  return d.toLocaleTimeString([], {...hm, second: span < 36e5 ? '2-digit' : undefined});
}

/** Long token addresses become 'So1111…1112'. */
export const shortSymbol = s => s.length > 16 ? s.slice(0, 6) + '…' + s.slice(-4) : s;
