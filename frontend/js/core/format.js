import { S, fill } from '../strings.js';
export const fmt = (v, d = 2) => v == null ? S.core.format.none : Number(v).toLocaleString(undefined, {minimumFractionDigits: d, maximumFractionDigits: d});
/** Price with 5 significant digits below 1 (2 decimals from 100, 4 from 1), so 0.00000001 never shows as 0.00. Exponent form below 1e-12. */
export const fmtPx = v => {
  if (v == null) return S.core.format.none; v = Number(v); if (v === 0) return '0';
  const a = Math.abs(v); if (a < 1e-12) return v.toExponential(2);
  const d = a >= 100 ? 2 : a >= 1 ? 4 : Math.min(12, Math.ceil(-Math.log10(a)) + 4);
  return v.toLocaleString(undefined, {minimumFractionDigits: d, maximumFractionDigits: d});
};
export const fmtQty = v => v == null ? S.core.format.none : Number(v).toLocaleString(undefined, {maximumFractionDigits: v >= 100 ? 2 : v >= 1 ? 4 : 6});

/** Axis label: date + time for spans over 30 hours, seconds only for spans under an hour. */
export function fmtTime(ts, span) {
  const d = new Date(ts), hm = {hour: '2-digit', minute: '2-digit'};
  if (span > 36e5 * 30) return d.toLocaleDateString([], {month: 'short', day: 'numeric'}) + ' ' + d.toLocaleTimeString([], hm);
  return d.toLocaleTimeString([], {...hm, second: span < 36e5 ? '2-digit' : undefined});
}

/** Bytes as '1.4 MB'. */
export function fmtBytes(n) {
  if (n == null) return S.core.format.none;
  const u = ['B', 'KB', 'MB', 'GB', 'TB']; let i = 0; while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; }
  return `${n.toFixed(i && n < 10 ? 1 : 0)} ${u[i]}`;
}

/** Seconds as '50s', '12m 05s', '3h 20m'. */
export function fmtDur(s) {
  if (s == null) return S.core.format.none;
  s = Math.round(s); if (s < 60) return fill(S.core.format.seconds, {s});
  const m = Math.floor(s / 60); if (m < 60) return fill(S.core.format.minutes, {m, s: String(s % 60).padStart(2, '0')});
  return fill(S.core.format.hours, {h: Math.floor(m / 60), m: String(m % 60).padStart(2, '0')});
}

/** Unix ms as a local date and time. */
export const fmtDateTime = ts => ts == null ? S.core.format.none : new Date(ts).toLocaleString([], {month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit'});

/** Long token addresses become 'So1111…1112'. */
export const shortSymbol = s => s.length > 16 ? s.slice(0, 6) + '…' + s.slice(-4) : s;
