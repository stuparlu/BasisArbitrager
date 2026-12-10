import { S, fill } from '../../../../common/literals/index.js';
import { Button } from '../../../../components/primitives/button.js';
import { Card } from '../../../../components/primitives/card.js';
import { LineChart, Legend } from '../../../../components/display/chart.js';
import { CheckboxField, SelectField, TextField } from '../../../../components/inputs/fields/index.js';
import { toast } from '../../../../components/feedback/toast.js';
import { h, render } from '../../../../core/dom/build.js';
import { fmt, fmtDateTime, fmtPx, polish } from '../../../../common/format/index.js';
import { atRightEdge } from '../../../../components/display/viewport.js';
import {TimeLiterals} from '../../../../common/literals/time/TimeLiterals.js';
import {ColourLiterals} from '../../../../common/literals/colours/ColourLiterals.js';
import {VocabularyLiterals} from '../../../../common/literals/vocabulary/VocabularyLiterals.js';
import {DimensionLiterals} from '../../../../common/literals/dimensions/DimensionLiterals.js';
import {FormatLiterals} from '../../../../common/literals/format/FormatLiterals.js';

const MIN = 60_000, DEFAULT_MINUTES = 60, DEBOUNCE_MS = TimeLiterals.HISTORY_REFETCH_MS;
const RANGES = [[15, S.labels.history.range.min15], [60, S.labels.history.range.hour1], [360, S.labels.history.range.hour6], [1440, S.labels.history.range.hour24], [4320, S.labels.history.range.day3], [10080, S.labels.history.range.day7]].map(([value, label]) => ({value, label}));
const OPTIONS = [...RANGES, {value: 'all', label: S.labels.history.range.all}, {value: 'custom', label: S.labels.history.range.custom}];

/** Value of an <input type=datetime-local> (local time, seconds) for unix ms, and back (NaN when empty/invalid). */
const toLocalInput = t => { const d = new Date(t - new Date(t).getTimezoneOffset() * MIN); return d.toISOString().slice(0, 19); };
const fromLocalInput = s => s ? new Date(s).getTime() : NaN;

/**
 * The price and net-gap charts of one opportunity over its stored quote history — the SAME panel for both History subtabs (cross-exchange
 * and triangular), because both endpoints return the same series shape (`ts`, `prices`, `routes`, `best`, `stats`, `bounds`, and the watch's
 * threshold used for the dashed level line). The window is any {from, to} (presets, All data, From/To fields, or zoom/pan on either chart);
 * both charts share it. A gesture redraws instantly from the data on screen, then (250 ms after it stops) the visible window is fetched
 * again, so zooming in shows finer data and zooming out coarser data over more history. `follow` = the window ends at 'now' and slides with
 * every new collector cycle; panning/zooming away from the right edge pauses it.
 */
