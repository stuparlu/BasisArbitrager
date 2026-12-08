import { api } from '../../api/index.js';
import { S, fill } from '../../strings.js';
import { Badge } from '../../components/badge.js';
import { Button, whileBusy } from '../../components/button.js';
import { Card, Note } from '../../components/card.js';
import { DataTable, showTable, actionsColumn } from '../../components/data-table.js';
import { askConfirm } from '../../components/dialog.js';
import { NumberField, SelectField, TextField } from '../../components/fields/index.js';
import { Form } from '../../components/form.js';
import { StatsRow } from '../../components/stats.js';
import { act, toast } from '../../components/toast.js';
import { h, render } from '../../core/dom.js';
import { Page } from '../../core/page.js';
import { fmt, fmtDateTime, fmtDur } from '../../core/format.js';
import { session } from '../../core/session.js';
import { setting } from '../../core/settings.js';

const PERIODS = [[60, S.reports.period.hour], [360, S.reports.period.hours6], [1440, S.reports.period.hours24], [4320, S.reports.period.days3], [10080, S.reports.period.days7]].map(([value, label]) => ({value, label}));
const SORTS = [['hits', S.reports.sort.hits], ['max_net_bps', S.reports.sort.maxNet], ['available_s', S.reports.sort.available], ['pair', S.reports.sort.pair]].map(([value, label]) => ({value, label}));
const span = r => fill(S.common.unit.range, {from: fmtDateTime(r.period_from), to: fmtDateTime(r.period_to)});

const fail = e => toast(e.message, 'bad');

