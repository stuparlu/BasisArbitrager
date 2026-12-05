import { api } from '../../../api/index.js';
import { Card } from '../../../components/card.js';
import { Button } from '../../../components/button.js';
import { LineChart, Legend } from '../../../components/chart.js';
import { CheckboxField, SelectField, TextField } from '../../../components/fields/index.js';
import { toast } from '../../../components/toast.js';
import { h, render } from '../../../core/dom.js';
import { fmt, fmtDateTime, fmtPx } from '../../../core/format.js';
import { lifecycle } from '../../../core/lifecycle.js';
import { session } from '../../../core/session.js';
import { atRightEdge } from '../../../core/viewport.js';

const MIN = 60_000, DEFAULT_MINUTES = 60, DEBOUNCE_MS = 250;
const RANGES = [[15, '15 min'], [60, '1 hour'], [360, '6 hours'], [1440, '24 hours'], [4320, '3 days'], [10080, '7 days']].map(([value, label]) => ({value, label}));
const OPTIONS = [...RANGES, {value: 'all', label: 'All data'}, {value: 'custom', label: 'Custom'}];

/** Value of an <input type=datetime-local> (local time, seconds) for unix ms, and back (NaN when empty/invalid). */
const toLocalInput = t => { const d = new Date(t - new Date(t).getTimezoneOffset() * MIN); return d.toISOString().slice(0, 19); };
const fromLocalInput = s => s ? new Date(s).getTime() : NaN;

/** Price and net-gap charts of one watchlist row. The window is any {from, to} (presets, All data, From/To fields, or zoom/pan on either chart);
 *  both charts share it. A gesture redraws instantly from the data on screen, then (250 ms after it stops) the visible window is fetched again
 *  from the server, so zooming in shows finer data and zooming out coarser data over more history. `follow` = the window ends at 'now' and slides
 *  with every new collector cycle; panning/zooming away from the right edge pauses it. */
