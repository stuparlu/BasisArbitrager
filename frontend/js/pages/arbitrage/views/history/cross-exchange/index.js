import { api } from '../../../../../api/index.js';
import { S, fill } from '../../../../../common/literals/index.js';
import { Button } from '../../../../../components/primitives/button.js';
import { Card } from '../../../../../components/primitives/card.js';
import { LineChart, Legend } from '../../../../../components/display/chart.js';
import { CheckboxField, SelectField, TextField } from '../../../../../components/inputs/fields/index.js';
import { toast } from '../../../../../components/feedback/toast.js';
import { h, render } from '../../../../../core/dom/build.js';
import { fmt, fmtDateTime, fmtPx, title, polish } from '../../../../../common/format/index.js';
import { View } from '../../../../../core/view/view.js';
import { session } from '../../../../../core/state/session.js';
import { atRightEdge } from '../../../../../components/display/viewport.js';
import {RouteLiterals} from '../../../../../common/literals/routes/RouteLiterals.js';
import {TimeLiterals} from '../../../../../common/literals/time/TimeLiterals.js';
import {ColourLiterals} from '../../../../../common/literals/colours/ColourLiterals.js';
import {VocabularyLiterals} from '../../../../../common/literals/vocabulary/VocabularyLiterals.js';
import {DimensionLiterals} from '../../../../../common/literals/dimensions/DimensionLiterals.js';
import {FormatLiterals} from '../../../../../common/literals/format/FormatLiterals.js';

const MIN = 60_000, DEFAULT_MINUTES = 60, DEBOUNCE_MS = TimeLiterals.HISTORY_REFETCH_MS;
const RANGES = [[15, S.labels.history.range.min15], [60, S.labels.history.range.hour1], [360, S.labels.history.range.hour6], [1440, S.labels.history.range.hour24], [4320, S.labels.history.range.day3], [10080, S.labels.history.range.day7]].map(([value, label]) => ({value, label}));
const OPTIONS = [...RANGES, {value: 'all', label: S.labels.history.range.all}, {value: 'custom', label: S.labels.history.range.custom}];

/** Value of an <input type=datetime-local> (local time, seconds) for unix ms, and back (NaN when empty/invalid). */
const toLocalInput = t => { const d = new Date(t - new Date(t).getTimezoneOffset() * MIN); return d.toISOString().slice(0, 19); };
const fromLocalInput = s => s ? new Date(s).getTime() : NaN;

/** The Cross-Exchange subtab of History: price and net-gap charts of one watchlist row. The window is any {from, to} (presets,
 *  All data, From/To fields, or zoom/pan on either chart); both charts share it. A gesture redraws instantly from the data on
 *  screen, then (250 ms after it stops) the visible window is fetched again from the server, so zooming in shows finer data and
 *  zooming out coarser data over more history. `follow` = the window ends at 'now' and slides with every new collector cycle;
 *  panning/zooming away from the right edge pauses it. */
export class CrossExchangeHistoryView extends View {
  constructor() {
    super({id: RouteLiterals.SUBTABS.crossExchange, label: S.titles.opportunities.subtab.crossExchange});
    const life = this.life;
    let watches = [], exchanges = [], seq = 0, lastRun = null, latestRun = null;   // lastRun: cycle already drawn; latestRun: newest announced
    let view = null, follow = true, bounds = {first_ts: null, last_ts: null}, timer = null;
    const exName = id => title(exchanges.find(e => e.id === id)?.name) ?? `#${id}`;

    const watch = new SelectField({label: S.labels.history.label.watch}).onChange(() => fetchWindow().catch(fail));
    const range = new SelectField({label: S.labels.history.label.range, options: OPTIONS, value: DEFAULT_MINUTES}).onChange(() => choose(range.value));
    const from = new TextField({label: S.labels.common.label.from, type: 'datetime-local', width: 'mid'}).onChange(() => typed());
    const to = new TextField({label: S.labels.common.label.to, type: 'datetime-local', width: 'mid'}).onChange(() => typed());
    from.input.step = to.input.step = 1;
    const auto = new CheckboxField({label: S.labels.history.label.autoRefresh, checked: true});
    const live = h('span'), info = h('span', {class: 'mut'});
    const priceLegend = h('div'), gapLegend = h('div');
    const onView = v => applyView(v, true), onReset = () => reset();
    const price = LineChart({interactive: true, onView, onReset}), gapChart = LineChart({interactive: true, onView, onReset});
    const resetBtn = Button({label: S.buttons.history.btn.reset, variant: 'secondary', onClick: () => reset()});

    const el = h('div', {},
      h('div', {class: 'toolbar toolbar--end'}, watch.el, range.el, from.el, to.el, resetBtn, auto.el, Button({label: S.buttons.history.btn.reload, variant: 'secondary', onClick: () => fetchWindow().catch(fail)}), live, info),
      Card({title: S.titles.history.title.price}, priceLegend, price.el),
      Card({title: S.titles.history.title.netGap}, gapLegend, gapChart.el, h('p', {class: 'mut', text: S.notes.history.note.gap})));

    const fail = e => toast(e.message, 'bad');
    const now = () => Date.now();
    /** How close to 'now' the right edge must be to count as following live data. */
    const tolerance = () => Math.max(FormatLiterals.MS_PER_HOUR / 10, (view ? (view.to - view.from) * 0.02 : 0));   // 6 s at minimum
    const limits = () => ({min: Math.min(bounds.first_ts ?? view.from, view.from), max: Math.max(now(), view.to)});

    /** The window to draw: when the stored data starts inside the window (e.g. 1 hour asked, 5 minutes collected) the empty lead-in is cut off. */
    const shown = () => bounds.first_ts != null && bounds.first_ts > view.from
      ? {from: Math.min(bounds.first_ts, view.to - TimeLiterals.CHART_MIN_SPAN_MS), to: view.to} : view;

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
      if (Number.isNaN(a) || Number.isNaN(b) || b <= a) { toast(S.messages.history.msg.badDates, 'bad'); syncFields(); return; }
      range.value = 'custom'; follow = b >= now() - tolerance();
      applyView({from: a, to: b}, false);
    }

