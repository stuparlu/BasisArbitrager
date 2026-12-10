import { api } from '../../api/index.js';
import { S, fill } from '../../common/literals/index.js';
import { Badge } from '../../components/primitives/badge.js';
import { Button, whileBusy } from '../../components/primitives/button.js';
import { Card, Note } from '../../components/primitives/card.js';
import { DataTable, showTable, actionsColumn } from '../../components/display/data-table.js';
import { askConfirm } from '../../components/feedback/dialog.js';
import { NumberField, SelectField, TextField } from '../../components/inputs/fields/index.js';
import { Form } from '../../components/inputs/form.js';
import { StatsRow } from '../../components/primitives/stats.js';
import { act, toast } from '../../components/feedback/toast.js';
import { h, render } from '../../core/dom/build.js';
import { Page } from '../../core/view/page.js';
import { fmt, fmtDateTime, fmtDur, polish } from '../../common/format/index.js';
import { session } from '../../core/state/session.js';
import { settings } from '../../core/state/settings.js';
import {RouteLiterals} from '../../common/literals/routes/RouteLiterals.js';

const PERIODS = [[60, S.labels.reports.period.hour], [360, S.labels.reports.period.hours6], [1440, S.labels.reports.period.hours24], [4320, S.labels.reports.period.days3], [10080, S.labels.reports.period.days7]].map(([value, label]) => ({value, label}));
const SORTS = [['hits', S.labels.reports.sort.hits], ['max_net_bps', S.labels.reports.sort.maxNet], ['available_s', S.labels.reports.sort.available], ['pair', S.labels.reports.sort.pair]].map(([value, label]) => ({value, label}));
const span = r => fill(S.labels.common.unit.range, {from: fmtDateTime(r.period_from), to: fmtDateTime(r.period_to)});

const fail = e => toast(e.message, 'bad');