export class HistoryPanel {
  /** `source(range)` -> the payload; `onData(payload)` after every draw (a view's own tables); `levelOf` reads the watch's threshold in bps. */
  constructor({source, onData = null, levelOf = d => d.min_gap_bps, empty = S.messages.history.msg.addPair}) {
    this.source = source; this.onData = onData; this.levelOf = levelOf; this.empty = empty;
    this.seq = 0; this.lastRun = null; this.latestRun = null; this.view = null; this.follow = true;
    this.bounds = {first_ts: null, last_ts: null}; this.timer = null; this.auto = new CheckboxField({label: S.labels.history.label.autoRefresh, checked: true});
    const auto = this.auto;

    this.watch = new SelectField({label: S.labels.history.label.watch}).onChange(() => this.fetchWindow().catch(fail));
    this.range = new SelectField({label: S.labels.history.label.range, options: OPTIONS, value: DEFAULT_MINUTES}).onChange(() => this.choose(this.range.value));
    this.from = new TextField({label: S.labels.common.label.from, type: 'datetime-local', width: 'mid'}).onChange(() => this.typed());
    this.to = new TextField({label: S.labels.common.label.to, type: 'datetime-local', width: 'mid'}).onChange(() => this.typed());
    this.from.input.step = this.to.input.step = 1;
    this.live = h('span'); this.info = h('span', {class: 'mut'});
    this.priceLegend = h('div'); this.gapLegend = h('div');
    const onView = v => this.applyView(v, true), onReset = () => this.reset();
    this.price = LineChart({interactive: true, onView, onReset}); this.gapChart = LineChart({interactive: true, onView, onReset});
    this.resetBtn = Button({label: S.buttons.history.btn.reset, variant: 'secondary', onClick: () => this.reset()});
    this.reloadBtn = Button({label: S.buttons.history.btn.reload, variant: 'secondary', onClick: () => this.fetchWindow().catch(fail)});

    this.el = h('div', {},
      h('div', {class: 'toolbar toolbar--end'}, this.watch.el, this.range.el, this.from.el, this.to.el, this.resetBtn, auto.el, this.reloadBtn, this.live, this.info),
      Card({title: S.titles.history.title.price}, this.priceLegend, this.price.el),
      Card({title: S.titles.history.title.netGap}, this.gapLegend, this.gapChart.el, h('p', {class: 'mut', text: S.notes.history.note.gap})));
  }

  get value() { return this.watch.value; }

  /** The options of the watch select (`[{value, label}]`); the current value is kept when it is still there. */
  setOptions(options) { this.watch.setOptions(options); }

  now() { return Date.now(); }
  /** How close to 'now' the right edge must be to count as following live data. */
  tolerance() { return Math.max(FormatLiterals.MS_PER_HOUR / 10, (this.view ? (this.view.to - this.view.from) * 0.02 : 0)); }   // 6 s at minimum
  limits() { return {min: Math.min(this.bounds.first_ts ?? this.view.from, this.view.from), max: Math.max(this.now(), this.view.to)}; }

  /** The window to draw: when the stored data starts inside the window (e.g. 1 hour asked, 5 minutes collected) the empty lead-in is cut off. */
  shown() {
    return this.bounds.first_ts != null && this.bounds.first_ts > this.view.from
      ? {from: Math.min(this.bounds.first_ts, this.view.to - TimeLiterals.CHART_MIN_SPAN_MS), to: this.view.to} : this.view;
  }

  syncFields() {
    if (!this.view) return;
    const v = this.shown();
    if (document.activeElement !== this.from.input) this.from.value = toLocalInput(v.from);
    if (document.activeElement !== this.to.input) this.to.value = toLocalInput(v.to);
  }

  /** Make `v` the window: redraw both charts from the data on screen at once, fetch the real data shortly after. `gesture` = came from zoom/pan. */
  applyView(v, gesture) {
    this.view = v;
    const lim = this.limits(); this.price.setLimits(lim); this.gapChart.setLimits(lim);
    if (gesture) { this.follow = atRightEdge(v, lim, this.tolerance()); this.range.value = 'custom'; }
    this.price.setView(gesture ? v : this.shown()); this.gapChart.setView(gesture ? v : this.shown()); this.syncFields(); this.showLive();
    clearTimeout(this.timer); this.timer = setTimeout(() => this.fetchWindow().catch(fail), DEBOUNCE_MS);
  }

  choose(value) {
    const t = this.now();
    if (value === 'custom') return;
    this.follow = true;
    if (value === 'all') this.applyView({from: this.bounds.first_ts ?? t - DEFAULT_MINUTES * MIN, to: t}, false);
    else this.applyView({from: t - Number(value) * MIN, to: t}, false);
  }

  reset() { this.range.value = DEFAULT_MINUTES; this.choose(DEFAULT_MINUTES); }

  typed() {                                                           // the From / To boxes were edited
    const a = fromLocalInput(this.from.value), b = Math.min(fromLocalInput(this.to.value), this.now());
    if (Number.isNaN(a) || Number.isNaN(b) || b <= a) { toast(S.messages.history.msg.badDates, 'bad'); this.syncFields(); return; }
    this.range.value = 'custom'; this.follow = b >= this.now() - this.tolerance();
    this.applyView({from: a, to: b}, false);
  }

