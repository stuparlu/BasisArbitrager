import { api } from '../../../api/index.js';
import { Button } from '../../../components/button.js';
import { Card } from '../../../components/card.js';
import { LineChart } from '../../../components/chart.js';
import { CheckboxField, SelectField } from '../../../components/fields/index.js';
import { OrderBook } from '../../../components/order-book.js';
import { toast } from '../../../components/toast.js';
import { h, render } from '../../../core/dom.js';
import { shortSymbol } from '../../../core/format.js';
import { lifecycle } from '../../../core/lifecycle.js';
import { ms, setting } from '../../../core/settings.js';

const opts = values => values.map(v => ({value: v, label: String(v)}));
const RANGES = [[15, '15 min'], [60, '1 hour'], [360, '6 hours'], [1440, '24 hours']].map(([value, label]) => ({value, label}));

/** Live order book / DEX price ladder of one market, with its stored price chart. Nothing it fetches is stored. */
export function createLive(ctx) {
  const life = lifecycle();
  let pairs = [], last = 0, busy = 0, kind = 'orderbook', seq = 0;
  let ticks = {}, stored = null, chartKey = '', chartAt = 0;          // chart data: stored history, or ticks collected while this view is open

  const pair = new SelectField({label: 'Pair'}).onChange(() => syncMarkets());
  const market = new SelectField({label: 'Exchange / market'}).onChange(() => fetchLive());
  const depth = new SelectField({label: 'Levels', options: opts([10, 20, 50]), value: 20}).onChange(() => fetchLive());
  const range = new SelectField({label: 'Chart range', options: RANGES, value: 60}).onChange(() => { chartKey = ''; drawChart(); });
  const auto = new CheckboxField({label: 'auto-refresh', checked: true});
  const info = h('span', {class: 'mut'}), src = h('span', {class: 'mut'}), note = h('p', {class: 'mut'}), body = h('div', {class: 'scroll-x'});
  const chart = LineChart({tall: true});
  const el = h('section', {}, h('h1', {text: 'Live market'}),
    h('div', {class: 'toolbar toolbar--end'}, pair.el, market.el, depth.el, range.el, auto.el, Button({label: 'Reload', variant: 'secondary', onClick: () => fetchLive()}), info),
    h('div', {class: 'live-grid'},
      Card({title: ['Price ', src]}, chart.el, note),
      Card({title: 'Order book'}, body)));
  const fail = e => toast(e.message, 'bad');

  async function load() { pairs = await api.pairs.list(); sync(); }

  /** Fill the selects from `pairs`, keeping the current choice, or jumping to a market chosen with "View live". */
  function sync() {
    const go = ctx.takeLiveTarget();
    const pv = go ? String(go.pair) : pair.value, mv = go ? String(go.market) : market.value;
    pair.setOptions(pairs.length ? pairs.map(p => ({value: p.id, label: p.name})) : [{value: '', label: '(no pairs)'}], {keep: false});
    if (pv && pairs.some(p => String(p.id) === pv)) pair.value = pv;
    syncMarkets(mv);
  }

  function syncMarkets(keep) {
    const p = pairs.find(x => String(x.id) === pair.value), ms = p ? p.markets : [];
    market.setOptions(ms.length ? ms.map(m => ({value: m.id, label: `${m.exchange} · ${m.market_type} · ${shortSymbol(m.market_symbol)}`})) : [{value: '', label: '(no markets)'}], {keep: false});
    if (keep && ms.some(m => String(m.id) === keep)) market.value = keep;
    fetchLive();
  }

  async function fetchLive() {
    const mid = market.value, my = ++seq;
    if (!mid) {
      render(body, h('p', {class: 'mut', text: 'This pair has no markets yet. Add one on the Pairs & markets page.'}));
      info.textContent = ''; chart.draw([], []); src.textContent = ''; note.textContent = ''; return;
    }
    busy++;
    try {
      const b = await api.markets.book(mid, depth.value);
      if (my !== seq) return;                                        // a newer selection was made meanwhile
      kind = b.kind; last = Date.now(); render(body, OrderBook(b));
      (ticks[mid] ||= []).push([b.ts, b.summary.bid, b.summary.ask, b.summary.mid]); if (ticks[mid].length > setting('ui.live_ticks_max')) ticks[mid].shift();
      drawChart();
      info.textContent = `updated ${new Date(b.ts).toLocaleTimeString()}${b.cached ? ' (cached)' : ''} · refreshes every ${(b.kind === 'quotes' ? ms('ui.live_dex_poll_s') : ms('ui.live_poll_s')) / 1000}s`;
    } catch (e) { if (my === seq) { render(body, h('p', {class: 'neg', text: e.message})); info.textContent = ''; } }
    finally { busy--; }
  }

  async function drawChart() {
    const mid = market.value; if (!mid) return;
    const key = mid + '|' + range.value, now = Date.now();
    if (key !== chartKey) { chartKey = key; stored = null; chartAt = 0; }
    if (now - chartAt > ms('ui.chart_refetch_s')) {                                      // stored history only changes when the collector runs: refetch at most every ui.chart_refetch_s
      chartAt = now;
      try { const hist = await api.markets.history(mid, range.value); if (key === chartKey) stored = hist; } catch (e) { /* keep the ticks */ }
    }
    const useStored = stored && stored.ts.length >= 2;
    const ts = useStored ? stored.ts : (ticks[mid] || []).map(t => t[0]), mids = useStored ? stored.mid : (ticks[mid] || []).map(t => t[3]);
    const top = Math.max(...mids.filter(v => v != null), 0);
    chart.draw(ts, [{name: 'mid', values: mids}], [], top >= 100 ? 2 : top >= 1 ? 4 : 6);
    src.textContent = useStored ? '· stored history (mid)' : '· live ticks since you opened this view (mid)';
    note.textContent = useStored ? `${stored.raw_points} stored snapshots in this range.` : 'No stored history for this market. Put its pair on the watchlist with this exchange and start the collector to keep history; until then the chart fills in from live polling.';
  }

  return {
    id: 'live', label: 'Live market', el,
    show() {
      life.stop(); load().catch(fail);
      life.every(1000, () => { if (!document.hidden && auto.value && market.value && !busy && Date.now() - last >= (kind === 'quotes' ? ms('ui.live_dex_poll_s') : ms('ui.live_poll_s'))) fetchLive(); });
      life.on(window, 'resize', () => drawChart());
    },
    hide() { life.stop(); },
  };
}
