import { api } from '../../../api/index.js';
import { S, fill } from '../../../strings.js';
import { showTable } from '../../../components/data-table.js';
import { Card, Note } from '../../../components/card.js';
import { Button } from '../../../components/button.js';
import { LineChart, Legend } from '../../../components/chart.js';
import { CheckboxField, SelectField, TextField } from '../../../components/fields/index.js';
import { Form } from '../../../components/form.js';
import { toast } from '../../../components/toast.js';
import { h, render } from '../../../core/dom.js';
import { fmt, fmtDateTime, fmtPx } from '../../../core/format.js';
import { View } from '../../../core/view.js';
import { session } from '../../../core/session.js';
import { atRightEdge } from '../../../core/viewport.js';

const MIN = 60_000, DEFAULT_MINUTES = 60, DEBOUNCE_MS = 250;
const RANGES = [[15, S.history.range.min15], [60, S.history.range.hour1], [360, S.history.range.hour6], [1440, S.history.range.hour24], [4320, S.history.range.day3], [10080, S.history.range.day7]].map(([value, label]) => ({value, label}));
const OPTIONS = [...RANGES, {value: 'all', label: S.history.range.all}, {value: 'custom', label: S.history.range.custom}];
const TRI_WINDOWS = [{value: 60, label: S.triangular.period.hour}, {value: 360, label: S.triangular.period.hours6}, {value: 1440, label: S.triangular.period.hours24}, {value: 10080, label: S.triangular.period.days7}];
const triLabel = w => `${w.exchange}${w.start_asset ? ' · ' + w.start_asset : ''}`;

/** Value of an <input type=datetime-local> (local time, seconds) for unix ms, and back (NaN when empty/invalid). */
const toLocalInput = t => { const d = new Date(t - new Date(t).getTimezoneOffset() * MIN); return d.toISOString().slice(0, 19); };
const fromLocalInput = s => s ? new Date(s).getTime() : NaN;

/** Price and net-gap charts of one watchlist row. The window is any {from, to} (presets, All data, From/To fields, or zoom/pan on either chart);
 *  both charts share it. A gesture redraws instantly from the data on screen, then (250 ms after it stops) the visible window is fetched again
 *  from the server, so zooming in shows finer data and zooming out coarser data over more history. `follow` = the window ends at 'now' and slides
 *  with every new collector cycle; panning/zooming away from the right edge pauses it. */
export class HistoryView extends View {
  constructor() {
    super({id: 'history', label: S.nav.tabs.arbitrage.history});
    const life = this.life;
  let watches = [], triWatches = [], exchanges = [], seq = 0, lastRun = null, latestRun = null;      // lastRun: last collector cycle already drawn; latestRun: the newest one the server announced
  let view = null, follow = true, bounds = {first_ts: null, last_ts: null}, timer = null, activeTab = 'cross';
  const exName = id => exchanges.find(e => e.id === id)?.name ?? `#${id}`;

  const watch = new SelectField({label: S.history.label.watch}).onChange(() => fetchWindow().catch(fail));
  const range = new SelectField({label: S.history.label.range, options: OPTIONS, value: DEFAULT_MINUTES}).onChange(() => choose(range.value));
  const from = new TextField({label: S.common.label.from, type: 'datetime-local', width: 'mid'}).onChange(() => typed());
  const to = new TextField({label: S.common.label.to, type: 'datetime-local', width: 'mid'}).onChange(() => typed());
  from.input.step = to.input.step = 1;
  const auto = new CheckboxField({label: S.history.label.autoRefresh, checked: true});
  const live = h('span'), info = h('span', {class: 'mut'});
  const priceLegend = h('div'), gapLegend = h('div');
  const onView = v => applyView(v, true), onReset = () => reset();
  const price = LineChart({interactive: true, onView, onReset}), gapChart = LineChart({interactive: true, onView, onReset});
  const resetBtn = Button({label: S.history.btn.reset, variant: 'secondary', onClick: () => reset()});

  const triWatch = new SelectField({label: S.triangular.label.watch, placeholder: S.common.choose}).onChange(() => loadTri().catch(fail));
  const triSpan = new SelectField({label: S.common.label.period, options: TRI_WINDOWS, value: 1440});
  const triForm = Form({onSubmit: () => loadTri().catch(fail)}, triWatch.el, triSpan.el, Button({label: S.triangular.btn.showHistory, variant: 'secondary', submit: true}));
  const triInfo = h('p', {class: 'mut'}), triHost = h('div'), triWinHost = h('div');

  const tabCross = h('a', {class: 'tabs__tab is-active', href: '#arbitrage/history', text: S.opportunities.subtab.crossExchange});
  const tabTri = h('a', {class: 'tabs__tab', href: '#arbitrage/history/triangular', text: S.nav.tabs.arbitrage.triangular});
  const crossPanel = h('div', {},
    h('div', {class: 'toolbar toolbar--end'}, watch.el, range.el, from.el, to.el, resetBtn, auto.el, Button({label: S.history.btn.reload, variant: 'secondary', onClick: () => fetchWindow().catch(fail)}), live, info),
    Card({title: S.history.title.price}, priceLegend, price.el),
    Card({title: S.history.title.netGap}, gapLegend, gapChart.el,
      h('p', {class: 'mut', text: S.history.note.gap})));
  const triPanel = h('div', {}, Card({title: S.triangular.title.history}, triForm, triInfo, triHost, triWinHost,
    Note(S.triangular.note.history)));
  triPanel.hidden = true;
  const el = h('section', {}, h('h1', {text: S.nav.tabs.arbitrage.history}), h('nav', {class: 'tabs'}, tabCross, tabTri), crossPanel, triPanel);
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
    if (Number.isNaN(a) || Number.isNaN(b) || b <= a) { toast(S.history.msg.badDates, 'bad'); syncFields(); return; }
    range.value = 'custom'; follow = b >= now() - tolerance();
    applyView({from: a, to: b}, false);
  }