  /** First draw: the default window when none is set yet, then the fetch. */
  async load() {
    if (!this.view) { this.range.value = DEFAULT_MINUTES; this.follow = true; this.view = {from: this.now() - DEFAULT_MINUTES * MIN, to: this.now()}; }
    await this.fetchWindow();
  }

  async fetchWindow() {
    clearTimeout(this.timer);
    const my = ++this.seq, id = this.watch.value;
    if (!id) { this.price.draw([], []); this.gapChart.draw([], []); render(this.priceLegend); render(this.gapLegend); this.info.textContent = this.empty; this.onData?.(null); return; }
    if (this.follow) { const span = this.view.to - this.view.from; this.view = {from: this.now() - span, to: this.now()}; }      // slide the window to now
    const asked = this.view;
    const seen = this.latestRun;                                      // read BEFORE the data so a cycle landing in between still redraws
    const hist = await this.source(asked);
    this.lastRun = seen;
    if (my !== this.seq || this.view !== asked) return;               // a newer selection or gesture was made while this request was in flight
    this.bounds = hist.bounds;
    const lim = this.limits(); this.price.setLimits(lim); this.gapChart.setLimits(lim);
    const pn = Object.keys(hist.prices), gn = Object.keys(hist.routes);
    render(this.priceLegend, Legend(pn.map(polish))); render(this.gapLegend, Legend(gn.map(polish)));
    this.price.setView(this.shown(), false); this.gapChart.setView(this.shown(), false);
    this.price.draw(hist.ts, pn.map(n => ({name: polish(n), values: hist.prices[n]})), [], fmtPx);
    this.gapChart.draw(hist.ts, gn.map(n => ({name: polish(n), values: hist.routes[n]})), [{y: 0, color: ColourLiterals.token(ColourLiterals.TOKEN_MUTED)}, {y: this.levelOf(hist), color: ColourLiterals.token(ColourLiterals.TOKEN_POSITIVE), dash: DimensionLiterals.CHART_REF_DASH}], 2);
    this.syncFields();
    const s = hist.stats;
    this.info.textContent = s.points
      ? fill(s.raw_points > s.points ? S.messages.history.msg.statsShowing : S.messages.history.msg.stats, {raw: s.raw_points, points: s.points, from: fmtDateTime(s.from_ts), to: fmtDateTime(s.to_ts), best: fmt(s.max_net, 1), worst: fmt(s.min_net, 1), pct: s.pct_above})
      : S.messages.history.msg.noHistory;
    this.onData?.(hist);
  }

  showLive() {                                                        // only the 'paused' note lives here; the collector dot is in the page header
    render(this.live, this.follow ? null : h('span', {class: 'mut', text: S.messages.history.msg.pausedFollow}));
  }

  /** The server announces every finished collector cycle (state topic): the charts are a stored window, so they are fetched again, never pushed point by point. */
  async onState(s) {
    this.latestRun = s.last_run_ms;
    if (this.lastRun === null) { this.lastRun = this.latestRun; return; }            // first announcement after opening: what the first fetch drew is current
    if (!this.auto.value || this.latestRun === this.lastRun) return;
    this.lastRun = this.latestRun;
    if (this.follow) await this.fetchWindow().catch(() => {});
  }

  /** Subscribe to the state topic and keep the charts sized on resize (view lifecycle). */
  attach(life) {
    this.lastRun = this.latestRun = null;
    life.live(VocabularyLiterals.TOPICS.state, {}, s => this.onState(s).catch(() => {}));
    life.on(window, 'resize', () => { this.price.setView(this.view); this.gapChart.setView(this.view); });
  }

  hide() { clearTimeout(this.timer); }
}

const fail = e => toast(e.message, 'bad');