export function createHistory() {
  const life = lifecycle();
  let watches = [], exchanges = [], seq = 0, lastRun = null, latestRun = null;      // lastRun: last collector cycle already drawn; latestRun: the newest one the server announced
  let view = null, follow = true, bounds = {first_ts: null, last_ts: null}, timer = null;
  const exName = id => exchanges.find(e => e.id === id)?.name ?? `#${id}`;

  const watch = new SelectField({label: 'Watchlist item'}).onChange(() => fetchWindow().catch(fail));
  const range = new SelectField({label: 'Range', options: OPTIONS, value: DEFAULT_MINUTES}).onChange(() => choose(range.value));
  const from = new TextField({label: 'From', type: 'datetime-local', width: 'mid'}).onChange(() => typed());
  const to = new TextField({label: 'To', type: 'datetime-local', width: 'mid'}).onChange(() => typed());
  from.input.step = to.input.step = 1;
  const auto = new CheckboxField({label: 'auto-refresh', checked: true});
  const live = h('span'), info = h('span', {class: 'mut'});
  const priceLegend = h('div'), gapLegend = h('div');
  const onView = v => applyView(v, true), onReset = () => reset();
  const price = LineChart({interactive: true, onView, onReset}), gapChart = LineChart({interactive: true, onView, onReset});
  const resetBtn = Button({label: 'Reset', variant: 'secondary', onClick: () => reset()});
  const el = h('section', {}, h('h1', {text: 'History'}),
    h('div', {class: 'toolbar toolbar--end'}, watch.el, range.el, from.el, to.el, resetBtn, auto.el, Button({label: 'Reload', variant: 'secondary', onClick: () => fetchWindow().catch(fail)}), live, info),
    Card({title: 'Price (mid)'}, priceLegend, price.el),
    Card({title: 'Net gap after fees (bps)'}, gapLegend, gapChart.el,
      h('p', {class: 'mut', text: "One line per buy/sell route; dashed line = this watch's min gap, grey line = 0. Fees are the current fees on each market. Only collector cycles that ran are shown, so gaps in the line mean the collector was off. Scroll to zoom, drag to pan (both charts move together), double-click or Reset to go back to the last hour."})));
  const fail = e => toast(e.message, 'bad');

  const now = () => Date.now();
  /** How close to 'now' the right edge must be to count as following live data. */
  const tolerance = () => Math.max(6000, (view ? (view.to - view.from) * 0.02 : 0));
  const limits = () => ({min: Math.min(bounds.first_ts ?? view.from, view.from), max: Math.max(now(), view.to)});

  /** The window to draw: when the stored data starts inside the window (e.g. 1 hour asked, 5 minutes collected) the empty lead-in is cut off. */
  const shown = () => bounds.first_ts != null && bounds.first_ts > view.from ? {from: Math.min(bounds.first_ts, view.to - 30_000), to: view.to} : view;

  function syncFields() {
    if (!view) return;
    const v = shown();
    if (document.activeElement !== from.input) from.value = toLocalInput(v.from);
    if (document.activeElement !== to.input) to.value = toLocalInput(v.to);
  }

  /** Make `v` the window: redraw both charts from the data on screen at once, fetch the real data shortly after. `gesture` = came from zoom/pan. */
  function applyView(v, gesture) {
    view = v;
    const lim = limits(); price.setLimits(lim); gapChart.setLimits(lim);
    if (gesture) { follow = atRightEdge(v, lim, tolerance()); range.value = 'custom'; }
    price.setView(gesture ? v : shown()); gapChart.setView(gesture ? v : shown()); syncFields(); showLive();
    clearTimeout(timer); timer = setTimeout(() => fetchWindow().catch(fail), DEBOUNCE_MS);
  }

  function choose(value) {
    const t = now();
    if (value === 'custom') return;
    follow = true;
    if (value === 'all') applyView({from: bounds.first_ts ?? t - DEFAULT_MINUTES * MIN, to: t}, false);
    else applyView({from: t - Number(value) * MIN, to: t}, false);
  }

  function reset() { range.value = DEFAULT_MINUTES; choose(DEFAULT_MINUTES); }

  function typed() {                                                  // the From / To boxes were edited
    const a = fromLocalInput(from.value), b = Math.min(fromLocalInput(to.value), now());
    if (Number.isNaN(a) || Number.isNaN(b) || b <= a) { toast('Pick a From and a To date; To must be after From.', 'bad'); syncFields(); return; }
    range.value = 'custom'; follow = b >= now() - tolerance();
    applyView({from: a, to: b}, false);
  }

  async function load() {
    [watches, exchanges] = await Promise.all([api.watchlist.list(session.activeId), api.exchanges.list()]);
    watch.setOptions(watches.length ? watches.map(w => ({value: w.id, label: `${w.pair} (${w.exchange_ids.map(exName).join(', ')})`})) : [{value: '', label: '(watchlist is empty)'}]);
    if (!view) { range.value = DEFAULT_MINUTES; follow = true; view = {from: now() - DEFAULT_MINUTES * MIN, to: now()}; }
    await fetchWindow();
  }

  async function fetchWindow() {
    clearTimeout(timer);
    const my = ++seq, id = watch.value;
    if (!id) { price.draw([], []); gapChart.draw([], []); render(priceLegend); render(gapLegend); info.textContent = 'Add a pair to the watchlist first.'; return; }
    if (follow) { const span = view.to - view.from; view = {from: now() - span, to: now()}; }      // slide the window to now
    const asked = view;
    const seen = latestRun;                                          // read BEFORE the data so a cycle landing in between still triggers a redraw
    const hist = await api.history(id, asked);
    lastRun = seen;
    if (my !== seq || view !== asked) return;                         // a newer selection or gesture was made while this request was in flight (it schedules its own fetch)
    bounds = hist.bounds;
    const lim = limits(); price.setLimits(lim); gapChart.setLimits(lim);
    const pn = Object.keys(hist.prices), gn = Object.keys(hist.routes);
    render(priceLegend, Legend(pn)); render(gapLegend, Legend(gn));
    price.setView(shown(), false); gapChart.setView(shown(), false);
    price.draw(hist.ts, pn.map(n => ({name: n, values: hist.prices[n]})), [], fmtPx);
    gapChart.draw(hist.ts, gn.map(n => ({name: n, values: hist.routes[n]})), [{y: 0, color: '#8b949e'}, {y: hist.min_gap_bps, color: '#3fb950', dash: [5, 4]}], 2);
    syncFields();
    const s = hist.stats;
    info.textContent = s.points
      ? `${s.raw_points} snapshots in view${s.raw_points > s.points ? ` (showing ${s.points})` : ''} · ${fmtDateTime(s.from_ts)} – ${fmtDateTime(s.to_ts)} · best net ${fmt(s.max_net, 1)} bps, worst ${fmt(s.min_net, 1)} · at/above min gap ${s.pct_above}% of the time`
      : 'No history in this range. Start the collector on the Dashboard page; one point is saved per cycle.';
  }

  function showLive() {                                               // only the 'paused' note lives here; the collector dot is in the page header
    render(live, follow ? null : h('span', {class: 'mut', text: 'paused (not at the latest data) – Reset to follow'}));
  }

  /** The server announces every finished collector cycle (state topic): the chart is a stored window, so it is fetched again, never pushed point by point. */
  async function onState(s) {
    latestRun = s.last_run_ms;
    if (lastRun === null) { lastRun = latestRun; return; }            // first announcement after opening: what the first fetch drew is current
    if (auto.value && follow && latestRun !== lastRun) { lastRun = latestRun; await fetchWindow().catch(() => {}); }
  }

  return {
    id: 'history', label: 'History', el,
    show() { life.stop(); lastRun = latestRun = null; life.live('state', {}, onState); load().catch(fail); life.on(window, 'resize', () => { price.setView(view); gapChart.setView(view); }); },
    hide() { life.stop(); clearTimeout(timer); },
  };
}
