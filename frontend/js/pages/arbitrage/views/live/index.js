import { api } from '../../../../api/index.js';
import { S, fill } from '../../../../common/literals/index.js';
import { Button } from '../../../../components/primitives/button.js';
import { Card } from '../../../../components/primitives/card.js';
import { LineChart } from '../../../../components/display/chart.js';
import { CheckboxField, SelectField } from '../../../../components/inputs/fields/index.js';
import { OrderBook } from '../../../../components/display/order-book.js';
import { toast } from '../../../../components/feedback/toast.js';
import { h, render } from '../../../../core/dom/build.js';
import { patch } from '../../../../core/dom/patch.js';
import { fmtPx, shortSymbol, title } from '../../../../common/format/index.js';
import { View } from '../../../../core/view/view.js';
import { settings } from '../../../../core/state/settings.js';
import { socket } from '../../../../core/connection/index.js';
import {RouteLiterals} from '../../../../common/literals/routes/RouteLiterals.js';
import {IconLiterals} from '../../../../common/literals/icons/IconLiterals.js';
import {VocabularyLiterals} from '../../../../common/literals/vocabulary/VocabularyLiterals.js';

const opts = values => values.map(v => ({value: v, label: String(v)}));
const RANGES = [[15, S.labels.live.range.min15], [60, S.labels.live.range.hour1], [360, S.labels.live.range.hour6], [1440, S.labels.live.range.hour24]].map(([value, label]) => ({value, label}));

