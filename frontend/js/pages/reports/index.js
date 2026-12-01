import { api } from '../../api/index.js';
import { Badge } from '../../components/badge.js';
import { Button, whileBusy } from '../../components/button.js';
import { Card, Note } from '../../components/card.js';
import { DataTable, actionsColumn } from '../../components/data-table.js';
import { askConfirm } from '../../components/dialog.js';
import { NumberField, SelectField, TextField } from '../../components/fields/index.js';
import { Form } from '../../components/form.js';
import { StatsRow } from '../../components/stats.js';
import { act, toast } from '../../components/toast.js';
import { h, render } from '../../core/dom.js';
import { fmt, fmtDateTime, fmtDur } from '../../core/format.js';
import { session } from '../../core/session.js';
import { setting } from '../../core/settings.js';

const PERIODS = [[60, 'Last hour'], [360, 'Last 6 hours'], [1440, 'Last 24 hours'], [4320, 'Last 3 days'], [10080, 'Last 7 days']].map(([value, label]) => ({value, label}));
const SORTS = [['hits', 'Most common'], ['max_net_bps', 'Largest gap'], ['available_s', 'Longest available'], ['pair', 'Pair name']].map(([value, label]) => ({value, label}));
const span = r => `${fmtDateTime(r.period_from)} → ${fmtDateTime(r.period_to)}`;

const fail = e => toast(e.message, 'bad');