    async function load() {
      [watches, exchanges] = await Promise.all([api.watchlist.list(session.activeId), api.exchanges.list()]);
      watch.setOptions(watches.length ? watches.map(w => ({value: w.id, label: fill(S.messages.history.msg.watchOption, {pair: w.pair, exchanges: w.exchange_ids.map(exName).join(', ')})})) : [{value: '', label: S.placeholders.history.placeholder.watchlistEmpty}]);
      if (!view) { range.value = DEFAULT_MINUTES; follow = true; view = {from: now() - DEFAULT_MINUTES * MIN, to: now()}; }
      await fetchWindow();
    }

    async function fetchWindow() {
      clearTimeout(timer);
      const my = ++seq, id = watch.value;
      if (!id) { price.draw([], []); gapChart.draw([], []); render(priceLegend); render(gapLegend); info.textContent = S.messages.history.msg.addPair; return; }
      if (follow) { const span = view.to - view.from; view = {from: now() - span, to: now()}; }      // slide the window to now
      const asked = view;
      const seen = latestRun;                                          // read BEFORE the data so a cycle landing in between still redraws
      const hist = await api.history(id, asked);
      lastRun = seen;
      if (my !== seq || view !== asked) return;                         // a newer selection or gesture was made while this request was in flight
      bounds = hist.bounds;
      const lim = limits(); price.setLimits(lim); gapChart.setLimits(lim);
      const pn = Object.keys(hist.prices), gn = Object.keys(hist.routes);
      render(priceLegend, Legend(pn.map(polish))); render(gapLegend, Legend(gn.map(polish)));
      price.setView(shown(), false); gapChart.setView(shown(), false);
      price.draw(hist.ts, pn.map(n => ({name: polish(n), values: hist.prices[n]})), [], fmtPx);
      gapChart.draw(hist.ts, gn.map(n => ({name: polish(n), values: hist.routes[n]})), [{y: 0, color: ColourLiterals.token(ColourLiterals.TOKEN_MUTED)}, {y: hist.min_gap_bps, color: ColourLiterals.token(ColourLiterals.TOKEN_POSITIVE), dash: DimensionLiterals.CHART_REF_DASH}], 2);
      syncFields();
      const s = hist.stats;
      info.textContent = s.points
        ? fill(s.raw_points > s.points ? S.messages.history.msg.statsShowing : S.messages.history.msg.stats, {raw: s.raw_points, points: s.points, from: fmtDateTime(s.from_ts), to: fmtDateTime(s.to_ts), best: fmt(s.max_net, 1), worst: fmt(s.min_net, 1), pct: s.pct_above})
        : S.messages.history.msg.noHistory;
    }

    function showLive() {                                               // only the 'paused' note lives here; the collector dot is in the page header
      render(live, follow ? null : h('span', {class: 'mut', text: S.messages.history.msg.pausedFollow}));
    }

    /** The server announces every finished collector cycle (state topic): the chart is a stored window, so it is fetched again, never pushed point by point. */
    async function onState(s) {
      latestRun = s.last_run_ms;
      if (lastRun === null) { lastRun = latestRun; return; }            // first announcement after opening: what the first fetch drew is current
      if (!auto.value || latestRun === lastRun) return;
      lastRun = latestRun;
      if (follow) await fetchWindow().catch(() => {});
    }

    this.el = el;
    this.onShow = async () => {
      lastRun = latestRun = null;
      life.live(VocabularyLiterals.TOPICS.state, {}, onState);
      life.on(window, 'resize', () => { price.setView(view); gapChart.setView(view); });
      try { await load(); } catch (e) { fail(e); }
    };
    this.onHide = () => clearTimeout(timer);
  }
}