/** Live order book / DEX price ladder of one market, with its stored price chart. The book is PUSHED by the server while this view is open; nothing is stored. */
export class LiveView extends View {
  constructor(ctx) {
    super({id: RouteLiterals.VIEWS.arbitrage.live, label: S.titles.nav.tabs.arbitrage.live});
    const life = this.life;
  let pairs = [], unsubBook = null, watching = null, latestRun = null;
  let ticks = {}, stored = null, chartKey = '', needStored = true;          // chart data: stored history (fetched again when the collector finishes a cycle), or ticks collected while this view is open

  const pair = new SelectField({label: S.labels.common.label.pair}).onChange(() => syncMarkets());
  const market = new SelectField({label: S.labels.live.label.market}).onChange(() => watchBook());
  const depth = new SelectField({label: S.labels.live.label.levels, options: opts([10, 20, 50]), value: 20}).onChange(() => watchBook());
  const range = new SelectField({label: S.labels.live.label.chartRange, options: RANGES, value: 60}).onChange(() => { chartKey = ''; drawChart(); });
  const auto = new CheckboxField({label: S.labels.live.label.live, checked: true}).onChange(() => watchBook());
  const info = h('span', {class: 'mut'}), src = h('span', {class: 'mut'}), note = h('p', {class: 'mut'}), body = h('div', {class: 'scroll-x'});
  const chart = LineChart({tall: true});
  const el = h('section', {}, h('h1', {text: S.titles.nav.tabs.arbitrage.live}),
    h('div', {class: 'toolbar toolbar--end'}, pair.el, market.el, depth.el, range.el, auto.el, Button({label: S.buttons.live.btn.reload, variant: 'secondary', onClick: () => watchBook()}), info),
    h('div', {class: 'live-grid'},
      Card({title: [S.titles.live.title.price, src]}, chart.el, note),
      Card({title: S.titles.live.title.orderBook}, body)));
  const fail = e => toast(e.message, 'bad');

  async function load() { pairs = await api.pairs.list(); sync(); }

  /** Fill the selects from `pairs`, keeping the current choice, or jumping to a market chosen with "View live". */
  function sync() {
    const go = ctx.takeLiveTarget();
    const pv = go ? String(go.pair) : pair.value, mv = go ? String(go.market) : market.value;
    pair.setOptions(pairs.length ? pairs.map(p => ({value: p.id, label: p.name})) : [{value: '', label: S.placeholders.live.placeholder.noPairs}], {keep: false});
    if (pv && pairs.some(p => String(p.id) === pv)) pair.value = pv;
    syncMarkets(mv);
  }

  function syncMarkets(keep) {
    const p = pairs.find(x => String(x.id) === pair.value), ms = p ? p.markets : [];
    market.setOptions(ms.length ? ms.map(m => ({value: m.id, label: fill(S.messages.live.msg.marketOption, {exchange: title(m.exchange), type: m.market_type, symbol: shortSymbol(m.symbol_label)})})) : [{value: '', label: S.placeholders.live.placeholder.noMarkets}], {keep: false});
    if (keep && ms.some(m => String(m.id) === keep)) market.value = keep;
    watchBook();
  }

  /** (Re)subscribe to the pushed book of the selected market and depth; the server answers with the current book at once. */
  function watchBook() {
    unsubBook?.(); unsubBook = null; watching = null;
    const mid = market.value;
    if (!mid) {
      render(body, h('p', {class: 'mut', text: S.messages.live.msg.noMarkets}));
      info.textContent = ''; chart.draw([], []); src.textContent = ''; note.textContent = ''; return;
    }
    drawChart();
    if (!auto.value) { info.textContent = S.messages.live.msg.paused; return; }
    watching = Number(mid);
    unsubBook = socket.subscribe(VocabularyLiterals.TOPICS.book, {market_id: watching, depth: Number(depth.value)}, onBook);
  }

  function onBook(b) {
    if (b.market_id !== watching) return;
    if (b.error) { render(body, h('p', {class: 'neg', text: b.error})); info.textContent = ''; return; }
    if (b.pending) { render(body, h('p', {class: 'mut', text: S.messages.live.msg.bookPending})); info.textContent = ''; return; }   // the collector fills it in its next cycle
    patch(body, OrderBook(b));                                                      // same book shape: the nodes (and the scroll position) stay, only numbers change
    (ticks[b.market_id] ||= []).push([b.ts, b.summary.bid, b.summary.ask, b.summary.mid]); if (ticks[b.market_id].length > settings.get('ui.live_ticks_max')) ticks[b.market_id].shift();
    drawChart();
    info.textContent = fill(b.cached ? S.messages.live.msg.updatedCached : S.messages.live.msg.updated, {time: new Date(b.ts).toLocaleTimeString()}) + (b.age_s == null ? '' : IconLiterals.SEPARATOR + fill(S.messages.live.msg.bookAge, {s: b.age_s}));
  }

  /** A finished collector cycle adds a stored point: fetch the chart history again (once per cycle, not on every book tick). */
  function onState(s) {
    const was = latestRun; latestRun = s.last_run_ms;
    if (was !== null && was !== latestRun) { needStored = true; drawChart(); }
    const err = watching && s.errors && s.errors[watching];
    if (err) { render(body, h('p', {class: 'neg', text: err})); info.textContent = ''; }        // a book the collector could not fetch says why here
  }

  async function drawChart() {
    const mid = market.value; if (!mid) return;
    const key = mid + '|' + range.value;
    if (key !== chartKey) { chartKey = key; stored = null; needStored = true; }
    if (needStored) {                                                                    // stored history only changes when the collector finishes a cycle
      needStored = false;
      try { const hist = await api.markets.history(mid, range.value); if (key === chartKey) stored = hist; } catch (e) { /* keep the ticks */ }
    }
    const useStored = stored && stored.ts.length >= 2;
    const ts = useStored ? stored.ts : (ticks[mid] || []).map(t => t[0]), mids = useStored ? stored.mid : (ticks[mid] || []).map(t => t[3]);
    chart.draw(ts, [{name: S.labels.live.label.mid, values: mids}], [], fmtPx);
    src.textContent = useStored ? S.messages.live.msg.storedSource : S.messages.live.msg.liveSource;
    note.textContent = useStored ? fill(S.messages.live.msg.storedCount, {n: stored.raw_points}) : S.messages.live.msg.noStored;
  }

    this.el = el;
    this.onShow = () => {
      latestRun = null; load().catch(fail);
      life.live(VocabularyLiterals.TOPICS.state, {}, onState);
      life.changed([VocabularyLiterals.CHANGED.pairs, VocabularyLiterals.CHANGED.markets, VocabularyLiterals.CHANGED.tokens], () => load().catch(() => {}));
      life.on(window, 'resize', () => drawChart());
    };
    this.onHide = () => { unsubBook?.(); unsubBook = null; watching = null; };
  }
}
