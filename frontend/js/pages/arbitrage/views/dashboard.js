import { api } from '../../../api/index.js';
import { Badge } from '../../../components/badge.js';
import { Button, setLabel, setVariant, whileBusy } from '../../../components/button.js';
import { Card, Note } from '../../../components/card.js';
import { DataTable } from '../../../components/data-table.js';
import { NumberField } from '../../../components/fields/index.js';
import { act, toast } from '../../../components/toast.js';
import { h, render } from '../../../core/dom.js';
import { fmt, fmtPx } from '../../../core/format.js';
import { lifecycle } from '../../../core/lifecycle.js';
import { ms } from '../../../core/settings.js';
import { session } from '../../../core/session.js';

const ageSeconds = (m, now) => m.fetched_at ? Math.round((now - m.fetched_at) / 1000) : null;

const marketTable = (w, now) => DataTable({
  rows: w.markets, empty: 'no enabled markets on the watched exchanges',
  rowClass: m => { const age = ageSeconds(m, now); return age == null || age > 60 ? 'stale' : ''; },       // no quote yet, or the collector is not refreshing it
  columns: [
    {label: 'Market', key: 'label', align: 'left'}, {label: 'Bid', render: m => fmtPx(m.bid)}, {label: 'Ask', render: m => fmtPx(m.ask)},
    {label: 'Bid size', render: m => fmt(m.bid_depth, 4)}, {label: 'Ask size', render: m => fmt(m.ask_depth, 4)}, {label: 'Fee bps', render: m => fmt(m.fee_taker_bps, 1)},
    {label: 'Age', render: m => ageSeconds(m, now) == null ? 'no data' : ageSeconds(m, now) + 's'},
  ]});

const routeTable = w => DataTable({
  rows: w.routes.slice(0, 6), empty: 'waiting for quotes', rowClass: r => r.alert ? 'alert-row' : '',
  columns: [
    {label: 'Buy', render: r => 'buy ' + r.buy, align: 'left'}, {label: 'Sell', render: r => 'sell ' + r.sell, align: 'left'},
    {label: 'Gross bps', render: r => fmt(r.gross_bps, 1)},
    {label: 'Net bps', render: r => fmt(r.net_bps, 1), cellClass: r => r.net_bps >= 0 ? 'pos' : 'neg'},
    {label: 'Coins', render: r => fmt(r.coins, 4)},
  ]});

const watchCard = (w, now) => Card({class: w.enabled ? '' : 'stale',
  title: [w.pair, w.enabled ? null : [' ', Badge('paused')], ' ', h('span', {class: 'mut', text: `alert at net ≥ ${fmt(w.min_gap_bps, 1)} bps`}), w.best?.alert ? [' ', Badge('gap', 'ok')] : null]},
  h('div', {class: 'grid2'}, marketTable(w, now), routeTable(w)));

/** Live gaps of the active user's watchlist + collector controls. */
export function createDashboard() {
  const life = lifecycle();
  const collectBtn = Button({label: 'Start collecting', onClick: toggleCollect});
  const interval = new NumberField({label: 'every', suffix: 's', inline: true, min: 5, max: 3600, value: 10}).onChange(saveInterval);
  const refreshBtn = Button({label: 'Refresh now', variant: 'secondary', onClick: () => whileBusy(refreshBtn, async () => { await act(() => api.refresh()); load(); })});
  for (const x of [collectBtn, interval.el, refreshBtn]) x.classList.add('admin-only');          // the collector is run by an administrator
  const info = h('span', {class: 'mut'}), cards = h('div');
  const el = h('section', {}, h('h1', {text: 'Dashboard'}), h('div', {class: 'toolbar'}, collectBtn, interval.el, refreshBtn, info), cards);

  async function load() {
    if (session.activeId == null) return;
    const d = await api.dashboard(session.activeId), s = d.state, now = Date.now();
    setLabel(collectBtn, s.collecting ? 'Stop collecting' : 'Start collecting'); setVariant(collectBtn, s.collecting ? 'danger' : 'primary');
    if (document.activeElement !== interval.input) interval.value = s.interval_s;
    const errs = Object.values(s.errors || {});
    render(info, `${s.runs} runs${s.took_s != null ? `, last ${s.took_s}s` : ''}`, errs.length ? [' · ', h('span', {class: 'neg', text: `${errs.length} market error(s): ${errs[0]}`})] : null);
    render(cards, d.watches.length ? d.watches.map(w => watchCard(w, now)) : Card({class: 'mut'}, "Nothing on this user's watchlist yet. Add a pair on the Watchlist page."));
  }
  async function toggleCollect() {
    const on = collectBtn.textContent.startsWith('Start');
    await act(() => (async () => { if (interval.number != null) await api.settings.patch({'collector.interval_s': interval.number}); return api.collector.set(on); })(), on ? 'Collecting' : 'Stopped'); load();
  }
  function saveInterval() { return act(() => api.settings.patch({'collector.interval_s': interval.number}), 'Interval saved'); }
  const poll = () => { if (!document.hidden) load().catch(() => {}); };

  return {
    id: 'dashboard', label: 'Dashboard', el,
    show() { life.stop(); load().catch(e => toast(e.message, 'bad')); life.every(() => ms('ui.poll_s'), poll); },
    hide() { life.stop(); },
  };
}