/** Reports: scan the stored quote history of the active user's watchlist for a period and save what arbitrage was found. A saved report never changes. */
export class ReportsPage extends Page {
  constructor() {
    super();
  let reports = [], open = null, openPair = null;
  const period = new SelectField({label: S.common.label.period, options: PERIODS, value: 1440});
  const days = new NumberField({label: S.reports.label.days, min: 0, step: 'any', placeholder: S.reports.placeholder.days, width: 'num'});
  const threshold = new NumberField({label: S.reports.label.threshold, step: 'any', value: 0, width: 'mid'});
  const name = new TextField({label: S.reports.label.name, placeholder: S.reports.placeholder.name, width: 'wide'});
  const generate = Button({label: S.reports.btn.generate, submit: true});
  const listHost = h('div'), detail = h('div');
  const el = h('section', {}, h('h1', {text: S.nav.pages.reports}),
    Card({title: S.reports.title.newReport}, Form({onSubmit: () => whileBusy(generate, create, S.reports.msg.scanning)}, period.el, days.el, threshold.el, name.el, generate),
      Note(S.reports.note.newReport)),
    Card({title: S.reports.title.saved}, listHost), detail);

  async function load() {
    if (session.activeId == null) { render(listHost, Note(S.reports.note.pickUser)); render(detail, null); return; }
    reports = await api.reports.list(session.activeId); drawList();
  }

  function drawList() {
    showTable(listHost, {rows: reports, empty: S.reports.empty.reports, columns: [
      {label: S.common.label.name, key: 'name', align: 'left'}, {label: S.reports.col.created, align: 'left', render: r => fmtDateTime(r.created_at)}, {label: S.common.label.period, align: 'left', render: span, class: 'mut'},
      {label: S.reports.col.netAbove, render: r => fill(S.common.unit.bps, {value: fmt(r.min_net_bps)})}, {label: S.reports.col.pairsFound, render: r => fill(S.common.unit.ratio, {a: r.pairs_found, b: r.pairs_checked})},
      actionsColumn(r => [Button({label: S.reports.btn.open, variant: 'secondary', size: 'sm', onClick: () => { location.hash = `#reports/${r.id}`; }}),
        Button({label: S.common.btn.delete, variant: 'danger', size: 'sm', onClick: () => remove(r)})])]});

  }

  async function create() {
    let minutes = period.number;                                         // a custom number of days overrides the dropdown
    if (days.input.value !== '') {
      if (!(days.number > 0)) { toast(S.reports.msg.customDays, 'bad'); return; }
      minutes = Math.max(1, Math.round(days.number * 1440));
    }
    const body = {user_id: session.activeId, minutes, min_net_bps: threshold.number ?? 0};
    if (name.value.trim()) body.name = name.value.trim();
    const r = await act(() => api.reports.create(body), S.reports.msg.reportSaved);
    if (r) { name.clear(); location.hash = `#reports/${r.id}`; }
  }

  async function remove(r) {
    if (!await askConfirm(fill(S.reports.confirm.deleteReport, {name: r.name, count: r.pairs_found}), S.reports.confirm.deleteReportTitle)) return;
    if (await act(() => api.reports.remove(r.id), S.reports.msg.reportDeleted)) { if (open?.id === r.id) { open = null; openPair = null; render(detail, null); location.hash = '#reports'; } load(); }
  }

  async function openReport(id) {
    try { open = await api.reports.get(id); } catch (e) { toast(e.message, 'bad'); return; }
    openPair = null; sortField.value = 'hits'; drawDetail();
  }

  const sortField = new SelectField({label: S.reports.label.sortBy, options: SORTS, value: 'hits'}).onChange(() => drawDetail());

  function drawDetail() {
    if (!open) { render(detail, null); return; }
    const key = sortField.value, rows = [...open.pairs].sort((a, b) => key === 'pair' ? a.pair.localeCompare(b.pair) : b[key] - a[key]);
    const table = DataTable({rows, empty: S.reports.empty.detail, columns: [
      {label: S.common.label.pair, key: 'pair', align: 'left'}, {label: S.common.label.hits, key: 'hits'}, {label: S.reports.col.largestNet, render: p => fill(S.common.unit.bps, {value: fmt(p.max_net_bps)})}, {label: S.reports.col.averageNet, render: p => fill(S.common.unit.bps, {value: fmt(p.avg_net_bps)})},
      {label: S.common.label.available, render: p => fmtDur(p.available_s)}, {label: S.reports.col.longestStreak, render: p => fmtDur(p.longest_s)}, {label: S.common.label.windows, key: 'windows'},
      {label: S.reports.col.firstLast, render: p => fill(S.common.unit.range, {from: fmtDateTime(p.first_seen), to: fmtDateTime(p.last_seen)}), class: 'mut'}, {label: S.reports.col.bestRoute, align: 'left', render: p => p.best_route},
      actionsColumn(p => Button({label: openPair === p.id ? S.reports.btn.hide : S.reports.btn.details, variant: 'secondary', size: 'sm', onClick: () => { openPair = openPair === p.id ? null : p.id; drawDetail(); }}))]});
    const total = open.pairs.length;
    render(detail, Card({title: open.name, meta: span(open)},
      StatsRow([{label: S.reports.stat.pairsWithArbitrage, value: fill(S.reports.msg.pairsOf, {total, checked: open.pairs_checked}), tone: total ? 'pos' : null}, {label: S.reports.stat.samples, value: open.samples}, {label: S.reports.stat.threshold, value: fill(S.reports.msg.bpsNet, {value: fmt(open.min_net_bps)})}]),
      h('div', {class: 'toolbar'}, sortField.el), table, pairDetail(),
      Note(S.reports.note.detail)));
  }

  function pairDetail() {
    const p = open.pairs.find(x => x.id === openPair); if (!p) return null;
    const routes = DataTable({rows: p.routes, columns: [
      {label: S.reports.col.buy, key: 'buy_label', align: 'left'}, {label: S.reports.col.sell, key: 'sell_label', align: 'left'}, {label: S.reports.col.fees, render: r => fill(S.common.unit.feePair, {buy: fmt(r.buy_fee_bps, 1), sell: fmt(r.sell_fee_bps, 1)})},
      {label: S.common.label.hits, key: 'hits'}, {label: S.reports.col.largestNet, render: r => fill(S.common.unit.bps, {value: fmt(r.max_net_bps)})}, {label: S.reports.col.averageNet, render: r => fill(S.common.unit.bps, {value: fmt(r.avg_net_bps)})},
      {label: S.common.label.available, render: r => fmtDur(r.available_s)}, {label: S.reports.col.longestStreak, render: r => fmtDur(r.longest_s)}]});
    const wins = DataTable({rows: p.window_list, columns: [
      {label: S.common.label.from, render: w => fmtDateTime(w.start_ts), align: 'left'}, {label: S.common.label.to, render: w => fmtDateTime(w.end_ts)}, {label: S.reports.col.lasted, render: w => fmtDur(w.duration_s)},
      {label: S.reports.col.largestNet, render: w => fill(S.common.unit.bps, {value: fmt(w.max_net_bps)})}, {label: S.reports.col.bestRoute, render: w => w.best_route, align: 'left'}]});
    return Card({title: p.pair, meta: p.windows > p.window_list.length ? fill(S.reports.msg.windowsShown, {shown: p.window_list.length, total: p.windows}) : fill(S.reports.msg.windowsCount, {n: p.windows}), class: 'card--inner'},
      h('h3', {text: S.reports.title.routes}), routes, h('h3', {text: S.reports.title.whenAvailable}), wins);
  }

    this.el = el;
    this.onShow = (sub) => {
      days.input.max = days.input.placeholder = setting('collector.history_days'); days.input.placeholder = fill(S.reports.placeholder.daysMax, {n: setting('collector.history_days')});
      load().catch(fail);
      const id = Number(sub); if (id) openReport(id); else { open = null; render(detail, null); }
    };
  }
}
