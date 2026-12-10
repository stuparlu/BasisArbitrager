import { h } from '../../core/dom/build.js';
import { S, fill } from '../../common/literals/index.js';
import { fmt, fmtPx, fmtQty } from '../../common/format/index.js';
import { StatsRow } from '../primitives/stats.js';

const spread = s => s.spread_bps == null ? S.messages.components.orderBook.msg.none : fill(S.messages.components.orderBook.msg.bps, {value: fmt(s.spread_bps, 2)});

/** Live view of one market from GET /markets/{id}/book: a real order book (CEX) or the latest stored quote (DEX: it has no order book). */
export function OrderBook(b) {
  const s = b.summary, m = b.market;
  const head = StatsRow([
    {label: S.labels.components.orderBook.label.market, value: fill(S.messages.components.orderBook.msg.market, {pair: m.pair, exchange: m.exchange, type: m.market_type})},
    {label: S.labels.components.orderBook.label.bestBid, value: fmtPx(s.bid), tone: 'pos'}, {label: S.labels.components.orderBook.label.bestAsk, value: fmtPx(s.ask), tone: 'neg'},
    {label: S.labels.components.orderBook.label.mid, value: fmtPx(s.mid)}, {label: S.labels.components.orderBook.label.spread, value: spread(s)},
  ]);
  if (b.kind === 'quote') return h('div', {}, head, storedQuote(b));
  return h('div', {}, head, depthTable(b, s));
}

function storedQuote(b) {
  const age = Math.max(0, Math.round(((b.now ?? Date.now()) - b.fetched_at) / 1000));
  return h('p', {class: 'mut', text: fill(S.messages.components.orderBook.msg.quote, {usd: fmt(b.quote_usd ?? 0, 0), age, route: b.route ? fill(b.impact_bps != null ? S.messages.components.orderBook.msg.routeImpact : S.messages.components.orderBook.msg.route, {route: b.route, impact: fmt(b.impact_bps, 1)}) : ''})});
}

function depthTable(b, s) {
  let cum = 0; const bids = b.bids.map(([p, q]) => ({p, q, c: (cum += q), usd: cum * p}));
  cum = 0; let usd = 0; const asks = b.asks.map(([p, q]) => ({p, q, c: (cum += q), usd: (usd += p * q)}));
  const max = Math.max(bids.at(-1)?.c ?? 0, asks.at(-1)?.c ?? 0) || 1;
  const row = (cls, l) => h('tr', {class: cls},
    h('td', {}, h('span', {text: fmtPx(l.p)})), h('td', {}, h('span', {text: fmtQty(l.q)})),
    h('td', {}, h('span', {text: fmtQty(l.c)}), h('div', {class: 'bar', style: {width: `${l.c / max * 100}%`}})), h('td', {}, h('span', {text: fill(S.messages.components.orderBook.msg.usd, {value: fmt(l.usd, 0)})})));
  return h('table', {class: 'bk'},
    h('tr', {}, S.titles.components.orderBook.cols.map(t => h('th', {text: t}))),
    [...asks].reverse().map(l => row('ask', l)),
    h('tr', {class: 'mid'}, h('td', {colSpan: 4, text: fill(S.messages.components.orderBook.msg.midRow, {mid: fmtPx(s.mid), spread: spread(s)})})),
    bids.map(l => row('bid', l)));
}
