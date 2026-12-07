import { h } from '../core/dom.js';
import { fmt, fmtPx, fmtQty } from '../core/format.js';
import { StatsRow } from './stats.js';

/** Live view of one market from GET /markets/{id}/book: a real order book (CEX) or the latest stored quote (DEX: it has no order book). */
export function OrderBook(b) {
  const s = b.summary, m = b.market;
  const head = StatsRow([
    {label: 'Market', value: `${m.pair} · ${m.exchange} ${m.market_type}`},
    {label: 'Best bid', value: fmtPx(s.bid), tone: 'pos'}, {label: 'Best ask', value: fmtPx(s.ask), tone: 'neg'},
    {label: 'Mid', value: fmtPx(s.mid)}, {label: 'Spread', value: s.spread_bps == null ? '–' : fmt(s.spread_bps, 2) + ' bps'},
  ]);
  if (b.kind === 'quote') return h('div', {}, head, storedQuote(b));
  return h('div', {}, head, depthTable(b, s));
}

function storedQuote(b) {
  const age = Math.max(0, Math.round(((b.now ?? Date.now()) - b.fetched_at) / 1000));
  return h('p', {class: 'mut', text: `A DEX has no order book. This is the latest quote the collector stored for this market: the price of swapping about $${fmt(b.quote_usd ?? 0, 0)} each way, ${age} s old${b.route ? ` (${b.route}${b.impact_bps != null ? `, price impact ${fmt(b.impact_bps, 1)} bps` : ''})` : ''}. It updates only while the market is on a watchlist and the collector is on.`});
}

function depthTable(b, s) {
  let cum = 0; const bids = b.bids.map(([p, q]) => ({p, q, c: (cum += q), usd: cum * p}));
  cum = 0; let usd = 0; const asks = b.asks.map(([p, q]) => ({p, q, c: (cum += q), usd: (usd += p * q)}));
  const max = Math.max(bids.at(-1)?.c ?? 0, asks.at(-1)?.c ?? 0) || 1;
  const row = (cls, l) => h('tr', {class: cls},
    h('td', {}, h('span', {text: fmtPx(l.p)})), h('td', {}, h('span', {text: fmtQty(l.q)})),
    h('td', {}, h('span', {text: fmtQty(l.c)}), h('div', {class: 'bar', style: {width: `${l.c / max * 100}%`}})), h('td', {}, h('span', {text: `$${fmt(l.usd, 0)}`})));
  return h('table', {class: 'bk'},
    h('tr', {}, ['Price', 'Size (coins)', 'Total (coins)', 'Total ($)'].map(t => h('th', {text: t}))),
    [...asks].reverse().map(l => row('ask', l)),
    h('tr', {class: 'mid'}, h('td', {colSpan: 4, text: `mid ${fmtPx(s.mid)} · spread ${s.spread_bps == null ? '–' : fmt(s.spread_bps, 2) + ' bps'}`})),
    bids.map(l => row('bid', l)));
}