/** Reports: scan the stored quote history of the active user's watchlist for a period and save what arbitrage was found. A saved report never changes. */
export class ReportsPage extends Page {
  constructor() {
    super();
  let reports = [], open = null, openPair = null;
  const period = new SelectField({label: S.labels.common.label.period, options: PERIODS, value: 1440});
  const days = new NumberField({label: S.labels.reports.label.days, min: 0, step: 'any', placeholder: S.placeholders.reports.placeholder.days, width: 'num'});
  const threshold = new NumberField({label: S.labels.reports.label.threshold, step: 'any', value: 0, width: 'mid'});
  const name = new TextField({label: S.labels.reports.label.name, placeholder: S.placeholders.reports.placeholder.name, width: 'wide'});
  const generate = Button({label: S.buttons.reports.btn.generate, submit: true});
  const listHost = h('div'), detail = h('div');
  const el = h('section', {}, h('h1', {text: S.titles.nav.pages.reports}),
    Card({title: S.titles.reports.title.newReport}, Form({onSubmit: () => whileBusy(generate, create, S.messages.reports.msg.scanning)}, period.el, days.el, threshold.el, name.el, generate),
      Note(S.notes.reports.note.newReport)),
    Card({title: S.titles.reports.title.saved}, listHost), detail);

  async function load() {
    if (session.activeId == null) { render(listHost, Note(S.notes.reports.note.pickUser)); render(detail, null); return; }
    reports = await api.reports.list(session.activeId); drawList();
  }

  function drawList() {
    showTable(listHost, {rows: reports, empty: S.empty.reports.empty.reports, columns: [
      {label: S.labels.common.label.name, key: 'name', align: 'left'}, {label: S.titles.reports.col.created, align: 'left', render: r => fmtDateTime(r.created_at)}, {label: S.labels.common.label.period, align: 'left', render: span, class: 'mut'},
      {label: S.titles.reports.col.netAbove, render: r => fill(S.labels.common.unit.bps, {value: fmt(r.min_net_bps)})}, {label: S.titles.reports.col.pairsFound, render: r => fill(S.labels.common.unit.ratio, {a: r.pairs_found, b: r.pairs_checked})},
      actionsColumn(r => [Button({label: S.buttons.reports.btn.open, variant: 'secondary', size: 'sm', onClick: () => { location.hash = RouteLiterals.href(RouteLiterals.PAGES.reports, r.id); }}),
        Button({label: S.buttons.common.btn.delete, variant: 'danger', size: 'sm', onClick: () => remove(r)})])]});

  }

  async function create() {
    let minutes = period.number;                                         // a custom number of days overrides the dropdown
    if (days.input.value !== '') {
      if (!(days.number > 0)) { toast(S.messages.reports.msg.customDays, 'bad'); return; }
      minutes = Math.max(1, Math.round(days.number * 1440));
    }
    const body = {user_id: session.activeId, minutes, min_net_bps: threshold.number ?? 0};
    if (name.value.trim()) body.name = name.value.trim();
    const r = await act(() => api.reports.create(body), S.messages.reports.msg.reportSaved);
    if (r) { name.clear(); location.hash = RouteLiterals.href(RouteLiterals.PAGES.reports, r.id); }
  }

  async function remove(r) {
    if (!await askConfirm(fill(S.messages.reports.confirm.deleteReport, {name: r.name, count: r.pairs_found}), S.messages.reports.confirm.deleteReportTitle)) return;
    if (await act(() => api.reports.remove(r.id), S.messages.reports.msg.reportDeleted)) { if (open?.id === r.id) { open = null; openPair = null; render(detail, null); location.hash = RouteLiterals.href(RouteLiterals.PAGES.reports); } load(); }
  }

  async function openReport(id) {
    try { open = await api.reports.get(id); } catch (e) { toast(e.message, 'bad'); return; }
    openPair = null; sortField.value = 'hits'; drawDetail();
  }

  const sortField = new SelectField({label: S.labels.reports.label.sortBy, options: SORTS, value: 'hits'}).onChange(() => drawDetail());

  function drawDetail() {
    if (!open) { render(detail, null); return; }
    const key = sortField.value, rows = [...open.pairs].sort((a, b) => key === 'pair' ? a.pair.localeCompare(b.pair) : b[key] - a[key]);
    const table = DataTable({rows, empty: S.empty.reports.empty.detail, columns: [
      {label: S.labels.common.label.pair, key: 'pair', align: 'left'}, {label: S.labels.common.label.hits, key: 'hits'}, {label: S.titles.reports.col.largestNet, render: p => fill(S.labels.common.unit.bps, {value: fmt(p.max_net_bps)})}, {label: S.titles.reports.col.averageNet, render: p => fill(S.labels.common.unit.bps, {value: fmt(p.avg_net_bps)})},
      {label: S.labels.common.label.available, render: p => fmtDur(p.available_s)}, {label: S.titles.reports.col.longestStreak, render: p => fmtDur(p.longest_s)}, {label: S.labels.common.label.windows, key: 'windows'},
      {label: S.titles.reports.col.firstLast, render: p => fill(S.labels.common.unit.range, {from: fmtDateTime(p.first_seen), to: fmtDateTime(p.last_seen)}), class: 'mut'}, {label: S.titles.reports.col.bestRoute, align: 'left', render: p => p.best_route},
      actionsColumn(p => Button({label: openPair === p.id ? S.buttons.reports.btn.hide : S.buttons.reports.btn.details, variant: 'secondary', size: 'sm', onClick: () => { openPair = openPair === p.id ? null : p.id; drawDetail(); }}))]});
    const total = open.pairs.length;
    render(detail, Card({title: open.name, meta: span(open)},
      StatsRow([{label: S.labels.reports.stat.pairsWithArbitrage, value: fill(S.messages.reports.msg.pairsOf, {total, checked: open.pairs_checked}), tone: total ? 'pos' : null}, {label: S.labels.reports.stat.samples, value: open.samples}, {label: S.labels.reports.stat.threshold, value: fill(S.messages.reports.msg.bpsNet, {value: fmt(open.min_net_bps)})}]),
      h('div', {class: 'toolbar'}, sortField.el), table, pairDetail(),
      Note(S.notes.reports.note.detail)));
  }

  function pairDetail() {
    const p = open.pairs.find(x => x.id === openPair); if (!p) return null;
    const routes = DataTable({rows: p.routes, columns: [
      {label: S.titles.reports.col.buy, align: 'left', render: r => polish(r.buy_label)}, {label: S.titles.reports.col.sell, align: 'left', render: r => polish(r.sell_label)}, {label: S.titles.reports.col.fees, render: r => fill(S.labels.common.unit.feePair, {buy: fmt(r.buy_fee_bps, 1), sell: fmt(r.sell_fee_bps, 1)})},
      {label: S.labels.common.label.hits, key: 'hits'}, {label: S.titles.reports.col.largestNet, render: r => fill(S.labels.common.unit.bps, {value: fmt(r.max_net_bps)})}, {label: S.titles.reports.col.averageNet, render: r => fill(S.labels.common.unit.bps, {value: fmt(r.avg_net_bps)})},
      {label: S.labels.common.label.available, render: r => fmtDur(r.available_s)}, {label: S.titles.reports.col.longestStreak, render: r => fmtDur(r.longest_s)}]});
    const wins = DataTable({rows: p.window_list, columns: [
      {label: S.labels.common.label.from, render: w => fmtDateTime(w.start_ts), align: 'left'}, {label: S.labels.common.label.to, render: w => fmtDateTime(w.end_ts)}, {label: S.titles.reports.col.lasted, render: w => fmtDur(w.duration_s)},
      {label: S.titles.reports.col.largestNet, render: w => fill(S.labels.common.unit.bps, {value: fmt(w.max_net_bps)})}, {label: S.titles.reports.col.bestRoute, render: w => w.best_route, align: 'left'}]});
    return Card({title: p.pair, meta: p.windows > p.window_list.length ? fill(S.messages.reports.msg.windowsShown, {shown: p.window_list.length, total: p.windows}) : fill(S.messages.reports.msg.windowsCount, {n: p.windows}), class: 'card--inner'},
      h('h3', {text: S.titles.reports.title.routes}), routes, h('h3', {text: S.titles.reports.title.whenAvailable}), wins);
  }

    this.el = el;
    this.onShow = (sub) => {
      days.input.max = days.input.placeholder = settings.get('collector.history_days'); days.input.placeholder = fill(S.placeholders.reports.placeholder.daysMax, {n: settings.get('collector.history_days')});
      load().catch(fail);
      const id = Number(sub); if (id) openReport(id); else { open = null; render(detail, null); }
    };
  }
}