/** Reports: scan the stored quote history of the active user's watchlist for a period and save what arbitrage was found. A saved report never changes. */
export function createReportsPage() {
  let reports = [], open = null, openPair = null;
  const period = new SelectField({label: 'Period', options: PERIODS, value: 1440});
  const days = new NumberField({label: 'Or custom days', min: 0, step: 'any', placeholder: 'e.g. 14', width: 'num'});
  const threshold = new NumberField({label: 'Counts as arbitrage above (bps net)', step: 'any', value: 0, width: 'mid'});
  const name = new TextField({label: 'Name (optional)', placeholder: 'Report date and time', width: 'wide'});
  const generate = Button({label: 'Generate report', submit: true});
  const listHost = h('div'), detail = h('div');
  const el = h('section', {}, h('h1', {text: 'Reports'}),
    Card({title: 'New report'}, Form({onSubmit: () => whileBusy(generate, create, 'Scanning…')}, period.el, days.el, threshold.el, name.el, generate),
      Note('Scans the stored price history of every pair on your watchlist. Pick a period, or type a number of days (decimals allowed, it overrides the dropdown); history is kept for the number of days set in Admin > Settings. A route counts when its net gap, after both taker fees, is above the threshold. Time is counted in collector cycles.')),
    Card({title: 'Saved reports'}, listHost), detail);

  async function load() {
    if (session.activeId == null) { render(listHost, Note('Pick a user first.')); render(detail, null); return; }
    reports = await api.reports.list(session.activeId); drawList();
  }

  function drawList() {
    render(listHost, DataTable({rows: reports, empty: 'no reports yet', columns: [
      {label: 'Name', key: 'name', align: 'left'}, {label: 'Created', align: 'left', render: r => fmtDateTime(r.created_at)}, {label: 'Period', align: 'left', render: span, class: 'mut'},
      {label: 'Net above', render: r => `${fmt(r.min_net_bps)} bps`}, {label: 'Pairs found', render: r => `${r.pairs_found} / ${r.pairs_checked}`},
      actionsColumn(r => [Button({label: 'Open', variant: 'secondary', size: 'sm', onClick: () => { location.hash = `#reports/${r.id}`; }}),
        Button({label: 'Delete', variant: 'danger', size: 'sm', onClick: () => remove(r)})])]}));
  }

  async function create() {
    let minutes = period.number;                                         // a custom number of days overrides the dropdown
    if (days.input.value !== '') {
      if (!(days.number > 0)) { toast('Custom days must be more than 0', 'bad'); return; }
      minutes = Math.max(1, Math.round(days.number * 1440));
    }
    const body = {user_id: session.activeId, minutes, min_net_bps: threshold.number ?? 0};
    if (name.value.trim()) body.name = name.value.trim();
    const r = await act(() => api.reports.create(body), 'Report saved');
    if (r) { name.clear(); location.hash = `#reports/${r.id}`; }
  }

  async function remove(r) {
    if (!await askConfirm(`Delete report "${r.name}"?\n\nThis also deletes its ${r.pairs_found} pair summaries with their routes and availability windows. This cannot be undone.`, 'Delete report')) return;
    if (await act(() => api.reports.remove(r.id), 'Report deleted')) { if (open?.id === r.id) { open = null; openPair = null; render(detail, null); location.hash = '#reports'; } load(); }
  }

  async function openReport(id) {
    try { open = await api.reports.get(id); } catch (e) { toast(e.message, 'bad'); return; }
    openPair = null; sortField.value = 'hits'; drawDetail();
  }

  const sortField = new SelectField({label: 'Sort by', options: SORTS, value: 'hits'}).onChange(() => drawDetail());

  function drawDetail() {
    if (!open) { render(detail, null); return; }
    const key = sortField.value, rows = [...open.pairs].sort((a, b) => key === 'pair' ? a.pair.localeCompare(b.pair) : b[key] - a[key]);
    const table = DataTable({rows, empty: 'No arbitrage above the threshold in this period.', columns: [
      {label: 'Pair', key: 'pair', align: 'left'}, {label: 'Hits', key: 'hits'}, {label: 'Largest net', render: p => `${fmt(p.max_net_bps)} bps`}, {label: 'Average net', render: p => `${fmt(p.avg_net_bps)} bps`},
      {label: 'Available', render: p => fmtDur(p.available_s)}, {label: 'Longest streak', render: p => fmtDur(p.longest_s)}, {label: 'Windows', key: 'windows'},
      {label: 'First → last seen', render: p => `${fmtDateTime(p.first_seen)} → ${fmtDateTime(p.last_seen)}`, class: 'mut'}, {label: 'Best route', align: 'left', render: p => p.best_route},
      actionsColumn(p => Button({label: openPair === p.id ? 'Hide' : 'Details', variant: 'secondary', size: 'sm', onClick: () => { openPair = openPair === p.id ? null : p.id; drawDetail(); }}))]});
    const total = open.pairs.length;
    render(detail, Card({title: open.name, meta: span(open)},
      StatsRow([{label: 'Pairs with arbitrage', value: `${total} of ${open.pairs_checked}`, tone: total ? 'pos' : null}, {label: 'Samples', value: open.samples}, {label: 'Threshold', value: `${fmt(open.min_net_bps)} bps net`}]),
      h('div', {class: 'toolbar'}, sortField.el), h('div', {class: 'table-wrap'}, table), pairDetail(),
      Note('Time available = hits x the collector cycle seen in that period. A streak ends when a route drops below the threshold or samples are more than 2.5 cycles apart. Fees are the ones at the time the report was made.')));
  }

  function pairDetail() {
    const p = open.pairs.find(x => x.id === openPair); if (!p) return null;
    const routes = DataTable({rows: p.routes, columns: [
      {label: 'Buy', key: 'buy_label', align: 'left'}, {label: 'Sell', key: 'sell_label', align: 'left'}, {label: 'Fees', render: r => `${fmt(r.buy_fee_bps, 1)} + ${fmt(r.sell_fee_bps, 1)} bps`},
      {label: 'Hits', key: 'hits'}, {label: 'Largest net', render: r => `${fmt(r.max_net_bps)} bps`}, {label: 'Average net', render: r => `${fmt(r.avg_net_bps)} bps`},
      {label: 'Available', render: r => fmtDur(r.available_s)}, {label: 'Longest streak', render: r => fmtDur(r.longest_s)}]});
    const wins = DataTable({rows: p.window_list, columns: [
      {label: 'From', render: w => fmtDateTime(w.start_ts), align: 'left'}, {label: 'To', render: w => fmtDateTime(w.end_ts)}, {label: 'Lasted', render: w => fmtDur(w.duration_s)},
      {label: 'Largest net', render: w => `${fmt(w.max_net_bps)} bps`}, {label: 'Best route', render: w => w.best_route, align: 'left'}]});
    return Card({title: p.pair, meta: p.windows > p.window_list.length ? `showing the ${p.window_list.length} longest of ${p.windows} windows` : `${p.windows} window(s)`, class: 'card--inner'},
      h('h3', {text: 'Routes'}), h('div', {class: 'table-wrap'}, routes), h('h3', {text: 'When it was available'}), h('div', {class: 'table-wrap'}, wins));
  }

  return {
    el,
    show(sub) {
      days.input.max = days.input.placeholder = setting('collector.history_days'); days.input.placeholder = `up to ${setting('collector.history_days')}`;
      load().catch(fail);
      const id = Number(sub); if (id) openReport(id); else { open = null; render(detail, null); }
    },
    hide() {},
  };
}
