import { S, fill } from '../literals/index.js';
import {IconLiterals} from '../literals/icons/IconLiterals.js';
import {FormatLiterals} from '../literals/format/FormatLiterals.js';
import {VocabularyLiterals} from '../literals/vocabulary/VocabularyLiterals.js';

export const fmt = (v, d = FormatLiterals.DECIMALS_MONEY) => v == null ? S.labels.core.format.none : Number(v).toLocaleString(undefined, FormatLiterals.digits(d));
/** Price with 5 significant digits below 1 (2 decimals from 100, 4 from 1), so 0.00000001 never shows as 0.00. Exponent form below 1e-12. */
export const fmtPx = v => {
  if (v == null) return S.labels.core.format.none; v = Number(v); if (v === 0) return FormatLiterals.ZERO_TEXT;
  const a = Math.abs(v); if (a < FormatLiterals.PRICE_SMALLEST) return v.toExponential(FormatLiterals.DECIMALS_MONEY);
  const d = a >= FormatLiterals.MAGNITUDE_HIGH ? FormatLiterals.DECIMALS_PRICE_HIGH
    : a >= FormatLiterals.MAGNITUDE_MID ? FormatLiterals.DECIMALS_PRICE_MID
    : Math.min(FormatLiterals.DECIMALS_PRICE_MAX, Math.ceil(-Math.log10(a)) + FormatLiterals.PRICE_SIGNIFICANT_EXTRA);
  return v.toLocaleString(undefined, FormatLiterals.digits(d));
};
export const fmtQty = v => v == null ? S.labels.core.format.none : Number(v).toLocaleString(undefined, FormatLiterals.maxDigits(
  v >= FormatLiterals.MAGNITUDE_HIGH ? FormatLiterals.DECIMALS_QTY_HIGH
    : v >= FormatLiterals.MAGNITUDE_MID ? FormatLiterals.DECIMALS_QTY_MID : FormatLiterals.DECIMALS_QTY_LOW));

/** Axis label: date + time for spans over 30 hours, seconds only for spans under an hour. */
export function fmtTime(ts, span) {
  const d = new Date(ts), hm = FormatLiterals.INTL_HOUR_MINUTE;
  if (span > FormatLiterals.MS_PER_HOUR * FormatLiterals.HOURS_BEFORE_DATE_LABEL) return d.toLocaleDateString([], FormatLiterals.INTL_MONTH_DAY) + FormatLiterals.SPACE + d.toLocaleTimeString([], hm);
  return d.toLocaleTimeString([], {...hm, second: span < FormatLiterals.MS_PER_HOUR ? FormatLiterals.INTL_TWO_DIGIT : undefined});
}

/** Bytes as '1.4 MB'. */
export function fmtBytes(n) {
  if (n == null) return S.labels.core.format.none;
  const u = S.labels.core.format.bytes; let i = 0;
  while (n >= FormatLiterals.BYTES_BASE && i < u.length - 1) { n /= FormatLiterals.BYTES_BASE; i++; }
  const decimals = i && n < FormatLiterals.BYTES_DECIMAL_BELOW ? FormatLiterals.DECIMALS_ONE : FormatLiterals.DECIMALS_WHOLE;
  return `${n.toFixed(decimals)}${FormatLiterals.SPACE}${u[i]}`;
}

/** Seconds as '50s', '12m 05s', '3h 20m'. */
export function fmtDur(s) {
  if (s == null) return S.labels.core.format.none;
  s = Math.round(s); if (s < FormatLiterals.SECONDS_PER_MINUTE) return fill(S.labels.core.format.seconds, {s});
  const m = Math.floor(s / FormatLiterals.SECONDS_PER_MINUTE);
  if (m < FormatLiterals.MINUTES_PER_HOUR) return fill(S.labels.core.format.minutes, {m, s: String(s % FormatLiterals.SECONDS_PER_MINUTE).padStart(FormatLiterals.PAD_WIDTH, FormatLiterals.PAD_CHAR)});
  return fill(S.labels.core.format.hours, {h: Math.floor(m / FormatLiterals.MINUTES_PER_HOUR), m: String(m % FormatLiterals.MINUTES_PER_HOUR).padStart(FormatLiterals.PAD_WIDTH, FormatLiterals.PAD_CHAR)});
}

/** Unix ms as a local date and time. */
export const fmtDateTime = ts => ts == null ? S.labels.core.format.none : new Date(ts).toLocaleString([], FormatLiterals.INTL_DATE_TIME);

/** Long token addresses become 'So1111…1112'. */
export const shortSymbol = s => s.length > FormatLiterals.SYMBOL_SHORTEN_ABOVE
  ? s.slice(0, FormatLiterals.SYMBOL_HEAD) + IconLiterals.ELLIPSIS + s.slice(-FormatLiterals.SYMBOL_TAIL) : s;

/** A name as it is shown: the database keeps `jupiter`, the card says `Jupiter`. Never applied to keys, ids or symbols. */
export const title = v => typeof v === 'string' && v ? v[0].toUpperCase() + v.slice(1) : v;

/** Exchange kind as shown: CEX / DEX (an unknown kind falls back to the capitalised value). */
export const kind = v => v == null ? v : VocabularyLiterals.KIND_LABELS[v] ?? title(v);

/** Market type as shown: Spot / Perp / DEX. */
export const marketType = v => v == null ? v : VocabularyLiterals.TYPE_LABELS[v] ?? title(v);

/** The three markets of a triangular opportunity as ONE route: `SOL/USDC → WBTC/SOL → WBTC/USDC`. */
export const route = (markets = []) => markets.map(m => m.label).filter(Boolean).join(IconLiterals.ARROW);

/** A label the SERVER built (`bybit spot`, `buy bybit spot → sell binance spot`, `bybit BTC/USDT → binance BTC/USDT`) as the UI shows it:
 *  every lower-case word is a NAME or a type, so it is capitalised; the route verbs (buy/sell) and the market symbols (already upper case)
 *  are left alone. The stored text stays exactly as the server wrote it — this is display only. */
export const polish = text => String(text ?? '').replace(/[A-Za-z][\w.-]*/g, w => {
  const lower = w.toLowerCase();
  if (VocabularyLiterals.KIND_LABELS[lower]) return VocabularyLiterals.KIND_LABELS[lower];
  if (VocabularyLiterals.TYPE_LABELS[lower]) return VocabularyLiterals.TYPE_LABELS[lower];
  if (VocabularyLiterals.LABEL_VERBS.includes(lower)) return w;
  return w === lower ? w[0].toUpperCase() + w.slice(1) : w;                 // `BTC` / `BTC/USDT` untouched
});