  async function load() {
    [watches, triWatches, exchanges] = await Promise.all([api.watchlist.list(session.activeId), api.triangular.list(session.activeId), api.exchanges.list()]);
    watch.setOptions(watches.length ? watches.map(w => ({value: w.id, label: fill(S.history.msg.watchOption, {pair: w.pair, exchanges: w.exchange_ids.map(exName).join(', ')})})) : [{value: '', label: S.history.placeholder.watchlistEmpty}]);
    triWatch.setOptions(triWatches.length ? triWatches.map(w => ({value: w.id, label: triLabel(w)})) : [{value: '', label: S.triangular.empty.watches}]);
    if (!view) { range.value = DEFAULT_MINUTES; follow = true; view = {from: now() - DEFAULT_MINUTES * MIN, to: now()}; }
    await fetchWindow();
  }

  /** The Triangular subtab: stored history of one triangular opportunity, the same tables the old Triangular tab had. */
  async function loadTri() {
    if (triWatch.number == null) { triInfo.textContent = S.triangular.msg.chooseWatch; render(triHost); render(triWinHost); return; }
    let d; try { d = await api.triangular.history(triWatch.number, triSpan.number ?? 1440); } catch (e) { toast(e.message, 'bad'); return; }
    triInfo.textContent = fill(d.samples ? S.triangular.msg.histInfo : S.triangular.msg.histInfoEmpty, {samples: d.samples, markets: d.markets});
    showTable(triHost, {class: 'table--nowrap table--fixed', minWidth: '1060px', rows: d.triangles, empty: S.triangular.empty.history, columns: [
      {label: S.triangular.col.path, key: 'path', align: 'left'}, {label: S.triangular.col.legs, align: 'left', render: x => x.legs.join(' · ')},
      {label: S.common.label.hits, width: '70px', key: 'hits'}, {label: S.triangular.col.bestNetBps, width: '110px', render: x => fmt(x.max_net_bps, 2), cellClass: x => x.hits ? 'pos' : ''},
      {label: S.triangular.col.avgNetBps, width: '110px', render: x => fmt(x.avg_net_bps, 2)}, {label: S.common.label.available, width: '100px', render: x => fill(S.common.unit.seconds, {value: fmt(x.available_s, 0)})},
      {label: S.triangular.col.longest, width: '90px', render: x => fill(S.common.unit.seconds, {value: fmt(x.longest_s, 0)})}, {label: S.common.label.windows, width: '90px', render: x => x.windows.length}]});
    const wins = d.triangles.flatMap(x => x.windows.map(w => ({...w, path: x.path}))).sort((a, b) => b.start_ts - a.start_ts);
    showTable(triWinHost, {class: 'table--nowrap table--fixed', minWidth: '760px', rows: wins, empty: S.triangular.empty.windows, columns: [
      {label: S.triangular.col.path, key: 'path', align: 'left'}, {label: S.common.label.from, width: '190px', render: w => fmtDateTime(w.start_ts)}, {label: S.common.label.to, width: '190px', render: w => fmtDateTime(w.end_ts)},
      {label: S.triangular.col.lasted, width: '90px', render: w => fill(S.common.unit.seconds, {value: fmt(w.duration_s, 0)})}, {label: S.triangular.col.bestNetBps, width: '120px', render: w => fmt(w.max_net_bps, 2), cellClass: () => 'pos'}]});
  }

  /** Cross-Exchange and Triangular are subtabs; the URL keeps the choice (#arbitrage/history/triangular). */
  function selectTab(tab) {
    activeTab = tab;
    tabCross.classList.toggle('is-active', tab === 'cross');
    tabTri.classList.toggle('is-active', tab === 'tri');
    crossPanel.hidden = tab !== 'cross';
    triPanel.hidden = tab !== 'tri';
    if (tab === 'tri') loadTri().catch(fail);
  }

  async function fetchWindow() {
    clearTimeout(timer);
    const my = ++seq, id = watch.value;
    if (!id) { price.draw([], []); gapChart.draw([], []); render(priceLegend); render(gapLegend); info.textContent = S.history.msg.addPair; return; }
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
      ? fill(s.raw_points > s.points ? S.history.msg.statsShowing : S.history.msg.stats, {raw: s.raw_points, points: s.points, from: fmtDateTime(s.from_ts), to: fmtDateTime(s.to_ts), best: fmt(s.max_net, 1), worst: fmt(s.min_net, 1), pct: s.pct_above})
      : S.history.msg.noHistory;
  }

  function showLive() {                                               // only the 'paused' note lives here; the collector dot is in the page header
    render(live, follow ? null : h('span', {class: 'mut', text: S.history.msg.pausedFollow}));
  }

  /** The server announces every finished collector cycle (state topic): the chart is a stored window, so it is fetched again, never pushed point by point. */
  async function onState(s) {
    latestRun = s.last_run_ms;
    if (lastRun === null) { lastRun = latestRun; return; }            // first announcement after opening: what the first fetch drew is current
    if (!auto.value || latestRun === lastRun) return;
    lastRun = latestRun;
    if (follow) await fetchWindow().catch(() => {});
    if (activeTab === 'tri') loadTri().catch(() => {});
  }

    this.el = el;
    this.onShow = async () => {
      lastRun = latestRun = null;
      life.live('state', {}, onState);
      try { await load(); selectTab(location.hash.split('/')[2] === 'triangular' ? 'tri' : 'cross'); } catch (e) { fail(e); }
      life.on(window, 'resize', () => { price.setView(view); gapChart.setView(view); });
    };
    this.onHide = () => clearTimeout(timer);
  }
}
