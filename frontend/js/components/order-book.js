import { h } from '../core/dom.js';
import { fmt, fmtPx, fmtQty } from '../core/format.js';
import { StatsRow } from './stats.js';

/** Live depth of one market from GET /markets/{id}/book: a real order book (CEX) or a price ladder from swap quotes (DEX). */
export function OrderBook(b) {
  const s = b.summary, m = b.market;
  const head = StatsRow([
    {label: 'Market', value: `${m.pair} · ${m.exchange} ${m.market_type}`},
    {label: 'Best bid', value: fmtPx(s.bid), tone: 'pos'}, {label: 'Best ask', value: fmtPx(s.ask), tone: 'neg'},
    {label: 'Mid', value: fmtPx(s.mid)}, {label: 'Spread', value: s.spread_bps == null ? '–' : fmt(s.spread_bps, 2) + ' bps'},
  ]);
  if (b.kind === 'quotes') return h('div', {}, head, quoteLadder(b, s));
  return h('div', {}, head, depthTable(b, s));
}

function quoteLadder(b, s) {
  const impact = (px, sign) => px == null ? '–' : fmt(sign * (px - s.mid) / s.mid * 1e4, 1);
  const th = t => h('th', {text: t});
  return h('div', {},
    h('p', {class: 'mut', text: 'A DEX has no order book. These are the prices a swap of each size would actually get (Jupiter quotes), so they show how the price moves as you trade larger.'}),
    h('table', {class: 'bk'}, h('tr', {}, ['Trade size', 'Buy price', 'Impact bps', 'Coins bought', 'Sell price', 'Impact bps', 'Coins sold'].map(th)),
      b.levels.map(l => h('tr', {}, [`$${fmt(l.usd, 0)}`, fmtPx(l.buy_px), impact(l.buy_px, 1), fmtQty(l.buy_qty), fmtPx(l.sell_px), impact(l.sell_px, -1), fmtQty(l.sell_qty)].map(t => h('td', {text: t}))))));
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
