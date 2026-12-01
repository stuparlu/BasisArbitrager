import { api } from '../../../api/index.js';
import { Card, Note } from '../../../components/card.js';
import { Button } from '../../../components/button.js';
import { LineChart, Legend } from '../../../components/chart.js';
import { CheckboxField, SelectField } from '../../../components/fields/index.js';
import { toast } from '../../../components/toast.js';
import { h, render } from '../../../core/dom.js';
import { fmt } from '../../../core/format.js';
import { lifecycle } from '../../../core/lifecycle.js';
import { ms } from '../../../core/settings.js';
import { session } from '../../../core/session.js';

const RANGES = [[15, '15 min'], [60, '1 hour'], [360, '6 hours'], [1440, '24 hours'], [4320, '3 days'], [10080, '7 days']].map(([value, label]) => ({value, label}));

/** Price and net-gap charts of one watchlist row, redrawn when a new collector cycle has landed. */
export function createHistory() {
  const life = lifecycle();
  let watches = [], exchanges = [], seq = 0, lastRun = null;      // lastRun: last collector cycle already drawn
  const exName = id => exchanges.find(e => e.id === id)?.name ?? `#${id}`;

  const watch = new SelectField({label: 'Watchlist item'}).onChange(() => draw().catch(fail));
  const range = new SelectField({label: 'Range', options: RANGES, value: 60}).onChange(() => draw().catch(fail));
  const auto = new CheckboxField({label: 'auto-refresh', checked: true});
  const live = h('span'), info = h('span', {class: 'mut'});
  const priceLegend = h('div'), gapLegend = h('div');
  const price = LineChart(), gapChart = LineChart();
  const el = h('section', {}, h('h1', {text: 'History'}),
    h('div', {class: 'toolbar toolbar--end'}, watch.el, range.el, auto.el, Button({label: 'Reload', variant: 'secondary', onClick: () => draw().catch(fail)}), live, info),
    Card({title: 'Price (mid)'}, priceLegend, price.el),
    Card({title: 'Net gap after fees (bps)'}, gapLegend, gapChart.el,
      h('p', {class: 'mut', text: "One line per buy/sell route; dashed line = this watch's min gap, grey line = 0. Fees are the current fees on each market. Only collector cycles that ran are shown, so gaps in the line mean the collector was off."})));
  const fail = e => toast(e.message, 'bad');

  async function load() {
    [watches, exchanges] = await Promise.all([api.watchlist.list(session.activeId), api.exchanges.list()]);
    watch.setOptions(watches.length ? watches.map(w => ({value: w.id, label: `${w.pair} (${w.exchange_ids.map(exName).join(', ')})`})) : [{value: '', label: '(watchlist is empty)'}]);
    await draw();
  }

  async function draw() {
    const my = ++seq, id = watch.value;
    if (!id) { price.draw([], []); gapChart.draw([], []); render(priceLegend); render(gapLegend); info.textContent = 'Add a pair to the watchlist first.'; return; }
    const seen = (await api.state()).last_run_ms;                    // read BEFORE the data so a cycle landing in between still triggers a redraw
    const hist = await api.history(id, range.value);
    lastRun = seen;
    if (my !== seq) return;                                           // a newer selection was made while this request was in flight
    const pn = Object.keys(hist.prices), gn = Object.keys(hist.routes);
    render(priceLegend, Legend(pn)); render(gapLegend, Legend(gn));
    const firstVals = hist.prices[pn[0]]?.filter(v => v != null) ?? [0];
    price.draw(hist.ts, pn.map(n => ({name: n, values: hist.prices[n]})), [], Math.max(...firstVals) > 1000 ? 2 : 4);
    gapChart.draw(hist.ts, gn.map(n => ({name: n, values: hist.routes[n]})), [{y: 0, color: '#8b949e'}, {y: hist.min_gap_bps, color: '#3fb950', dash: [5, 4]}], 2);
    const s = hist.stats;
    info.textContent = s.points
      ? `${s.raw_points} snapshots${s.raw_points > s.points ? ` (showing ${s.points})` : ''} · ${new Date(s.from_ts).toLocaleTimeString()}–${new Date(s.to_ts).toLocaleTimeString()} · best net ${fmt(s.max_net, 1)} bps, worst ${fmt(s.min_net, 1)} · at/above min gap ${s.pct_above}% of the time`
      : 'No history in this range. Start the collector on the Dashboard page; one point is saved per cycle.';
  }

  async function poll() {                                             // cheap state check every ui.poll_s; redraw only when a new collector cycle has landed
    if (document.hidden) return;
    try {
      const s = await api.state();
      render(live, s.collecting ? h('span', {class: 'pos', text: `● collecting every ${s.interval_s}s`}) : [h('span', {class: 'neg', text: '● collector is off'}), ' – no new points (start it on the Dashboard page)']);
      if (auto.value && s.last_run_ms !== lastRun) { lastRun = s.last_run_ms; await draw(); }
    } catch (e) { /* next tick retries */ }
  }

  return {
    id: 'history', label: 'History', el,
    show() { life.stop(); load().catch(fail); life.every(() => ms('ui.poll_s'), poll); life.on(window, 'resize', () => draw().catch(() => {})); },
    hide() { life.stop(); },
  };
}
